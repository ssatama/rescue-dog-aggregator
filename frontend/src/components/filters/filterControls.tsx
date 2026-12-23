"use client";

import React from "react";
import { cn } from "@/lib/utils";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { FILTER_DEFAULTS, isDefaultFilterValue } from "@/constants/filters";
import { countryOptionLabel } from "@/utils/countryNames";
import type { FilterConfig, SharedFilterProps } from "@/types/filterComponents";
import { FilterHeading } from "./FilterHeading";
import LifestyleFilters from "./LifestyleFilters";

function FilterGroup({ title, children }: { title: string; children: React.ReactNode }): React.JSX.Element {
  return (
    <section className="space-y-2">
      <FilterHeading>{title}</FilterHeading>
      {children}
    </section>
  );
}

/** One choice of a few, as a grid of flat buttons. */
function OptionGrid({
  name,
  options,
  value,
  onChange,
  className,
}: {
  name: string;
  options: string[];
  value: string;
  onChange: (value: string) => void;
  className: string;
}): React.JSX.Element {
  return (
    <div data-testid={`${name}-button-grid`} className={cn("grid gap-2", className)}>
      {options.map((option) => {
        const active = option === value;
        return (
          <button
            key={option}
            type="button"
            data-testid={`${name}-button-${option}`}
            aria-pressed={active}
            onClick={() => onChange(option)}
            className={cn(
              "min-h-11 rounded-lg border px-3 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:min-h-9",
              !active && "border-line bg-surface text-ink hover:bg-soft",
              // "Any" is no filter, so it is marked more quietly than a choice
              active && (isDefaultFilterValue(option) ? "border-ink bg-surface text-ink" : "border-ink bg-ink text-surface"),
            )}
          >
            {option}
          </button>
        );
      })}
    </div>
  );
}

export function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}): React.JSX.Element {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger aria-label={label} className="h-11 rounded-lg border-line bg-surface text-ink shadow-none lg:h-9">
        <SelectValue />
      </SelectTrigger>
      <SelectContent className="max-h-72">
        {options.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

type FilterFieldsProps = Pick<
  SharedFilterProps,
  | "organizationFilter"
  | "setOrganizationFilter"
  | "organizations"
  | "sexFilter"
  | "setSexFilter"
  | "sexOptions"
  | "sizeFilter"
  | "setSizeFilter"
  | "sizeOptions"
  | "ageCategoryFilter"
  | "setAgeCategoryFilter"
  | "ageOptions"
  | "availableCountryFilter"
  | "setAvailableCountryFilter"
  | "availableCountries"
  | "lifestyleFilters"
  | "setLifestyleFilter"
  | "filterCounts"
> & {
  show: Omit<FilterConfig, "showSearch">;
  /** The breed picker: a search field in the sidebar, a list in the drawer */
  breedField: React.ReactNode;
};

/** The filters, the same in the desktop sidebar and the phone drawer. */
export function FilterFields({ show, breedField, ...props }: FilterFieldsProps): React.JSX.Element {
  return (
    <div className="space-y-6">
      {show.showShipsTo && (
        <FilterGroup title="Adoptable to country">
          <FilterSelect
            label="Filter by adoptable country"
            value={props.availableCountryFilter}
            onChange={props.setAvailableCountryFilter}
            options={props.availableCountries.map((country) => ({ value: country, label: countryOptionLabel(country) }))}
          />
        </FilterGroup>
      )}
      {show.showSize && (
        <FilterGroup title="Size">
          <OptionGrid name="size" options={props.sizeOptions} value={props.sizeFilter} onChange={props.setSizeFilter} className="grid-cols-2" />
        </FilterGroup>
      )}
      {show.showAge && (
        <FilterGroup title="Age">
          <OptionGrid name="age" options={props.ageOptions} value={props.ageCategoryFilter} onChange={props.setAgeCategoryFilter} className="grid-cols-2" />
        </FilterGroup>
      )}
      {show.showSex && (
        <FilterGroup title="Sex">
          <OptionGrid name="sex" options={props.sexOptions} value={props.sexFilter} onChange={props.setSexFilter} className="grid-cols-3" />
        </FilterGroup>
      )}
      {props.lifestyleFilters && props.setLifestyleFilter && (
        <LifestyleFilters values={props.lifestyleFilters} onChange={props.setLifestyleFilter} counts={props.filterCounts?.lifestyle} />
      )}
      {show.showBreed && <FilterGroup title="Breed">{breedField}</FilterGroup>}
      {show.showOrganization && (
        <FilterGroup title="Organization">
          <FilterSelect
            label="Filter by organization"
            value={props.organizationFilter || FILTER_DEFAULTS.ORGANIZATION}
            onChange={props.setOrganizationFilter}
            options={props.organizations.map((org) => ({
              value: org.id != null ? String(org.id) : FILTER_DEFAULTS.ORGANIZATION,
              label: org.name,
            }))}
          />
        </FilterGroup>
      )}
    </div>
  );
}
