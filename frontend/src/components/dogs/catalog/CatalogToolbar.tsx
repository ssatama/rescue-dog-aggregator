"use client";

import React from "react";
import Link from "next/link";
import { Layers, SlidersHorizontal, X } from "lucide-react";
import SortMenu from "./SortMenu";
import { ENERGY_BANDS, FILTER_DEFAULTS, FIRST_TIME_FRIENDLY, LIVES_WELL_WITH } from "@/constants/filters";
import { countryOptionLabel, getCountryName } from "@/utils/countryNames";
import type { Filters, OrganizationMetadata } from "@/types/dogsPage";
import { SHOWS_TYPED_TEXT } from "@/lib/searchText";

type FilterKey = Exclude<keyof Filters, "sortFilter">;

/** Each filter's "off" value; removing a chip sets it back to this. */
export const FILTER_RESET: Record<FilterKey, string> = {
  searchQuery: "",
  sizeFilter: FILTER_DEFAULTS.SIZE,
  ageFilter: FILTER_DEFAULTS.AGE,
  sexFilter: FILTER_DEFAULTS.SEX,
  organizationFilter: FILTER_DEFAULTS.ORGANIZATION,
  breedFilter: FILTER_DEFAULTS.BREED,
  breedGroupFilter: FILTER_DEFAULTS.GROUP,
  locationCountryFilter: FILTER_DEFAULTS.COUNTRY,
  availableCountryFilter: FILTER_DEFAULTS.COUNTRY,
  availableRegionFilter: FILTER_DEFAULTS.REGION,
  goodWithKidsFilter: "",
  goodWithDogsFilter: "",
  goodWithCatsFilter: "",
  firstTimeFriendlyFilter: "",
  energyFilter: "",
};

const LIFESTYLE_CHIPS = Object.fromEntries(
  [...LIVES_WELL_WITH, FIRST_TIME_FRIENDLY].map(({ key, chip }) => [key, () => chip]),
) as Record<(typeof LIVES_WELL_WITH)[number]["key"] | typeof FIRST_TIME_FRIENDLY.key, () => string>;

export interface FilterChip {
  key: FilterKey;
  label: string;
}

/** A chip for every active filter, in the order the filter panel lists them.
 * Filters a landing page fixes (age on /dogs/puppies) have no chip: they
 * cannot be removed there. */
export function activeFilterChips(
  filters: Filters,
  organizations: OrganizationMetadata[] = [],
  fixed: FilterKey[] = [],
): FilterChip[] {
  const label: Record<FilterKey, (value: string) => string> = {
    searchQuery: (value) => `“${value}”`,
    availableCountryFilter: (value) => `Adoptable to ${countryOptionLabel(value)}`,
    availableRegionFilter: (value) => value,
    sizeFilter: (value) => value,
    ageFilter: (value) => value,
    sexFilter: (value) => value,
    breedFilter: (value) => value,
    breedGroupFilter: (value) => `${value} group`,
    organizationFilter: (value) =>
      organizations.find((org) => String(org.id) === value)?.name ?? "One rescue",
    locationCountryFilter: (value) => `In ${getCountryName(value)}`,
    ...LIFESTYLE_CHIPS,
    energyFilter: (value) =>
      `${ENERGY_BANDS.find((band) => band.value === value)?.label ?? value} energy`,
  };
  return (Object.keys(label) as FilterKey[])
    .filter((key) => !fixed.includes(key))
    .filter((key) => {
      const value = (filters[key] ?? "").trim();
      return value !== "" && value !== FILTER_RESET[key];
    })
    .map((key) => ({ key, label: label[key](filters[key].trim()) }));
}

interface CatalogToolbarProps {
  filters: Filters;
  /** Dogs matching every filter; null until the first count arrives. */
  total: number | null;
  organizations?: OrganizationMetadata[];
  fixed?: FilterKey[];
  onRemove: (key: FilterKey, value: string) => void;
  onClearAll: () => void;
  onSortChange: (sort: string) => void;
  /** The filter sidebar, which shows from 1024px and can be hidden there */
  sidebar?: { shown: boolean; onToggle: () => void };
  /** Below 1024px: opens the filter sheet */
  onOpenFilters?: () => void;
  activeFilterCount?: number;
  /** Shown beside the buttons on desktop, under them on phones */
  children?: React.ReactNode;
}

