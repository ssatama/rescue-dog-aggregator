import React from "react";
import { act, render, screen, waitFor } from "../../../test-utils";
import AdoptableNowRow, { resetAdoptableRowForTests } from "../AdoptableNowRow";
import { reportError } from "@/utils/logger";
import HomeDogRow from "../HomeDogRow";
import { getAnimals } from "@/services/animalsService";
import { resetVisitorLocationForTests, setVisitorCountry, ANYWHERE } from "@/lib/visitorLocation";
import type { Dog } from "@/types/dog";

jest.mock("@/lib/analytics", () => ({ trackLocationSet: jest.fn(), trackDogCardClicked: jest.fn(), trackFavoriteToggled: jest.fn() }));
jest.mock("@/services/animalsService", () => ({ getAnimals: jest.fn() }));
jest.mock("@/utils/logger", () => ({ reportError: jest.fn(), logger: { log: jest.fn(), error: jest.fn(), warn: jest.fn() } }));

const dog = (id: number): Dog =>
  ({ id, name: `Dog ${id}`, slug: `dog-${id}`, status: "available", organization: { name: "Rescue" } }) as unknown as Dog;

const SHOWN = [1, 2];
const RESCUES = [
  { ships_to: ["UK"], dog_count: 600 },
  { ships_to: ["UK", "DE"], dog_count: 40 },
  { ships_to: ["DE"], dog_count: 300 },
];

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  sessionStorage.setItem("visitorCountryGeo", "");
  resetVisitorLocationForTests();
  resetAdoptableRowForTests();
  (getAnimals as jest.Mock).mockReset();
});

function renderRow() {
  return render(<AdoptableNowRow rescues={RESCUES} shown={SHOWN} />);
}

describe("AdoptableNowRow", () => {
  it("is not there while no country is known", () => {
    renderRow();
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(getAnimals).not.toHaveBeenCalled();
  });

  it("shows dogs adoptable where the visitor lives, in the catalog's spelling", async () => {
    (getAnimals as jest.Mock).mockResolvedValue([dog(7)]);
    act(() => setVisitorCountry("GB"));
    renderRow();

    expect(await screen.findByRole("heading", { name: "Adoptable to you now" })).toBeInTheDocument();
    expect(getAnimals).toHaveBeenCalledWith(
      { sort: "recommended", available_to_country: "UK", limit: 10 },
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(screen.getByText("640 in United Kingdom")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /See all/ })).toHaveAttribute("href", "/dogs?available_country=UK");
    expect(screen.getByRole("link", { name: /Dog 7/ })).toBeInTheDocument();
  });

  it("doesn't repeat dogs the page already shows (#835)", async () => {
    (getAnimals as jest.Mock).mockResolvedValue([dog(1), dog(7), dog(2)]);
    act(() => setVisitorCountry("GB"));
    renderRow();
    expect(await screen.findByRole("link", { name: /Dog 7/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Dog [12]$/ })).not.toBeInTheDocument();
  });

  it("is there at once on the way back from a dog, so the scroll position still fits (#835)", async () => {
    (getAnimals as jest.Mock).mockResolvedValue([dog(7)]);
    act(() => setVisitorCountry("GB"));
    const { unmount } = renderRow();
    await screen.findByRole("link", { name: /Dog 7/ });
    unmount();

    renderRow();
    expect(screen.getByRole("link", { name: /Dog 7/ })).toBeInTheDocument();
    expect(getAnimals).toHaveBeenCalledTimes(1);
  });

  it("leaves the adoptable badge off the cards, since the title says it", async () => {
    const adoptable = { ...dog(7), organization: { name: "Rescue", ships_to: ["UK"] } } as unknown as Dog;
    (getAnimals as jest.Mock).mockResolvedValue([adoptable]);
    act(() => setVisitorCountry("GB"));
    const { unmount } = renderRow();
    await screen.findByRole("heading", { name: "Adoptable to you now" });
    expect(screen.queryByText(/Adoptable to you$/)).not.toBeInTheDocument();
    unmount();

    // The same dog in a row that isn't about location keeps it
    render(<HomeDogRow id="x" title="Waiting longest" href="/dogs" linkLabel="See all" dogs={[adoptable]} />);
    expect(screen.getByText(/Adoptable to you$/)).toBeInTheDocument();
  });

  it("stays away when no listed rescue adopts out to the country, or for Anywhere", () => {
    for (const choice of ["FR", ANYWHERE]) {
      act(() => setVisitorCountry(choice));
      const { unmount } = renderRow();
      expect(screen.queryByRole("region")).not.toBeInTheDocument();
      unmount();
    }
    expect(getAnimals).not.toHaveBeenCalled();
  });

  it("stays away when the fetch fails", async () => {
    (getAnimals as jest.Mock).mockRejectedValue(new Error("offline"));
    act(() => setVisitorCountry("DE"));
    renderRow();
    await waitFor(() => expect(reportError).toHaveBeenCalled());
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
  });
});
