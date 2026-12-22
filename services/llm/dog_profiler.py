"""
Dog Profiler Pipeline for enriching dog data with LLM.

Model selection is delegated to OpenRouter's auto-router, configured by
LLM_DEFAULT_MODEL and LLM_COST_TIER.

Following CLAUDE.md principles:
- Pure functions, no mutations
- Clear error handling
- Dependency injection
- Context manager support
"""

import asyncio
import logging
import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Optional

import sentry_sdk
from dotenv import load_dotenv
from pydantic import ValidationError

if TYPE_CHECKING:
    from services.connection_pool import ConnectionPoolService

from services.llm.config import get_llm_config
from services.llm.database_updater import DatabaseUpdater
from services.llm.extracted_profile_normalizer import ExtractedProfileNormalizer
from services.llm.grounding import is_sufficiently_grounded, source_text_length
from services.llm.llm_client import LLMClient
from services.llm.prompt_builder import PromptBuilder
from services.llm.quality_rubric import DogProfileQualityRubric
from services.llm.retry_handler import RetryConfig, RetryHandler
from services.llm.schemas.dog_profiler import DogProfilerData
from services.llm.statistics_tracker import StatisticsTracker

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

# A full profile is ~1000 output tokens, but reasoning shares the same budget
# and effort:low has been seen to spend over 3800 tokens before answering. The
# timeout has to grow with the budget or a long answer times out instead of
# truncating; 60s is also the ceiling the retry handler escalates timeouts to.
PROFILE_MAX_TOKENS = 8000
PROFILE_TIMEOUT_SECONDS = 60.0


class ProfileValidationError(ValueError):
    """A generated profile did not satisfy DogProfilerData.

    Carries a `prompt_adjustment` so the retry handler can tell the model which
    field it got wrong, rather than re-sending the identical prompt and losing
    the dog after three identical failures.
    """

    def __init__(self, message: str, prompt_adjustment: str):
        super().__init__(message)
        self.prompt_adjustment = prompt_adjustment


def _prompt_adjustment_for(error: ValidationError) -> str:
    """Turn pydantic's complaints into an instruction the model can act on."""
    faults = "; ".join(f"{'.'.join(str(part) for part in fault['loc'])}: {fault['msg']}" for fault in error.errors())

    return f"Your previous response was rejected. Fix exactly these fields and return the complete JSON object again - {faults}"


