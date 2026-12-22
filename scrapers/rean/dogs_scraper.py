"""Scraper for REAN (Rescuing European Animals in Need), a UK charity rehoming dogs from Romania."""

import re
import time
from datetime import date
from itertools import count
from typing import Any

import requests
from bs4 import BeautifulSoup, Tag

from scrapers.base_scraper import BaseScraper, ListingIncompleteError
from utils.shared_extraction_patterns import extract_age_from_text, extract_weight_from_text

USER_AGENT = "Mozilla/5.0 (compatible; RescueDogAggregator/1.0)"

# "louis- 4 years old - in Romania", "Daphne 3/4 year old - in Romania", "Danny -1 year old - Newmarket"
_TITLE_AGE = re.compile(
    r"(?:(?<![\d.,/])\d+(?:\s*[.,/–-]\s*\d+)?|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve))"
    r"\s*\+?\s*(?:weeks?|wks?|months?|mths?|years?|yrs?)\b(?:\s+old\b)?",
    re.IGNORECASE,
)
_TITLE_PART = re.compile(r"\s+[-–—]\s*|\s*[-–—]\s+|[()]")
_TITLE_STATUS = re.compile(r"\b(?:reserved|on hold)\b", re.IGNORECASE)
_BEFORE_AGE = re.compile(r"(?:\s+(?:is|now|aged?|around|about|approx\w*|nearly|almost|just|under|over)\b\.?)+$", re.IGNORECASE)
_STORY_AGE = re.compile(r"\d+(?:\.\d+)?\s+(?:months?|years?)\s+old\b", re.IGNORECASE)
# How to apply follows the story; one page splits the first word: "p lease message us"
_STORY_END = re.compile(r"p\s*lease\s+message\s+us|current\s+pets,", re.IGNORECASE)
_DOG_STORY = re.compile(r"\b(?:vaccinated|chipped|spayed|neutered|(?:months?|years?) old)\b", re.IGNORECASE)
# "(Updated 19/8/25)", "(updated1.4.26)", "(uptdated 1.4.26)", day first
_UPDATED = re.compile(r"\(\s*up\w*?\s*(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})\s*\)", re.IGNORECASE)

_SIZES = {"small": "Small", "medium": "Medium", "large": "Large", "big": "Large"}
_SIZE = r"\b(small|medium|large|big)"
_WHEN_GROWN = re.compile(r"\s+(?:when|once)\s+(?:fully\s+)?grown\b")
# The word must describe the dog: "a large dog", "medium to large sized lady",
# "small breed boy", "a big soft boy", "medium once fully grown". Not "a big
# garden", "large dogs" or "a little girl", which says nothing about size (#861).
_DOG_SIZE = re.compile(
    _SIZE + r"(?:\s*(?:to|-|/)\s*(small|medium|large|big))?"
    r"(?:[\s-]*(?:sized?|breed)\b(?!\s+(?:dogs|pups|puppies|breeds)\b)"
    r"|\s+in\s+size\b"
    r"|" + _WHEN_GROWN.pattern + r"|(?:\s+(?!hearted|energy)\w+)?\s+(?:dog|girl|boy|lady|chap|lad)\b)"
)
# Not this dog's: "good with small breed dogs", "not a big girl", "needs a medium sized garden"
_NOT_THIS_DOG = re.compile(r"\b(?:with|like|for|of|by|than|other|another|alongside|near|not|no|never|needs?|sees?)\b|n['’]t\b")

_FEMALE_WORDS = {"she", "her", "hers", "girl", "lady"}


def rean_external_id(name: str, page_type: str) -> str:
    """ID for a REAN dog, which has no ID or page of its own on the site.

    The name and page are the only fields every scrape reads reliably. Hashing
    the age text gave the same dog a new row on every birthday (#421), and the
    photo can change while the dog stays the same.
    """
    return f"rean-{page_type}-{name.lower().replace(' ', '-')}"


