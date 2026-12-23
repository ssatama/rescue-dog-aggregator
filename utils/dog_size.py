"""One weight scale for every rescue that sizes a dog by weight (#866), one
shoulder-height scale for those that size it by height (#631), and the adult
size in a German height text ("ca. 40 cm, im Wachstum").

Tierschutzverein Europa split at 35/55 cm and Daisy Family Rescue at 40/60 cm
for the same question; 40/60 is the common split. Animal Rescue Bosnia keeps
its own five sizes (with Tiny and XLarge), which the standardizer maps.
"""

import re

SMALL_BELOW_CM = 40
LARGE_FROM_CM = 60

# Younger dogs are still growing: their height today isn't their adult size
ADULT_FROM_MONTHS = 12

_NUMBER = r"(\d+(?:[.,]\d+)?)"
_HEIGHT_RANGE = re.compile(_NUMBER + r"\s*(?:cm)?\s*(?:-|–|bis)\s*" + _NUMBER + r"\s*cm", re.IGNORECASE)
_HEIGHT = re.compile(_NUMBER + r"\s*cm", re.IGNORECASE)
# mittelgroß first: it contains groß. "45 cm groß" is a height, not the word for Large
_SIZE_WORD = r"(mittelgro(?:ß|ss)|klein|(?<!cm )gro(?:ß|ss))"
_SIZES = {"klein": "Small", "mittelgroß": "Medium", "groß": "Large"}
# The rescue's word for the adult: "klein bleibend", "mittelgroßwerdend", "wird groß"
_ADULT_SIZE_WORD = re.compile(_SIZE_WORD + r"\s*(?:bleibend|werdend)|wird\s+" + _SIZE_WORD, re.IGNORECASE)
_NOT_GROWN = re.compile(r"nicht\s+(?:\w+\s+)?ausgewachsen", re.IGNORECASE)
# The adult's height follows ("Endgröße ca. 40 cm", "ausgewachsen ca. 50 cm")
# or, except after Endgröße, comes before ("55 cm (wenn ausgewachsen)", "ca. 50–60 cm werdend")
_FINAL_SIZE = re.compile(r"endgr(?:ö|oe|o)(?:ß|ss)e", re.IGNORECASE)
_ADULT_HEIGHT = re.compile(_FINAL_SIZE.pattern + r"|\bausgewachsen|kaum noch|cm\s*(?:gro(?:ß|ss)\s*)?werdend", re.IGNORECASE)
# \bwachsen keeps "ausgewachsen" (fully grown) out
_GROWING = re.compile(r"wachstum|wächst|\bwachsen|werdend", re.IGNORECASE)


def size_from_height_cm(height_cm: float) -> str | None:
    """Small below 40 cm, Medium below 60 cm, Large from 60 cm; None for no height."""
    if height_cm <= 0:
        return None
    if height_cm < SMALL_BELOW_CM:
        return "Small"
    return "Medium" if height_cm < LARGE_FROM_CM else "Large"


def size_from_weight_kg(weight_kg: float) -> str:
    """Tiny below 5 kg, Small below 12, Medium below 25, Large below 40, XLarge from 40."""
    for ceiling, size in ((5, "Tiny"), (12, "Small"), (25, "Medium"), (40, "Large")):
        if weight_kg < ceiling:
            return size
    return "XLarge"


def _height_cm(text: str) -> float | None:
    """The first height in the text; a range counts by its middle."""
    if match := _HEIGHT_RANGE.search(text):
        low, high = (float(group.replace(",", ".")) for group in match.groups())
        return (low + high) / 2
    if match := _HEIGHT.search(text):
        return float(match.group(1).replace(",", "."))
    return None


def _last_height_cm(text: str) -> float | None:
    """The last height in the text; a range counts by its middle."""
    matches = [*_HEIGHT_RANGE.finditer(text), *_HEIGHT.finditer(text)]
    # A range ends where its second height does, and comes first here
    return _height_cm(max(matches, key=lambda match: match.end()).group(0)) if matches else None


def size_from_height_text(height_text: str | None, age_months: int | None = None) -> str | None:
    """Adult size from a German page's height ("Ungefähre Größe", "Schulterhöhe"), by shoulder height.

    "ca. 50 cm, 17 kg" -> Medium; a range counts by its middle ("ca. 60 - 65 cm"
    -> Large). Without a height, the site's word ("mittelgroß"). A dog still
    growing (said so, or younger than ADULT_FROM_MONTHS) has no size yet,
    unless the rescue gives the adult's ("klein bleibend", "Endgröße ca. 40 cm")
    or the dog is already Large.
    """
    if not height_text:
        return None

    if match := _ADULT_SIZE_WORD.search(height_text):
        return _SIZES[(match.group(1) or match.group(2)).lower().replace("ss", "ß")]

    not_grown = _NOT_GROWN.search(height_text)
    text = _NOT_GROWN.sub(" ", height_text)
    adult = _ADULT_HEIGHT.search(text)
    # "60 cm werdend (aktuell 35 cm)": what follows werdend is not the adult's
    after = _height_cm(text[adult.end() :]) if adult and not adult.group(0).lower().startswith("cm") else None
    if adult and after is None and _FINAL_SIZE.fullmatch(adult.group(0)):
        adult = None  # "Endgröße unbekannt" gives no adult height
    growing = not_grown or _GROWING.search(text) or (age_months is not None and age_months < ADULT_FROM_MONTHS)
    # The adult's height may follow today's: "aktuell 35 cm (ca. 50 cm werdend)"
    height = (after or _last_height_cm(text[: adult.end()])) if adult else _height_cm(text)
    if growing and not adult:
        return "Large" if height is not None and height >= LARGE_FROM_CM else None  # it won't shrink
    if height is not None:
        return size_from_height_cm(height)

    words = {word.lower().replace("ss", "ß") for word in re.findall(_SIZE_WORD, text, re.IGNORECASE)}
    return _SIZES[words.pop()] if len(words) == 1 else None  # "klein bis mittelgroß" is no answer


# A page that says its dog is still growing is read again until it gives a
# grown size, but only while the dog is young: the rescue leaves the words on
# some grown dogs' pages (#631)
STILL_GROWING_UNTIL_MONTHS = 24


def awaits_grown_size(height_text: str | None, age_months: int | None) -> bool:
    """The page says the dog is still growing, and it is young enough to believe."""
    if not height_text or age_months is None or age_months >= STILL_GROWING_UNTIL_MONTHS:
        return False
    return bool(_NOT_GROWN.search(height_text) or _GROWING.search(height_text))