class DogProfilerPipeline:
    """Pipeline for enriching dog data with LLM-generated profiles."""

    def __init__(
        self,
        organization_id: int,
        dry_run: bool = False,
        retry_config: RetryConfig | None = None,
        connection_pool: Optional["ConnectionPoolService"] = None,
    ):
        """
        Initialize the dog profiler pipeline.

        Args:
            organization_id: ID of the organization to process
            dry_run: If True, don't save to database
            retry_config: Optional retry configuration
            connection_pool: Optional connection pool service for database operations
        """
        self.org_id = organization_id
        self.dry_run = dry_run
        self.connection_pool = connection_pool
        self.prompt_builder = PromptBuilder(organization_id)
        self.llm_client = LLMClient()
        self.normalizer = ExtractedProfileNormalizer()
        self.database_updater = DatabaseUpdater(connection_pool, dry_run)
        self.statistics = StatisticsTracker()
        self.quality_rubric = DogProfileQualityRubric()

        model_config = get_llm_config()
        self.model = model_config.default_model
        self.cost_tier = model_config.cost_tier

        # The auto-router already spreads requests across providers, so retries
        # stay on the same alias rather than falling back to a pinned model.
        if retry_config is None:
            retry_config = RetryConfig(
                max_attempts=3,
                initial_delay=2.0,
                backoff_factor=2.0,
                fallback_models=[self.model],
            )
        self.retry_handler = RetryHandler(retry_config)

    def _calculate_quality_score(self, profile: dict[str, Any], dog_data: dict[str, Any]) -> float:
        """
        Score a generated profile against the quality rubric.

        Args:
            profile: The normalized, schema-validated profile
            dog_data: The original source data the profile was derived from

        Returns:
            Score between 0 and QUALITY_SCORE_MAX
        """
        return self.quality_rubric.calculate_quality_score(profile, dog_data)

    def _normalize_profile_data(self, data: dict[str, Any]) -> dict[str, Any]:
        """
        Normalize model output to match our schema requirements.

        Delegates to ExtractedProfileNormalizer for all normalization logic.
        This keeps the pipeline focused on orchestration.

        Args:
            data: Raw data from LLM response

        Returns:
            Normalized data matching schema requirements
        """
        return self.normalizer.normalize(data)

    async def _call_llm_api(
        self,
        dog_data: dict[str, Any],
        model: str | None = None,
        timeout: float = 30.0,
        prompt_adjustment: str = "",
    ) -> dict[str, Any]:
        """
        Make LLM API call with specified model.

        This is separated out to be retryable.

        Args:
            dog_data: Dog information dictionary
            model: Model to use
            timeout: Request timeout
            prompt_adjustment: Optional prompt adjustment for retries

        Returns:
            Parsed JSON response

        Raises:
            Various exceptions that trigger retries
        """
        # Build messages using PromptBuilder
        messages = self.prompt_builder.build_messages(dog_data, prompt_adjustment)

        # Use LLMClient to make the API call and parse response
        return await self.llm_client.call_api_and_parse(
            messages=messages,
            model=model or self.model,
            temperature=0.7,
            max_tokens=PROFILE_MAX_TOKENS,
            timeout=timeout,
            cost_tier=self.cost_tier,
        )

    async def _generate_profile(
        self,
        dog_data: dict[str, Any],
        model: str | None = None,
        timeout: float = 30.0,
        prompt_adjustment: str = "",
    ) -> DogProfilerData:
        """Call the model and build a schema-valid profile, or raise.

        Args:
            dog_data: Dog information dictionary
            model: Model to use
            timeout: Request timeout
            prompt_adjustment: Correction carried over from a failed attempt

        Returns:
            The validated profile

        Raises:
            ProfileValidationError: If the model's answer does not satisfy the schema
        """
        dog_id = dog_data.get("id", "unknown")
        dog_name = dog_data.get("name") or "Unknown"

        start_time = time.time()
        profiler_result = await self._call_llm_api(
            dog_data=dog_data,
            model=model,
            timeout=timeout,
            prompt_adjustment=prompt_adjustment,
        )
        processing_time_ms = int((time.time() - start_time) * 1000)

        # Ensure we have the required metadata
        if "dog_profiler_data" in profiler_result:
            profile_data = profiler_result["dog_profiler_data"]
        else:
            profile_data = profiler_result

        # Add processing time before normalization
        profile_data["processing_time_ms"] = processing_time_ms

        # Normalize values to match our schema enums
        profile_data = self._normalize_profile_data(profile_data)

        # Add/update metadata fields
        profile_data["profiled_at"] = datetime.now(UTC).isoformat()
        profile_data["prompt_version"] = self.prompt_builder.get_prompt_version()
        profile_data["model_used"] = profiler_result.get("model_used", self.model)

        # A score the model didn't send stays missing. A filled-in 0.5 would
        # read as a guess, and the site hides guesses (#517, #696); a missing
        # score shows the answer, as for profiles from before scores existed.
        missing = [field for field in ("description", "energy_level", "trainability") if field not in profile_data["confidence_scores"]]
        if missing:
            logger.warning(f"Model sent no confidence score for {', '.join(missing)} for dog {dog_id} ({dog_name})")

        # Add source references if not present
        if "source_references" not in profile_data:
            profile_data["source_references"] = {
                "description": str((dog_data.get("properties") or {}).get("description") or ""),
                "personality_traits": "inferred from description",
            }

        try:
            return DogProfilerData(**profile_data)
        except ValidationError as e:
            raise ProfileValidationError(f"Profile for dog {dog_id} ({dog_name}) failed validation: {e}", prompt_adjustment=_prompt_adjustment_for(e)) from e

    async def process_dog(self, dog_data: dict[str, Any]) -> dict[str, Any] | None:
        """
        Process a single dog with error handling and retry logic.

        Args:
            dog_data: Dog information from database

        Returns:
            Profiler data dictionary or None if failed
        """
        dog_id = dog_data.get("id", "unknown")
        dog_name = dog_data.get("name") or "Unknown"

        if not is_sufficiently_grounded(dog_data):
            chars = source_text_length(dog_data)
            logger.warning(f"Skipping dog {dog_id} ({dog_name}): only {chars} chars of source text, below the grounding floor")
            self._alert_dog_dropped(
                dog_id,
                dog_name,
                reason="ungrounded",
                message=f"Dog {dog_id} ({dog_name}) has {chars} chars of source text, below the grounding floor - the scraper is not capturing its description",
            )
            return None

        try:
            logger.info(f"Processing dog {dog_id} ({dog_name})")

            # Validation runs inside the retried call: a schema failure is a
            # bad answer the model can be asked to correct, not a lost dog.
            validated_data = await self.retry_handler.execute_with_retry(
                self._generate_profile,
                dog_data=dog_data,
                model=self.model,
                timeout=PROFILE_TIMEOUT_SECONDS,
                prompt_adjustment="",  # Rewritten by the retry handler when an attempt says how
            )

            self.statistics.record_success()
            logger.info(f"Successfully processed dog {dog_id} ({dog_name})")

            # Convert to dict with proper datetime serialization
            result = validated_data.model_dump()
            # Ensure datetime is serialized
            if "profiled_at" in result and isinstance(result["profiled_at"], datetime):
                result["profiled_at"] = result["profiled_at"].isoformat()

            # Add original dog data fields that aren't in the schema
            result["dog_id"] = dog_id  # Database updater expects dog_id
            result["name"] = dog_name
            result["breed"] = dog_data.get("breed")
            result["external_id"] = dog_data.get("external_id")

            result["quality_score"] = self._calculate_quality_score(result, dog_data)

            return result

        except Exception as e:
            # A ValueError is a bad answer about this dog (invalid, truncated, empty,
            # unparseable); anything else is the provider failing every dog alike
            error_info = {"dog_id": dog_id, "dog_name": dog_name, "error": str(e), "dog_specific": isinstance(e, ValueError)}
            self.statistics.record_error(error_info)
            error_msg = f"Failed to process dog {dog_id} ({dog_name}): {str(e)}"
            logger.warning(error_msg)
            self._alert_dog_dropped(dog_id, dog_name, reason="llm_failure", error=e)
            return None

    def _alert_dog_dropped(
        self,
        dog_id: Any,
        dog_name: str,
        reason: str,
        error: Exception | None = None,
        message: str | None = None,
    ) -> None:
        """Report a dog that will be stored with no profile.

        Every drop here is silent in the product - the dog just renders without
        a personality section - so Sentry is the only place the failure can
        surface before someone notices a blank page.
        """
        with sentry_sdk.new_scope() as scope:
            scope.set_tag("llm.stage", "dog_profiler")
            scope.set_tag("llm.drop_reason", reason)
            scope.set_tag("llm.dog_id", str(dog_id))
            scope.set_tag("llm.org_id", str(self.org_id))
            scope.set_context(
                "llm_profiling",
                {
                    "dog_id": dog_id,
                    "dog_name": dog_name,
                    "organization_id": self.org_id,
                    "model": self.model,
                    "cost_tier": self.cost_tier,
                    "reason": reason,
                },
            )

            if error is not None:
                sentry_sdk.capture_exception(error, scope=scope)
            else:
                sentry_sdk.capture_message(message or f"Dog {dog_id} ({dog_name}) dropped: {reason}", level="warning", scope=scope)

    async def process_batch(self, dogs: list[dict[str, Any]], batch_size: int = 5) -> list[dict[str, Any]]:
        """
        Process multiple dogs in batches, saving each batch before the next one starts.

        A dropped connection or a killed run then costs one batch, not every
        profile paid for so far (#858).

        Args:
            dogs: List of dog data dictionaries
            batch_size: Number of dogs to process concurrently

        Returns:
            The saved profiles (in a dry run, the generated ones)
        """
        results = []

        for i in range(0, len(dogs), batch_size):
            batch = dogs[i : i + batch_size]
            logger.info(f"Processing batch {i // batch_size + 1} ({len(batch)} dogs)")

            # Process batch concurrently
            tasks = [self.process_dog(dog) for dog in batch]
            batch_results = await asyncio.gather(*tasks)

            # Filter out None results (failures)
            successful = [r for r in batch_results if r is not None]
            saved = successful if self.dry_run or (successful and await self.save_results(successful)) else []
            results.extend(saved)

            logger.info(f"Batch complete: {len(successful)}/{len(batch)} profiled, {len(saved)} {'kept (dry run)' if self.dry_run else 'saved'}")

            # Small delay between batches to avoid rate limits
            if i + batch_size < len(dogs):
                await asyncio.sleep(1)

        return results

    def record_failed_runs(self) -> dict[int, int]:
        """Count a failed run for each dog whose own answer failed; returns each one's total.

        An outage is not counted: it would take every dog it touched out of the backlog for good.
        Nor is a run in which every one of several dogs failed: a model or prompt
        regression (#409) gives every dog a bad answer, not just the one at fault.
        """
        errors = self.statistics.errors
        if len(errors) > 1 and self.statistics.success_count == 0:
            logger.warning(f"All {len(errors)} dogs failed profiling this run; not counting it against them")
            return self.database_updater.record_failed_runs([])
        return self.database_updater.record_failed_runs([error["dog_id"] for error in errors if error["dog_specific"]])

    def get_summary(self) -> dict[str, Any]:
        """
        Get processing summary statistics.

        Returns:
            Summary dictionary
        """
        return self.statistics.get_summary()

    def get_statistics(self) -> dict[str, Any]:
        """
        Get processing statistics (alias for get_summary).

        Returns:
            Statistics dictionary
        """
        return self.statistics.get_statistics()

    async def save_results(self, results: list[dict[str, Any]]) -> bool:
        """
        Save profiler results to database and purge the dogs' pages.

        Args:
            results: List of profiler data dictionaries

        Returns:
            True if successful
        """
        saved = await self.database_updater.save_results(results)
        if not saved:
            return False

        from services.revalidation_client import invalidate

        await invalidate(tags=["animals", *self._profiled_slug_tags(results)])
        return True

    def _profiled_slug_tags(self, results: list[dict[str, Any]]) -> list[str]:
        """Resolve profiled dogs to per-page cache tags.

        Deliberately avoids the bare ``animal``/``enhanced`` tags: those are
        attached to every dog-detail fetch, so purging them regenerates all
        ~1,300 detail pages for the sake of a handful of profiled dogs.
        Returns empty on failure — the listing tags still fire and stale
        detail pages expire on their own ``revalidate`` window.
        """
        dog_ids = [result["dog_id"] for result in results if result.get("dog_id")]
        if not dog_ids:
            return []

        try:
            return self.database_updater.get_slugs(dog_ids)
        except Exception as e:
            logger.warning(f"Could not resolve profiled slugs for cache invalidation: {e}")
            return []
