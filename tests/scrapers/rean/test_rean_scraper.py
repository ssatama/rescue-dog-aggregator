"""REAN on its two saved pages (2026-12-22, scripts and styling removed), and its text rules."""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from bs4 import BeautifulSoup

from scrapers.rean.dogs_scraper import (
    REANScraper,
    age_text,
    medical_status,
    photo_url,
    rean_external_id,
    rescue_context,
    sex_from_pronouns,
    size_from_story,
    split_title,
    updated_on,
    urgency_level,
)
from utils.birth_dates import age_columns

FIXTURES = Path(__file__).parents[2] / "fixtures" / "rean"
PHOTOS = "https://img1.wsimg.com/isteam/ip/a820747c-53ff-4d63-a4ae-ca1899d8137c"

pytestmark = pytest.mark.unit


@pytest.fixture
def scraper():
    scraper = REANScraper()
    scraper.logger = Mock()
    return scraper


@pytest.fixture
def dogs(scraper):
    pages = [Mock(content=(FIXTURES / f"{page}.html").read_bytes()) for page in scraper.pages]
    with patch("scrapers.rean.dogs_scraper.requests.get", side_effect=pages):
        return {dog["external_id"]: dog for dog in scraper.scrape_animals()}


def _block(number: int, title: str, story: str, photo: str = "") -> str:
    image = f'<img data-aid="CONTENT_IMAGE{number}_RENDERED" data-srclazy="{photo}" src="data:image/gif;base64,R0">' if photo else ""
    return f'<div data-ux="ContentCard"><h4 data-aid="CONTENT_HEADLINE{number}_RENDERED">{title}</h4>{image}<div data-aid="CONTENT_DESCRIPTION{number}_RENDERED">{story}</div></div>'


def _parse(scraper, *blocks: str) -> list[dict]:
    return scraper.parse_page(BeautifulSoup("".join(blocks), "html.parser"), "uk_foster")


class TestSavedPages:
    def test_every_dog_is_listed_with_its_own_photo(self, dogs):
        assert {external_id: dog["primary_image_url"].removeprefix(f"{PHOTOS}/") for external_id, dog in dogs.items()} == {
            "rean-romania-louis": "louis.jpg",
            "rean-romania-annie": "annie.jpg",
            "rean-romania-lindsey": "lindsey.jpg",
            "rean-romania-athena": "athena.jpg",
            "rean-romania-sunny": "sunny.jpg",
            "rean-romania-daphne": "daphne.jpg",
            "rean-romania-rocco": "dog.jpg",
            "rean-romania-alexa": "514282681_1190570573111265_9170780346239321032.jpg",
            "rean-uk_foster-freddie": "Freddy1.jpg",
            "rean-uk_foster-danny": "515437836_1172441188257537_6994747783644169215.jpg",
            "rean-uk_foster-george": "George2.jpg",
            # Titled in another kind of block, and missed until #861
            "rean-uk_foster-stanley": "stan.jpg",
            "rean-uk_foster-owen": "owen.jpg",
        }

    def test_sizes_are_the_ones_the_rescue_states(self, dogs):
        """ "A big garden" made Freddie and George Large, "little girl" made Annie Small (#861)."""
        assert {dog["name"]: dog["standardized_size"] for dog in dogs.values()} == {
            "Louis": "Large",
            "Annie": None,
            "Lindsey": "Medium",
            "Athena": "Large",
            "Sunny": None,
            "Daphne": "Medium",
            "Rocco": None,
            "Alexa": "Medium",
            "Freddie": None,
            "Danny": "Medium",  # "will grow into about 15kilos"
            "George": None,
            "Stanley": None,
            "Owen": None,
        }

    def test_a_story_holds_no_heading_and_no_instructions(self, dogs):
        for dog in dogs.values():
            story = dog["properties"]["description"]
            assert dog["name"] in story[:40]
            assert "years old - " not in story and "in Romanialouis" not in story
            assert "message us" not in story and "apply" not in story and "Current pets" not in story
            assert story.endswith((".26)", "/25)"))

    def test_a_story_is_kept_whole(self, dogs):
        assert dogs["rean-romania-annie"]["properties"]["description"] == (
            "Annie is around 1 year old. she is a friendly little girl with people and dogs. she will be vaccinated,spayed,chipped and tested before she travels. (uptdated 1.4.26)"
        )
        # Its instructions are split as "p", "lease message us"
        assert dogs["rean-romania-louis"]["properties"]["description"].endswith("is about 4 years old. (updated 1.4.26)")
        assert dogs["rean-romania-lindsey"]["properties"]["description"].startswith("Lindsey is a small to medium size friendly girl who has had a bad start to life. she is")

    def test_a_neighbours_sentence_does_not_reach_the_dog(self, dogs):
        """Owen's "around 7 months old" sits in the middle of George's instructions (#421)."""
        george = dogs["rean-uk_foster-george"]

        assert george["age_text"] == "4.5 years"
        assert "Shipdam" not in george["properties"]["description"]

    def test_locations_come_from_the_title(self, dogs):
        places = {dog["name"]: dog["properties"]["current_location"] for dog in dogs.values()}

        assert places["Louis"] == "Romania"
        assert (places["Danny"], places["Stanley"], places["Owen"]) == ("Newmarket", "Surrey", "Norfolk")

    def test_an_age_counts_from_the_day_the_rescue_wrote_it(self, dogs):
        owen = dogs["rean-uk_foster-owen"]

        assert (owen["age_text"], owen["age_stated_at"]) == ("7 months", "2026-04-01")
        age = age_columns(owen)
        assert age.age_observed_at.isoformat() == "2026-04-01"
        assert age.age_min_months > 12  # not a puppy in December 2026

    def test_the_properties_the_ai_prompt_uses(self, dogs):
        freddie, louis = dogs["rean-uk_foster-freddie"]["properties"], dogs["rean-romania-louis"]["properties"]

        assert (freddie["urgency_level"], freddie["medical_status"], freddie["transport_required"]) == ("urgent", "neutered, vaccinated and chipped", False)
        assert (louis["urgency_level"], louis["medical_status"], louis["transport_required"]) == ("standard", None, True)
        assert dogs["rean-romania-alexa"]["properties"]["rescue_context"] == "rescued from kill shelter"


