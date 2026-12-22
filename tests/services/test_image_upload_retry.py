"""A failed CDN upload must be retried on the next scrape, not kept forever (#457)."""

from contextlib import contextmanager
from unittest.mock import MagicMock, Mock

import pytest

from services.image_processing_service import ImageProcessingService

SOURCE = "https://www.dogstrust.org.uk/images/800x600/dogs/3662774/068Tf00000eYhBiIAK.jpg"
CDN = "https://images.rescuedogs.me/dogs-trust/dolly.jpg"


class _Database:
    """Hands out one stored dog's photo, and knows whether a connection is open."""

    def __init__(self, stored_primary, stored_original):
        self.row = (stored_primary, stored_original)
        self.opened = 0
        self.open_now = False

    @contextmanager
    def connect(self):
        self.opened += 1
        self.open_now = True
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value.fetchone.return_value = self.row
        try:
            yield conn
        finally:
            self.open_now = False


def _service_and_database(stored_primary, stored_original):
    database = _Database(stored_primary, stored_original)

    def upload(*args, **kwargs):
        assert not database.open_now, "a connection is held while a photo uploads (#859)"
        return CDN, True

    r2 = Mock()
    r2.upload_image_with_circuit_breaker.side_effect = upload
    return ImageProcessingService(r2_service=r2), r2, database


@pytest.mark.unit
class TestPrimaryImageUploadRetry:
    def test_unchanged_source_already_on_cdn_is_reused(self):
        service, r2, database = _service_and_database(CDN, SOURCE)

        result = service.process_primary_image({"name": "Dolly", "primary_image_url": SOURCE}, (11271,), database.connect)

        assert result["primary_image_url"] == CDN
        r2.upload_image_with_circuit_breaker.assert_not_called()

    def test_unchanged_source_left_off_cdn_by_a_failed_upload_is_retried(self):
        service, r2, database = _service_and_database(SOURCE, SOURCE)

        result = service.process_primary_image({"name": "Dolly", "primary_image_url": SOURCE}, (11271,), database.connect)

        r2.upload_image_with_circuit_breaker.assert_called_once()
        assert result["primary_image_url"] == CDN
        assert result["original_image_url"] == SOURCE

    def test_changed_source_is_uploaded(self):
        service, r2, database = _service_and_database(CDN, SOURCE)
        new_source = SOURCE.replace("eYhBiIAK", "egy92IAA")

        result = service.process_primary_image({"name": "Dolly", "primary_image_url": new_source}, (11271,), database.connect)

        r2.upload_image_with_circuit_breaker.assert_called_once()
        assert result["original_image_url"] == new_source

    def test_a_new_dog_needs_no_connection(self):
        """Nothing is stored to compare its photo with (#569)."""
        service, r2, database = _service_and_database(None, None)

        assert service.process_primary_image({"name": "Dolly", "primary_image_url": SOURCE}, None, database.connect)["primary_image_url"] == CDN
        assert database.opened == 0
