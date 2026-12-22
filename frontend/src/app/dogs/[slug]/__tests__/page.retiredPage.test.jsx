/**
 * Retired dogs are ~90% of dog pages and nearly all their traffic is crawlers.
 * They get a small page without the full profile, so each render writes little
 * to ISR (#758).
 */
import { render, screen } from "@testing-library/react";
import { DogDetailPageAsync } from "../page";
import { getAnimalBySlug } from "../../../../services/animalsService";
import { getAnimals, getBreedStats } from "../../../../services/serverAnimalsService";

jest.mock("next/navigation", () => ({
  notFound: jest.fn(),
  permanentRedirect: jest.fn(),
}));
jest.mock("../../../../components/layout/Layout", () => ({
  __esModule: true,
  default: ({ children }) => <main>{children}</main>,
}));
jest.mock("../DogDetailClient", () => ({
  __esModule: true,
  default: () => <div data-testid="full-dog-page" />,
}));
jest.mock("../../../../services/animalsService", () => ({ getAnimalBySlug: jest.fn() }));
jest.mock("../../../../services/serverAnimalsService", () => ({
  getAnimals: Object.assign(jest.fn(), { orFallback: jest.fn().mockResolvedValue([]) }),
  getBreedStats: Object.assign(jest.fn(), { orFallback: jest.fn().mockResolvedValue({ qualifying_breeds: [] }) }),
}));

const dog = {
  id: 12114,
  slug: "robby-12114",
  name: "Robby",
  standardized_breed: "Greyhound",
  standardized_size: "Large",
  breed_slug: "greyhound",
  organization: { name: "Many Tears", slug: "many-tears" },
};

async function renderDog(overrides) {
  getAnimalBySlug.mockResolvedValue({ ...dog, ...overrides });
  render(await DogDetailPageAsync({ params: Promise.resolve({ slug: dog.slug }) }));
}

describe("dog detail page: retired dogs", () => {
  beforeEach(() => jest.clearAllMocks());

  it("shows a small page that says the dog is no longer listed", async () => {
    await renderDog({ active: false });

    expect(screen.getByRole("heading", { level: 1, name: "Robby" })).toBeInTheDocument();
    expect(screen.getByTestId("retired-listing-notice")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "More dogs from Many Tears" })).toHaveAttribute("href", "/organizations/many-tears");
    expect(screen.queryByTestId("full-dog-page")).not.toBeInTheDocument();
  });

  it("fetches no similar dogs or breed stats for it", async () => {
    await renderDog({ active: false });

    expect(getAnimals.orFallback).not.toHaveBeenCalled();
    expect(getBreedStats.orFallback).not.toHaveBeenCalled();
  });

  it.each([[true], [undefined]])("keeps the full page when active is %s", async (active) => {
    await renderDog({ active });

    expect(screen.getByTestId("full-dog-page")).toBeInTheDocument();
  });
});