class TestParsePage:
    def test_a_dog_without_an_age_is_still_a_dog(self, scraper):
        dogs = _parse(scraper, _block(1, "Bella - Hull", "Bella is lovely and chipped.<br>Current pets, ages of children", "//img1.wsimg.com/ip/bella.jpg/:/rs=w:600"))

        assert [(dog["name"], dog["age_text"], dog["properties"]["current_location"]) for dog in dogs] == [("Bella", None, "Hull")]

    def test_a_reserved_dog_says_so_and_keeps_its_id(self, scraper):
        (dog,) = _parse(scraper, _block(1, "Lindsey - Reserved - 5 years old - Norfolk", "Lindsey is lovely."))

        assert (dog["external_id"], dog["name"]) == ("rean-uk_foster-lindsey", "Lindsey - RESERVED")

    def test_a_dog_without_a_photo_is_not_given_its_neighbours(self, scraper):
        """The old fallback handed out photos by position (#861)."""
        first, second = _parse(scraper, _block(1, "Rex 2 years old", "Rex."), _block(2, "Max 3 years old", "Max.", "//img1.wsimg.com/ip/max.jpg"))

        assert "primary_image_url" not in first
        assert second["primary_image_url"] == "https://img1.wsimg.com/ip/max.jpg"

    def test_the_pages_own_notes_are_not_dogs(self, scraper):
        assert _parse(scraper, _block(1, "Scroll down", "Send us an email.")) == []
        scraper.logger.warning.assert_not_called()

    def test_a_skipped_entry_with_a_photo_is_logged(self, scraper):
        assert _parse(scraper, _block(1, "Send us a message", "Current pets, ages of any children", "//img1.wsimg.com/ip/team.jpg")) == []
        assert "Send us a message" in scraper.logger.warning.call_args.args[0]

    def test_a_story_may_mention_current_pets(self, scraper):
        story = "He gets on with his fosterer's current pets. He is 14kg. (Updated 1.4.26)<br>Please message us. Current pets, ages"
        (dog,) = _parse(scraper, _block(1, "Rex 2 years old", story))

        assert dog["properties"]["description"].endswith("He is 14kg. (Updated 1.4.26)")

    def test_a_nameless_entry_is_skipped_not_saved_as_unknown(self, scraper):
        assert _parse(scraper, _block(1, "3 years old - Hull", "A lovely dog.")) == []
        scraper.logger.warning.assert_called_once()

    def test_two_dogs_listed_under_one_name_get_separate_ids(self, scraper, stub_clock):
        page = BeautifulSoup(_block(1, "Bella 2 years old", "Bella.") + _block(2, "Bella 4 months old", "Bella."), "html.parser")
        with patch.object(scraper, "fetch_page", return_value=page):
            ids = [dog["external_id"] for dog in scraper.scrape_animals()]

        assert ids == ["rean-romania-bella", "rean-romania-bella-2", "rean-uk_foster-bella", "rean-uk_foster-bella-2"]

    def test_an_age_in_the_story_counts_only_without_one_in_the_title(self, scraper):
        first, second = _parse(
            scraper,
            _block(1, "Rex 2 years old", "Rex plays with a 7 months old pup."),
            _block(2, "Max - Hull", "Max is 3 years old. Current pets", "//img1.wsimg.com/ip/max.jpg"),
        )

        assert (first["age_text"], second["age_text"]) == ("2 years", "3 years")


