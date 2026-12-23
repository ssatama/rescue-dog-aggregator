"use client";

import React, { useCallback } from "react";
import SearchTypeahead from "@/components/search/SearchTypeahead";
import { getBreedSuggestions } from "@/services/animalsService";
import { FILTER_DEFAULTS } from "@/constants/filters";
import { useFilterOptions } from "@/hooks/useFilterOptions";
import type { DesktopFiltersProps } from "@/types/filterComponents";
import { FilterFields } from "./filterControls";
import { activeLifestyleCount } from "./LifestyleFilters";

export default function DesktopFilters({
  searchQuery,

  organizationFilter,
  setOrganizationFilter,
  organizations,

  showAge = true,
  showBreed = true,
  showOrganization = true,
  standardizedBreedFilter = "",
  setStandardizedBreedFilter,
  handleBreedSearch,
  handleBreedClear: handleBreedClearFromParent,
  handleBreedValueChange,

  sexFilter,
  setSexFilter,
  sexOptions,

  sizeFilter,
  setSizeFilter,
  sizeOptions,

  ageCategoryFilter,
  setAgeCategoryFilter,
  ageOptions,

  locationCountryFilter,
  setLocationCountryFilter,
  locationCountries,

  availableCountryFilter,
  setAvailableCountryFilter,
  availableCountries,

  availableRegionFilter,
  setAvailableRegionFilter,
  availableRegions,

  lifestyleFilters,
  setLifestyleFilter,

  resetFilters,

  filterCounts,
}: DesktopFiltersProps) {
  const {
    dynamicSizeOptions,
    dynamicAgeOptions,
    dynamicSexOptions,
    activeFilterCount: basicFilterCount,
  } = useFilterOptions({
    filterValues: {
      searchQuery,
      organizationFilter,
      standardizedBreedFilter,
      sexFilter,
      sizeFilter,
      ageCategoryFilter,
      locationCountryFilter,
      availableCountryFilter,
      availableRegionFilter,
    },
    filterCounts,
    sizeOptions,
    ageOptions,
    sexOptions,
  });

  const activeFilterCount =
    basicFilterCount + (lifestyleFilters ? activeLifestyleCount(lifestyleFilters) : 0);

  const handleBreedClear = useCallback(() => {
    if (handleBreedClearFromParent) {
      handleBreedClearFromParent();
    } else {
      setStandardizedBreedFilter?.(FILTER_DEFAULTS.BREED);
    }
  }, [handleBreedClearFromParent, setStandardizedBreedFilter]);

  return (
    <aside data-testid="desktop-filters-container" aria-label="Filter options" className="hidden lg:block w-72 shrink-0">
      <div data-testid="desktop-filters-panel" className="rounded-2xl border border-line bg-surface p-5">
        <div className="mb-5 flex min-h-6 items-center justify-between">
          <h2 data-testid="filters-title" className="font-display text-lg font-bold text-ink">
            Filters
          </h2>
          {activeFilterCount > 0 && (
            <button
              type="button"
              data-testid="clear-all-filters"
              onClick={resetFilters}
              className="rounded text-sm font-semibold text-primary hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Clear all ({activeFilterCount})
            </button>
          )}
        </div>
        <FilterFields
          show={{ showShipsTo: true, showSize: true, showSex: true, showAge, showBreed, showOrganization }}
          organizationFilter={organizationFilter}
          setOrganizationFilter={setOrganizationFilter}
          organizations={organizations}
          sexFilter={sexFilter}
          setSexFilter={setSexFilter}
          sexOptions={dynamicSexOptions}
          sizeFilter={sizeFilter}
          setSizeFilter={setSizeFilter}
          sizeOptions={dynamicSizeOptions}
          ageCategoryFilter={ageCategoryFilter}
          setAgeCategoryFilter={setAgeCategoryFilter}
          ageOptions={dynamicAgeOptions}
          availableCountryFilter={availableCountryFilter}
          setAvailableCountryFilter={setAvailableCountryFilter}
          availableCountries={availableCountries}
          lifestyleFilters={lifestyleFilters}
          setLifestyleFilter={setLifestyleFilter}
          filterCounts={filterCounts}
          breedField={
            <SearchTypeahead
              data-testid="breed-search-input"
              placeholder="Search breeds..."
              value={standardizedBreedFilter === FILTER_DEFAULTS.BREED ? "" : standardizedBreedFilter}
              onValueChange={handleBreedValueChange}
              onSuggestionSelect={(breed: string) => setStandardizedBreedFilter?.(breed)}
              onSearch={(breed: string) => (handleBreedSearch ?? setStandardizedBreedFilter)?.(breed)}
              onClear={handleBreedClear}
              fetchSuggestions={getBreedSuggestions}
              debounceMs={300}
              maxSuggestions={8}
              showHistory={true}
              showClearButton={true}
              showDidYouMean={true}
              historyKey="breed-search-history"
              className="w-full"
              skipLocalFuzzySearch={true}
            />
          }
        />
      </div>
    </aside>
  );
}
