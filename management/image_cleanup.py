"""Delete photos from R2 that nothing shows, so the bucket stays under the free 10 GB.

The cron runs this after every batch. Two kinds of photo go:

- the gallery of a dog not seen for RETIRED_GALLERY_DAYS: its page shows only
  the main photo, which stays. The gallery is also trimmed on the row, so a
  dog that comes back fetches its photos again instead of showing dead links.
- any photo no dog or rescue refers to (a replaced photo, a renamed dog),
  once it is MIN_AGE_DAYS old.

By hand (a dry run unless --delete is given):

    uv run python management/image_cleanup.py --database-url "$RAILWAY_DATABASE_URL"
"""

import argparse
import logging
import os
import re
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import unquote

import psycopg2
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from management.seed_dev_data import PHOTOS as SEED_PHOTOS  # noqa: E402
from utils.r2_service import R2Service  # noqa: E402

logger = logging.getLogger(__name__)

PHOTO_PREFIX = "rescue_dogs/"
# Logos and photos the frontend and configs hardcode
KEPT_PREFIX = "rescue_dogs/organizations/"
RETIRED_GALLERY_DAYS = 14
MIN_AGE_DAYS = 7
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

_TRIM_RETIRED_GALLERIES_SQL = f"""
    UPDATE animals
    SET images = (SELECT jsonb_agg(photo) FROM jsonb_array_elements(images) AS photo WHERE photo ->> 'url' = primary_image_url)
    WHERE {_RETIRED}
    AND jsonb_typeof(images) = 'array'
    AND EXISTS (SELECT 1 FROM jsonb_array_elements(images) AS photo WHERE photo ->> 'url' IS DISTINCT FROM primary_image_url)
"""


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


def unused_objects(objects: list[dict[str, Any]], referenced: set[str], min_age_days: int = MIN_AGE_DAYS) -> list[dict[str, Any]]:
    """Objects of photos nothing refers to, none of whose files is newer than min_age_days."""
    cutoff = datetime.now(UTC) - timedelta(days=min_age_days)
    recent = {photo_id(o["Key"]) for o in objects if o["LastModified"] >= cutoff}
    kept = referenced | recent
    return [o for o in objects if o["Key"].startswith(PHOTO_PREFIX) and not o["Key"].startswith(KEPT_PREFIX) and photo_id(o["Key"]) not in kept]


def clean_up_images(connection: Any, delete: bool, min_age_days: int = MIN_AGE_DAYS, max_share: float = MAX_SHARE) -> dict[str, Any]:
    if not R2Service.prepare_for_parallel_uploads():
        raise CleanupRefusedError("R2 is not configured")
    s3 = R2Service._get_s3_client()
    bucket = os.environ["R2_BUCKET_NAME"]
    domain = os.environ["R2_CUSTOM_DOMAIN"].removeprefix("https://").removeprefix("http://").rstrip("/")

    # The bucket first: a photo stored after this can't be in the list
    objects = [o for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket) for o in page.get("Contents", [])]
    unused = unused_objects(objects, referenced_photos(connection, domain), min_age_days)
    summary = {
        "bucket_mb": round(sum(o["Size"] for o in objects) / 1e6),
        "unused_objects": len(unused),
        "unused_mb": round(sum(o["Size"] for o in unused) / 1e6),
    }
    if len(unused) > max_share * len(objects):
        raise CleanupRefusedError(f"{len(unused)} of {len(objects)} objects look unused, over the {max_share:.0%} limit")
    if not delete:
        return summary

    # Rows before files, so no row is left pointing at a deleted photo
    with connection.cursor() as cursor:
        cursor.execute(_TRIM_RETIRED_GALLERIES_SQL)
        summary["galleries_trimmed"] = cursor.rowcount
    connection.commit()
    failed = 0
    for start in range(0, len(unused), DELETE_BATCH):
        batch = [{"Key": o["Key"]} for o in unused[start : start + DELETE_BATCH]]
        failed += len(s3.delete_objects(Bucket=bucket, Delete={"Objects": batch, "Quiet": True}).get("Errors", []))
    summary["failed_deletes"] = failed
    return summary


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True, help="The production database: every photo it doesn't mention counts as unused")
    parser.add_argument("--delete", action="store_true", help="Trim the galleries and delete the files")
    parser.add_argument("--min-age-days", type=int, default=MIN_AGE_DAYS)
    parser.add_argument("--max-share", type=float, default=MAX_SHARE, help="Refuse to delete more than this share of the bucket")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    with closing(psycopg2.connect(args.database_url)) as connection:
        try:
            logger.info(clean_up_images(connection, args.delete, args.min_age_days, args.max_share))
        except CleanupRefusedError as refusal:
            logger.error(refusal)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