@pytest.mark.parametrize(
    ("title", "parts"),
    [
        ("louis- 4 years old - in Romania", ("Louis", "4 years old", "Romania")),
        ("Annie 1 year old - in Romania", ("Annie", "1 year old", "Romania")),
        ("Daphne 3/4 year old - in Romania", ("Daphne", "3/4 year old", "Romania")),
        ("Danny -1 year old - Newmarket", ("Danny", "1 year old", "Newmarket")),
        ("Freddie - 4.5 years old - Norfolk", ("Freddie", "4.5 years old", "Norfolk")),
        ("Ned - 1 year old - St Albans", ("Ned", "1 year old", "St Albans")),
        ("Dalya - 6 months old", ("Dalya", "6 months old", None)),
        ("Big Ben - 2 years old - Kent", ("Big Ben", "2 years old", "Kent")),
        ("Bella - Hull", ("Bella", None, "Hull")),
        ("Pip - 1 year old - Stoke-on-Trent", ("Pip", "1 year old", "Stoke-on-Trent")),
        ("Mary-Ann 2 years old - Kent", ("Mary-Ann", "2 years old", "Kent")),
        # Typed by hand, so the same dog can come back with a note (#861)
        ("Lindsey - RESERVED - 5 years old - Norfolk", ("Lindsey", "5 years old", "Norfolk")),
        ("Lindsey 5 years old - Norfolk - RESERVED", ("Lindsey", "5 years old", "Norfolk")),
        ("RESERVED - Lindsey - Norfolk", ("Lindsey", None, "Norfolk")),
        ("Lindsey (5 years old) - Norfolk", ("Lindsey", "5 years old", "Norfolk")),
        ("Lindsey around 5 years old - Norfolk", ("Lindsey", "5 years old", "Norfolk")),
        ("Lindsey, 5 yrs old - Norfolk", ("Lindsey", "5 yrs old", "Norfolk")),
        ("Lindsey5 years old - Norfolk", ("Lindsey", "5 years old", "Norfolk")),
        ("Lindsey — just over 5 years old — Norfolk", ("Lindsey", "5 years old", "Norfolk")),
        ("Lindsey 3–4 years old - Norfolk", ("Lindsey", "3–4 years old", "Norfolk")),
        ("Lindsey 5+ years - Norfolk", ("Lindsey", "5+ years", "Norfolk")),
        ("Lindsey five years old - in Romania", ("Lindsey", "five years old", "Romania")),
    ],
)
def test_split_title(title, parts):
    assert split_title(title) == parts


@pytest.mark.parametrize(
    ("story", "size"),
    [
        # Production stories
        ("He will grow into a medium boy once fully grown.", "Medium"),
        ("Dixie is a tiny little pup, she is friendly and will grow into a medium girl once fully grown", "Medium"),
        ("He is a big soft boy, around 2 years old. We need someone who has experience with large dogs.", "Large"),
        ("Leo is a small breed boy, currently around 4.5 months old.", "Small"),
        ("Candy is small in size. Vaccinated and chipped.", "Small"),
        ("Indy is around 7 months old, will be medium once fully grown.", "Medium"),
        ("She is currently around 9 years old, a large girl, but soft gentle and friendly.", "Large"),
        ("Nora is around 3 years old, small size and spayed.", "Small"),
        ("she is a calm and friendly medium to large sized lady.", "Large"),
        ("Freddie needs a home who like long walks and a big garden.", None),
        ("She is a beautiful little girl looking for a home of her own.", None),
        ("They were rescued abandoned as tiny pups in the bushes.", None),
        # Not this dog
        ("She is good with small breed dogs.", None),
        ("He lives with a large dog and two cats.", None),
        ("A big hearted boy.", None),
        ("She is not a big girl.", None),
        ("He isn't a large dog.", None),
        ("He is scared when he sees a large dog.", None),
        ("She needs a medium sized garden.", None),
        ("She is a medium energy girl.", None),
        # The adult's size counts
        ("She is a small girl now and will grow into a large dog.", "Large"),
        ("She is a small girl now but a medium girl once fully grown.", "Medium"),
        ("", None),
    ],
)
def test_size_from_story(story, size):
    assert size_from_story(story) == size


