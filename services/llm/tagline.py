"""A dog's tagline: one true detail about this dog, or none (#837)."""

import re

TAGLINE_MAX_CHARS = 60

# Phrases that fit any dog. 74% of the taglines had one of the first six.
BANNED_PHRASES = re.compile(
    r"\bready\b|\bseek|\badventur|\bcompanion|\bcuddl|heart of gold|\blooking for\b|\bsearching for\b|\bwaiting\b|\bforever\b"
    r"|\bsoul\b|\bbest friend\b|\bperfect\b|\bfur(?:ry|ever)\b|\blove to give\b|\bfull of love\b|\bgentle giant\b|\bbundle of\b|\bsweetheart\b",
    re.IGNORECASE,
)

NO_ANSWER = ("", "null", "none", "n/a", "unknown", "not mentioned", "not specified", "not stated", "not provided")

TAGLINE_RULE = (
    "TAGLINE: one specific, true detail about THIS dog from the rescue's text: a habit, a skill, a like, a funny moment, "
    "how they play or rest, a striking look. At most 50 characters, a complete phrase, without the dog's name. It must not fit most other dogs. "
    "Choose one that makes a visitor smile or picture the dog: never a fault, a fear, an illness, a flaw in the body or trouble with people or other animals. Those belong in the description. "
    'Two real ones, for the style only: "Rests his head on your feet", "Carries her blanket from room to room". '
    "Never use: ready, seeking, looking for, waiting, adventure, companion, cuddle, heart of gold, forever, soul, best friend, "
    "perfect, furry, love to give, gentle giant, sweetheart. "
    "Don't add or sharpen anything the text doesn't say. If it holds no such detail, answer null: no tagline is better than one that fits any dog."
)


def clean_tagline(tagline: object) -> str | None:
    """The model's tagline, or None for one that is empty, too long or a stock phrase."""
    if not isinstance(tagline, str):
        return None
    text = tagline.strip()
    if len(text) > 1 and text[0] == text[-1] == '"':
        text = text[1:-1]
    text = text.rstrip(".").strip()
    if text.lower() in NO_ANSWER or len(text) > TAGLINE_MAX_CHARS or BANNED_PHRASES.search(text):
        return None
    return text
