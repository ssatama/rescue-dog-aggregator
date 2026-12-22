#!/usr/bin/env python3
"""Age and weight from free text, and photo gallery URLs, shared by the scrapers."""

import re
from urllib.parse import urlparse


def extract_age_from_text(text: str | None) -> float | None:
    """
    Extract age in decimal years from text using consolidated patterns.

    Consolidates age extraction logic from:
    - theunderdog: extract_age_years(), extract_age_text()
    - misis_rescue: extract_age_from_text()
    - rean: extract_age()

    Args:
        text: Text containing age information

    Returns:
        Age in decimal years or None if not extractable
    """
    if not text:
        return None

    text = text.lower().strip()

    # Pattern 1: "around X years", "around 2 years", "around two years"
    match = re.search(
        r"around\s+(two|three|four|five|six|seven|eight|nine|ten|\d+(?:\.\d+)?)\s+years?",
        text,
    )
    if match:
        age_text = match.group(1)
        # Convert word to number
        word_to_num = {
            "two": 2,
            "three": 3,
            "four": 4,
            "five": 5,
            "six": 6,
            "seven": 7,
            "eight": 8,
            "nine": 9,
            "ten": 10,
        }
        if age_text in word_to_num:
            return float(word_to_num[age_text])
        try:
            return float(age_text)
        except ValueError:
            pass

    # Pattern 2: "X months old", "18 months"
    match = re.search(r"(\d+(?:\.\d+)?)\s+months?\s*(?:old)?", text)
    if match:
        months = float(match.group(1))
        return round(months / 12.0, 2)

    # Pattern 3: "2-3 years", "8-10 years" (take average)
    match = re.search(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\s+years?", text)
    if match:
        year1 = float(match.group(1))
        year2 = float(match.group(2))
        return (year1 + year2) / 2.0

    # Pattern 4: "3 years old", "approximately 3 years", "nearly 2 years old"
    match = re.search(
        r"(?:nearly|approximately|roughly|about|exactly)?\s*(\d+(?:\.\d+)?)\s+years?\s*(?:old)?",
        text,
    )
    if match:
        return float(match.group(1))

    # Pattern 5: "8+ years", "3+ years old" (use minimum)
    match = re.search(r"(\d+(?:\.\d+)?)\+\s*years?", text)
    if match:
        return float(match.group(1))

    # Pattern 6: "under 1 year", "less than 2 years"
    match = re.search(r"(?:under|less than)\s+(\d+(?:\.\d+)?)\s+years?", text)
    if match:
        max_years = float(match.group(1)) - 0.5  # Estimate
        return max(max_years, 0.5)

    # Pattern 7: Written numbers - "two years", "eighteen months"
    number_map = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
        "eleven": 11,
        "twelve": 12,
        "thirteen": 13,
        "fourteen": 14,
        "fifteen": 15,
        "sixteen": 16,
        "seventeen": 17,
        "eighteen": 18,
        "nineteen": 19,
        "twenty": 20,
    }
    for word, num in number_map.items():
        if f"{word} year" in text:
            return float(num)
        if f"{word} month" in text:
            return round(num / 12.0, 2)

    # Pattern 8: Veterinary estimates (from misis_rescue)
    match = re.search(
        r"(?:vet|veterinary).*?(?:estimates?|assessment).*?(\d+(?:\.\d+)?)\s*(?:years?|y)",
        text,
    )
    if match:
        return float(match.group(1))

    # Pattern 9: "vet estimated her X y" patterns
    match = re.search(r"vet estimated.*?(\d+(?:\.\d+)?)\s*y", text)
    if match:
        return float(match.group(1))

    # Pattern 10: "4 y old", "roughly 3 y old"
    match = re.search(r"(?:roughly|approximately|about)?\s*(\d+(?:\.\d+)?)\s*y\s+old", text)
    if match:
        return float(match.group(1))

    # Pattern 11: Age categories to estimated years
    if "puppy" in text:
        return 0.5
    elif "young" in text or "adolescent" in text:
        return 1.5
    elif "adult" in text:
        return 3.0
    elif "senior" in text:
        return 8.0

    return None


