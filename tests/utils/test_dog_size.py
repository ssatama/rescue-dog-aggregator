"""One shoulder-height scale for every rescue that gives a height (#631)."""

from datetime import date

import pytest

from scrapers.daisy_family_rescue.dog_detail_scraper import DaisyFamilyRescueDogDetailScraper
from utils.dog_size import size_from_height_cm


@pytest.mark.unit
@pytest.mark.parametrize(
    ("height_cm", "size"),
    [(20, "Small"), (39.5, "Small"), (40, "Medium"), (59, "Medium"), (60, "Large"), (105, "Large"), (0, None), (-3, None)],
)
def test_the_scale(height_cm, size):
    assert size_from_height_cm(height_cm) == size


@pytest.mark.unit
@pytest.mark.parametrize(
    ("height", "born", "size", "pending"),
    [
        # Grown dogs, on the scale shared with Tierschutzverein
        ("39 cm", "05/2020", "Small", False),
        ("59 cm", "05/2020", "Medium", False),
        ("60 cm", "05/2020", "Large", False),
        ("39,5 cm", "05/2020", "Small", False),
        ("58 cm", None, "Medium", False),
        # Real puppies' pages (#860): the adult height, or none yet
        ("aktuell ca. 50 cm (ausgewachsen voraussichtlich 60 bis 65 cm)", "05/2026", "Large", False),
        ("aktuell ca. 40 cm (ausgewachsen voraussichtlich ca. 55 cm)", "05/2026", "Medium", False),
        ("im Wachstum (ca. 50–60 cm werdend)", "01/2026", "Medium", False),
        ("im Wachstum (ausgewachsen voraussichtlich 55-60 cm)", "ca. 12/2025", "Medium", False),
        ("im Wachstum, ausgewachsen kleinbleibend", "09/2026", "Small", False),
        ("43 cm (Stand Oktober 2026; noch im Wachstum)", "05/2026", None, True),
        ("aktuell ca. 40 cm (im Wachstum)", "ca. 8 Monate", None, True),
        ("noch im Wachstum", "05/2026", None, True),
        ("49 cm", "02/2026", None, False),
        ("Stand Oktober: 60cm", "01/2026", "Large", False),
    ],
)
def test_daisy_sizes_a_dog_as_an_adult(monkeypatch, height, born, size, pending):
    monkeypatch.setattr("utils.birth_dates.today_utc", lambda: date(2026, 12, 22))
    facts = {"Schulterhöhe:": height, **({"Alter:": born} if born else {})}

    dog = DaisyFamilyRescueDogDetailScraper()._process_steckbrief_data(facts)

    assert dog.get("size") == size
    assert dog.get("properties", {}).get("size_pending", False) is pending


@pytest.mark.unit
def test_daisy_reads_decimal_commas():
    """ "12,5 kg" was stored as 5 kg (#860)."""
    properties = DaisyFamilyRescueDogDetailScraper()._process_steckbrief_data({"Gewicht:": "12,5 kg", "Schulterhöhe:": "53,5 cm"})["properties"]
    assert (properties["weight_kg"], properties["height_cm"]) == (12.5, 53.5)
