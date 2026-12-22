"""Main photos: each source URL reaches R2 once, and one already there isn't fetched again."""

from unittest.mock import MagicMock, Mock

import pytest

from services.image_processing_service import PACED_FAILURES_IN_A_ROW, ImageProcessingService

SITE = "https://rescue.example"
CDN = "https://images.rescuedogs.me/org"


def _dog(name: str, photo: str) -> dict:
    return {"name": name, "primary_image_url": photo}


def _connect(stored: dict[str, str]) -> MagicMock:
    connect = MagicMock()
    connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value.fetchall.return_value = list(stored.items())
    return connect


@pytest.fixture
def r2():
    service = Mock()
    service.upload_image_with_size.side_effect = lambda url, name, org: {"url": f"{CDN}/{url.rsplit('/', 1)[-1]}", "original_url": url}
    return service


@pytest.fixture
def images(r2):
    return ImageProcessingService(r2_service=r2)


def _fetched(r2) -> list[str]:
    return sorted(call.args[0] for call in r2.upload_image_with_size.call_args_list)


@pytest.mark.unit
class TestMainPhotos:
    def test_a_photo_already_on_r2_is_reused(self, images, r2):
        dogs = [_dog("Old", f"{SITE}/old.jpg"), _dog("New", f"{SITE}/new.jpg")]

        images.batch_process_images(dogs, "org", connect=_connect({f"{SITE}/old.jpg": f"{CDN}/stored.jpg"}))

        assert _fetched(r2) == [f"{SITE}/new.jpg"]
        assert [(d["primary_image_url"], d["original_image_url"]) for d in dogs] == [
            (f"{CDN}/stored.jpg", f"{SITE}/old.jpg"),
            (f"{CDN}/new.jpg", f"{SITE}/new.jpg"),
        ]

    def test_dogs_sharing_a_photo_share_one_upload(self, images, r2):
        dogs = [_dog(name, f"{SITE}/litter.jpg") for name in ("A", "B", "C")]

        images.batch_process_images(dogs, "org", connect=_connect({}))

        assert _fetched(r2) == [f"{SITE}/litter.jpg"]
        assert {d["primary_image_url"] for d in dogs} == {f"{CDN}/litter.jpg"}

    def test_without_a_database_everything_is_uploaded(self, images, r2):
        images.batch_process_images([_dog("A", f"{SITE}/a.jpg"), _dog("B", f"{SITE}/b.jpg")], "org")

        assert _fetched(r2) == [f"{SITE}/a.jpg", f"{SITE}/b.jpg"]

    def test_data_urls_and_r2_urls_are_left_alone(self, images, r2):
        dogs = [_dog("Data", "data:image/png;base64,abc"), _dog("Stored", f"{CDN}/x.jpg"), {"name": "None"}]

        assert images.batch_process_images(dogs, "org", connect=_connect({})) == dogs
        r2.upload_image_with_size.assert_not_called()
        assert not any("original_image_url" in d for d in dogs)

    def test_one_failing_photo_keeps_its_source_url_and_costs_the_others_nothing(self, images, r2):
        def upload(url, name, org):
            if url.endswith("a.jpg"):
                raise RuntimeError("boom")
            return {"url": f"{CDN}/b.jpg"}

        r2.upload_image_with_size.side_effect = upload
        dogs = [_dog("A", f"{SITE}/a.jpg"), _dog("B", f"{SITE}/b.jpg")]

        images.batch_process_images(dogs, "org")

        assert [d["primary_image_url"] for d in dogs] == [f"{SITE}/a.jpg", f"{CDN}/b.jpg"]
        assert dogs[0]["original_image_url"] == f"{SITE}/a.jpg"

    def test_without_r2_the_source_urls_stay(self, images, r2):
        r2.prepare_for_parallel_uploads.return_value = False
        dogs = [_dog("A", f"{SITE}/a.jpg")]

        images.batch_process_images(dogs, "org")

        assert dogs[0]["primary_image_url"] == f"{SITE}/a.jpg"
        r2.upload_image_with_size.assert_not_called()


@pytest.mark.unit
class TestPacedMainPhotos:
    """A rescue that asks for pacing gets its main photos fetched one request slot at a time."""

    def test_every_download_waits_for_its_slot(self, images, r2):
        order = Mock()
        order.attach_mock(r2.upload_image_with_size, "fetch")

        images.batch_process_images([_dog(n, f"{SITE}/{n}.jpg") for n in "abc"], "org", pace=order.pace)

        assert [call[0] for call in order.mock_calls] == ["pace", "fetch"] * 3

    def test_a_site_that_refuses_us_isnt_asked_for_the_rest(self, images, r2):
        r2.upload_image_with_size.side_effect = None
        r2.upload_image_with_size.return_value = None
        dogs = [_dog(str(n), f"{SITE}/{n}.jpg") for n in range(10)]

        images.batch_process_images(dogs, "org", pace=Mock())

        assert r2.upload_image_with_size.call_count == PACED_FAILURES_IN_A_ROW
        assert all(d["original_image_url"] == d["primary_image_url"] for d in dogs)
