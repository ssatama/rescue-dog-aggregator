"""Daisy Family Rescue over plain HTTP, in the rescue's own German (#863).

The listing fixture is the live page of 2026-12-22 with nine of its dogs, two
of them reserved; the dog page is Massimo's of 2026-09-24.
"""

from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import requests
from bs4 import BeautifulSoup

from scrapers.base_scraper import DetailPageError, ListingIncompleteError
from scrapers.daisy_family_rescue.dogs_scraper import DaisyFamilyRescueScraper, birth_text, breed, measure, place, sex, steckbrief, story_text
from utils.unified_standardization import UnifiedStandardizer

FIXTURES = Path(__file__).parents[2] / "fixtures"
LISTING = (FIXTURES / "listings" / "daisy.html").read_text(encoding="utf-8")
MASSIMO = (FIXTURES / "galleries" / "daisy_massimo.html").read_text(encoding="utf-8")

STORY = "Ich bin durch und durch ein Menschenhund: offen, freundlich und immer dabei. Fremde Hunde jagt man bei mir in Landshut nicht."
FOOTER = "Daisy Family Rescue e.V. Deutsche Skatbank DE42 8306 5408 0004 2433 31 BIC GENODEF1SLR Verwendungszweck: Spende für unsere Hunde"


def _page(*widgets: str, heading: str = "Luna") -> BeautifulSoup:
    """Like the live page: a text widget per line, and the site's footer in a template of its own."""

    def texts(lines):
        return "".join(f'<div class="elementor-widget-text-editor"><div class="elementor-widget-container"><p>{line}</p></div></div>' for line in lines)

    return BeautifulSoup(
        f'<h1 class="elementor-heading-title">{heading}</h1><div data-elementor-type="single-post">{texts(widgets)}</div><footer data-elementor-type="footer">{texts([FOOTER])}</footer>',
        "html.parser",
    )


def _response(text: str = "", status: int = 200) -> Mock:
    response = Mock(content=text.encode(), status_code=status)
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(str(status), response=response)
    return response


@pytest.fixture
def scraper():
    scraper = DaisyFamilyRescueScraper()
    scraper.skip_existing_animals = False
    scraper.session_manager = None
    return scraper


def _dog(scraper, *widgets: str, card: str = "Luna", **page) -> dict:
    listed = {"external_id": "hund-luna", "name": "Luna", "adoption_url": "https://daisyfamilyrescue.de/hund-luna/", "card": card}
    return scraper.build_dog(listed, _page(*widgets, **page))


@pytest.mark.unit
class TestListing:
    def test_lists_every_dog_but_the_reserved_ones(self, scraper):
        with patch("requests.get", return_value=_response(LISTING)):
            dogs = scraper.get_animal_list()

        assert [dog["external_id"] for dog in dogs] == ["hund-alma", "hund-denica", "hund-blair", "hund-sandy", "hund-bruno-2", "hund-sharko", "hund-spirit"]
        assert dogs[0]["adoption_url"] == "https://daisyfamilyrescue.de/hund-alma/"
        assert "01/2017" in dogs[5]["card"]

    def test_a_reworded_section_still_counts(self, scraper):
        """The rescue has reworded these headings before."""
        with patch("requests.get", return_value=_response(LISTING.replace("Unsere Rüden", "Unsere Jungs"))):
            assert len(scraper.get_animal_list()) == 7

    def test_no_dog_links_raise_and_say_what_the_page_had(self, scraper):
        """Zero dogs used to end as a warning without a cause (Sentry PYTHON-FASTAPI-Y)."""
        with patch("requests.get", return_value=_response(LISTING.replace("/hund-", "/tiere/"))), pytest.raises(ListingIncompleteError, match="10 cards but no dog links"):
            scraper.collect_data()
        with patch("requests.get", return_value=_response("<html></html>")), pytest.raises(ListingIncompleteError, match="0 cards"):
            scraper.collect_data()

    def test_every_dog_reserved_is_no_failure(self, scraper):
        page = '<h2 class="elementor-heading-title">Wir sind bereits reserviert</h2><article class="ecs-post-loop"><a href="/hund-pepe/">Pepe</a></article>'
        with patch("requests.get", return_value=_response(page)):
            assert scraper.get_animal_list() == []

    def test_a_dog_page_that_fails_is_counted_and_skips_one_dog(self, scraper):
        def get(url, **kwargs):
            if url.endswith("/unsere-hunde/"):
                return _response(LISTING)
            return _response(status=404) if "blair" in url else _response(MASSIMO)

        with patch("requests.get", side_effect=get):
            dogs = scraper.collect_data()

        assert len(dogs) == 6
        assert scraper.detail_failures == ["https://daisyfamilyrescue.de/hund-blair/"]