/** The filters button and the sort menu, then, once something is filtered,
 * "214 dogs match" and a removable chip per filter (#494). On phones the two
 * buttons stay on screen while the dogs scroll (#836), which is why the
 * wrappers are `contents` there: a sticky row sticks only within its parent. */
export default function CatalogToolbar({
  filters,
  total,
  organizations,
  fixed,
  onRemove,
  onClearAll,
  onSortChange,
  sidebar,
  onOpenFilters,
  activeFilterCount = 0,
  children,
}: CatalogToolbarProps): React.JSX.Element {
  const chips = activeFilterChips(filters, organizations, fixed);
  const country = filters.availableCountryFilter;
  const adoptableIn = country && country !== FILTER_DEFAULTS.COUNTRY ? getCountryName(country) : null;

  return (
    <div className="max-lg:contents lg:mb-4 lg:grid lg:gap-3" data-testid="catalog-toolbar">
      <div className="max-lg:contents lg:flex lg:min-h-9 lg:flex-wrap lg:items-center lg:gap-3">
        <div className="sticky top-16 z-20 -mx-4 mb-1 flex items-center justify-between gap-2 bg-background px-4 py-2 sm:-mx-6 sm:px-6 lg:static lg:order-2 lg:m-0 lg:ml-auto lg:shrink-0 lg:p-0">
          {onOpenFilters && (
            <button
              type="button"
              onClick={onOpenFilters}
              aria-label={activeFilterCount > 0 ? `Open filters (${activeFilterCount} active)` : "Open filters"}
              className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-sm font-medium text-ink hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden"
            >
              <SlidersHorizontal className="h-4 w-4 text-subtle" aria-hidden="true" />
              Filters
              {activeFilterCount > 0 && (
                <span className="rounded-full bg-orange-600 px-1.5 text-xs font-bold text-white">{activeFilterCount}</span>
              )}
            </button>
          )}
          {sidebar && (
            <button
              type="button"
              onClick={sidebar.onToggle}
              aria-expanded={sidebar.shown}
              className="hidden h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-sm font-medium text-ink hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:inline-flex"
            >
              <SlidersHorizontal className="h-4 w-4 text-subtle" aria-hidden="true" />
              {sidebar.shown ? "Hide filters" : "Show filters"}
            </button>
          )}
          {/* Swipe left the desktop header (#486); phones reach it from the tab bar (#499) */}
          <Link
            href="/swipe"
            className="hidden h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-sm font-medium text-ink hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:inline-flex"
          >
            <Layers className="h-4 w-4 text-subtle" aria-hidden="true" />
            Quick browse
          </Link>
          <SortMenu value={filters.sortFilter ?? FILTER_DEFAULTS.SORT} onChange={onSortChange} />
        </div>
        {children}
      </div>

      <div className={chips.length > 0 ? "flex flex-wrap items-center gap-x-3 gap-y-2 max-lg:mb-4" : "sr-only"}>
        <p className="text-sm text-subtle" aria-live="polite" data-testid="result-count">
          {/* Unfiltered, the page's own heading has the count */}
          {total !== null && chips.length > 0 && (
            <>
              <span className="font-display text-lg font-bold text-ink">
                {total.toLocaleString("en-GB")} {total === 1 ? "dog" : "dogs"}
              </span>{" "}
              {total === 1 ? "matches" : "match"}
              {adoptableIn && <> you can adopt in {adoptableIn}</>}
            </>
          )}
        </p>
        {chips.length > 0 && (
          <ul className="flex flex-wrap items-center gap-2" aria-label="Active filters">
            {chips.map((chip) => (
              <li key={chip.key}>
                <button
                  type="button"
                  onClick={() => onRemove(chip.key, FILTER_RESET[chip.key])}
                  className={`inline-flex items-center gap-1.5 rounded-full bg-soft py-1 pl-3 pr-2 text-sm font-medium text-ink transition-colors hover:bg-line focus:outline-none focus-visible:ring-2 focus-visible:ring-ring ${chip.key === "searchQuery" || chip.key === "breedFilter" ? SHOWS_TYPED_TEXT : ""}`}
                >
                  {chip.label}
                  <X className="h-3.5 w-3.5 text-subtle" aria-hidden="true" />
                  <span className="sr-only">Remove filter</span>
                </button>
              </li>
            ))}
            <li>
              <button
                type="button"
                onClick={onClearAll}
                className="rounded-full px-2 py-1 text-sm font-medium text-subtle underline-offset-2 hover:text-ink hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Clear all
              </button>
            </li>
          </ul>
        )}
      </div>
    </div>
  );
}
