"""Remove volunteers' email addresses and phone numbers from scraped text.

Rescues write them into a dog's story. We would keep them after the listing is
gone, serve them from the API and send them to the profiling model, while the
dog page links to the rescue's own page, where the contact is current.
"""

import re
from typing import Any

REMOVED = "[contact removed]"

_CONTACT = re.compile(
    r"""
    (?P<url>https?://[^\s"'<>]+)                              # kept: image names hold long numbers
    | [\w.+-]+(?:@|[ ]?[(\[]at[)\]][ ]?)[\w-]+(?:\.[\w-]+)+    # email, also "info(at)..."
    | (?:(?<!\d)\+|(?<![\w/])00)[1-9]\d{0,2}(?:[\s/().-]{0,3}\d){7,12}  # +43 660 1234567, 0043 ...
    # 0160 1234567; rescues also type the letter o for a zero. Four or more
    # digits must come first, so dates (01-10-2025, 03/09/ 2025) don't match.
    # Glued to a word ("Bohn0160 1234567"), only a number with a space counts.
    | (?:(?<![\w/])|(?<=[^\W\d_])(?=0\d{3,4}[ ]))0[1-9][\do]{2,4}(?:[ /–-]{0,3}[\do]){4,8}[ /–-]{0,3}\d(?!\d)
    | \(0[1-9]\d{1,4}\)[ /–-]{0,3}\d(?:[ /–-]?\d){5,8}(?!\d)    # (0160) 1234567
    | (?<![\w/])06\d[ /-]\d{3}[ /-]?\d{3,4}(?!\d)              # Bosnia: 061 123 456
    """,
    re.VERBOSE,
)


def without_contact_details(value: Any) -> Any:
    """The value with every email address and phone number in its text replaced."""
    if isinstance(value, str):
        return _CONTACT.sub(lambda match: match["url"] or REMOVED, value)
    if isinstance(value, dict):
        return {key: without_contact_details(item) for key, item in value.items()}
    if isinstance(value, list):
        return [without_contact_details(item) for item in value]
    return value
