"""The cleanup deletes for good, so these pin down what it must never touch."""

import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import Mock, patch

import pytest
from psycopg2.extras import Json

from management import railway_scraper_cron as cron
from management.image_cleanup import GRACE_DAYS, RECORD_KEY, CleanupRefusedError, clean_up_images, photo_id, unused_objects
from management.seed_dev_data import PHOTOS as SEED_PHOTOS
from utils.r2_service import R2Service

BASE = "https://images.rescuedogs.me/"
TODAY = datetime.now(UTC).date()


def files(name: str) -> list[dict]:
    keys = [f"rescue_dogs/{name}.jpg", *(f"rescue_dogs/{name}_w{w}.webp" for w in (320, 640, 1200))]
    return [{"Key": key, "Size": 1000} for key in keys]


@pytest.mark.unit
class TestUnusedObjects:
    def test_an_original_goes_or_stays_with_its_variants(self):
        objects = files("org/used_1") + files("org/unused_2")

        unused = unused_objects(objects, {"rescue_dogs/org/used_1"})

        assert [o["Key"] for o in unused] == [o["Key"] for o in files("org/unused_2")]

    def test_logos_and_anything_outside_the_photo_folder_stay(self):
        assert unused_objects([*files("organizations/logo"), {"Key": "other/x.jpg", "Size": 1}], set()) == []

    def test_photo_id_keeps_dots_and_width_like_names(self):
        assert photo_id("rescue_dogs/x_e.v./st. bo_ab12.jpg") == photo_id("rescue_dogs/x_e.v./st. bo_ab12_w640.webp") == "rescue_dogs/x_e.v./st. bo_ab12"


@pytest.fixture
def bucket(monkeypatch):
    """A fake bucket: set .objects and .record, read .deleted."""
    monkeypatch.setenv("R2_BUCKET_NAME", "test-bucket")
    monkeypatch.setenv("R2_CUSTOM_DOMAIN", "images.rescuedogs.me")
    s3 = Mock(objects=[], deleted=[], record={}, errors=[])
    s3.get_paginator.return_value.paginate.side_effect = lambda **_: [{"Contents": s3.objects}]

    def delete_objects(Bucket, Delete):
        s3.deleted += [o["Key"] for o in Delete["Objects"]]
        return {"Errors": s3.errors}

    def put_object(Key, Body, **_):
        assert Key == RECORD_KEY
        s3.record = json.loads(Body)

    s3.put_object.side_effect = put_object
    s3.get_object.side_effect = lambda **_: {"Body": BytesIO(json.dumps(s3.record).encode())}
    s3.delete_objects.side_effect = delete_objects
    with patch.object(R2Service, "prepare_for_parallel_uploads", return_value=True), patch.object(R2Service, "_get_s3_client", return_value=s3):
        yield s3


