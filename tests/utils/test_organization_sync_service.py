"""Tests for organization sync service — enabled→active cascade.

Verifies that ``config.enabled`` propagates to ``organizations.active`` on
both INSERT and UPDATE, and that drift between the two triggers an update.
"""

from datetime import datetime
from unittest.mock import patch

import pytest

from utils.config_models import (
    Location,
    OrganizationConfig,
    OrganizationMetadata,
    ScraperInfo,
    SocialMedia,
)
from utils.organization_sync_service import (
    NullLogoUploadService,
    OrganizationRecord,
    OrganizationSyncService,
)


def _make_config(*, enabled: bool = True) -> OrganizationConfig:
    """Build a minimal valid OrganizationConfig for sync tests."""
    return OrganizationConfig(
        schema_version="1.0",
        id="testorg",
        name="Test Org",
        enabled=enabled,
        scraper=ScraperInfo(
            class_name="FakeScraper",
            module="scrapers.fake.fake_scraper",
        ),
        metadata=OrganizationMetadata(
            website_url="https://example.com",
            description="desc",
            social_media=SocialMedia(),
            location=Location(country="DE", city="Berlin"),
            service_regions=["DE"],
            ships_to=["DE"],
            established_year=2020,
        ),
    )


def _db_row(active: bool = True) -> dict:
    """Simulate a row from get_database_organizations SELECT."""
    return {
        "id": 42,
        "config_id": "testorg",
        "name": "Test Org",
        "website_url": "https://example.com",
        "description": "desc",
        "social_media": {"website": "https://example.com"},
        "created_at": datetime(2026, 1, 1),
        "updated_at": datetime(2026, 1, 1),
        "ships_to": ["DE"],
        "established_year": 2020,
        "logo_url": None,
        "country": "DE",
        "city": "Berlin",
        "service_regions": ["DE"],
        "adoption_fees": {},
        "active": active,
    }


