"""Scraper implementation for Woof Project organization."""

import re
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

from scrapers.base_scraper import BaseScraper
from utils.shared_extraction_patterns import gallery_urls

USER_AGENT = "Mozilla/5.0 (compatible; RescueDogAggregator/1.0)"

# A dog's own page: /adoption/<slug>/, relative or on any host
DOG_PAGE = re.compile(r"^(?:https?://[^/]+)?/adoption/[^/]+/?$")

# Card badges that mean the dog can't be adopted, and those that only promote an available dog
UNAVAILABLE_BADGES = {"adopted", "reserved"}
PROMOTION_BADGES = {"spotlight", "waiting longest"}


class WoofProjectScraper(BaseScraper):
    """Scraper for Woof Project rescue organization.

    The site is static HTML (Astro, rebuilt in December 2026, #807). The
    listing is one page of <article class="acard"> cards; a dog's page has
    its name in the <h1>, facts in <dl class="facts">, a photo gallery and a
    "My story" section.
    """

    def __init__(self, config_id: str = "woof-project", organization_id=None):
        if organization_id is not None:
            super().__init__(organization_id=organization_id)
        else:
            super().__init__(config_id=config_id)

        self.base_url = "https://woofproject.eu"
        self.listing_url = "https://woofproject.eu/adoption/"

    def collect_data(self) -> list[dict[str, Any]]:
        """Available dogs, each with its page's details."""
        available_dogs = self.get_animal_list()

        # Record every external_id before filtering, so stale detection sees all listed dogs
        for dog in available_dogs:
            dog["external_id"] = self._generate_external_id(dog["url"])
            dog["adoption_url"] = dog["url"]

        if self.skip_existing_animals and available_dogs:
            dogs_to_process = self.filtering_service.filter_existing_animals(available_dogs)
        else:
            dogs_to_process = available_dogs

        all_dogs_data = []
        for dog_info in dogs_to_process:
            try:
                self.respect_rate_limit()
                dog_data = self.scrape_animal_details(dog_info["url"])
                if dog_data:
                    all_dogs_data.append(dog_data)
            except Exception as e:
                self.logger.error(f"Error collecting data for {dog_info.get('url', 'unknown')}: {e}")
        return all_dogs_data

    def _standardize_name(self, name: str | None) -> str | None:
        """Title-case a name ("LISBON" -> "Lisbon", "MAX-ZEUS" -> "Max-Zeus")."""
        if not name:
            return None
        return "-".join(part.title() for part in name.strip().split("-"))

    def get_animal_list(self) -> list[dict[str, str]]:
        """Available dogs from the listing, one page. A failed load raises ListingIncompleteError."""
        response = self.get_listing_page(self.listing_url, headers={"User-Agent": USER_AGENT})
        soup = BeautifulSoup(response.text, "html.parser")
        return [dog for dog in map(self._available_dog, soup.select("article.acard")) if dog]

    def _available_dog(self, card: Tag) -> dict[str, str] | None:
        """The dog on a listing card, or None if it is adopted or reserved."""
        name = card.find("h3")
        link = card.find("a", href=DOG_PAGE)
        if name is None or link is None:
            self.logger.warning(f"Listing card without a name or dog link: {card.get('data-id')}")
            return None
        dog_name = name.get_text(" ", strip=True)
        # Badge text starts with an icon ("♛ Spotlight"), so match on the words
        badges = {re.sub(r"[^a-z ]", "", badge.get_text(" ", strip=True).lower()).strip() for badge in card.select(".badge")}
        # The site also marks status with a class (badge--reserved), whatever the wording
        status_classes = {cls.removeprefix("badge--") for badge in card.select(".badge") for cls in badge.get("class", [])}
        if (badges | status_classes) & UNAVAILABLE_BADGES:
            return None
        if badges - PROMOTION_BADGES:
            # A badge the site hasn't used before: keep the dog rather than hide it
            self.logger.warning(f"Unknown badge {sorted(badges - PROMOTION_BADGES)!r} on {dog_name}: listed as available")
        return {"name": dog_name, "url": urljoin(self.base_url, str(link["href"]))}

    def scrape_animal_details(self, url: str) -> dict[str, Any] | None:
        """A dog's page as a scraped dog, or None if it can't be read."""
        try:
            soup = self._fetch_detail_page(url)
            if not soup:
                return None

            h1 = soup.find("h1")
            name = h1.get_text(" ", strip=True) if h1 else None
            facts = self._extract_facts(soup)
            breed = facts.get("looks like")
            age = self._normalize_age(facts.get("estimated age"))
            size = self._normalize_size(facts.get("size"))
            sex = self._normalize_sex(facts.get("sex"))
            photos = [urljoin(self.base_url, self._largest(img)) for img in soup.select(".gal .slide img[src]")]
            primary_image_url = photos[0] if photos else None

            # Missing values stay None: never store a breed, size, age or sex the rescue didn't state
            result = {
                "name": self._standardize_name(name),
                "external_id": self._generate_external_id(url),
                "adoption_url": url,
                "primary_image_url": primary_image_url,
                "image_urls": gallery_urls(primary_image_url, photos),
                "breed": breed,
                "age": age,
                "size": size,
                "sex": sex,
                "animal_type": "dog",
                "status": "available",
            }

            properties = {
                "description": self._extract_story(soup),
                "location": facts.get("location"),
                "measurements": facts.get("measurements"),
                "in_care_since": facts.get("in our care since"),
                "health": self._list_items(soup, ".vet li") or None,
                "good_with": self._list_items(soup, "ul.good li:not(.good__need)") or None,
                "ideal_home": next(iter(self._list_items(soup, "ul.good li.good__need")), None),
            }
            # A fact the page didn't give is left out, not stored as null (#568)
            result["properties"] = {key: value for key, value in properties.items() if value is not None}

            return self.process_animal(result)

        except Exception as e:
            self.logger.error(f"Error scraping detail page {url}: {e}")
            return None

    @staticmethod
    def _largest(img: Tag) -> str:
        """The widest srcset candidate; photos on media.woofproject.eu put a 768px resize in src."""
        candidates = []
        for candidate in str(img.get("srcset") or "").split(","):
            url, _, width = candidate.strip().partition(" ")
            if url and width.endswith("w") and width[:-1].isdigit():
                candidates.append((int(width[:-1]), url))
        return max(candidates)[1] if candidates else str(img["src"])

    def _extract_facts(self, soup: BeautifulSoup) -> dict[str, str]:
        """The <dl class="facts"> list as lower-cased label -> value."""
        facts = {}
        for dt in soup.select("dl.facts dt"):
            dd = dt.find_next_sibling("dd")
            value = dd.get_text(" ", strip=True) if dd else ""
            # Missing data is left out, never shown as "Unknown"
            if value and value.lower() != "unknown":
                facts[dt.get_text(" ", strip=True).lower()] = value
        return facts

    def _extract_story(self, soup: BeautifulSoup) -> str | None:
        """The "My story" paragraphs, one per line pair. Its container differs with and without a video."""
        heading = next((h for h in soup.find_all("h2") if h.get_text(strip=True).lower() == "my story"), None)
        prose = heading.parent.select_one(".prose") if heading else None
        if prose is None:
            return None
        paragraphs = [p.get_text(" ", strip=True) for p in prose.find_all(["p", "li"])]
        return "\n\n".join(p for p in paragraphs if p) or None

    def _list_items(self, soup: BeautifulSoup, selector: str) -> list[str]:
        """List item texts without their ✓ / ♥ markers."""
        items = []
        for li in soup.select(selector):
            for marker in li.find_all("i"):
                marker.extract()
            text = li.get_text(" ", strip=True)
            if text:
                items.append(text)
        return items

    def _normalize_sex(self, value: str | None) -> str | None:
        text = (value or "").strip().lower()
        if text == "male":
            return "Male"
        if text == "female":
            return "Female"
        return None

    def _normalize_age(self, value: str | None) -> str | None:
        """Pass the stated age through, dropping a trailing "old" ("4 years old")."""
        if not value:
            return None
        return re.sub(r"\s+old$", "", value.strip(), flags=re.IGNORECASE)

    # Checked in this order so "extra small" isn't read as small
    _SIZE_PATTERNS = (
        ("Tiny", r"\b(tiny|x[- ]?small|xtra small|extra small)\b"),
        ("Medium", r"medium"),
        ("Small", r"small"),
        ("Large", r"large|giant"),
    )
    _SIZE_ORDER = ("Tiny", "Small", "Medium", "Large")

    def _normalize_size(self, value: str | None) -> str | None:
        """Map "Medium", "Xtra Small", "Small to Medium" to a size; a range takes its upper end."""
        text = (value or "").lower()
        found = set()
        for category, pattern in self._SIZE_PATTERNS:
            if re.search(pattern, text):
                found.add(category)
                text = re.sub(pattern, " ", text)
        return max(found, key=self._SIZE_ORDER.index) if found else None

    def _fetch_detail_page(self, url: str) -> BeautifulSoup | None:
        try:
            response = requests.get(url, timeout=self.timeout, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except Exception as e:
            self.logger.error(f"Error fetching detail page {url}: {e}")
            return None

    def _generate_external_id(self, url: str) -> str:
        """The page slug with a 'wp-' prefix (kept from the WordPress site, so ids stay stable)."""
        return f"wp-{url.rstrip('/').split('/')[-1]}"
