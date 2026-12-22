import re
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

from scrapers.base_scraper import BaseScraper, DetailPageError, ListingIncompleteError
from utils.birth_dates import age_columns
from utils.dog_size import awaits_grown_size, size_from_height_text
from utils.shared_extraction_patterns import gallery_urls

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; rescue-dog-aggregator)"}

# The labels of the Steckbrief, one text widget per line: "Alter: 01/2026"
_STECKBRIEF_LINE = re.compile(
    r"(Alter|Geschlecht|Rasse|Herkunft|Aufenthaltsort|Gewicht|Schulterhöhe|Charakter|Verträgt sich mit \w+|Verträglich mit \w+"
    r"|Als Zweithund(?: geeignet)?|Halter|Traumzuhause|Schutzgebühr)\s*:\s*(.*)"
)
# Kept in German, as the rescue writes them: the profile prompt reads German (#863)
_GERMAN_PROPERTIES = {
    "Geschlecht": "sex_german",
    "Charakter": "character_german",
    "Halter": "ideal_owner_german",
    "Traumzuhause": "ideal_home_german",
}
# Short widgets on a dog's page are its name and Steckbrief lines; story paragraphs run from ~119 characters
MIN_STORY_WIDGET_CHARS = 80

_BIRTH_DATE = re.compile(r"\b(\d{1,2})/(\d{4})\b")
_IMAGE = re.compile(r"\.(?:jpe?g|png|webp)(?:\?|$)", re.IGNORECASE)
# "in Hessisch Lichtenau", "PS in Holzwickede" (Pflegestelle), "in der Südheide", "in 21401 Thomasburg"
_BEFORE_PLACE = re.compile(r"^(?:PS\s+)?(?:bald\s+)?(?:(?:in|im)\s+)?(?:(?:der|dem)\s+)?(?:\d{5}\s+)?")
_ENGLISH_PLACES = {"München": "Munich", "Köln": "Cologne", "Nürnberg": "Nuremberg", "Hannover": "Hanover", "Deutschland": "Germany"}


def _words(element: Tag) -> str:
    return " ".join(element.get_text().split())


def _outside_site_templates(element: Tag) -> bool:
    """Not in the site's header or footer, which hold the logo and the bank details."""
    return element.find_parent(attrs={"data-elementor-type": ["header", "footer"]}) is None


def text_widgets(page: BeautifulSoup) -> list[str]:
    return [_words(widget) for widget in page.select(".elementor-widget-text-editor") if _outside_site_templates(widget)]


def steckbrief(page: BeautifulSoup) -> dict[str, str]:
    """The Steckbrief's lines by label, blank ones left out."""
    lines = (_STECKBRIEF_LINE.match(widget) for widget in text_widgets(page))
    return {line.group(1): line.group(2).strip() for line in lines if line and line.group(2).strip()}


def story_text(page: BeautifulSoup) -> str | None:
    """The dog's story in the rescue's own German: the widgets long enough to be prose that aren't a Steckbrief line.

    Only known labels count as one, because a story paragraph can open with
    "Ich bin ... ein Menschenhund: ..." too.
    """
    return "\n\n".join(text for text in text_widgets(page) if len(text) >= MIN_STORY_WIDGET_CHARS and not _STECKBRIEF_LINE.match(text)) or None


def photo_urls(page: BeautifulSoup) -> list[str]:
    """The dog's photos: the hero, then the gallery and slider, which link to full-size uploads (#487)."""
    images = [image.get("src", "") for image in page.select(".elementor-widget-image img") if _outside_site_templates(image)]
    links = [link["href"] for link in page.select(".elementor-gallery__container a[href], .swiper-slide a[href]") if _outside_site_templates(link)]
    hero = next(filter(_IMAGE.search, images), None)
    return gallery_urls(hero, [link for link in links if _IMAGE.search(link)])


def birth_text(stated: str | None, card: str) -> str | None:
    """The page's "Alter", or the card's birth date when the page's is missing or a typo.

    "07/20218" is no date. "01/2027" for a dog born 01/2017 is one, and from
    2027 even a possible one, so of two dates the older counts.
    """
    on_card = _BIRTH_DATE.search(card)
    if on_card is None:
        return stated
    if not stated or not age_columns({"age_text": stated, "date_of_birth": stated}).birth_date_min:
        return on_card.group(0)
    on_page = _BIRTH_DATE.search(stated)
    return on_card.group(0) if on_page and _year_month(on_card) < _year_month(on_page) else stated


def _year_month(date: re.Match[str]) -> tuple[int, int]:
    return int(date.group(2)), int(date.group(1))


def sex(stated: str) -> str | None:
    text = stated.lower()
    if re.search(r"weiblich|hündin", text):
        return "Female"
    return "Male" if re.search(r"männlich|rüde", text) else None


def breed(stated: str | None) -> str | None:
    """The rescue's own words; the breed registry reads German.

    It takes any "Schäferhund" for a German Shepherd, but Belgian, White Swiss
    and Caucasian ones are Schäferhunde too, so only "Deutscher" is one (#571).
    """
    return re.sub(r"(?<!deutscher )schäferhund", "Shepherd", stated, flags=re.IGNORECASE) if stated else None


def place(stated: str) -> str | None:
    """ "in Hannover" -> "Hanover", "in Nordmazedonien, häusliches Umfeld" -> "North Macedonia"."""
    if "nordmazedonien" in stated.lower():
        return "North Macedonia"
    name = _BEFORE_PLACE.sub("", stated.strip())
    for german, english in _ENGLISH_PLACES.items():
        name = re.sub(rf"\b{german}\b", english, name)
    return name or None


