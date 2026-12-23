import React from "react";
import { fireEvent, render, screen } from "../../../test-utils";
import HomeHero, { QUICK_CHIPS } from "../HomeHero";
import { trackDogCardClicked } from "@/lib/analytics";

jest.mock("@/lib/analytics", () => ({ trackDogCardClicked: jest.fn(), trackFavoriteToggled: jest.fn() }));

jest.mock("../../search/GlobalSearch", () => ({
  __esModule: true,
  default: ({ surface }: { surface: string }) => <div data-testid={`search-${surface}`} />,
}));

describe("HomeHero", () => {
  it("leads with the one H1, the live numbers, the big search and the quick chips", () => {
    render(<HomeHero totalDogs={1722} totalRescues={11} />);

    expect(screen.getByRole("heading", { level: 1, name: "Find a rescue dog you can adopt" })).toBeInTheDocument();
    expect(screen.getByText(/1,722 dogs from 11 rescues/)).toBeInTheDocument();
    expect(screen.getByTestId("search-home")).toBeInTheDocument();
    const chips = screen.getAllByRole("link");
    expect(chips.map((chip) => chip.getAttribute("href"))).toEqual(QUICK_CHIPS.map((chip) => chip.href));
    expect(screen.getByRole("link", { name: "Good with children" })).toHaveAttribute("href", "/dogs?good_with_kids=true");
  });

  it("says the update frequency the scrapers keep and no jargon", () => {
    const { container } = render(<HomeHero totalDogs={1722} totalRescues={11} />);
    expect(container).toHaveTextContent("updated three times a week");
    expect(container).not.toHaveTextContent(/aggregat|twice weekly/i);
  });

  it("invents no numbers when the statistics are missing", () => {
    const { container } = render(<HomeHero totalDogs={0} totalRescues={0} />);
    expect(container).not.toHaveTextContent(/\d/);
  });

  it("offers swipe as Quick browse, since the desktop header no longer links it (#499)", () => {
    render(<HomeHero totalDogs={1722} totalRescues={11} />);
    expect(screen.getByRole("link", { name: "Quick browse" })).toHaveAttribute("href", "/swipe");
  });

  it("links the dog beside the search to its page (#835)", () => {
    const dog = { id: 9, name: "Baby", slug: "baby-9", llm_tagline: "Happiest curled up", primary_image_url: "https://images.rescuedogs.me/b.jpg" };
    render(<HomeHero totalDogs={1722} totalRescues={11} dog={dog as never} />);
    const link = screen.getByTestId("home-hero-dog");
    expect(link).toHaveAttribute("href", "/dogs/baby-9");
    expect(link).toHaveAccessibleName("Baby Happiest curled up");
    // Phones get the first dogs right under the search instead
    expect(link).toHaveClass("hidden", "lg:flex");

    fireEvent.click(link);
    expect(trackDogCardClicked).toHaveBeenCalledWith("9", 0, "home-hero");
  });
});
