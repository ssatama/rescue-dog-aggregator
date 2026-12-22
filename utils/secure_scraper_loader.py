"""Loads a rescue's scraper and attaches the services it needs."""

import importlib
import logging
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)


class ScraperProtocol(Protocol):
    """Protocol defining the expected scraper interface."""

    def __init__(self, config_id: str) -> None: ...

    def run(self) -> bool: ...


@dataclass(frozen=True)
class ScraperModuleInfo:
    """Immutable scraper module information."""

    module_path: str
    class_name: str

    def __post_init__(self):
        """Validate module info."""
        if not self.module_path or not self.class_name:
            raise ValueError("Module path and class name are required")

        if not self.module_path.startswith("scrapers."):
            raise ValueError("Module path must start with 'scrapers.'")


class SecureScraperLoader:
    """Loads a scraper class named in configs/organizations/ and wires up its services."""

    def load_scraper_class(self, module_info: ScraperModuleInfo) -> type[ScraperProtocol]:
        """Import the module and return its scraper class."""
        return getattr(importlib.import_module(module_info.module_path), module_info.class_name)

    def create_scraper_instance(self, module_info: ScraperModuleInfo, config_id: str) -> ScraperProtocol:
        """Create scraper instance with dependency injection."""
        from config import enable_world_class_scraper_logging

        scraper_class = self.load_scraper_class(module_info)

        try:
            # Quiet service logs; scraper loggers stay at INFO (config.py)
            enable_world_class_scraper_logging()
            # Create instance with config_id first
            instance = scraper_class(config_id=config_id)

            # Then sync the organization and attach it with the services
            self._inject_services(instance)

            logger.info(f"Created scraper instance: {module_info.class_name} with config_id: {config_id}")
            return instance

        except Exception as e:
            logger.error(f"Failed to create scraper instance: {e}")
            raise

    def _inject_services(self, scraper_instance):
        """Inject services into scraper instance after organization_id is established."""
        try:
            from services.database_service import DatabaseService
            from services.image_processing_service import ImageProcessingService
            from services.metrics_collector import MetricsCollector
            from services.session_manager import SessionManager
            from utils.db_connection import get_database_pool

            connection_pool = get_database_pool()
            organization_id = self._sync_organization(scraper_instance.org_config)

            scraper_instance.attach(
                organization_id,
                database_service=DatabaseService(connection_pool),
                session_manager=SessionManager(connection_pool, organization_id, scraper_instance.skip_existing_animals),
                image_processing_service=ImageProcessingService(),
                metrics_collector=MetricsCollector(),
            )

        except Exception as e:
            logger.error(f"CRITICAL: Service injection failed: {e}")
            raise RuntimeError(f"Scraper cannot operate without database services: {e}") from e

    @staticmethod
    def _sync_organization(org_config) -> int:
        """Make sure the organization row matches its config, and return its id."""
        from utils.organization_sync_service import create_default_sync_service

        result = create_default_sync_service().sync_single_organization(org_config)
        if not result or not result.success:
            raise RuntimeError(f"Organization sync failed for {org_config.id}: {getattr(result, 'error', None) or 'no result'}")
        return result.organization_id