@pytest.mark.unit
class TestOrganizationSyncEnabledCascade:
    """Cover the enabled→active propagation explicitly."""

    @pytest.mark.parametrize("enabled", [True, False])
    def test_create_organization_binds_enabled_to_last_insert_param(self, enabled):
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        config = _make_config(enabled=enabled)

        with (
            patch("utils.organization_sync_service.execute_command", return_value={"id": 42}) as mock_cmd,
            patch.object(service, "_sync_service_regions"),
            patch.object(service, "_sync_organization_logo"),
            patch("utils.organization_sync_service.generate_unique_organization_slug", return_value="test-org"),
        ):
            service.create_organization(config)

        insert_calls = [c for c in mock_cmd.call_args_list if "INSERT INTO organizations" in c.args[0]]
        assert len(insert_calls) == 1
        sql, params = insert_calls[0].args
        assert sql.count("%s") == len(params), "SQL placeholder count must match params length"
        assert params[-1] is enabled, f"Expected active={enabled} as last INSERT param, got {params[-1]}"

    @pytest.mark.parametrize("enabled", [True, False])
    def test_update_organization_binds_enabled_before_where_param(self, enabled):
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        config = _make_config(enabled=enabled)

        with (
            patch("utils.organization_sync_service.execute_command") as mock_cmd,
            patch.object(service, "_sync_service_regions"),
            patch.object(service, "_sync_organization_logo"),
            patch("utils.organization_sync_service.generate_unique_organization_slug", return_value="test-org"),
        ):
            service.update_organization(org_id=42, config=config)

        update_calls = [c for c in mock_cmd.call_args_list if "UPDATE organizations" in c.args[0]]
        assert len(update_calls) == 1
        sql, params = update_calls[0].args
        assert sql.count("%s") == len(params), "SQL placeholder count must match params length"
        assert params[-1] == 42, "Last UPDATE param must be the WHERE org_id"
        assert params[-2] is enabled, f"Expected active={enabled} as second-to-last UPDATE param, got {params[-2]}"

    def test_a_renamed_rescue_is_updated_not_created(self):
        """#866: matched by name, a new name in the YAML looked like a new rescue and failed on its config_id."""
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        row = _db_row() | {"name": "Old Name"}

        with (
            patch("utils.organization_sync_service.execute_query", return_value=[row]),
            patch.object(service, "create_organization") as create,
            patch.object(service, "update_organization") as update,
            patch.object(service, "_purge_live_dog_pages"),
        ):
            result = service.sync_single_organization(_make_config())
            status = service.get_sync_status({"testorg": _make_config()})

        create.assert_not_called()
        assert update.call_args.args[0] == 42
        assert (result.organization_id, result.was_created) == (42, False)
        assert (status["synced"], status["missing_from_db"], status["orphaned_in_db"], status["needs_update"]) == (1, [], [], ["testorg"])

    def test_get_database_organizations_populates_active(self):
        service = OrganizationSyncService(logo_service=NullLogoUploadService())

        with patch(
            "utils.organization_sync_service.execute_query",
            return_value=[_db_row(active=False)],
        ):
            result = service.get_database_organizations()

        record = result["testorg"]
        assert isinstance(record, OrganizationRecord)
        assert record.active is False

    def test_should_update_when_active_diverges_from_enabled(self):
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        config = _make_config(enabled=True)
        db_org = OrganizationRecord(
            id=42,
            name="Test Org",
            website_url="https://example.com",
            description="desc",
            social_media={"website": "https://example.com"},
            ships_to=["DE"],
            established_year=2020,
            logo_url=None,
            country="DE",
            city="Berlin",
            service_regions=["DE"],
            adoption_fees={},
            active=False,
        )

        assert service.should_update_organization(db_org, config) is True

    def test_should_not_update_when_active_matches_enabled(self):
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        config = _make_config(enabled=True)
        db_org = OrganizationRecord(
            id=42,
            name="Test Org",
            website_url="https://example.com",
            description="desc",
            social_media={"website": "https://example.com"},
            ships_to=["DE"],
            established_year=2020,
            logo_url=None,
            country="DE",
            city="Berlin",
            service_regions=["DE"],
            adoption_fees={},
            active=True,
        )

        assert service.should_update_organization(db_org, config) is False

    @pytest.mark.parametrize(
        ("field", "value"),
        [("country", "SR"), ("city", "Belgrade"), ("service_regions", ["SR", "MK"])],
    )
    def test_should_update_when_location_or_regions_change(self, field, value):
        """A corrected country code must reach the database (#450)."""
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        config = _make_config(enabled=True)
        fields = {
            "id": 42,
            "name": "Test Org",
            "website_url": "https://example.com",
            "description": "desc",
            "social_media": {"website": "https://example.com"},
            "ships_to": ["DE"],
            "established_year": 2020,
            "logo_url": None,
            "country": "DE",
            "city": "Berlin",
            "service_regions": ["DE"],
            "adoption_fees": {},
            "active": True,
        }
        fields[field] = value

        assert service.should_update_organization(OrganizationRecord(**fields), config) is True

    def test_sync_single_organization_flips_active_false_for_existing_row(self):
        """End-to-end: flipping config.enabled to False must UPDATE the row with active=False.

        Guards against a refactor that accidentally bypasses the UPDATE branch.
        """
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        config = _make_config(enabled=False)
        db_organizations = {
            "testorg": OrganizationRecord(
                id=42,
                name="Test Org",
                website_url="https://example.com",
                description="desc",
                social_media={"website": "https://example.com"},
                ships_to=["DE"],
                established_year=2020,
                logo_url=None,
                country="DE",
                city="Berlin",
                service_regions=["DE"],
                adoption_fees={},
                active=True,
            )
        }

        with (
            patch("utils.organization_sync_service.execute_command") as mock_cmd,
            patch.object(service, "_sync_service_regions"),
            patch.object(service, "_sync_organization_logo"),
            patch("utils.organization_sync_service.generate_unique_organization_slug", return_value="test-org"),
        ):
            result = service.sync_single_organization(config, db_organizations)

        assert result.success is True
        assert result.was_created is False
        update_calls = [c for c in mock_cmd.call_args_list if "UPDATE organizations" in c.args[0]]
        assert len(update_calls) == 1, "Expected exactly one UPDATE, got {}".format(len(update_calls))
        _, params = update_calls[0].args
        assert params[-2] is False, f"Flip to enabled=False must UPDATE with active=False (got {params[-2]})"


