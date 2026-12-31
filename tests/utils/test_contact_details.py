"""Contact details are removed from scraped text; dates and ids are not."""

import pytest

from utils.contact_details import REMOVED, without_contact_details


@pytest.mark.unit
class TestWithoutContactDetails:
    @pytest.mark.parametrize(
        "contact",
        [
            "anna.muster@example.org",
            "+43 660 1234567",
            "0043 676 123 45 67",
            "+49 (0) 1515 1234567",
            "0160 1234567",
            "016o 1234567",
            "01711234567",
            "0160/1234567",
            "05121 / 123456",
            "05121 – 123456",
            "(0160) 1234567",
            "061 123 456",
            "info(at)example.org",
            "info [at] example.org",
        ],
    )
    def test_removes_contact(self, contact):
        assert without_contact_details(f"Kontakt: {contact}, gerne abends") == f"Kontakt: {REMOVED}, gerne abends"

    def test_keeps_the_word_after_a_number(self):
        assert without_contact_details("Tel: 016o 1234567 oder Mail") == f"Tel: {REMOVED} oder Mail"

    def test_removes_an_email_glued_to_words(self):
        assert "@" not in without_contact_details("Send an emailrescue@example.comTo adopt")

    @pytest.mark.parametrize("text", ["Anna Muster0160 1234567", "Anna Muster+49 1515 1234567anna.muster@example.org"])
    def test_removes_contacts_glued_to_a_name(self, text):
        assert without_contact_details(text).replace(REMOVED, "") == "Anna Muster"

    @pytest.mark.parametrize(
        "text",
        [
            "geb. 03.2023 (2 Jahre alt)",
            "05/10/2023",
            "06/10/2023",
            "Ankunft 08.12.2023. 45 cm",
            "01-10-2025",
            "03/09/ 2025",
            "ab 01.11.2025 15 kg",
            "2026-09-27T10:00:12.123456+00:00",
            "Eglsee 504690",
            "DSC01234567890.jpg",
            "Chip 941000012345678",
            "https://example.org/img/0160-1234567.jpg",
            "Size: 55 cm, 20 kg",
        ],
    )
    def test_keeps_everything_else(self, text):
        assert without_contact_details(text) == text

    def test_walks_nested_properties_and_is_idempotent(self):
        properties = {"description": "a@example.org", "bullets": ["b@example.org", 3], "neutered": True, "age": None}
        cleaned = without_contact_details(properties)
        assert cleaned == {"description": REMOVED, "bullets": [REMOVED, 3], "neutered": True, "age": None}
        assert without_contact_details(cleaned) == cleaned
