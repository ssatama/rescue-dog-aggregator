"""Registered data fixes for management/backfill_commands.py.

Each scraper fix whose stored rows need repair registers one step here. A step
is a read-only query plus a pure planning function, so `backfill_commands.py
plan --steps` shows its change before anything is written, and `apply` runs
it once, after the forced re-scrape. Steps are idempotent: they are planned
from fresh rows at apply time, so a step that already ran plans nothing.

To add one: write the pure planner next to the fix, then append a Step to STEPS.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from management.age_backfill import plan_clears, rows_from_records
from scrapers.manytearsrescue.manytearsrescue_scraper import NOT_A_BREED
from scrapers.misis_rescue.detail_parser import dob_bullet, stated_age, weight_and_size
from utils.birth_dates import ages_at, as_date, as_int, resolve_age, today_utc
from utils.contact_details import without_contact_details
from utils.slug_generator import generate_animal_slug
from utils.standardization import parse_age_text


@dataclass(frozen=True)
class Change:
    """One column of one stored dog, as it is and as the step would leave it."""

    animal_id: int
    organization: str | None
    column: str
    was: Any
    now: Any


@dataclass(frozen=True)
class Step:
    name: str
    summary: str
    # Literal SQL with no parameters, so it also runs over the admin query API.
    # Must select `organization` (the config_id) for --org filtering.
    fetch_sql: str
    plan: Callable[[list[dict[str, Any]]], list[Change]]


def _plan_age_clears(records: list[dict[str, Any]]) -> list[Change]:
    return [Change(clear.animal_id, clear.organization, "age_text", clear.was, None) for clear in plan_clears(rows_from_records(records))]


# Rescues whose properties.breed is the text their site shows (checked against
# production on 2026-09-26). Until #560 they stored the standardized name as
# breed_raw. Many Tears joined after #571 fixed its breed parse (it stored
# "Can be the only dog"); only its active rows, which #572 re-scrapes before
# the steps run.
BREED_SOURCE_ORGS = ("animalrescuebosnia", "dogstrust", "manytearsrescue", "santerpawsbulgarianrescue", "woof-project")


def _plan_breed_raw(records: list[dict[str, Any]]) -> list[Change]:
    changes = []
    for record in records:
        source = (record["source_breed"] or "").strip(" ")  # spaces only, as btrim in fetch_sql
        # A Many Tears row the re-scrape didn't rewrite (detail fetch failed)
        # still holds "Can be the only dog" as its breed (#571)
        if record["organization"] == "manytearsrescue" and source.lower().startswith(NOT_A_BREED):
            continue
        if source and source != record["breed_raw"]:
            changes.append(Change(record["id"], record["organization"], "breed_raw", record["breed_raw"], source))
    return changes


def _plan_reslug(records: list[dict[str, Any]]) -> list[Change]:
    changes = []
    for record in records:
        slug = generate_animal_slug(record["name"], record["breed"], record["standardized_breed"], record["id"])
        if slug != record["slug"]:
            changes.append(Change(record["id"], record["organization"], "slug", record["slug"], slug))
    return changes


# Where each rescue that publishes a date of birth keeps it in a stored row,
# checked against production on 2026-09-26. MISIs' is one of its bullets.
DOB_SOURCES = {
    "animalrescuebosnia": "a.properties->>'date_of_birth'",
    "daisyfamilyrescue": "a.age_text",
    "hunderettung-europa": "a.properties->>'Geschätztes Alter'",
    "pets-in-turkey": "a.properties->>'birth_date'",
    "santerpawsbulgarianrescue": "a.properties->>'age_text'",
    "tierschutzverein-europa": "a.properties->>'Geburtstag'",
}
AGE_COLUMNS = ("birth_date_min", "birth_date_max", "age_observed_at", "age_min_months", "age_max_months")


def _stored_dob(record: dict[str, Any], today: date) -> str | None:
    if record["date_of_birth"]:
        return record["date_of_birth"]
    bullets = record.get("bullets")
    if isinstance(bullets, str):
        bullets = json.loads(bullets)
    return dob_bullet([str(bullet) for bullet in bullets], today) if isinstance(bullets, list) else None


def _plan_birth_dates(records: list[dict[str, Any]], today: date | None = None) -> list[Change]:
    """The birth range a save would store for each active dog, and its months as of today.

    The same rule as a re-scrape (utils/birth_dates.resolve_age with the row as
    stored): a published date of birth wins; otherwise the stored age is
    anchored where it was read, which for rows from before #561 is created_at.
    """
    today = today or today_utc()
    changes = []
    for record in records:
        # The stated age as it was read: stored months are refreshed, so once a
        # row has a range they are no longer what the rescue said.
        observed = as_date(record["age_observed_at"])
        if observed and (record["birth_date_min"] or record["birth_date_max"]):
            stated = ages_at(as_date(record["birth_date_min"]), as_date(record["birth_date_max"]), observed)
        else:
            stated = (as_int(record["age_min_months"]), as_int(record["age_max_months"]))
        age = resolve_age(date_of_birth=_stored_dob(record, today), age_text=record["age_text"], min_months=stated[0], max_months=stated[1], today=today, stored=record)
        for column in AGE_COLUMNS:
            was, now = record[column], getattr(age, column)
            same = as_int(was) == now if column.startswith("age_m") else as_date(was) == now
            if not same:
                changes.append(Change(record["id"], record["organization"], column, was, now))
    return changes


# A disabled rescue is never scraped, so no run retires its dogs: Galgos del Sol
# (disabled since 2025-10) kept status 'available' behind active = false.
# 'unknown' is what the stale path leaves on dogs that stop being listed (#566).
def _plan_disabled_org_status(records: list[dict[str, Any]]) -> list[Change]:
    return [Change(record["id"], record["organization"], "status", record["status"], "unknown") for record in records if record["status"] != "unknown"]


# Stories that name no dog fact: scrapers wrote them when a page had no story (#568)
_PLACEHOLDER_STORY = re.compile(
    r"^(no description available"
    r"|rescue dog from woof project available for adoption"
    r"|rescue dog .{1,60}? from the underdog organization)\.?$",
    re.IGNORECASE,
)
# Keys some scrapers kept the story under before properties.description was the one key (#568)
_OLD_STORY_KEYS = ("raw_description", "Beschreibung")


def _plan_description_key(records: list[dict[str, Any]]) -> list[Change]:
    changes = []
    for record in records:
        properties = record["properties"] if isinstance(record["properties"], dict) else json.loads(record["properties"] or "{}")
        fixed = dict(properties)
        story = (fixed.get("description") or "").strip()
        if not story or _PLACEHOLDER_STORY.match(story):
            story = next((fixed[key].strip() for key in _OLD_STORY_KEYS if isinstance(fixed.get(key), str) and fixed[key].strip() and not _PLACEHOLDER_STORY.match(fixed[key].strip())), "")
        for key in _OLD_STORY_KEYS:
            fixed.pop(key, None)
        if story:
            fixed["description"] = story
        else:
            fixed.pop("description", None)
        if fixed != properties:
            changes.append(Change(record["id"], record["organization"], "properties", json.dumps(properties, sort_keys=True), json.dumps(fixed, sort_keys=True)))
    return changes


def _plan_contact_details(records: list[dict[str, Any]]) -> list[Change]:
    changes = []
    for record in records:
        properties = record["properties"] if isinstance(record["properties"], dict) else json.loads(record["properties"] or "{}")
        fixed = without_contact_details(properties)
        if fixed != properties:
            changes.append(Change(record["id"], record["organization"], "properties", json.dumps(properties, sort_keys=True), json.dumps(fixed, sort_keys=True)))
    return changes


# A row names no breed when neither its breed nor its standardized breed does
# (empty or "Unknown"). A breed column with text is the rescue's and stays,
# even where standardisation never ran (#568).
_BREED_COLUMNS = ("breed", "standardized_breed", "primary_breed", "secondary_breed", "breed_group", "breed_type", "breed_slug", "breed_confidence")


def _is_unknown(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() == "unknown"


def _plan_unknown_to_null(records: list[dict[str, Any]]) -> list[Change]:
    changes = []
    for record in records:
        no_breed = all(record[column] is None or _is_unknown(record[column]) for column in ("breed", "standardized_breed"))
        if no_breed:
            changes += [Change(record["id"], record["organization"], column, record[column], None) for column in _BREED_COLUMNS if record[column] is not None]
        if _is_unknown(record["sex"]):
            changes.append(Change(record["id"], record["organization"], "sex", record["sex"], None))
    return changes


def _plan_misis_sizes(records: list[dict[str, Any]], today: date | None = None) -> list[Change]:
    """What the parser now reads from the stored facts: adult size, weight, and "1 ,5 years" (#860)."""
    today = today or today_utc()
    changes = []
    for record in records:
        properties = record["properties"] if isinstance(record["properties"], dict) else json.loads(record["properties"] or "{}")
        facts = [str(fact) for fact in properties.get("raw_bullet_points") or []]

        def change(column: str, now: Any, record: dict[str, Any] = record) -> None:
            if record[column] != now:
                changes.append(Change(record["id"], record["organization"], column, record[column], now))

        weight_kg, size = weight_and_size(facts)
        if size:
            change("size", size)
            change("standardized_size", size)
            fixed = {**properties, "weight": f"{weight_kg}kg", "standardized_size": size}
            fixed.pop("size_source", None)  # the rescue's own size, not the breed's
            if fixed != properties:
                changes.append(Change(record["id"], record["organization"], "properties", json.dumps(properties, sort_keys=True), json.dumps(fixed, sort_keys=True)))

        age_text = stated_age(facts)
        if age_text and age_text != record["age_text"] and not dob_bullet(facts, today):
            _, min_months, max_months = parse_age_text(age_text)
            age = resolve_age(date_of_birth=None, age_text=age_text, min_months=min_months, max_months=max_months, today=today, stated_at=as_date(record["age_observed_at"]))
            change("age_text", age_text)
            for column in AGE_COLUMNS:
                now = getattr(age, column)
                if (as_int(record[column]) if column.startswith("age_m") else as_date(record[column])) != now:
                    changes.append(Change(record["id"], record["organization"], column, record[column], now))
    return changes


STEPS: dict[str, Step] = {
    step.name: step
    for step in [
        Step(
            name="clear-fabricated-ages",
            summary='age_text placeholders ("Unknown", "unbekannt") with no parsed range become NULL',
            fetch_sql="""
                SELECT a.id, a.age_text, a.age_min_months, a.age_max_months, o.config_id AS organization
                FROM animals a
                LEFT JOIN organizations o ON o.id = a.organization_id
                WHERE a.age_text IS NOT NULL AND a.age_min_months IS NULL AND a.age_max_months IS NULL
            """,
            plan=_plan_age_clears,
        ),
        Step(
            name="restore-breed-raw",
            summary="breed_raw goes back to the rescue's own text in properties.breed (#560)",
            fetch_sql=f"""
                SELECT a.id, a.properties->>'breed' AS source_breed, a.breed_raw, o.config_id AS organization
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                WHERE o.config_id IN ({", ".join(f"'{org}'" for org in BREED_SOURCE_ORGS)})
                  -- Inactive Many Tears rows still hold the misparsed breed and are never re-scraped
                  AND (o.config_id <> 'manytearsrescue' OR a.active)
                  AND btrim(a.properties->>'breed') <> ''
                  AND btrim(a.properties->>'breed') IS DISTINCT FROM a.breed_raw
            """,
            plan=_plan_breed_raw,
        ),
        Step(
            name="derive-birth-dates",
            summary="active dogs get a birth-date range and ages that keep up with time (#561)",
            # to_jsonb reads the #561 columns as NULL on a database without them,
            # so the plan runs before the migration is applied. Once per row.
            fetch_sql=f"""
                SELECT a.id, o.config_id AS organization, a.age_text, a.age_min_months, a.age_max_months, a.created_at,
                       row_json->>'birth_date_min' AS birth_date_min,
                       row_json->>'birth_date_max' AS birth_date_max,
                       row_json->>'age_observed_at' AS age_observed_at,
                       CASE o.config_id {" ".join(f"WHEN '{org}' THEN {source}" for org, source in DOB_SOURCES.items())} END AS date_of_birth,
                       CASE WHEN o.config_id = 'misisrescue' THEN a.properties->'raw_bullet_points' END AS bullets
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                CROSS JOIN LATERAL to_jsonb(a) AS row_json
                WHERE a.active
            """,
            plan=_plan_birth_dates,
        ),
        Step(
            name="disabled-org-status-unknown",
            summary="Dogs of a disabled rescue (Galgos del Sol) are no longer 'available': status 'unknown', like any dog no longer listed (#566)",
            fetch_sql="""
                SELECT a.id, a.status, o.config_id AS organization
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                WHERE NOT o.active
                  AND NOT a.active
                  AND a.status = 'available'
            """,
            plan=_plan_disabled_org_status,
        ),
        Step(
            name="one-description-key",
            summary="The story is properties.description: moved from raw_description/Beschreibung, placeholder stories removed (#568)",
            fetch_sql="""
                SELECT a.id, a.properties, o.config_id AS organization
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                WHERE a.properties ?| array['raw_description', 'Beschreibung']
                   OR a.properties->>'description' ~* '^(no description available|rescue dog .*from .*)$'
                   OR a.properties->>'description' = ''
            """,
            plan=_plan_description_key,
        ),
        Step(
            name="unknown-to-null",
            summary="A dog with no breed has no breed fields (not 'Unknown'), and 'Unknown' sex becomes empty: missing data is left out (#568)",
            fetch_sql="""
                SELECT a.id, a.breed, a.standardized_breed, a.primary_breed, a.secondary_breed, a.breed_group, a.breed_type,
                       a.breed_slug, a.breed_confidence, a.sex, o.config_id AS organization
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                WHERE ((a.breed IS NULL OR lower(a.breed) = 'unknown')
                       AND (a.standardized_breed IS NULL OR lower(a.standardized_breed) = 'unknown')
                       AND num_nonnulls(a.breed, a.standardized_breed, a.primary_breed, a.secondary_breed, a.breed_group, a.breed_type, a.breed_slug, a.breed_confidence) > 0)
                   OR lower(a.sex) = 'unknown'
            """,
            plan=_plan_unknown_to_null,
        ),
        Step(
            name="reslug-unknown",
            summary="A slug made from the old literal 'Unknown' breed becomes name-breed-id, or name-id without a breed; the old one redirects by its id (#634)",
            fetch_sql=r"""
                SELECT a.id, a.slug, a.name, a.breed, a.standardized_breed, o.config_id AS organization
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                WHERE a.slug ~ '-unknown-[0-9]+$'
            """,
            plan=_plan_reslug,
        ),
        Step(
            name="misis-adult-size",
            summary="MISIs dogs get their expected adult size, and the weights and ages the parser misread (#860)",
            fetch_sql="""
                SELECT a.id, a.size, a.standardized_size, a.properties, a.age_text, a.age_min_months, a.age_max_months,
                       a.birth_date_min, a.birth_date_max, a.age_observed_at, o.config_id AS organization
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                WHERE o.config_id = 'misisrescue' AND a.active
            """,
            plan=_plan_misis_sizes,
        ),
        Step(
            name="contact-details",
            summary="Volunteers' email addresses and phone numbers are removed from properties, retired dogs included",
            fetch_sql=r"""
                SELECT a.id, a.properties, o.config_id AS organization
                FROM animals a
                JOIN organizations o ON o.id = a.organization_id
                WHERE a.properties::text ~ '@|[(\[]at[)\]]|[+0][0-9]'
            """,
            plan=_plan_contact_details,
        ),
    ]
}

_COLUMN = re.compile(r"^[a-z_][a-z0-9_]*$")


def get_steps(names: list[str]) -> list[Step]:
    unknown = [name for name in names if name not in STEPS]
    if unknown:
        raise ValueError(f"Unknown backfill step(s): {', '.join(unknown)}. Known: {', '.join(STEPS)}")
    return [STEPS[name] for name in names]


def plan_step(step: Step, records: list[dict[str, Any]], organizations: set[str] | None = None) -> list[Change]:
    """The step's changes, limited to the given organizations when set."""
    changes = step.plan(records)
    if organizations:
        changes = [change for change in changes if change.organization in organizations]
    return changes


def update_statements(changes: list[Change]) -> list[tuple[str, tuple[Any, ...]]]:
    """One parameterised UPDATE per change. Column names come from code, but are checked anyway."""
    statements = []
    for change in changes:
        if not _COLUMN.match(change.column):
            raise ValueError(f"Refusing to update suspicious column name {change.column!r}")
        statements.append((f"UPDATE animals SET {change.column} = %s WHERE id = %s", (change.now, change.animal_id)))
    return statements
