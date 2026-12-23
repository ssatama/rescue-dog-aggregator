"use client";

import React, { useEffect, useCallback, useMemo, useRef, useState } from "react";
import { useDebouncedCallback } from "use-debounce";
import { motion, AnimatePresence } from "framer-motion";
import { X } from "lucide-react";
import { FILTER_DEFAULTS } from "@/constants/filters";
import { useFilterOptions } from "@/hooks/useFilterOptions";
import type { MobileFilterDrawerProps, FilterConfig } from "@/types/filterComponents";
import { FilterFields, FilterSelect } from "./filterControls";
import { FilterHeading } from "./FilterHeading";
import { activeLifestyleCount } from "./LifestyleFilters";

const SEARCH_DEBOUNCE_MS = 400;

function applyLabel(matchCount: number | null | undefined): string {
  if (matchCount == null) return "Show dogs";
  if (matchCount === 0) return "No dogs match";
  return `Show ${matchCount.toLocaleString("en-GB")} ${matchCount === 1 ? "dog" : "dogs"}`;
}

const DEFAULT_FILTER_CONFIG: FilterConfig = {
  showAge: true,
  showBreed: true,
  showSize: true,
  showSex: true,
  showShipsTo: true,
  showOrganization: true,
  showSearch: true,
};

export default function MobileFilterDrawer({
  isOpen = false,
  onClose,

  searchQuery,
  handleSearchChange,

  organizationFilter,
  setOrganizationFilter,
  organizations,

  standardizedBreedFilter = "",
  setStandardizedBreedFilter,
  standardizedBreeds = [],

  sexFilter,
  setSexFilter,
  sexOptions,

  sizeFilter,
  setSizeFilter,
  sizeOptions,

  ageCategoryFilter,
  setAgeCategoryFilter,
  ageOptions,

  availableCountryFilter,
  setAvailableCountryFilter,
  availableCountries,

  lifestyleFilters,
  setLifestyleFilter,

  resetFilters,

  filterCounts,

  filterConfig = DEFAULT_FILTER_CONFIG,

  matchCount,
}: MobileFilterDrawerProps) {
  // The box shows what is typed at once; the search itself waits for a pause.
  // A new search from outside (Clear all) replaces the text, but the echo of
  // one this box sent does not, or it would undo letters typed since.
  const [searchText, setSearchText] = useState(searchQuery);
  const [sentSearch, setSentSearch] = useState(searchQuery);
  const [lastSearchQuery, setLastSearchQuery] = useState(searchQuery);
  const [outsideSearches, setOutsideSearches] = useState(0);
  if (searchQuery !== lastSearchQuery) {
    setLastSearchQuery(searchQuery);
    if (searchQuery !== sentSearch) {
      setSearchText(searchQuery);
      setSentSearch(searchQuery);
      setOutsideSearches((n) => n + 1);
    }
  }
  const debouncedSearch = useDebouncedCallback((value: string) => {
    setSentSearch(value);
    handleSearchChange?.(value);
  }, SEARCH_DEBOUNCE_MS);
  // A search set from outside wins over one still waiting to be sent
  useEffect(() => {
    if (outsideSearches > 0) debouncedSearch.cancel();
  }, [outsideSearches, debouncedSearch]);

  const handleReset = useCallback(() => {
    // Typed text not yet sent would otherwise come back after the reset
    debouncedSearch.cancel();
    setSearchText("");
    setSentSearch("");
    resetFilters();
    onClose();
  }, [debouncedSearch, resetFilters, onClose]);
  // Closing the drawer applies what was typed straight away
  useEffect(() => {
    if (!isOpen) debouncedSearch.flush();
  }, [isOpen, debouncedSearch]);
  useEffect(() => () => debouncedSearch.flush(), [debouncedSearch]);

  // A breed typed in the catalog's search can be missing from the list; keep it selectable
  const breedOptions = useMemo(() => {
    const breeds = standardizedBreeds.filter((breed) => breed !== FILTER_DEFAULTS.BREED);
    const current = standardizedBreedFilter;
    return current && current !== FILTER_DEFAULTS.BREED && !breeds.includes(current)
      ? [current, ...breeds]
      : breeds;
  }, [standardizedBreeds, standardizedBreedFilter]);

  const {
    dynamicSizeOptions,
    dynamicAgeOptions,
    dynamicSexOptions,
    sectionCounts,
  } = useFilterOptions({
    filterValues: {
      searchQuery,
      organizationFilter,
      standardizedBreedFilter,
      sexFilter,
      sizeFilter,
      ageCategoryFilter,
      availableCountryFilter,
    },
    filterCounts,
    sizeOptions,
    ageOptions,
    sexOptions,
  });

  // Fixing the page under the drawer drops its scroll position, so closing puts
  // it back. Not in the cleanup, which also runs when the visitor leaves the page.
  const lockedAt = useRef<number | null>(null);
  useEffect(() => {
    if (isOpen) {
      lockedAt.current = window.scrollY;

      document.body.style.position = "fixed";
      document.body.style.top = `-${lockedAt.current}px`;
      document.body.style.width = "100%";
      document.body.style.overflow = "hidden";
    } else if (lockedAt.current !== null) {
      window.scrollTo({ top: lockedAt.current, behavior: "instant" });
      lockedAt.current = null;
    }

    return () => {
      document.body.style.position = "";
      document.body.style.top = "";
      document.body.style.width = "";
      document.body.style.overflow = "";
    };
  }, [isOpen]);

  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    };

    if (isOpen) {
      document.addEventListener("keydown", handleEscape);
      return () => document.removeEventListener("keydown", handleEscape);
    }
  }, [isOpen, onClose]);

  const handleBackdropClick = useCallback(
    (e: React.MouseEvent) => {
      if (e.target === e.currentTarget) {
        onClose();
      }
    },
    [onClose],
  );

  const activeFilterCount = useMemo((): number => {
    let count = 0;
    // An active text search counts even where the drawer has no box for it
    // (the catalog edits it at the top of the page), so Clear all still shows
    if (searchQuery && searchQuery.trim() !== "") count++;
    if (filterConfig.showOrganization) count += sectionCounts.organization;
    if (filterConfig.showBreed) count += sectionCounts.breed;
    if (filterConfig.showSex) count += sectionCounts.sex;
    if (filterConfig.showSize) count += sectionCounts.size;
    if (filterConfig.showAge) count += sectionCounts.age;
    if (filterConfig.showShipsTo) count += sectionCounts.shipsToCountry;
    if (lifestyleFilters) count += activeLifestyleCount(lifestyleFilters);
    return count;
  }, [filterConfig, searchQuery, sectionCounts, lifestyleFilters]);

  if (!isOpen) {
    return null;
  }

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="fixed inset-0 bg-black/50 dark:bg-black/70 z-[60] lg:hidden"
            data-testid="filter-drawer-backdrop"
            onClick={handleBackdropClick}
          />

          {/* Full-screen Drawer */}
          <motion.div
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{
              type: "spring",
              damping: 25,
              stiffness: 300,
            }}
            className="fixed inset-0 bg-background z-[60] overflow-hidden lg:hidden flex flex-col"
            data-testid="mobile-filter-drawer"
            role="dialog"
            aria-modal="true"
            aria-labelledby="filter-drawer-title"
          >
            <div className="flex flex-shrink-0 items-center gap-3 border-b border-line py-2 pl-4 pr-2">
              <h2 id="filter-drawer-title" className="font-display text-lg font-bold text-ink">
                Filters
              </h2>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close filters"
                className="ml-auto grid h-11 w-11 place-items-center rounded-full text-ink hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <div className="flex-1 space-y-6 overflow-y-auto overflow-x-hidden overscroll-contain p-4">
              <FilterFields
                show={filterConfig}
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
                  <FilterSelect
                    label="Filter by breed"
                    value={standardizedBreedFilter || FILTER_DEFAULTS.BREED}
                    onChange={(value) => setStandardizedBreedFilter?.(value)}
                    options={[FILTER_DEFAULTS.BREED, ...breedOptions].map((breed) => ({ value: breed, label: breed }))}
                  />
                }
              />

              {/* Breed pages; the catalog uses the search at the top */}
              {filterConfig.showSearch && (
                <section className="space-y-2">
                  <label htmlFor="drawer-search" className="block">
                    <FilterHeading>Search these dogs</FilterHeading>
                  </label>
                  <input
                    id="drawer-search"
                    data-testid="search-input"
                    type="search"
                    value={searchText}
                    placeholder="Name or breed"
                    autoComplete="off"
                    enterKeyHint="search"
                    onChange={(e) => {
                      setSearchText(e.target.value);
                      debouncedSearch(e.target.value);
                    }}
                    className="h-11 w-full rounded-lg border border-line bg-surface px-3 text-base text-ink placeholder:text-subtle focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  />
                </section>
              )}
            </div>

            {/* Within reach of the thumb, whatever is scrolled above it (#836) */}
            <div
              className="flex flex-shrink-0 gap-2 border-t border-line bg-surface px-4 pt-3"
              style={{ paddingBottom: "max(0.75rem, env(safe-area-inset-bottom))" }}
            >
              {activeFilterCount > 0 && (
                <button
                  type="button"
                  data-testid="clear-all-filters"
                  onClick={handleReset}
                  className="h-12 shrink-0 rounded-xl border border-line px-4 font-semibold text-ink hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  Clear all ({activeFilterCount})
                </button>
              )}
              <button
                type="button"
                onClick={onClose}
                className="h-12 flex-1 rounded-xl bg-orange-600 font-semibold text-white hover:bg-orange-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              >
                {applyLabel(matchCount)}
              </button>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
