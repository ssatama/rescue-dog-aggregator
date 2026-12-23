"""A home that must be adults only reads as "no" for children (#837)."""

import pytest

from services.llm.extracted_profile_normalizer import ExtractedProfileNormalizer


@pytest.mark.unit
@pytest.mark.parametrize(
    ("answer", "shown"),
    [("adults_only", "no"), ("Adult-only", "no"), ("adults only", "no"), ("older_children", "older_children"), ("yes", "yes"), ("not sure", "unknown")],
)
def test_the_answer_for_children(answer, shown):
    assert ExtractedProfileNormalizer().normalize({"good_with_children": answer})["good_with_children"] == shown