@pytest.mark.unit
class TestDogPage:
    def test_a_saved_page(self, scraper):
        listed = {"external_id": "hund-massimo", "name": "Massimo", "adoption_url": "https://daisyfamilyrescue.de/hund-massimo/", "card": "Massimo 05/2020"}
        dog = scraper.build_dog(listed, BeautifulSoup(MASSIMO, "html.parser"))
        properties = dog["properties"]

        assert (dog["name"], dog["age_text"], dog["sex"], dog["breed"], dog["size"]) == ("Massimo", "05/2020", "Male", "Mischling", "Large")
        assert (properties["height_cm"], properties["weight_kg"], properties["origin"], properties["current_location"]) == (65, 25, "North Macedonia", "North Macedonia")
        assert properties["character_german"] == "freundlich, aufgeschlossen, neugierig, menschenbezogen"
        assert "Skatbank" not in properties["description"]

    def test_the_story_and_traits_stay_german(self, scraper):
        """The word-by-word translation made "yesgt" of "jagt" and "countrysideshut" of "Landshut"."""
        properties = _dog(scraper, "Alter: 01/2023", "Charakter: ruhig, verschmust", STORY)["properties"]

        assert properties["description"] == STORY
        assert properties["character_german"] == "ruhig, verschmust"

    def test_compatibility_with_dogs_and_cats(self, scraper):
        dog = _dog(scraper, "Verträgt sich mit Hunden: ja", "Verträglich mit Katzen: kann getestet werden")

        assert dog["properties"]["compatibility_german"] == "Hunden: ja, Katzen: kann getestet werden"

    def test_missing_facts_are_left_out(self, scraper):
        dog = _dog(scraper, "Rasse: Mischling", "Alter:")

        assert (dog["age_text"], dog["sex"], dog["size"], dog["primary_image_url"]) == (None, None, None, None)
        assert dog["properties"] == {}

    def test_a_page_without_a_steckbrief_fails_the_dog(self, scraper):
        with pytest.raises(DetailPageError):
            _dog(scraper, STORY)

    def test_the_name_is_the_pages_and_not_in_capitals(self, scraper):
        assert _dog(scraper, "Alter: 01/2023", heading="sharko")["name"] == "Sharko"
        assert _dog(scraper, "Alter: 01/2023", heading="BRUNO JUNIOR")["name"] == "Bruno Junior"

    @pytest.mark.parametrize(("stated", "spayed"), [("weiblich, kastriert", True), ("männlich", None), ("männlich, unkastriert", None), ("weiblich, nicht kastriert", None)])
    def test_spayed_only_when_the_page_says_so(self, scraper, stated, spayed):
        assert _dog(scraper, f"Geschlecht: {stated}")["properties"].get("spayed_neutered") is spayed

    def test_a_growing_dog_has_no_size_and_is_read_again(self, scraper):
        with patch("utils.birth_dates.today_utc") as today:
            today.return_value = date(2026, 12, 22)
            puppy = _dog(scraper, "Alter: 05/2026", "Schulterhöhe: 43 cm (noch im Wachstum)")
            grown = _dog(scraper, "Alter: 05/2020", "Schulterhöhe: ca. 65 cm")

        assert puppy["size"] is None and puppy["properties"]["size_pending"] is True
        assert grown["size"] == "Large" and "size_pending" not in grown["properties"]


@pytest.mark.unit
class TestStoryAndSteckbrief:
    def test_a_long_steckbrief_line_is_not_story(self):
        """hund-bjanka: a Charakter line of 150 characters."""
        line = "Charakter: verschmust, verspielt, aufgeschlossen, menschenbezogen, anhänglich, verträglich, lernfreudig, neugierig, aktiv, sensibel"

        assert story_text(_page(line, STORY)) == STORY
        assert story_text(_page("Als Zweithund geeignet: ja, am liebsten zu einem ruhigen, souveränen Rüden oder einer ruhigen Hündin", STORY)) == STORY

    def test_only_a_steckbrief_means_no_story(self):
        assert story_text(_page("Alter: 01/2026", "Rasse: Mischling")) is None

    def test_a_blank_line_does_not_take_the_next(self):
        """hund-josie: a blank Alter stored "Geschlecht: weiblich" as her age."""
        assert steckbrief(_page("Alter:", "Geschlecht: weiblich")) == {"Geschlecht": "weiblich"}


