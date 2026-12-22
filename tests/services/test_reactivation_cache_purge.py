"""A reactivated dog must not keep serving its retirement banner.

`mark_animal_as_seen` sets `active = true` unconditionally, but the scraper
only records an animal for cache invalidation on the "added" and "updated"
branches. A dog that goes missing, is marked inactive, then reappears with
byte-identical data takes the "no_change" branch - so its detail page keeps
serving the cached `noindex` plus "no longer listed" banner for the whole
48h revalidate window while the dog is in fact live again. That the session
manager notes such dogs is tested in test_session_manager_stale_detection.py.
"""

from unittest.mock import Mock

import pytest

from scrapers.base_scraper import BaseScraper


class _ConcreteScraper(BaseScraper):
    """BaseScraper is abstract; the purge helper needs no scraping behaviour."""

    def collect_data(self):
        return []


def _bare_scraper():
    scraper = _ConcreteScraper.__new__(_ConcreteScraper)
    scraper._changed_animal_ids = []
    return scraper


@pytest.mark.unit
def test_scraper_purges_reactivated_animal_on_no_change():
    """A reactivated dog is purged even when its scraped data is identical.

    This is the branch that was missing: `save_animal` returns "no_change",
    so neither the "added" nor "updated" purge fires, yet `active` has just
    flipped back to true and the cached page still says otherwise.
    """
    scraper = _bare_scraper()

    session_manager = Mock()
    session_manager.reactivated_animal_ids = [123]
    scraper.session_manager = session_manager

    scraper._purge_if_reactivated(123)

    assert 123 in scraper._changed_animal_ids


@pytest.mark.unit
def test_scraper_does_not_purge_a_continuously_active_animal():
    scraper = _bare_scraper()

    session_manager = Mock()
    session_manager.reactivated_animal_ids = []
    scraper.session_manager = session_manager

    scraper._purge_if_reactivated(123)

    assert scraper._changed_animal_ids == []
