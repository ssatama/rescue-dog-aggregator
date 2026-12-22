"""The "good" descriptions in the prompts must pass the schema the answer is checked against (#858).

They had 74 to 125 characters where the schema wants 150, and a dog whose
answers copied them never got a profile.
"""

import re
from pathlib import Path

import pytest

from services.llm.schemas.dog_profiler import DogProfilerData

GOOD_EXAMPLE = re.compile(r'^\s*(?:GOOD|- World-class|- Engaging): "(.+)"\s*$', re.MULTILINE)
EXAMPLES = [(path.stem, text) for path in sorted(Path("prompts/organizations").glob("*.yaml")) for text in GOOD_EXAMPLE.findall(path.read_text())]


@pytest.mark.unit
def test_the_examples_are_found():
    assert len(EXAMPLES) == 20
    assert {"many_tears", "dogs_trust", "misisrescue", "animalrescuebosnia"} <= {org for org, _ in EXAMPLES}


@pytest.mark.unit
@pytest.mark.parametrize("org, text", EXAMPLES, ids=[f"{org}-{text[:20]}" for org, text in EXAMPLES])
def test_every_good_example_passes_the_schema(org, text):
    profile = DogProfilerData.model_config["json_schema_extra"]["example"] | {"description": text}
    assert DogProfilerData(**profile).description == text