@pytest.mark.database
@pytest.mark.integration
class TestCleanUpImages:
    @pytest.fixture
    def connection(self):
        """Three dogs with a two-photo gallery each: listed, just gone, and long gone."""
        from utils.db_connection import get_db_connection

        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT id FROM organizations LIMIT 1")
                org_id = cursor.fetchone()[0]
                for name, active, days in (("listed", True, 60), ("gone", False, 5), ("longgone", False, 60)):
                    hero, extra = (f"{BASE}rescue_dogs/org/{name}_{n}.jpg" for n in ("hero", "extra"))
                    cursor.execute(
                        """INSERT INTO animals (name, slug, organization_id, external_id, adoption_url, active, last_seen_at, primary_image_url, images)
                           VALUES (%s, %s, %s, %s, 'https://example.org', %s, NOW() - %s * INTERVAL '1 day', %s, %s)""",
                        (name, f"clean-{name}", org_id, f"clean-{name}", active, days, hero, Json([{"url": hero}, {"url": extra}])),
                    )
            conn.commit()
            try:
                yield conn
            finally:
                conn.rollback()
                with conn.cursor() as cursor:
                    cursor.execute("DELETE FROM animals WHERE external_id LIKE 'clean-%'")
                conn.commit()

    @staticmethod
    def galleries(connection) -> dict[str, list[str]]:
        with connection.cursor() as cursor:
            cursor.execute("SELECT name, images FROM animals WHERE external_id LIKE 'clean-%'")
            return {name: [p["url"].rsplit("_", 1)[1] for p in images or []] for name, images in cursor.fetchall()}

    @staticmethod
    def every_photo() -> list[dict]:
        dogs = [o for dog in ("listed", "gone", "longgone") for n in ("hero", "extra") for o in files(f"org/{dog}_{n}")]
        return [*dogs, *files("org/orphan_1"), *files(SEED_PHOTOS[0][0].removesuffix(".jpg"))]

    def test_only_orphans_and_long_gone_dogs_extras_are_deleted(self, connection, bucket):
        bucket.objects = self.every_photo()

        summary = clean_up_images(connection, delete=True, grace_days=0, max_share=0.5)

        assert sorted(bucket.deleted) == sorted(o["Key"] for o in files("org/orphan_1") + files("org/longgone_extra"))
        assert self.galleries(connection) == {"listed": ["hero.jpg", "extra.jpg"], "gone": ["hero.jpg", "extra.jpg"], "longgone": []}
        assert summary["galleries_cleared"] == 1
        assert bucket.record == {}

    def test_a_photo_goes_only_after_the_grace_period(self, connection, bucket):
        """Cached pages show a replaced photo until they expire."""
        bucket.objects = self.every_photo()
        orphan, extra = "rescue_dogs/org/orphan_1", "rescue_dogs/org/longgone_extra"
        long_ago = (TODAY - timedelta(days=GRACE_DAYS)).isoformat()
        # The listed dog's photo was unused once and is used again
        bucket.record = {orphan: long_ago, "rescue_dogs/org/listed_hero": long_ago}

        clean_up_images(connection, delete=True, max_share=0.5)

        assert sorted(bucket.deleted) == sorted(o["Key"] for o in files("org/orphan_1"))
        assert bucket.record == {extra: TODAY.isoformat()}

    def test_a_failed_delete_is_raised_and_tried_again(self, connection, bucket):
        bucket.objects = self.every_photo()
        bucket.errors = [{"Key": "rescue_dogs/org/orphan_1_w320.webp", "Code": "InternalError"}]

        with pytest.raises(RuntimeError, match="1 of 8"):
            clean_up_images(connection, delete=True, grace_days=0, max_share=0.5)

        assert list(bucket.record) == ["rescue_dogs/org/orphan_1"]

    def test_a_dry_run_changes_nothing(self, connection, bucket):
        bucket.objects = self.every_photo()

        assert clean_up_images(connection, delete=False, grace_days=0, max_share=0.5)["due_objects"] == 8

        assert bucket.deleted == []
        assert self.galleries(connection)["longgone"] == ["hero.jpg", "extra.jpg"]

    def test_too_much_to_delete_is_refused_before_anything_changes(self, connection, bucket):
        """The wrong database makes nearly every photo look unused."""
        bucket.objects = self.every_photo()

        with pytest.raises(CleanupRefusedError):
            clean_up_images(connection, delete=True, grace_days=0)

        assert bucket.deleted == []
        assert self.galleries(connection)["longgone"] == ["hero.jpg", "extra.jpg"]


@pytest.mark.unit
class TestCronStep:
    def test_it_never_runs_outside_railway_production(self, monkeypatch):
        """A laptop's .env has the production bucket and a local database."""
        monkeypatch.delenv("RAILWAY_ENVIRONMENT_NAME", raising=False)
        with patch.object(cron, "clean_up_images") as clean:
            assert "skipped" in cron.clean_up_photos()
        clean.assert_not_called()

    def test_a_failure_is_reported_not_raised(self, monkeypatch):
        monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
        with (
            patch.object(cron, "get_db_connection"),
            patch.object(cron, "clean_up_images", side_effect=CleanupRefusedError("too much")),
            patch.object(cron.sentry_sdk, "capture_message") as capture,
        ):
            assert cron.clean_up_photos() == {"error": "too much"}
        capture.assert_called_once()
