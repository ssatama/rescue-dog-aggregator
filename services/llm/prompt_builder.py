"""
Prompt builder for LLM dog profiling.

Following CLAUDE.md principles:
- Single responsibility (prompt construction)
- Pure functions (no side effects)
- Immutable data (no mutations)
- Small file (<200 lines)
"""

import json
from pathlib import Path
from typing import Any

import yaml

from services.llm.schemas.dog_profiler import DESCRIPTION_MIN_CHARS
from services.llm.tagline import TAGLINE_RULE

# Org prompts say "150-250 characters, MUST be under 250", which pulls answers to
# the floor; a schema-rejected short description cost a retry on ~1 in 13 dogs in
# the 2026-09-23 backfill (#431). The margin keeps a near miss above the floor.
DESCRIPTION_MINIMUM_RULE = f"HARD MINIMUM: the description must be at least {DESCRIPTION_MIN_CHARS + 10} characters long. A shorter description is rejected."

# German source text leaked into traits and activities as "verspielt" or
# "Verspielt (playful)", which cards show verbatim (#505).
ENGLISH_OUTPUT_RULE = (
    "LANGUAGE: every text value must be in English, including each personality_traits, "
    "favorite_activities and unique_quirk entry. Translate source words; never copy the "
    "original-language word or add it in brackets. Only source_references may quote the source."
)

# special_needs and medical_needs aren't shown on the site, so a fact that is
# only there never reaches the visitor (#837).
MUST_KNOW_RULE = (
    "MUST KNOW: if the text says the dog is ill or disabled (deaf, blind, epilepsy, leishmaniosis), has bitten or guards, must wear a muzzle, or can only live "
    "without other pets or children, the description must say so, plainly and kindly. "
    'good_with_children is "older_children", never "yes", when the text gives a minimum age or asks for older, bigger or teenage children, and "no" when the home must be adults only.'
)


class PromptBuilder:
    """Builder for constructing LLM prompts from dog data and templates."""

    def __init__(self, organization_id: int):
        """
        Initialize prompt builder with organization-specific template.

        Args:
            organization_id: Organization ID for template selection

        Raises:
            ValueError: If no template found for organization or org not enabled
            FileNotFoundError: If template file doesn't exist
        """
        self.organization_id = organization_id
        self.prompt_template = self._load_prompt_template(organization_id)

    def _load_prompt_template(self, org_id: int) -> dict[str, Any]:
        """
        Load organization-specific prompt template from YAML using OrganizationConfigLoader.

        Args:
            org_id: Organization ID

        Returns:
            Prompt template dictionary

        Raises:
            ValueError: If no template found for organization or org not enabled
            FileNotFoundError: If template file doesn't exist
        """
        from services.llm.organization_config_loader import get_config_loader

        # Get config loader
        loader = get_config_loader()

        # Load organization config
        org_config = loader.load_config(org_id)
        if not org_config:
            raise ValueError(f"No configuration found for organization {org_id}")

        # Check if enabled (if the config has that field)
        template_path = Path(__file__).parent.parent.parent / "prompts" / "organizations" / org_config.prompt_file

        if not template_path.exists():
            raise FileNotFoundError(f"Prompt template not found: {template_path}. Organization {org_id} ({org_config.organization_name}) needs a prompt template to be created.")

        with open(template_path, encoding="utf-8") as f:
            return yaml.safe_load(f)

    def build_prompt(self, dog_data: dict[str, Any]) -> str:
        """
        Construct prompt with dog data.

        Args:
            dog_data: Dog information dictionary

        Returns:
            Formatted prompt string
        """
        # `or {}` rather than a get() default: every row loaded for profiling
        # carries these keys, so a NULL column arrives present-and-None and a
        # default never fires. Without this the model is handed the word
        # "None" as its source material.
        properties = dog_data.get("properties") or {}
        if isinstance(properties, dict):
            properties_str = json.dumps(properties, ensure_ascii=False, indent=2)
        else:
            properties_str = str(properties)

        # Format the extraction prompt with dog data
        prompt = self.prompt_template["extraction_prompt"].format(
            name=dog_data.get("name") or "Unknown",
            # Not "Mixed Breed": the model would repeat it as a fact (#568)
            breed=dog_data.get("breed") or "Not stated by the rescue",
            age_text=dog_data.get("age_text") or "Unknown age",
            properties=properties_str,
        )

        return f"{prompt}\n\n{DESCRIPTION_MINIMUM_RULE}\n\n{TAGLINE_RULE}\n\n{MUST_KNOW_RULE}\n\n{ENGLISH_OUTPUT_RULE}"

    def build_messages(self, dog_data: dict[str, Any], prompt_adjustment: str = "") -> list:
        """
        Build message list for LLM API call.

        Args:
            dog_data: Dog information dictionary
            prompt_adjustment: Optional prompt adjustment for retries

        Returns:
            List of message dictionaries for LLM API
        """
        # Build the base prompt
        prompt = self.build_prompt(dog_data)

        # Add adjustment to prompt if specified (for retries)
        if prompt_adjustment:
            prompt = f"{prompt}\n\n{prompt_adjustment}"

        return [
            {"role": "system", "content": self.prompt_template["system_prompt"]},
            {"role": "user", "content": prompt},
        ]

    def get_prompt_version(self) -> str:
        """
        Get the version of the loaded prompt template.

        Returns:
            Prompt template version string
        """
        return self.prompt_template["metadata"]["version"]

    def get_system_prompt(self) -> str:
        """
        Get the system prompt from the template.

        Returns:
            System prompt string
        """
        return self.prompt_template["system_prompt"]
