"""Delete photos from R2 that nothing shows, so the bucket stays under the free 10 GB.

The cron runs this after every batch. Two kinds of photo go:

- the gallery of a dog not seen for RETIRED_GALLERY_DAYS: its page shows only
  the main photo, which stays. The gallery is also cleared on the row, so a
  dog that comes back fetches its photos again instead of showing dead links.
- any photo no dog or rescue refers to (a replaced photo, a renamed dog).

A file goes once it has been unused for GRACE_DAYS, because cached pages show a
replaced photo until they expire. RECORD_KEY in the bucket holds since when.

By hand (a dry run unless --delete is given):

    uv run python management/image_cleanup.py --database-url "$RAILWAY_DATABASE_URL"
"""

import argparse
import json
import logging
import os
import re
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import unquote

import psycopg2
from botocore.exceptions import ClientError
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from management.seed_dev_data import PHOTOS as SEED_PHOTOS  # noqa: E402
from utils.r2_service import R2Service  # noqa: E402

logger = logging.getLogger(__name__)

PHOTO_PREFIX = "rescue_dogs/"
# Logos and photos the frontend and configs hardcode
KEPT_PREFIX = "rescue_dogs/organizations/"
RETIRED_GALLERY_DAYS = 14
# The longest a cached page can show a replaced photo (DOG_PAGE_REVALIDATE)
GRACE_DAYS = 30
RECORD_KEY = "cleanup/unused_since.json"
# More than this at once means the wrong database or a bug, not a normal week
MAX_SHARE = 0.10
DELETE_BATCH = 1000  # the most one DeleteObjects request takes

_RETIRED = f"NOT active AND COALESCE(last_seen_at, updated_at) < NOW() - INTERVAL '{RETIRED_GALLERY_DAYS} days'"

_REFERENCED_URLS_SQL = f"""
    SELECT primary_image_url FROM animals
    UNION SELECT original_image_url FROM animals
    UNION SELECT logo_url FROM organizations
    UNION SELECT photo ->> 'url'
    FROM animals, jsonb_array_elements(CASE WHEN jsonb_typeof(images) = 'array' THEN images ELSE '[]' END) AS photo
    WHERE NOT ({_RETIRED})
"""

# NULL, not a one-photo gallery: the API falls back to the main photo, and a
# dog that comes back counts as having no gallery yet, so scrapes fetch it
_CLEAR_RETIRED_GALLERIES_SQL = f"UPDATE animals SET images = NULL WHERE {_RETIRED} AND images IS NOT NULL"


class CleanupRefusedError(Exception):
    """The plan looks wrong, so nothing was changed."""


def photo_id(key: str) -> str:
    """The same for an original and its variants: rex_ab12.jpg, rex_ab12_w640.webp -> rex_ab12"""
    return re.sub(r"(_w\d+\.webp|\.[A-Za-z]+)$", "", key)


def referenced_photos(connection: Any, domain: str) -> set[str]:
    prefix = f"https://{domain}/"
    with connection.cursor() as cursor:
        cursor.execute(_REFERENCED_URLS_SQL)
        keys = [url[len(prefix) :] for (url,) in cursor.fetchall() if url and url.startswith(prefix)]
    seeds = [f"{PHOTO_PREFIX}{photo[0]}" for photo in SEED_PHOTOS]
    return {photo_id(form) for key in [*keys, *seeds] for form in (key, unquote(key))}


def unused_objects(objects: list[dict[str, Any]], referenced: set[str]) -> list[dict[str, Any]]:
    return [o for o in objects if o["Key"].startswith(PHOTO_PREFIX) and not o["Key"].startswith(KEPT_PREFIX) and photo_id(o["Key"]) not in referenced]


def _read_unused_since(s3: Any, bucket: str) -> dict[str, str]:
    """Photo id -> the day a cleanup first found it unused."""
    try:
        return json.loads(s3.get_object(Bucket=bucket, Key=RECORD_KEY)["Body"].read())
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey"):
            return {}
        raise


def clean_up_images(connection: Any, delete: bool, grace_days: int = GRACE_DAYS, max_share: float = MAX_SHARE) -> dict[str, Any]:
    if not R2Service.prepare_for_parallel_uploads():
        raise CleanupRefusedError("R2 is not configured")
    s3 = R2Service._get_s3_client()
    bucket = os.environ["R2_BUCKET_NAME"]
    domain = os.environ["R2_CUSTOM_DOMAIN"].removeprefix("https://").removeprefix("http://").rstrip("/")
    today = datetime.now(UTC).date()
    last_day = (today - timedelta(days=grace_days)).isoformat()

    # The bucket first: a photo stored after this can't be in the list
    objects = [o for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket) for o in page.get("Contents", [])]
    unused = unused_objects(objects, referenced_photos(connection, domain))
    # Only photos unused right now are carried over, so one that is used again starts afresh
    before = _read_unused_since(s3, bucket)
    unused_since = {photo: before.get(photo, today.isoformat()) for photo in {photo_id(o["Key"]) for o in unused}}
    due = [o for o in unused if unused_since[photo_id(o["Key"])] <= last_day]
    summary = {
        "bucket_mb": _megabytes(objects),
        "unused_mb": _megabytes(unused),
        "due_objects": len(due),
        "due_mb": _megabytes(due),
    }
    if len(due) > max_share * len(objects):
        raise CleanupRefusedError(f"{len(due)} of {len(objects)} objects are due for deletion, over the {max_share:.0%} limit")
    if not delete:
        return summary

    # Rows before files, so no row is left pointing at a deleted photo
    with connection.cursor() as cursor:
        cursor.execute(_CLEAR_RETIRED_GALLERIES_SQL)
        summary["galleries_cleared"] = cursor.rowcount
    connection.commit()
    # Again, in case a scrape run by hand has just brought a dog back
    due = unused_objects(due, referenced_photos(connection, domain))
    errors = []
    for start in range(0, len(due), DELETE_BATCH):
        batch = [{"Key": o["Key"]} for o in due[start : start + DELETE_BATCH]]
        errors += s3.delete_objects(Bucket=bucket, Delete={"Objects": batch, "Quiet": True}).get("Errors", [])
    gone = {photo_id(o["Key"]) for o in due} - {photo_id(e["Key"]) for e in errors}
    record = {photo: day for photo, day in unused_since.items() if photo not in gone}
    s3.put_object(Bucket=bucket, Key=RECORD_KEY, Body=json.dumps(record).encode(), ContentType="application/json")
    if errors:
        raise RuntimeError(f"{len(errors)} of {len(due)} photo files could not be deleted: {errors[0]}")
    return summary


def _megabytes(objects: list[dict[str, Any]]) -> int:
    return round(sum(o["Size"] for o in objects) / 1e6)


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True, help="The production database: every photo it doesn't mention counts as unused")
    parser.add_argument("--delete", action="store_true", help="Clear the galleries and delete the files")
    parser.add_argument("--grace-days", type=int, default=GRACE_DAYS, help="Below 1, only while no scrape runs: it stores photos before the rows that use them")
    parser.add_argument("--max-share", type=float, default=MAX_SHARE, help="Refuse to delete more than this share of the bucket")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    with closing(psycopg2.connect(args.database_url)) as connection:
        try:
            logger.info(clean_up_images(connection, args.delete, args.grace_days, args.max_share))
        except CleanupRefusedError as refusal:
            logger.error(refusal)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
