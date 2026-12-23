"""
Command-line interface for configuration management operations.
Handles CLI commands and coordinates between services and formatters.
"""

from management.formatters.config_formatter import ConfigFormatter
from management.services.config_service import ConfigService


class ConfigCLI:
    """Command-line interface for configuration management."""

    def __init__(self, config_service: ConfigService, formatter: ConfigFormatter):
        """Initialize CLI with dependencies."""
        self.config_service = config_service
        self.formatter = formatter

    def list_organizations(self, enabled_only: bool = False) -> bool:
        """List organizations command."""
        try:
            organizations = self.config_service.get_organizations_list(enabled_only=enabled_only)
            self.formatter.format_organizations_list(organizations)
            return True
        except Exception as e:
            print(f"❌ Error listing organizations: {e}")
            return False

    def show_organization(self, config_id: str) -> bool:
        """Show organization details command."""
        try:
            details = self.config_service.get_organization_details(config_id)
            self.formatter.format_organization_details(details)
            return True
        except Exception as e:
            print(f"❌ Error showing organization: {e}")
            print("Debug info:")
            return False

    def sync_organizations(self, dry_run: bool = False) -> bool:
        """Sync organizations command."""
        try:
            result = self.config_service.sync_organizations(dry_run=dry_run)
            self.formatter.format_sync_status(result)
            return True
        except Exception as e:
            print(f"❌ Error syncing organizations: {e}")
            return False

    def run_scraper(self, config_id: str) -> bool:
        """Run scraper command."""
        try:
            result = self.config_service.run_scraper(config_id)
            self.formatter.format_scraper_results(config_id, result)
            return True
        except Exception as e:
            print(f"❌ Error running scraper: {e}")
            return False

    def validate_configs(self) -> bool:
        """Validate configurations command."""
        try:
            result = self.config_service.validate_configs()
            self.formatter.format_validation_results(result)
            return True
        except Exception as e:
            print(f"❌ Error validating configs: {e}")
            return False
