"""The misis-adult-size backfill step (#860)."""

import json
from datetime import date

import pytest

from management.backfill_steps import Change, _plan_misis_sizes

TODAY = date(2026, 12, 22)


def _record(facts, size, **columns):
    properties = {"raw_bullet_points": facts, **columns.pop("properties", {})}
    ages = dict.fromkeys(("age_text", "age_min_months", "age_max_months", "birth_date_min", "birth_date_max", "age_observed_at"))
    return {"id": 1, "organization": "misisrescue", "size": size, "standardized_size": size, "properties": properties, **ages, **columns}


def _applied(record, changes):
    values = {change.column: change.now for change in changes}
    return {**record, **values, "properties": json.loads(values["properties"]) if "properties" in values else record["properties"]}


@pytest.mark.unit
def test_a_grown_puppy_gets_its_adult_size_and_a_second_run_plans_nothing():
    record = _record(["weighs around 8kg, should be expected to reach 25-27kg"], "Small", properties={"weight": "8.0kg", "standardized_size": "Small"})

    changes = _plan_misis_sizes([record], TODAY)

    assert Change(1, "misisrescue", "size", "Small", "Large") in changes
    assert Change(1, "misisrescue", "standardized_size", "Small", "Large") in changes
    applied = _applied(record, changes)
    assert applied["properties"]["weight"] == "8.0kg"
    assert applied["properties"]["standardized_size"] == "Large"
    assert _plan_misis_sizes([applied], TODAY) == []


@pytest.mark.unit
def test_a_misread_age_counts_from_the_day_the_post_was_written():
    record = _record(["1 ,5 years old"], None, age_text="5 years", age_observed_at="2021-09-13", birth_date_min="2015-09-13", birth_date_max="2016-09-13", age_min_months=123, age_max_months=135)

    changes = _plan_misis_sizes([record], TODAY)

    applied = _applied(record, changes)
    assert applied["age_text"] == "1.5 years"
    assert applied["birth_date_max"] == date(2020, 3, 13)
    assert _plan_misis_sizes([applied], TODAY) == []


@pytest.mark.unit
def test_a_dog_without_a_weight_is_left_alone():
    record = _record(["mixed breed"], None, standardized_size="Medium", properties={"size_source": "breed"})
    assert _plan_misis_sizes([record], TODAY) == []