def sex_from_pronouns(text: str | None) -> str | None:
    """Male or Female when every gendered word in the story agrees, else None.

    A majority isn't enough: "a volunteer found him and she took him to her
    home" is about a male dog and two of its words say female (#571).
    """
    words = re.findall(r"\b(she|her|hers|girl|lady|he|him|his|boy|chap)\b", (text or "").lower())
    kinds = {word in _FEMALE_WORDS for word in words}
    if len(kinds) != 1:
        return None
    return "Female" if kinds.pop() else "Male"


def split_title(title: str) -> tuple[str, str | None, str | None]:
    """(name, age, place) from "Freddie - 4.5 years old - Norfolk".

    The titles are typed by hand and the name is the dog's id, so notes around
    it are left out: "Lindsey - RESERVED - 5 yrs old" is still Lindsey.
    """
    title = _TITLE_STATUS.sub("", title).strip(" -–—")
    if age := _TITLE_AGE.search(title):
        before, after = title[: age.start()], title[age.end() :]
    else:
        before, _, after = title.partition(" - ")
    names = [part.strip(" -–—") for part in _TITLE_PART.split(before.replace(",", " - ").replace(":", " - "))]
    name = _BEFORE_AGE.sub("", next(filter(None, names), ""))
    # Not a stray rest of the age: "(1 year) 6 months - Norfolk"
    places = [re.sub(r"^in\s+", "", part.strip(" -–—"), flags=re.IGNORECASE) for part in _TITLE_PART.split(after) if not re.search(r"\d", part)]
    return name.title() if name.islower() or name.isupper() else name, age.group(0) if age else None, next(filter(None, places), None)


def age_text(stated: str | None) -> str | None:
    """ "4.5 years", "5 months": the wording stored so far, because a changed text restarts the dog's age (#561)."""
    if not stated:
        return None
    stated = re.sub(r"(\d)\s*,\s*(\d)", r"\1.\2", stated).replace("–", "-")
    stated = re.sub(r"\s*\+?\s*\b(?:yrs?|years?)\b", " years", re.sub(r"\bmths?\b", "months", stated))
    years = extract_age_from_text(stated)
    if not years:
        return stated
    if years < 1:
        return f"{round(years * 12)} months"
    return f"{years:.1f} years" if years != int(years) else f"{int(years)} years"


def story_text(description: Tag) -> str:
    """The dog's story, without the instructions for applying that follow it."""
    for line_break in description.find_all(["br", "p", "li", "div"]):
        line_break.insert_after("\n")
    paragraphs = [" ".join(line.split()) for line in description.get_text().split("\n")]
    text = "\n\n".join(paragraph for paragraph in paragraphs if paragraph)
    if end := _STORY_END.search(text):
        text = text[: end.start()]
    # "a bad start to life.she is"
    return re.sub(r"(?<=[a-z]{2})\.(?=[A-Z]|s?he\b)", ". ", text).strip()


def updated_on(story: str) -> str | None:
    """The day the rescue last edited the entry, so when its age was stated (ISO)."""
    match = _UPDATED.search(story)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year if year > 99 else 2000 + year, month, day).isoformat()
    except ValueError:
        return None


def size_from_story(story: str) -> str | None:
    """The dog's size when the story states it; a range takes its upper end, as at Woof Project."""
    sizes = []
    for clause in re.split(r"[.,;!?\n]", story.lower()):
        checked = 0
        for match in _DOG_SIZE.finditer(clause):
            before, checked = clause[checked : match.start()], match.end()
            if _NOT_THIS_DOG.search(clause, 0, match.start()):
                continue
            size = _SIZES[match.group(2) or match.group(1)]
            # "small now, will grow into a medium girl": the adult counts (#860)
            if "grow" in before or _WHEN_GROWN.search(match.group(0)) or _WHEN_GROWN.match(clause, match.end()):
                return size
            sizes.append(size)
    return sizes[0] if sizes else None


