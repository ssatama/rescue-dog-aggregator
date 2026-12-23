import React from "react";
import { fireEvent, render, screen } from "../../../test-utils";
import "@testing-library/jest-dom";
import DesktopFilters from "../DesktopFilters";

// Mock data for testing
const mockProps = {
  // Search
  searchQuery: "",
  handleSearchChange: jest.fn(),
  clearSearch: jest.fn(),

  // Organization
  organizationFilter: "any",
  setOrganizationFilter: jest.fn(),
  organizations: [
    { id: null, name: "Any organization" },
    { id: 1, name: "Rescue Organization 1" },
  ],

  // Breed
  standardizedBreedFilter: "Any breed",
  setStandardizedBreedFilter: jest.fn(),
  standardizedBreeds: ["Any breed", "Labrador", "Golden Retriever"],

  // Pet Details
  sexFilter: "Any",
  setSexFilter: jest.fn(),
  sexOptions: ["Any", "Male", "Female"],

  sizeFilter: "Any size",
  setSizeFilter: jest.fn(),
  sizeOptions: ["Any size", "Small", "Medium", "Large"],

  ageCategoryFilter: "Any age",
  setAgeCategoryFilter: jest.fn(),
  ageOptions: ["Any age", "Puppy", "Adult", "Senior"],

  // Location
  locationCountryFilter: "Any country",
  setLocationCountryFilter: jest.fn(),
  locationCountries: ["Any country", "USA"],

  availableCountryFilter: "Any country",
  setAvailableCountryFilter: jest.fn(),
  availableCountries: ["Any country", "Germany"],

  availableRegionFilter: "Any region",
  setAvailableRegionFilter: jest.fn(),
  availableRegions: ["Any region", "Europe"],

  // Filter management
  resetFilters: jest.fn(),
  filterCounts: null,
};

describe("DesktopFilters Component", () => {
  test("renders component without crashing", () => {
    render(<DesktopFilters {...mockProps} />);

    // Basic structure tests
    expect(screen.getByTestId("desktop-filters-container")).toBeInTheDocument();
    expect(screen.getByTestId("desktop-filters-panel")).toBeInTheDocument();
    expect(screen.getByTestId("filters-title")).toHaveTextContent("Filters");
  });

  test("has no search box: the header search edits the catalog search (#492)", () => {
    render(<DesktopFilters {...mockProps} />);

    expect(screen.queryByTestId("search-input")).not.toBeInTheDocument();
  });

  test("renders all filter sections", () => {
    render(<DesktopFilters {...mockProps} />);

    // Check for main filter sections
    expect(screen.getByText("Size")).toBeInTheDocument();
    expect(screen.getByText("Age")).toBeInTheDocument();
    expect(screen.getByText("Sex")).toBeInTheDocument();
    expect(screen.getByText("Breed")).toBeInTheDocument();
    expect(screen.getByText("Organization")).toBeInTheDocument();
    expect(screen.getByText("Adoptable to country")).toBeInTheDocument();
  });

  test("country filter select trigger has aria-label for accessibility", () => {
    render(<DesktopFilters {...mockProps} />);

    const countryTrigger = screen.getByRole("combobox", {
      name: "Filter by adoptable country",
    });
    expect(countryTrigger).toBeInTheDocument();
  });

  test("marks the chosen option, and clears everything from the top (#836)", () => {
    const setSizeFilter = jest.fn();
    const resetFilters = jest.fn();
    render(<DesktopFilters {...mockProps} sizeFilter="Small" setSizeFilter={setSizeFilter} resetFilters={resetFilters} />);

    expect(screen.getByRole("button", { name: "Small" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Any size" })).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(screen.getByRole("button", { name: "Large" }));
    expect(setSizeFilter).toHaveBeenCalledWith("Large");
    fireEvent.click(screen.getByRole("button", { name: "Clear all (1)" }));
    expect(resetFilters).toHaveBeenCalled();
  });
});