@pytest.mark.unit
class TestFacts:
    @pytest.mark.parametrize(
        ("stated", "card", "expected"),
        [
            ("05/2020", "Massimo 06/2021", "05/2020"),
            ("01/2027", "sharko 01/2017 • 58cm", "01/2017"),  # Sharko: a birth date in the future
            ("07/20218", "Spirit 07/2018 • 50 cm", "07/2018"),
            ("07/2025", "Sandy 07/2026 • 58 cm", "07/2025"),  # the typo on the card
            ("ca. 8 Monate", "Jason 02/2026 • 40 cm", "ca. 8 Monate"),
            (None, "Luna 01/2021", "01/2021"),
            ("4-5 Jahre", "Malenka 4-5 Jahre • 46 cm", "4-5 Jahre"),
            ("07/20218", "Spirit • 50 cm", "07/20218"),
            (None, "Luna", None),
        ],
    )
    def test_the_card_gives_the_birth_date_when_the_page_has_a_typo(self, stated, card, expected):
        with patch("utils.birth_dates.today_utc") as today:
            today.return_value = date(2026, 12, 22)
            assert birth_text(stated, card) == expected

    def test_a_mistyped_birth_date_that_has_come_true_is_still_a_typo(self):
        with patch("utils.birth_dates.today_utc") as today:
            today.return_value = date(2027, 3, 1)
            assert birth_text("01/2027", "sharko 01/2017 • 58cm") == "01/2017"

    @pytest.mark.parametrize(
        ("stated", "height"),
        [
            ("im Wachstum (ausgewachsen voraussichtlich 55-60 cm)", None),
            ("aktuell ca. 40 cm (ausgewachsen voraussichtlich ca. 55 cm)", 40),
            ("43 cm (Stand Oktober 2026; noch im Wachstum)", 43),
        ],
    )
    def test_the_height_is_todays_not_the_adults(self, scraper, stated, height):
        assert _dog(scraper, "Alter: 12/2025", f"Schulterhöhe: {stated}")["properties"].get("height_cm") == height

    @pytest.mark.parametrize(
        ("stated", "standardized"),
        [
            ("Mischling", "Mixed Breed"),
            ("Yorkshire Terrier", "Yorkshire Terrier"),
            ("Border Collie-Mischling", "Border Collie Cross"),
            ("Vermutlich HSH-Mischling", "Livestock Guardian Dog Cross"),
            ("Herdenschutz-Mischling", "Livestock Guardian Dog Cross"),
            ("Bracken-Mischling", "Hound Cross"),
            ("Deutscher Schäferhund-Mischling", "German Shepherd Dog Cross"),
            ("Belgischer Schäferhund", "Shepherd"),
            ("Schäferhund-Mischling", "Shepherd Cross"),
        ],
    )
    def test_the_registry_reads_the_rescues_breed(self, stated, standardized):
        assert UnifiedStandardizer().apply_full_standardization(breed=breed(stated))["standardized_breed"] == standardized

    @pytest.mark.parametrize(
        ("stated", "expected"),
        [
            ("Nordmazedonien", "North Macedonia"),
            ("in Nordmazedonien, häusliches Umfeld mit Familienanschluss", "North Macedonia"),
            ("in Hannover", "Hanover"),
            ("in der Südheide", "Südheide"),
            ("PS in Holzwickede", "Holzwickede"),
            ("in 21401 Thomasburg", "Thomasburg"),
            ("bei Stuttgart", "bei Stuttgart"),
            ("Landshut", "Landshut"),
            ("Inzell", "Inzell"),
            ("", None),
        ],
    )
    def test_places(self, stated, expected):
        assert place(stated) == expected

    def test_sex_and_measures(self):
        assert [sex(text) for text in ("weiblich, kastriert", "Rüde", "")] == ["Female", "Male", None]
        assert measure("12,5 kg (noch im Wachstum)", "kg") == 12.5
        assert measure("ca. 65 cm", "cm") == 65
        assert measure("im Wachstum", "cm") is None
