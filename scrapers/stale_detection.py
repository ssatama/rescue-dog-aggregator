"""The end of a run: stale detection, unless the run looks partial (#558).
A mixin of BaseScraper (#569)."""

from datetime import datetime

from scrapers.sentry_integration import alert_many_dogs_retired


class StaleDetection:
    """Mark listed dogs seen, then age out the ones no longer listed."""

    # More than this share of found dogs failing to save makes the run a
    # partial failure, which skips stale detection (#558). Found, not collected:
    # with skip_existing_animals only new dogs are collected, and one new dog
    # that fails every run would otherwise be 100%. Validator rejections don't
    # count: they repeat for the same dog every run.
    SAVE_ERROR_PARTIAL_FAILURE_RATE = 0.2

    # Warnings only, stale detection still runs (#856). In 16 months of runs, 7
    # that passed as fine were under 75% of the usual count; runs that retire
    # over 25% of a listing come about once a month over all rescues.
    LOW_COUNT_WARNING_SHARE = 0.75
    RETIRED_WARNING_SHARE = 0.25
    RETIRED_WARNING_MINIMUM = 5

    def _finalize_scrape(self, animals_data, processing_stats):
        """Stale data detection phase: Handle partial failures and update stale data."""
        phase_start = datetime.now()

        # Check for potential partial failure before updating stale data
        correct_animals_found = self.animals_found
        count_dropped = self.detect_partial_failure(correct_animals_found)
        save_errors = processing_stats.save_errors
        too_many_save_errors = correct_animals_found > 0 and save_errors / correct_animals_found > self.SAVE_ERROR_PARTIAL_FAILURE_RATE
        potential_failure = count_dropped or too_many_save_errors
        processing_stats.potential_failure_detected = potential_failure

        if potential_failure:
            self.logger.warning("Potential partial failure detected - skipping stale data update")
            # A note, so the run completes as "warning" in _log_completion_metrics,
            # or keeps saying so if it fails before then
            if count_dropped:
                # Surface to Sentry — log alone doesn't page. Zero-dogs path is
                # handled earlier in run(), so this covers the drop-rate case.
                self._emit_partial_failure_alert(correct_animals_found)
                self._run_notes.append("Potential partial failure - low animal count detected")
            if too_many_save_errors:
                # _report_losses has already warned Sentry (dogs_not_saved)
                self._run_notes.append(f"Potential partial failure - {save_errors} of {correct_animals_found} found dogs failed to save")
        else:
            if self.session_manager:
                self._warn_if_fewer_than_usual(correct_animals_found)
                # Every dog the site listed is seen, whether it was skipped as
                # existing, rejected or failed to save: a listed dog is not stale (#558)
                if self.session_manager.mark_found_animals_as_seen() is None:
                    # Stale detection now would count listed dogs as missing
                    self.logger.warning("Could not mark found dogs as seen - skipping stale data update")
                    self._run_notes.append("Stale detection skipped - found dogs could not be marked as seen")
                elif not self.session_manager.update_stale_data_detection():
                    self._run_notes.append("Stale detection failed")
                else:
                    self._purge_retired()
                    self._warn_if_many_retired(correct_animals_found)
            else:
                self._log_service_unavailable("SessionManager", "stale data detection disabled")

            # Note: Scrape log completion with detailed metrics happens in _log_completion_metrics phase

        phase_duration = (datetime.now() - phase_start).total_seconds()
        self.metrics_collector.track_phase_timing("stale_data_detection", phase_duration)

    def _warn_if_fewer_than_usual(self, animals_found):
        """Losing up to half a listing isn't blocked, so say it: the missing dogs go offline after three runs."""
        usual = self.session_manager.get_historical_average_dogs_found()
        if usual and animals_found < usual * self.LOW_COUNT_WARNING_SHARE:
            self._emit_partial_failure_alert(animals_found)
            self._run_notes.append(f"Only {animals_found} dogs found, usually about {usual:.0f}")

    def _warn_if_many_retired(self, animals_found):
        """A large share of the listing went offline at once."""
        retired = len(self.session_manager.retired_animal_ids)
        if retired >= self.RETIRED_WARNING_MINIMUM and retired > (animals_found + retired) * self.RETIRED_WARNING_SHARE:
            try:
                alert_many_dogs_retired(self.get_organization_name(), retired, animals_found, org_id=self.organization_id, scrape_log_id=self.scrape_log_id)
            except Exception as e:
                # A failed alert must not end a good run as an error
                self.logger.error(f"Failed to emit many-dogs-retired Sentry alert: {e}")
            self._run_notes.append(f"{retired} dogs no longer listed, {animals_found} still are")

    def _purge_retired(self):
        """Purge the pages of dogs stale detection just retired (#735).

        Otherwise each keeps its cached live listing, indexable and without
        the "no longer listed" notice, for at least the revalidate window.
        """
        retired = getattr(self.session_manager, "retired_animal_ids", None)
        if isinstance(retired, list):
            for animal_id in retired:
                self.mark_animal_changed(animal_id)

    def _record_all_found_external_ids(self, animals_data):
        """Record all external_ids from discovered animals for accurate stale detection.

        This must be called BEFORE any skip_existing_animals filtering happens.
        It records which animals were actually found on the website so that
        mark_found_animals_as_seen() only marks those specific animals as seen,
        not ALL available animals in the database.

        Args:
            animals_data: List of animal data dictionaries from collect_data()
        """
        if not self.session_manager:
            return

        recorded_count = 0
        for animal_data in animals_data:
            external_id = animal_data.get("external_id")
            if external_id:
                self.session_manager.record_found_animal(external_id)
                recorded_count += 1

        if recorded_count > 0:
            self.logger.debug(f"Recorded {recorded_count} external IDs as found for stale detection")