@pytest.mark.parametrize(
    ("story", "day"),
    [
        ("Vaccinated and chipped. (Updated 19/8/25)", "2025-08-19"),
        ("before she travels (updated1.4.26)", "2026-04-01"),
        ("before she travels. (uptdated 1.4.26)", "2026-04-01"),
        ("Vaccinated and chipped. (Update 22/4/2025)", "2025-04-22"),
        ("(Updated 31/2/25)", None),
        ("Rescued on 1.4.26", None),
    ],
)
def test_updated_on(story, day):
    assert updated_on(story) == day


@pytest.mark.parametrize(
    ("stated", "text"),
    [
        ("4.5 years old", "4.5 years"),
        ("1 year old", "1 years"),
        ("4.5 months", "5 months"),
        ("3/4 year old", "4 years"),
        ("5 yrs old", "5 years"),
        ("8 mths", "8 months"),
        ("5+ years", "5 years"),
        ("1,5 years old", "1.5 years"),
        ("five years old", "5 years"),
        ("3–4 years old", "3.5 years"),
        ("8 weeks old", "8 weeks old"),
        (None, None),
    ],
)
def test_age_text_keeps_the_stored_wording(stated, text):
    """A changed text would restart a stored dog's age (#561)."""
    assert age_text(stated) == text


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("//img1.wsimg.com/isteam/ip/a/louis.jpg/:/cr=t:12.48%25,l:0%25/rs=w:600,h:600,cg:true", "https://img1.wsimg.com/isteam/ip/a/louis.jpg"),
        ("https://img1.wsimg.com/isteam/ip/a/bobbie.jpg/::/rs=w:600", "https://img1.wsimg.com/isteam/ip/a/bobbie.jpg"),
        ("https://img1.wsimg.com/isteam/ip/a/bobbie.jpg", "https://img1.wsimg.com/isteam/ip/a/bobbie.jpg"),
        ("data:image/gif;base64,R0lGODlhAQABAAD", None),
    ],
)
def test_photo_url(url, expected):
    assert photo_url(BeautifulSoup(f'<img src="{url}">', "html.parser").img) == expected


def test_the_id_depends_only_on_name_and_page():
    """Hashing the age text gave the same dog a new row every time it got older (#421)."""
    assert rean_external_id("Alexa", "romania") == "rean-romania-alexa"
    assert rean_external_id("Big Ben", "uk_foster") == "rean-uk_foster-big-ben"


@pytest.mark.parametrize(
    ("story", "sex"),
    [
        # Production stories (Annie, Sunny): every gendered word agrees
        ("Annie is around 1 year old. she is a friendly little girl with people and dogs. she will be spayed before she travels.", "Female"),
        ("Sunny is a super friendly little chap around 4 months old. He will be chipped before he travels.", "Male"),
        # The rescuers' pronouns outvote the dog's: not a guess worth showing
        ("Our volunteer found him and she took him to her home.", None),
        ("Rocco is a friendly 5 year old. Vaccinated and chipped.", None),
    ],
)
def test_the_sex_is_guessed_only_when_the_story_agrees(story, sex):
    """#571: REAN never states the sex."""
    assert sex_from_pronouns(story) == sex


@pytest.mark.parametrize(
    ("story", "level"),
    [
        ("Toby desperately needs a loving home.", "urgent"),
        ("George has been stuck in kennels for over a year.", "urgent"),
        ("Vaccinated and ready to travel.", "urgent"),
        ("He came directly from the shelter.", "standard"),
    ],
)
def test_urgency_level(story, level):
    assert urgency_level(story) == level


@pytest.mark.parametrize(
    ("story", "status"),
    [("Spayed, vaccinated and chipped.", "spayed, vaccinated and chipped"), ("Vaccinated and chipped.", "vaccinated and chipped"), ("He will be vaccinated.", None)],
)
def test_medical_status(story, status):
    assert medical_status(story) == status


@pytest.mark.parametrize(
    ("story", "context"),
    [
        ("Rescued from a local kill shelter.", "rescued from kill shelter"),
        ("Found on the streets, now in a shelter.", "rescued from shelter, found on streets"),
        ("Louis is friendly and smart.", None),
    ],
)
def test_rescue_context(story, context):
    assert rescue_context(story) == context