def size_from_weight(weight_kg: float) -> str:
    if weight_kg < 15:
        return "Small"
    return "Medium" if weight_kg < 30 else "Large"


def medical_status(story: str) -> str | None:
    match = re.search(r"(?:(?:spayed|neutered),?\s+)?vaccinated\s+and\s+chipped", story.lower())
    return match.group(0) if match else None


def urgency_level(story: str) -> str:
    urgent = r"\b(?:desperate(?:ly)?|urgent(?:ly)?|emergency|stuck|dire|ready to travel|critical)\b"
    return "urgent" if re.search(urgent, story.lower()) else "standard"


def rescue_context(story: str) -> str | None:
    text = story.lower()
    contexts = []
    if "kill shelter" in text:
        contexts.append("rescued from kill shelter")
    elif "shelter" in text:
        contexts.append("rescued from shelter")
    if "street" in text:
        contexts.append("found on streets")
    if "terrible conditions" in text:
        contexts.append("rescued from terrible conditions")
    if "foster" in text:
        contexts.append("in foster care")
    return ", ".join(contexts) or None


def photo_url(image: Tag | None) -> str | None:
    """The upload behind a lazy-loaded photo: "//img1.wsimg.com/.../louis.jpg/:/cr=t:12%25" -> "https://.../louis.jpg"."""
    if image is None:
        return None
    url = image.get("data-srclazy") or image.get("src") or ""
    if "wsimg.com" not in url:
        return None  # a data: placeholder
    return re.sub(r"^//", "https://", url.split("/:")[0])


