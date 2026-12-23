"""A tagline is one true detail about this dog, or left out (#837)."""

import pytest

from services.llm.extracted_profile_normalizer import ExtractedProfileNormalizer
from services.llm.organization_config_loader import get_config_loader
from services.llm.prompt_builder import MUST_KNOW_RULE, PromptBuilder
from services.llm.tagline import TAGLINE_RULE, clean_tagline

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "tagline",
    ["Rests his head on your feet", "First in her litter to learn 'sit'", "Quiet — no barking issues", "Already walks on a lead", "Has a vendetta against squirrels"],
)
def test_a_concrete_detail_is_kept(tagline):
    assert clean_tagline(tagline) == tagline


@pytest.mark.parametrize(
    "tagline",
    [
        "A bright young lad ready for new adventures",
        "A sensitive explorer with a heart of gold",
        "Loyal companion seeking loving family",
        "Playful pup who loves cuddles",
        "Still waiting for his forever home",
        "A gentle soul",
        "x" * 61,
        "",
        "null",
        "Unknown",
        "N/A",
        "Not mentioned.",
        None,
        ["a list"],
    ],
)
def test_a_stock_phrase_or_no_answer_leaves_the_tagline_out(tagline):
    assert clean_tagline(tagline) is None


def test_quotes_and_the_final_full_stop_are_removed():
    assert clean_tagline(' "Hides toys in his treasure corner." ') == "Hides toys in his treasure corner"
    assert clean_tagline('First to learn "sit"') == 'First to learn "sit"'


@pytest.mark.parametrize("profile", [{}, {"tagline": None}, {"tagline": "Ready for love"}])
def test_the_profile_has_no_tagline_then(profile):
    assert ExtractedProfileNormalizer().normalize(profile)["tagline"] is None


@pytest.mark.parametrize("org_id", get_config_loader().get_supported_organizations())
def test_every_rescues_prompt_has_the_shared_rules_once(org_id):
    prompt = PromptBuilder(org_id).build_prompt({"name": "Bella", "properties": {}})

    assert prompt.count(TAGLINE_RULE) == 1
    assert prompt.count(MUST_KNOW_RULE) == 1
    assert "hook" not in prompt.lower()
