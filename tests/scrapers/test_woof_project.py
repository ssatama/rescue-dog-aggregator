"""Woof Project scraper against the Astro site (rebuilt December 2026, #807)."""

import re
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import requests
from bs4 import BeautifulSoup

from scrapers.woof_project.dogs_scraper import WoofProjectScraper

FIXTURES = Path(__file__).parent.parent / "fixtures"
ADOPTION = "https://woofproject.eu/adoption/"


@pytest.fixture
def scraper():
    return WoofProjectScraper(config_id="woof-project")


def _scrape(scraper, html: str, slug: str):
    response = Mock(text=html, raise_for_status=lambda: None)
    with patch("scrapers.woof_project.dogs_scraper.requests.get", return_value=response):
        return scraper.scrape_animal_details(f"{ADOPTION}{slug}/")


def _saved(slug: str) -> str:
    return (FIXTURES / "galleries" / f"woof_{slug}.html").read_text()


def _card(slug: str, name: str, badge: str | None = None) -> str:
    badge_html = f'<span class="badge acard__badge">{badge}</span>' if badge else ""
    return f'<article class="acard" data-id="dogs/{slug}"><a href="/adoption/{slug}/"><div class="acard__photo"><img src="/uploads/{slug}.webp"/>{badge_html}</div><div class="acard__info"><h3>{name}</h3></div></a></article>'


@pytest.mark.unit
class TestWoofProjectListing:
    def test_the_saved_listing(self, scraper):
        html = (FIXTURES / "listings" / "woof_project.html").read_text()

        with patch.object(scraper, "get_listing_page", return_value=Mock(text=html)) as get:
            dogs = scraper.get_animal_list()

        # 18 cards; Scotch is reserved. Spotlight and Waiting longest are promotions.
        assert [dog["name"] for dog in dogs] == [
            "Onyx",
            "Ayaz",
            "Jharna",
            "Shani",
            "Taro",
            "Fargo",
            "Vroula",
            "Moos",
            "Bunney",
            "Anton",
            "Nador",
            "Takies",
            "Rou",
            "Sarita",
            "Chicago",
            "Darren",
            "Banjo",
        ]
        assert dogs[0]["url"] == f"{ADOPTION}onyx/"
        # Same slugs as the WordPress site, so existing dogs keep their ids
        assert scraper._generate_external_id(dogs[0]["url"]) == "wp-onyx"
        get.assert_called_once_with(ADOPTION, headers={"User-Agent": "Mozilla/5.0 (compatible; RescueDogAggregator/1.0)"})

    @pytest.mark.parametrize("badge", ["Reserved", "RESERVED", "Adopted"])
    def test_a_status_badge_marks_the_dog_unavailable(self, scraper, badge):
        card = BeautifulSoup(_card("nala", "Nala", badge), "html.parser").article

        assert scraper._available_dog(card) is None

    @pytest.mark.parametrize("badge", ["♛ Spotlight", "Waiting longest", None])
    def test_a_promotion_badge_keeps_the_dog_quietly(self, scraper, badge):
        card = BeautifulSoup(_card("nala", "Nala", badge), "html.parser").article

        with patch.object(scraper, "logger") as logger:
            assert scraper._available_dog(card) == {"name": "Nala", "url": f"{ADOPTION}nala/"}

        logger.warning.assert_not_called()

    def test_a_status_class_marks_the_dog_whatever_the_wording(self, scraper):
        card = BeautifulSoup(_card("nala", "Nala", "Gereserveerd").replace('class="badge ', 'class="badge badge--reserved '), "html.parser").article

        assert scraper._available_dog(card) is None

    def test_an_absolute_dog_link_on_another_host(self, scraper):
        card = BeautifulSoup(_card("nala", "Nala").replace('href="/adoption/', 'href="https://www.woofproject.eu/adoption/'), "html.parser").article

        assert scraper._available_dog(card) == {"name": "Nala", "url": "https://www.woofproject.eu/adoption/nala/"}

    def test_an_unknown_badge_is_logged_and_the_dog_kept(self, scraper):
        card = BeautifulSoup(_card("nala", "Nala", "Urgent"), "html.parser").article

        with patch.object(scraper, "logger") as logger:
            assert scraper._available_dog(card) == {"name": "Nala", "url": f"{ADOPTION}nala/"}

        assert "urgent" in logger.warning.call_args.args[0]

    def test_a_card_without_a_dog_link_is_logged_and_skipped(self, scraper):
        card = BeautifulSoup('<article class="acard" data-id="dogs/nala"><h3>Nala</h3></article>', "html.parser").article

        with patch.object(scraper, "logger") as logger:
            assert scraper._available_dog(card) is None

        logger.warning.assert_called_once()


