"""Every rescue's config names a scraper class that exists."""

import pytest

from scrapers.base_scraper import BaseScraper
from utils.config_loader import ConfigLoader
from utils.secure_scraper_loader import ScraperModuleInfo, SecureScraperLoader

CONFIGS = ConfigLoader().load_all_configs()


@pytest.mark.unit
@pytest.mark.parametrize("org", sorted(CONFIGS))
def test_the_scraper_in_every_config_loads(org):
    scraper = CONFIGS[org].scraper

    loaded = SecureScraperLoader().load_scraper_class(ScraperModuleInfo(module_path=scraper.module, class_name=scraper.class_name))

    assert issubclass(loaded, BaseScraper)