def measure(stated: str | None, unit: str) -> int | float | None:
    """The first number with this unit: "12,5 kg" -> 12.5."""
    match = re.search(rf"(\d+(?:[.,]\d+)?)\s*{unit}", stated or "", re.IGNORECASE)
    if not match:
        return None
    value = float(match.group(1).replace(",", "."))
    return int(value) if value.is_integer() else value


class DaisyFamilyRescueScraper(BaseScraper):
    """Daisy Family Rescue e.V.: one listing page, then a page per dog, both plain HTML.

    Text stays in German. A word-by-word translation used to replace parts of
    words ("jagt" became "yesgt") and lost breeds (#863).
    """

    def __init__(self, config_id="daisyfamilyrescue", organization_id=None):
        if organization_id is not None:
            super().__init__(organization_id=organization_id)
        else:
            super().__init__(config_id=config_id)
        self.listing_url = "https://daisyfamilyrescue.de/unsere-hunde/"

    def collect_data(self) -> list[dict[str, Any]]:
        dogs = self.get_animal_list()
        if self.skip_existing_animals:
            dogs = self.filtering_service.filter_existing_animals(dogs)
        else:
            # Every listed dog is found, even one whose page then fails (#558)
            self._record_all_found_external_ids(dogs)
        return self.fetch_details(dogs, self._fetch_dog, attempts=self.max_retries + 1)

    def get_animal_list(self) -> list[dict[str, Any]]:
        """The dogs on the listing, without the section of reserved ones.

        Headings and cards are siblings in page order, so a card belongs to the
        last heading before it. The rescue rewords the headings, so any section
        that isn't "reserviert" counts.
        """
        page = BeautifulSoup(self.get_listing_page(self.listing_url, headers=HEADERS).content, "html.parser")
        dogs, reserved, cards, links = [], False, 0, 0
        for element in page.select("h2.elementor-heading-title, article.ecs-post-loop"):
            if element.name == "h2":
                reserved = "reserviert" in element.get_text().lower()
                continue
            cards += 1
            # A card has a link around its photo, too; a newsletter card has none to a dog
            link = next((link for link in element.select("a[href*='/hund-']") if _words(link)), None)
            if link is None:
                continue
            links += 1
            if reserved:
                continue
            url = urljoin(self.listing_url, link["href"])
            dogs.append(
                {
                    "external_id": urlparse(url).path.strip("/").split("/")[0],
                    "name": _words(link).split(" - ")[0].strip(),
                    "adoption_url": url,
                    "card": element.get_text(" ", strip=True),
                }
            )
        if not links:
            raise ListingIncompleteError(f"{self.listing_url} has {cards} cards but no dog links")
        return dogs

    def _fetch_dog(self, listed: dict[str, Any]) -> dict[str, Any]:
        response = requests.get(listed["adoption_url"], headers=HEADERS, timeout=self.timeout)
        response.raise_for_status()
        return self.build_dog(listed, BeautifulSoup(response.content, "html.parser"))

    def build_dog(self, listed: dict[str, Any], page: BeautifulSoup) -> dict[str, Any]:
        facts = steckbrief(page)
        if not facts:
            raise DetailPageError(f"{listed['adoption_url']} has no Steckbrief")

        heading = page.select_one("h1.elementor-heading-title")
        name = (_words(heading) if heading else "") or listed["name"]
        stated_sex = facts.get("Geschlecht", "")
        height = facts.get("Schulterhöhe")
        age_text = birth_text(facts.get("Alter"), listed["card"])
        # A puppy's height today isn't its adult size (#860)
        age_months = age_columns({"age_text": age_text, "date_of_birth": age_text}).age_min_months
        size = size_from_height_text(height, age_months)
        compatibility = [f"{label.rsplit(' ', 1)[1]}: {value}" for label, value in facts.items() if label.startswith(("Verträgt", "Verträglich"))]

        properties = {
            "description": story_text(page),
            **{key: facts.get(label) for label, key in _GERMAN_PROPERTIES.items()},
            "compatibility_german": ", ".join(compatibility),
            "origin": place(facts.get("Herkunft", "")),
            "current_location": place(facts.get("Aufenthaltsort", "")),
            "weight_kg": measure(facts.get("Gewicht"), "kg"),
            # Today's: "im Wachstum (ausgewachsen voraussichtlich 55-60 cm)" gives only the adult's
            "height_cm": measure((height or "").split("(")[0], "cm"),
            "adoption_fee_eur": measure(facts.get("Schutzgebühr"), "€"),
            "spayed_neutered": bool(re.search(r"(?<!un)(?<!nicht )(?:kastriert|sterilisiert)", stated_sex, re.IGNORECASE)),
            # Skip-existing reads the dog again until its page gives a grown size (#631)
            "size_pending": size is None and awaits_grown_size(height, age_months),
        }
        photos = photo_urls(page)
        return {
            "external_id": listed["external_id"],
            "name": name.title() if name.islower() or name.isupper() else name,
            "adoption_url": listed["adoption_url"],
            "animal_type": "dog",
            "status": "available",
            "age_text": age_text,
            "date_of_birth": age_text,  # "01/2026" (#561)
            "sex": sex(stated_sex),
            "breed": breed(facts.get("Rasse")),
            "size": size,
            "primary_image_url": photos[0] if photos else None,
            "image_urls": photos,
            "properties": {key: value for key, value in properties.items() if value},
        }