class REANScraper(BaseScraper):
    """REAN lists its dogs on two GoDaddy pages, one block per dog: a title, a photo and the story.

    Dogs have no page or ID of their own. Both pages are plain HTML, photos
    included, and the builder numbers the parts of a block alike:
    CONTENT_HEADLINE2, CONTENT_IMAGE2 and CONTENT_DESCRIPTION2 are one dog.
    """

    def __init__(self, config_id="rean", organization_id=None):
        if organization_id is not None:
            super().__init__(organization_id=organization_id)
        else:
            super().__init__(config_id=config_id)
        self.base_url = "https://rean.org.uk"
        self.pages = {
            "romania": "/dogs-%26-puppies-in-romania",
            "uk_foster": "/dogs-in-foster-in-the-uk",
        }

    def collect_data(self) -> list[dict[str, Any]]:
        animals = self.scrape_animals()
        if self.skip_existing_animals:
            return self.filtering_service.filter_existing_animals(animals)
        # Not filtering, so record the ids for stale detection here
        for animal in animals:
            if self.session_manager:
                self.session_manager.record_found_animal(animal["external_id"])
        return animals

    def scrape_animals(self) -> list[dict[str, Any]]:
        """The dogs on both pages.

        A page that can't be fetched, or has no dogs, raises: BaseScraper then
        ends the run as an error and no dog is counted as missing.
        """
        animals = []
        for number, (page_type, path) in enumerate(self.pages.items()):
            if number:
                time.sleep(self.rate_limit_delay)
            url = f"{self.base_url}{path}"
            dogs = self.parse_page(self.fetch_page(url), page_type)
            if not dogs:
                raise ListingIncompleteError(f"REAN {page_type} page {url} has no dogs")

            ids_on_page: dict[str, int] = {}
            for dog in dogs:
                # Two dogs listed under one name must not share a row. The
                # suffix follows page order, so it is only stable while both
                # stay listed; no REAN name has been reused yet.
                external_id = dog["external_id"]
                ids_on_page[external_id] = ids_on_page.get(external_id, 0) + 1
                if ids_on_page[external_id] > 1:
                    dog["external_id"] = f"{external_id}-{ids_on_page[external_id]}"
                    self.logger.warning(f"Two REAN dogs named {dog['name']} on {page_type}; the second is {dog['external_id']}")
                animals.append(dog)
        return animals

    def fetch_page(self, url: str) -> BeautifulSoup:
        for attempt in count():
            try:
                response = requests.get(url, timeout=self.timeout, headers={"User-Agent": USER_AGENT})
                response.raise_for_status()
                return BeautifulSoup(response.content, "html.parser")
            except requests.RequestException as e:
                if attempt >= self.max_retries:
                    raise ListingIncompleteError(f"REAN page {url} failed to load: {e}") from e
                self.logger.warning(f"Attempt {attempt + 1} failed for {url}: {e}")
                time.sleep(2**attempt)

    def parse_page(self, soup: BeautifulSoup, page_type: str) -> list[dict[str, Any]]:
        """Every dog on a page, in page order."""
        dogs = []
        for description in soup.select('[data-aid^="CONTENT_DESCRIPTION"]'):
            number = re.sub(r"\D", "", description["data-aid"])
            block = description.find_parent(attrs={"data-ux": ["ContentCard", "Section"]})
            if block is None:
                continue
            # Other headings in a block are hidden copies, often of a neighbour's title
            headings = [block.find(attrs={"data-aid": aid}) for aid in (f"CONTENT_HEADLINE{number}_RENDERED", "CONTENT_SECTION_TITLE_RENDERED")]
            titles = [" ".join(heading.get_text().split()) for heading in headings if heading]
            title = next((title for title in titles if _TITLE_AGE.search(title)), None)
            photo = photo_url(block.find(attrs={"data-aid": f"CONTENT_IMAGE{number}_RENDERED"}))
            if title is None:
                # A dog without an age has a photo and a dog's story; the page's own notes don't
                if not photo:
                    continue
                title = titles[0] if titles else ""
                if not _DOG_STORY.search(description.get_text()):
                    self.logger.warning(f"Skipped a REAN entry on {page_type} that doesn't read like a dog: {title!r}")
                    continue

            dog = self.build_dog(title, story_text(description), photo, page_type)
            if dog:
                dogs.append(dog)
            else:
                self.logger.warning(f"Skipped a REAN entry on {page_type} with no name")
        return dogs

    def build_dog(self, title: str, story: str, photo: str | None, page_type: str) -> dict[str, Any] | None:
        """One dog, or None without a name: the id is built from it, so nameless entries would share a row (#605)."""
        name, title_age, place = split_title(title)
        if not name:
            return None

        status = _TITLE_STATUS.search(title)
        in_romania = page_type == "romania"
        properties: dict[str, Any] = {
            "source_page": page_type,
            "current_location": "Romania" if in_romania else place or "UK",
            "transport_required": in_romania,
            "medical_status": medical_status(story),
            "rescue_context": rescue_context(story),
            "urgency_level": urgency_level(story),
            "origin_country": "Romania",
            "description": story or None,
        }
        weight_kg = extract_weight_from_text(story)
        if weight_kg:
            properties["weight_kg"] = weight_kg
        # REAN never states the sex; the story's pronouns usually do (#571)
        sex = sex_from_pronouns(story)
        if sex:
            properties["sex_source"] = "pronouns"

        # The story can hold a neighbour's age, so it only counts when the title has none
        story_age = None if title_age else _STORY_AGE.search(story)
        dog = {
            "external_id": rean_external_id(name, page_type),
            # Shown, so the dog doesn't look available, but not part of the id
            "name": f"{name} - {status.group(0).upper()}" if status else name,
            "organization_id": self.organization_id,
            "adoption_url": self.org_config.metadata.website_url if self.org_config else self.base_url,
            "animal_type": "dog",
            "age": age_text(title_age or (story_age.group(0) if story_age else None)),
            "age_stated_at": updated_on(story),
            "breed": None,
            "sex": sex,
            "size": size_from_story(story) or (size_from_weight(weight_kg) if weight_kg else None),
            "properties": properties,
        }
        if photo:
            dog["primary_image_url"] = photo
            # Compared with the stored source, so an unchanged photo isn't uploaded again
            dog["original_image_url"] = photo
        return self.process_animal(dog)
