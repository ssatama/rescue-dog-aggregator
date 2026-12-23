"""
Secure configuration-based scraper runner with dependency injection.
Follows CLAUDE.md principles: immutable data, pure functions, early returns.
"""

import logging
from dataclasses import dataclass
from typing import Any, Protocol

from utils.config_loader import ConfigLoader
from utils.organization_sync_service import (
    OrganizationSyncService,
    create_default_sync_service,
)
from utils.secure_scraper_loader import ScraperModuleInfo, SecureScraperLoader

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScraperInfo:
    """Immutable scraper information."""

    config_id: str
    name: str
    enabled: bool
    scraper_class: str
    module: str
    display_name: str


@dataclass(frozen=True)
class ScraperRunResult:
    """Immutable scraper run result."""

    config_id: str
    success: bool
    organization: str | None = None
    animals_found: int | None = None
    error: str | None = None
    # The status in scrape_logs: a "warning" run succeeded, but not all of it
    status: str | None = None


@dataclass(frozen=True)
class BatchRunResult:
    """Immutable batch run result."""

    success: bool
    total_orgs: int
    successful: int
    failed: int
    results: list[ScraperRunResult]
    error: str | None = None


class ConfigLoaderProtocol(Protocol):
    """Protocol for configuration loaders."""

    def load_all_configs(self) -> dict[str, Any]: ...

    def load_config(self, org_id: str) -> Any: ...

    def get_enabled_orgs(self) -> list[Any]: ...


class SecureConfigScraperRunner:
    """Secure scraper runner with dependency injection."""

    def __init__(
        self,
        config_loader: ConfigLoaderProtocol | None = None,
        scraper_loader: SecureScraperLoader | None = None,
        sync_service: OrganizationSyncService | None = None,
    ):
        """Initialize with injected dependencies."""
        self.config_loader = config_loader or ConfigLoader()
        self.scraper_loader = scraper_loader or SecureScraperLoader()
        self.sync_service = sync_service or create_default_sync_service()

    def list_available_scrapers(self) -> list[ScraperInfo]:
        """List all available scrapers from configs (pure function)."""
        configs = self.config_loader.load_all_configs()

        scrapers = []
        for config_id, config in configs.items():
            scraper_info = ScraperInfo(
                config_id=config_id,
                name=config.name,
                enabled=config.enabled,
                scraper_class=config.scraper.class_name,
                module=config.scraper.module,
                display_name=config.get_display_name(),
            )
            scrapers.append(scraper_info)

        return scrapers

    def validate_scraper_config(self, config_id: str) -> tuple[bool, str | None]:
        """Validate scraper configuration (pure function)."""
        try:
            config = self.config_loader.load_config(config_id)

            # Check if enabled
            if not config.is_enabled_for_scraping():
                return False, f"Organization '{config.get_display_name()}' is disabled"

            # Raises when the module or the class isn't there
            self.scraper_loader.load_scraper_class(ScraperModuleInfo(module_path=config.scraper.module, class_name=config.scraper.class_name))

            return True, None

        except Exception as e:
            return False, f"Configuration validation error: {e}"

    def load_scraper_safely(self, config_id: str):
        """Load scraper with validation and error handling."""
        # Validate configuration first
        is_valid, error = self.validate_scraper_config(config_id)
        if not is_valid:
            raise ValueError(error)

        # Load configuration
        config = self.config_loader.load_config(config_id)

        # Create module info
        module_info = ScraperModuleInfo(module_path=config.scraper.module, class_name=config.scraper.class_name)

        # Load scraper class and create instance
        scraper = self.scraper_loader.create_scraper_instance(module_info, config_id)

        logger.info(f"Successfully loaded scraper for {config_id}")
        return scraper

    def run_scraper(self, config_id: str) -> ScraperRunResult:
        """Run a specific scraper with error handling. Loading it syncs its organization."""
        try:
            # Load configuration
            config = self.config_loader.load_config(config_id)

            # Early return if disabled
            if not config.is_enabled_for_scraping():
                return ScraperRunResult(
                    config_id=config_id,
                    success=False,
                    error=f"Organization '{config.get_display_name()}' is disabled",
                )

            # Load scraper
            scraper = self.load_scraper_safely(config_id)

            # Run scraper
            success = scraper.run()

            if success:
                return ScraperRunResult(
                    config_id=config_id,
                    success=True,
                    organization=config.get_display_name(),
                    animals_found=getattr(scraper, "animals_found", 0),
                    status=getattr(scraper, "final_status", None),
                )
            else:
                return ScraperRunResult(
                    config_id=config_id,
                    success=False,
                    error="Scraper returned False (check logs for details)",
                )

        except Exception as e:
            logger.error(f"Error running scraper for {config_id}: {e}")
            return ScraperRunResult(config_id=config_id, success=False, error=str(e))

    def get_scraper_status(self, config_id: str) -> dict[str, Any]:
        """Get status information for a scraper."""
        try:
            # Validate configuration
            is_valid, error = self.validate_scraper_config(config_id)

            if not is_valid:
                return {
                    "config_id": config_id,
                    "valid": False,
                    "error": error,
                    "can_run": False,
                }

            # Load configuration
            config = self.config_loader.load_config(config_id)

            # Check organization sync status
            mapping = self.sync_service.get_config_to_db_mapping()
            org_synced = config_id in mapping

            return {
                "config_id": config_id,
                "name": config.name,
                "enabled": config.enabled,
                "valid": True,
                "can_run": config.enabled and org_synced,
                "organization_synced": org_synced,
                "organization_db_id": mapping.get(config_id),
                "scraper_class": config.scraper.class_name,
                "scraper_module": config.scraper.module,
                "display_name": config.get_display_name(),
            }

        except Exception as e:
            logger.error(f"Error getting scraper status for {config_id}: {e}")
            return {
                "config_id": config_id,
                "valid": False,
                "error": str(e),
                "can_run": False,
            }

    def get_all_scraper_status(self) -> list[dict[str, Any]]:
        """Get status for all scrapers."""
        scrapers = self.list_available_scrapers()
        return [self.get_scraper_status(scraper.config_id) for scraper in scrapers]