@pytest.mark.unit
class TestWoofProjectDogPage:
    def test_a_dog_with_a_video(self, scraper):
        dog = _scrape(scraper, _saved("onyx"), "onyx")

        assert dog["name"] == "Onyx"
        assert dog["external_id"] == "wp-onyx"
        assert dog["adoption_url"] == f"{ADOPTION}onyx/"
        assert dog["sex"] == "Male"
        assert dog["age_text"] == "7 years"
        assert dog["age_min_months"] == 84
        assert dog["size"] == "Small"
        assert dog["breed"] == "Dachshund x Cavalier King Charles Spaniel"
        assert dog["primary_image_url"] == "https://woofproject.eu/uploads/img_0681.webp"
        assert dog["image_urls"][0] == dog["primary_image_url"]
        assert len(dog["image_urls"]) == len(set(dog["image_urls"])) > 1
        assert all("/uploads/" in url for url in dog["image_urls"])

        properties = dog["properties"]
        assert properties["description"].startswith("Hi, I'm Onyx, a gentle, sweet-natured boy")
        assert properties["description"].count("\n\n") == 2
        assert "Share" not in properties["description"]
        assert properties["location"] == "Cyprus"
        assert properties["measurements"] == "Shoulder height 39 cm · Height 49 cm · Length 60 cm"
        assert properties["in_care_since"] == "October 2026"
        assert properties["health"] == ["Vaccinated", "Neutered", "Microchipped", "Full health tests", "EU passport"]
        assert properties["good_with"] == ["Good with dogs"]
        assert properties["ideal_home"].startswith("A calm, patient home where Onyx")

    def test_a_dog_without_a_video_keeps_its_story(self, scraper):
        # Without a video the story sits in section.story, not div.duo__story
        dog = _scrape(scraper, _saved("takies"), "takies")

        assert dog["name"] == "Takies"
        assert dog["properties"]["description"].startswith("Hi, I am Takies.")
        assert dog["properties"]["description"].count("\n\n") == 2
        assert "good_with" not in dog["properties"]
        assert dog["properties"]["ideal_home"] == "A calm home with a gentle touch (good with some dogs)"

    def test_photos_are_the_full_size_upload_not_the_src_resize(self, scraper):
        # On media.woofproject.eu src is a 768px resize; the original is the widest srcset entry
        dog = _scrape(scraper, _saved("takies"), "takies")

        assert dog["primary_image_url"] == "https://media.woofproject.eu/2026/10/3d9d844c05b2933c32902f2fdc066cdc.jpeg"
        assert not any(re.search(r"-\d+x\d+\.jpe?g$", url) for url in dog["image_urls"])

    def test_missing_values_stay_none(self, scraper):
        html = '<html><body><h1>Ghost</h1><div class="gal"><div class="slide"><img src="/uploads/ghost.webp"/></div></div></body></html>'

        dog = _scrape(scraper, html, "ghost")

        assert dog["sex"] is None
        assert dog["age_text"] is None
        assert dog["size"] is None
        assert dog["breed"] is None
        # Missing, not stored as null (#568)
        assert dog["properties"] == {}

    def test_an_unknown_fact_is_left_out(self, scraper):
        html = '<html><body><h1>Ghost</h1><dl class="facts"><div><dt>Location</dt><dd>Unknown</dd></div><div><dt>Sex</dt><dd>Female</dd></div></dl></body></html>'

        dog = _scrape(scraper, html, "ghost")

        assert "location" not in dog["properties"]
        assert dog["sex"] == "Female"

    def test_a_page_that_fails_once_is_read_again_and_one_that_keeps_failing_is_counted(self, scraper, stub_clock):
        """Failed pages used to be dropped without a count, so nothing warned when all of them failed (#862)."""
        scraper.skip_existing_animals = False
        calls = []

        def get(url, **kwargs):
            calls.append(url)
            if "onyx" in url or calls.count(url) == 1:
                raise requests.ConnectionError("reset")
            return Mock(text="<html><body><h1>Takies</h1></body></html>")

        listing = f"<html><body>{_card('onyx', 'Onyx')}{_card('takies', 'Takies')}</body></html>"
        with patch.object(scraper, "get_listing_page", return_value=Mock(text=listing)), patch("scrapers.woof_project.dogs_scraper.requests.get", side_effect=get):
            dogs = scraper.collect_data()

        assert [dog["name"] for dog in dogs] == ["Takies"]
        assert scraper.detail_failures == [f"{ADOPTION}onyx/"]

    @pytest.mark.parametrize(("value", "expected"), [("4 years old", "4 years"), ("7 years", "7 years"), ("8 months", "8 months"), (None, None)])
    def test_age_normalization(self, scraper, value, expected):
        assert scraper._normalize_age(value) == expected

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("Small", "Small"),
            ("Medium", "Medium"),
            ("Large", "Large"),
            ("Small to Medium", "Medium"),
            ("Medium-Large", "Large"),
            ("Xtra Small", "Tiny"),
            ("Enormous", None),
            ("", None),
        ],
    )
    def test_size_normalization(self, scraper, value, expected):
        assert scraper._normalize_size(value) == expected

    @pytest.mark.parametrize(("name", "expected"), [("LISBON", "Lisbon"), ("MAX-ZEUS", "Max-Zeus"), ("  Buddy  ", "Buddy"), ("", None), (None, None)])
    def test_name_standardization(self, scraper, name, expected):
        assert scraper._standardize_name(name) == expected


@pytest.mark.unit
class TestWoofProjectCollectData:
    def test_only_dogs_the_filter_keeps_are_fetched(self, scraper, stub_clock):
        listing = f"<html><body>{_card('onyx', 'Onyx')}{_card('takies', 'Takies')}</body></html>"
        scraper.skip_existing_animals = True
        scraper.filtering_service = Mock(filter_existing_animals=lambda dogs: [dog for dog in dogs if dog["external_id"] == "wp-takies"])

        with patch.object(scraper, "get_listing_page", return_value=Mock(text=listing)), patch.object(scraper, "scrape_animal_details", return_value={"name": "Takies"}) as details:
            dogs = scraper.collect_data()

        assert dogs == [{"name": "Takies"}]
        details.assert_called_once_with(f"{ADOPTION}takies/")
