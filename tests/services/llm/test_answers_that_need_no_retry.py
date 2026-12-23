"""Answers GPT-6 Luna often gives, taken as they are instead of asked for again."""

import pytest

from services.llm.extracted_profile_normalizer import ExtractedProfileNormalizer

pytestmark = pytest.mark.unit


def test_sentences_in_a_list_become_one_text():
    profile = ExtractedProfileNormalizer().normalize({"special_needs": ["Needs a kind dog at home ", "Needs a secure garden."], "medical_needs": []})

    assert profile["special_needs"] == "Needs a kind dog at home. Needs a secure garden."
    assert profile["medical_needs"] is None


def test_a_long_list_is_cut_like_a_long_text():
    assert len(ExtractedProfileNormalizer().normalize({"special_needs": ["Needs a garden."] * 40})["special_needs"]) <= 200


def test_no_activity_in_the_text_is_a_hidden_guess_and_one_is_enough():
    normalize = ExtractedProfileNormalizer().normalize

    assert normalize({"favorite_activities": []})["confidence_scores"]["favorite_activities"] == 0.1
    assert normalize({"favorite_activities": ["swimming"]})["favorite_activities"] == ["swimming"]
    assert normalize({"favorite_activities": ["unknown", ""]})["confidence_scores"]["favorite_activities"] == 0.1


def test_a_list_with_anything_but_text_is_left_for_the_schema_to_reject():
    assert ExtractedProfileNormalizer().normalize({"unique_quirk": [None]})["unique_quirk"] == [None]


@pytest.mark.parametrize(("answer", "kept"), [("Unknown", None), ("None.", None), (["Unknown"], None), (["Unknown", "Loves a ball"], "Loves a ball."), ("None known", "None known")])
def test_a_placeholder_is_no_answer(answer, kept):
    assert ExtractedProfileNormalizer().normalize({"unique_quirk": answer})["unique_quirk"] == kept
