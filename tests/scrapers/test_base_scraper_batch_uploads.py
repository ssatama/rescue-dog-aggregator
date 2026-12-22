"""Test that BaseScraper uses batch uploads for ALL scrapers."""

from unittest.mock import MagicMock, Mock, patch

import pytest

from scrapers.base_scraper import BaseScraper
from utils.config_models import OrganizationMetadata


@pytest.mark.external
@pytest.mark.integration
@pytest.mark.unit
class TestBaseScraperBatchUploads:
    """Test batch upload functionality in BaseScraper."""

    @pytest.fixture
    def mock_services(self):
        """Create mock services for testing."""
        with (
            patch("scrapers.base_scraper.ConfigLoader") as mock_loader,
            patch("services.image_processing_service.ImageProcessingService") as mock_image_service,
        ):
            # Mock config
            mock_config = Mock()
            mock_config.metadata = OrganizationMetadata()
            mock_config.get_scraper_config_dict.return_value = {
                "rate_limit_delay": 0.1,
                "max_retries": 1,
                "timeout": 10,
            }
            mock_config.name = "TestOrg"
            mock_loader.return_value.load_config.return_value = mock_config

            # Mock image processing service
            mock_image_service_instance = Mock()
            mock_image_service_instance.batch_process_images = Mock(side_effect=lambda animals, *args, **kwargs: animals)
            mock_image_service_instance.batch_process_galleries = Mock(return_value=(0, 0, 0))
            mock_image_service.return_value = mock_image_service_instance

            # Mock progress tracker
            mock_progress_tracker = Mock()
            mock_progress_tracker.update = Mock()
            mock_progress_tracker.should_log_progress = Mock(return_value=False)
            mock_progress_tracker.get_progress_message = Mock(return_value="")
            mock_progress_tracker.log_batch_progress = Mock()
            mock_progress_tracker.track_processing_stats = Mock()
            mock_progress_tracker.track_image_stats = Mock()
            mock_progress_tracker.track_quality_stats = Mock()
            mock_progress_tracker.track_performance_stats = Mock()
            mock_progress_tracker.log_completion_summary = Mock()

            yield {
                "image_service": mock_image_service_instance,
                "config": mock_config,
                "progress_tracker": mock_progress_tracker,
            }

    def test_batch_upload_for_single_animal(self, mock_services):
        """Test that batch upload is used even for a single animal."""

        class TestScraper(BaseScraper):
            def collect_data(self):
                return [
                    {
                        "name": "Test Dog",
                        "external_id": "test-1",
                        "adoption_url": "https://example.com/dog",
                        "primary_image_url": "https://example.com/dog.jpg",
                        "sex": "Female",
                    }
                ]

        scraper = TestScraper(config_id="test")
        scraper.image_processing_service = mock_services["image_service"]
        scraper.database_service = MagicMock()
        scraper.progress_tracker = mock_services["progress_tracker"]

        # Mock database connection
        with patch.object(scraper, "save_animal", return_value=(1, "created")):
            scraper._process_animals_data(scraper.collect_data())

        # Verify batch_process_images was called even for 1 animal
        mock_services["image_service"].batch_process_images.assert_called_once()
        call_args = mock_services["image_service"].batch_process_images.call_args
        assert len(call_args[0][0]) == 1  # First positional arg is animals_data

    @pytest.mark.parametrize("paced", [True, False])
    def test_photos_get_the_scrapers_request_clock_only_when_paced(self, mock_services, paced):
        """pace_photo_downloads hands wait_for_request_slot to both photo steps (#692)."""
        mock_services["config"].get_scraper_config_dict.return_value = {"rate_limit_delay": 0.1, "max_retries": 1, "timeout": 10, "pace_photo_downloads": paced}

        class TestScraper(BaseScraper):
            def collect_data(self):
                return [{"name": "Test Dog", "external_id": "test-1", "adoption_url": "https://example.com/dog", "primary_image_url": "https://example.com/dog.jpg", "sex": "Female"}]

        scraper = TestScraper(config_id="test")
        scraper.image_processing_service = mock_services["image_service"]
        scraper.database_service = MagicMock()
        scraper.progress_tracker = mock_services["progress_tracker"]

        with patch.object(scraper, "save_animal", return_value=(1, "created")):
            scraper._process_animals_data(scraper.collect_data())

        for step in ("batch_process_images", "batch_process_galleries"):
            pace = getattr(mock_services["image_service"], step).call_args.kwargs["pace"]
            assert pace == (scraper.wait_for_request_slot if paced else None)

    @pytest.mark.parametrize(
        ("paced", "counts", "line"),
        [
            (True, (150, 148, 262), "🖼️ Gallery photos: fetched 150, stored 148; 262 left for later runs"),
            (True, (2, 0, 0), "🖼️ Gallery photos: fetched 2, stored 0"),
            (False, (5, 5, 0), "🖼️ Gallery photos: fetched 5, stored 5"),
            (True, (0, 0, 0), None),
        ],
    )
    def test_the_run_log_says_how_many_gallery_photos_were_stored(self, mock_services, paced, counts, line):
        """The image service's INFO is muted in scraper runs, so the scraper logs its counts."""
        mock_services["config"].get_scraper_config_dict.return_value = {"rate_limit_delay": 0.1, "max_retries": 1, "timeout": 10, "pace_photo_downloads": paced}
        mock_services["image_service"].batch_process_galleries.return_value = counts

        class TestScraper(BaseScraper):
            def collect_data(self):
                return [{"name": "Test Dog", "external_id": "test-1", "adoption_url": "https://example.com/dog", "primary_image_url": "https://example.com/dog.jpg", "sex": "Female"}]

        scraper = TestScraper(config_id="test")
        scraper.image_processing_service = mock_services["image_service"]
        scraper.database_service = MagicMock()
        scraper.progress_tracker = mock_services["progress_tracker"]
        scraper.logger = Mock()

        with patch.object(scraper, "save_animal", return_value=(1, "created")):
            scraper._process_animals_data(scraper.collect_data())

        gallery_lines = [call.args[0] for call in scraper.logger.info.call_args_list if "Gallery photos" in call.args[0]]
        assert gallery_lines == ([line] if line else [])
        assert not [call for call in scraper.logger.warning.call_args_list if "Gallery" in call.args[0]]

    def test_batch_upload_with_no_images(self, mock_services):
        """Test that batch upload handles animals with no images gracefully."""

        class TestScraper(BaseScraper):
            def collect_data(self):
                return [
                    {"name": "Dog 1", "external_id": "test-1"},
                    {
                        "name": "Dog 2",
                        "external_id": "test-2",
                        "adoption_url": "https://example.com/dog",
                        "primary_image_url": "https://example.com/dog2.jpg",
                        "sex": "Female",
                    },
                ]  # No image

        scraper = TestScraper(config_id="test")
        scraper.image_processing_service = mock_services["image_service"]
        scraper.database_service = MagicMock()
        scraper.progress_tracker = mock_services["progress_tracker"]

        with patch.object(scraper, "save_animal", return_value=(1, "created")):
            scraper._process_animals_data(scraper.collect_data())

        # Verify batch_process_images was still called
        mock_services["image_service"].batch_process_images.assert_called_once()
        call_args = mock_services["image_service"].batch_process_images.call_args
        # The dog with no image is rejected before any upload (#569)
        assert [dog["external_id"] for dog in call_args[0][0]] == ["test-2"]
