"""Model settings for the LLM profiler, read from the environment."""

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class LLMConfig:
    """Which model to call. `cost_tier` only applies to `openrouter/auto`."""

    default_model: str
    cost_tier: str


@lru_cache(maxsize=1)
def get_llm_config() -> LLMConfig:
    """Read `LLM_DEFAULT_MODEL` and `LLM_COST_TIER` once per process."""
    return LLMConfig(
        default_model=os.getenv("LLM_DEFAULT_MODEL", "openrouter/auto"),
        cost_tier=os.getenv("LLM_COST_TIER", "medium"),
    )