def extract_weight_from_text(text: str | None) -> float | None:
    """
    Extract weight in kg from text with unit conversion.

    Consolidates weight extraction logic from:
    - theunderdog: extract_size_and_weight()
    - misis_rescue: extract_weight_kg()
    - rean: extract_weight()

    Args:
        text: Text containing weight information

    Returns:
        Weight in kg as float or None if not extractable
    """
    if not text:
        return None

    text_lower = text.lower()

    # Pattern 1: Multiple weights - "was 35kg, now 30kg" (take the last/current one)
    multiple_weights = re.findall(r"(\d+\.?\d*)\s*k(?:g|ilos?)", text_lower, re.IGNORECASE)
    if len(multiple_weights) > 1:
        # Take the last weight mentioned (most current)
        return float(multiple_weights[-1])

    # Pattern 2: Ranges with "around" - "✔️weighs around 22-25kg"
    match = re.search(r"weighs\s+around\s+(\d+\.?\d*)-(\d+\.?\d*)\s*k(?:g|ilos?)", text_lower)
    if match:
        weight1 = float(match.group(1))
        weight2 = float(match.group(2))
        return (weight1 + weight2) / 2

    # Pattern 3: Range with kg - "15-20kg", "(15-20kg)"
    match = re.search(r"(\d+\.?\d*)-(\d+\.?\d*)\s*k(?:g|ilos?)", text_lower)
    if match:
        weight1 = float(match.group(1))
        weight2 = float(match.group(2))
        return (weight1 + weight2) / 2

    # Pattern 4: "weighs X kg" - specific weighing mentions
    match = re.search(r"weighs\s+(\d+\.?\d*)\s*k(?:g|ilos?)", text_lower)
    if match:
        return float(match.group(1))

    # Pattern 5: "weight: 15 kg" - formatted weight info
    match = re.search(r"weight:\s*(\d+\.?\d*)\s*k(?:g|ilos?)", text_lower)
    if match:
        return float(match.group(1))

    # Pattern 6: Simple kg mentions - "30kg", "(around 30kg)"
    match = re.search(r"(\d+\.?\d*)\s*k(?:g|ilos?)", text_lower)
    if match:
        return float(match.group(1))

    # Pattern 7: Pounds conversion - "20 pounds", "44 lbs"
    match = re.search(r"(\d+\.?\d*)\s*(?:pounds?|lbs?)", text_lower)
    if match:
        pounds = float(match.group(1))
        return round(pounds * 0.453592, 1)  # Convert to kg

    return None


# Photo galleries (#487)

_WORDPRESS_SIZE_SUFFIX = re.compile(r"-\d+x\d+(_c)?(?=\.[a-z]+$)", re.I)
_UNVIEWABLE_IMAGE_SUFFIXES = (".heic", ".heif", ".tif", ".tiff", ".pdf")


def wordpress_original(url: str) -> str:
    """The upload a WordPress resize was made from: "host/2026/05/a-600x600.jpg" -> "host/2026/05/a.jpg".

    Used to spot the same photo in two sizes, e.g. a hero resize and its
    full-size gallery original. WordPress keeps resizes next to their
    original, so the folder is part of the key: "2025/03/1.jpg" and
    "2025/04/1.jpg" are different photos.
    """
    parsed = urlparse(url)
    folder, _, name = parsed.path.rpartition("/")
    return f"{parsed.netloc}{folder}/{_WORDPRESS_SIZE_SUFFIX.sub('', name)}"


def gallery_urls(hero: str | None, candidates: list[str]) -> list[str]:
    """Hero first, then the candidates in page order, each photo once.

    Photos are compared by their WordPress original, so resizes don't count
    twice, and formats a browser can't show are skipped.
    """
    urls: list[str] = []
    seen: set[str] = set()
    for url in [hero, *candidates]:
        if not url or url.lower().split("?", 1)[0].endswith(_UNVIEWABLE_IMAGE_SUFFIXES):
            continue
        original = wordpress_original(url)
        if original not in seen:
            seen.add(original)
            urls.append(url)
    return urls