@pytest.mark.unit
class TestDisablingARescueRetiresItsDogs:
    """#630: nothing scrapes a disabled rescue, so nothing else would mark its dogs gone."""

    @pytest.mark.parametrize("enabled", [True, False])
    @pytest.mark.parametrize("drifted", [True, False])
    def test_every_sync_of_a_disabled_rescue_retires_its_dogs(self, enabled, drifted):
        """Every sync, not only the one that disables it: a retire that failed once is retried (review of #640)."""
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        db_org = OrganizationRecord(id=42, name="Test Org", updated_at=datetime.now(), active=enabled)

        with (
            patch.object(service, "should_update_organization", return_value=drifted),
            patch.object(service, "update_organization"),
            patch.object(service, "retire_dogs", return_value=["rex-1"]) as retire_dogs,
            patch("utils.organization_sync_service.execute_query", return_value=[{"slug": "live-1"}]),
            patch.object(service, "_purge_dog_pages") as purge,
        ):
            service.sync_single_organization(_make_config(enabled=enabled), {"testorg": db_org})

        if enabled:
            retire_dogs.assert_not_called()
        else:
            retire_dogs.assert_called_once_with(42, "Test Org")

        # Dog pages carry no listing tags, so a rescue change must purge them by slug (#759)
        purged = [call.args[0] for call in purge.call_args_list]
        assert (["live-1"] in purged) == drifted
        assert (["rex-1"] in purged) == (not enabled)

    def test_a_failed_dog_lookup_does_not_fail_the_sync(self):
        service = OrganizationSyncService(logo_service=NullLogoUploadService())
        with patch("utils.organization_sync_service.execute_query", side_effect=RuntimeError("pool down")):
            service._purge_live_dog_pages(42)

    def test_purging_dog_pages_never_raises(self):
        with patch("services.revalidation_client.invalidate_sync", side_effect=RuntimeError("down")) as invalidate:
            OrganizationSyncService._purge_dog_pages(["rex-1"])
        invalidate.assert_called_once_with(tags=["rex-1"])
        OrganizationSyncService._purge_dog_pages([])


@pytest.mark.database
@pytest.mark.integration
def test_retiring_marks_the_dogs_no_longer_listed_and_logs_the_count(caplog):
    import psycopg2

    from config import get_database_config

    service = OrganizationSyncService(logo_service=NullLogoUploadService())

    with caplog.at_level("INFO"):
        retired = service.retire_dogs(901, "Mock Test Org")

    # utils.db_connection.execute_query is mocked suite-wide, so read the rows directly
    with psycopg2.connect(**get_database_config()) as conn, conn.cursor() as cursor:
        cursor.execute("SELECT status, active FROM animals WHERE organization_id = 901")
        rows = cursor.fetchall()
    assert len(retired) == len(rows) > 0
    assert set(rows) == {("unknown", False)}
    assert f"Retired {len(retired)} dogs" in caplog.text
    assert service.retire_dogs(901, "Mock Test Org") == []


@pytest.mark.database
@pytest.mark.integration
def test_retiring_keeps_a_reserved_dogs_status():
    """As stale detection does: only the listing status becomes 'unknown' (review of #640)."""
    import psycopg2

    from config import get_database_config

    with psycopg2.connect(**get_database_config()) as conn, conn.cursor() as cursor:
        cursor.execute("UPDATE animals SET status = 'reserved' WHERE id = 9001")
    OrganizationSyncService(logo_service=NullLogoUploadService()).retire_dogs(901, "Mock Test Org")

    with psycopg2.connect(**get_database_config()) as conn, conn.cursor() as cursor:
        cursor.execute("SELECT status, active FROM animals WHERE id = 9001")
        assert cursor.fetchone() == ("reserved", False)
