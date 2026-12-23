/**
 * Chip and "Clear all" fixes from the #526 review (#494 part 2).
 */

import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { useRouter, usePathname, useSearchParams } from "next/navigation";
import DogsPageClientSimplified from "../DogsPageClientSimplified";
import * as api from "../../../services/animalsService";

jest.mock("next/navigation", () => ({
  useRouter: jest.fn(),
  usePathname: jest.fn(),
  useSearchParams: jest.fn(),
}));

jest.mock("../../../services/animalsService", () => ({
  getAnimals: jest.fn(),
  getFilterCounts: jest.fn(),
  getAvailableRegions: jest.fn(),
}));

jest.mock("../../../components/dogs/DogCard", () => {
  return function DogCard({ dog, listContext }) {
    return <div data-testid="dog-card" data-list={listContext}>{dog.name}</div>;
  };
});

describe("catalog chips (#494)", () => {
  let router;

  function renderAt(pathname, query, initialParams = {}) {
    usePathname.mockReturnValue(pathname);
    useSearchParams.mockReturnValue(new URLSearchParams(query));
    return render(<DogsPageClientSimplified initialDogs={[]} metadata={{}} initialParams={initialParams} />);
  }

  beforeEach(() => {
    jest.clearAllMocks();
    router = { push: jest.fn(), replace: jest.fn() };
    useRouter.mockReturnValue(router);
    api.getAnimals.mockResolvedValue([{ id: 1, name: "Rex", slug: "rex-1" }]);
    api.getFilterCounts.mockResolvedValue({ total: 1 });
    api.getAvailableRegions.mockResolvedValue(["London"]);
  });

  it("drops the count of all dogs from the heading once a filter is on", () => {
    usePathname.mockReturnValue("/dogs");
    const headingsAt = (query) => {
      useSearchParams.mockReturnValue(new URLSearchParams(query));
      const { unmount } = render(<DogsPageClientSimplified initialDogs={[]} metadata={{}} title="1,474 rescue dogs" />);
      const texts = screen.getAllByRole("heading", { level: 1 }).map((h) => h.textContent);
      unmount();
      return [...new Set(texts)];
    };

    expect(headingsAt("")).toEqual(["1,474 rescue dogs"]);
    expect(headingsAt("breed=Lurcher")).toEqual(["Rescue dogs"]);
  });

  it("finds a breed typed without its capital (#836)", async () => {
    usePathname.mockReturnValue("/dogs");
    useSearchParams.mockReturnValue(new URLSearchParams(""));
    render(<DogsPageClientSimplified initialDogs={[]} metadata={{ standardizedBreeds: ["Any breed", "Podenco"] }} />);

    fireEvent.change(await screen.findByPlaceholderText("Search breeds..."), { target: { value: "podenco " } });

    await waitFor(() =>
      expect(api.getAnimals).toHaveBeenCalledWith(expect.objectContaining({ primary_breed: "Podenco" }), expect.anything()),
    );
  });

  it("shows the start of the list after a new order, only when that start is off screen (#836)", async () => {
    renderAt("/dogs", "");
    const scrollIntoView = jest.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    const top = jest.spyOn(Element.prototype, "getBoundingClientRect");
    const pick = async (label) => {
      fireEvent.keyDown(screen.getByRole("combobox", { name: "Sort dogs" }), { key: "Enter" });
      const option = await screen.findByRole("option", { name: label });
      scrollIntoView.mockClear(); // The menu scrolls its own options
      fireEvent.click(option);
      return scrollIntoView.mock.calls.filter(([options]) => options?.behavior === "instant");
    };

    top.mockReturnValue({ top: 120, bottom: 0, left: 0, right: 0, width: 0, height: 0 });
    expect(await pick("Newest")).toHaveLength(0);
    top.mockReturnValue({ top: -2800, bottom: 0, left: 0, right: 0, width: 0, height: 0 });
    expect(await pick("Youngest")).toHaveLength(1);
    top.mockRestore();
  });

  it("Clear all on a landing page stays there and keeps its fixed filter", async () => {
    renderAt("/dogs/puppies", "breed=Labrador", { age_category: "Puppy" });

    fireEvent.click(await screen.findByRole("button", { name: "Clear all" }));

    expect(router.replace).toHaveBeenCalledWith("/dogs/puppies", { scroll: false });
    await waitFor(() =>
      expect(api.getAnimals).toHaveBeenLastCalledWith(
        expect.not.objectContaining({ primary_breed: expect.anything() }),
        expect.anything(),
      ),
    );
    // The page promises puppies, so dogs without a recorded age stay off it
    expect(api.getAnimals).toHaveBeenLastCalledWith(
      expect.objectContaining({ age_category: "Puppy", age_known: "true" }),
      expect.anything(),
    );
  });

  it("the catalog's own age filter still includes dogs without an age", async () => {
    renderAt("/dogs", "age=Adult");
    await waitFor(() =>
      expect(api.getAnimals).toHaveBeenCalledWith(expect.objectContaining({ age_category: "Adult" }), expect.anything()),
    );
    expect(api.getAnimals).not.toHaveBeenCalledWith(expect.objectContaining({ age_known: expect.anything() }), expect.anything());
  });

  it("removing the country chip drops its region too", async () => {
    renderAt("/dogs", "available_country=UK&available_region=London");

    const countryChip = await screen.findByRole("button", { name: /^Adoptable to/ });
    fireEvent.click(countryChip);

    await waitFor(() => expect(router.push).toHaveBeenCalled(), { timeout: 1500 });
    const url = router.push.mock.calls.at(-1)[0];
    expect(url).not.toContain("available_country");
    expect(url).not.toContain("available_region");
  });
});

describe("the catalog on a breed page (#500)", () => {
  let router;

  beforeEach(() => {
    jest.clearAllMocks();
    router = { push: jest.fn(), replace: jest.fn() };
    useRouter.mockReturnValue(router);
    usePathname.mockReturnValue("/breeds/lurcher");
    useSearchParams.mockReturnValue(new URLSearchParams(""));
    api.getFilterCounts.mockResolvedValue({ total: 0 });
    api.getAvailableRegions.mockResolvedValue([]);
  });

  it("lists the page's breed with no chip for it and no site search that would leave the breed", async () => {
    api.getAnimals.mockResolvedValue([{ id: 1, name: "Rex", slug: "rex-1" }]);
    render(<DogsPageClientSimplified initialDogs={[]} metadata={{}} initialParams={{ primary_breed: "Lurcher" }} hideHero hideBreadcrumbs />);

    await waitFor(() =>
      expect(api.getAnimals).toHaveBeenCalledWith(expect.objectContaining({ primary_breed: "Lurcher" }), expect.anything()),
    );
    expect(screen.queryByRole("button", { name: /Lurcher/ })).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText("Search breeds, rescues or names")).not.toBeInTheDocument();
    // Card clicks are reported as the breed page's, not the catalog's
    expect((await screen.findByTestId("dog-card")).dataset.list).toBe("breed-page");
  });

  it("puts the phone filters button in the toolbar, not alone in a row of its own (#662)", async () => {
    api.getAnimals.mockResolvedValue([{ id: 1, name: "Rex", slug: "rex-1" }]);
    render(<DogsPageClientSimplified initialDogs={[]} metadata={{}} initialParams={{ primary_breed: "Lurcher" }} hideHero hideBreadcrumbs />);

    const buttons = await screen.findAllByRole("button", { name: /Open filters/ });
    expect(buttons).toHaveLength(1);
    expect(screen.getByTestId("catalog-toolbar")).toContainElement(buttons[0]);
  });

  it("says none are listed, not that filters matched nothing, when the breed has no dogs", async () => {
    api.getAnimals.mockResolvedValue([]);
    render(<DogsPageClientSimplified initialDogs={[]} metadata={{}} initialParams={{ primary_breed: "Lurcher" }} hideHero hideBreadcrumbs />);

    expect(await screen.findByText("None listed right now")).toBeInTheDocument();
    expect(screen.queryByText("No dogs match your filters")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Browse all dogs" }));
    expect(router.push).toHaveBeenCalledWith("/dogs");
  });
});

describe("the catalog on a rescue page (#501)", () => {
  let router;

  beforeEach(() => {
    jest.clearAllMocks();
    router = { push: jest.fn(), replace: jest.fn() };
    useRouter.mockReturnValue(router);
    usePathname.mockReturnValue("/organizations/some-rescue");
    useSearchParams.mockReturnValue(new URLSearchParams(""));
    api.getFilterCounts.mockResolvedValue({ total: 0 });
    api.getAvailableRegions.mockResolvedValue([]);
  });

  const metadata = { organizations: [{ id: null, name: "Any organization" }, { id: 7, name: "Some Rescue" }] };

  it("lists the rescue's dogs with no chip or picker for the rescue and no site search", async () => {
    api.getAnimals.mockResolvedValue([{ id: 1, name: "Rex", slug: "rex-1" }]);
    render(<DogsPageClientSimplified initialDogs={[]} metadata={metadata} initialParams={{ organization_id: "7" }} hideHero hideBreadcrumbs />);

    await waitFor(() =>
      expect(api.getAnimals).toHaveBeenCalledWith(expect.objectContaining({ organization_id: "7" }), expect.anything()),
    );
    expect(screen.queryByRole("button", { name: /Some Rescue/ })).not.toBeInTheDocument();
    expect(screen.queryByTestId("organization-filter")).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText("Search breeds, rescues or names")).not.toBeInTheDocument();
    // Card clicks are reported as the rescue page's, not the catalog's
    expect((await screen.findByTestId("dog-card")).dataset.list).toBe("org-page");
  });

  it("says none are listed when the rescue has no dogs", async () => {
    api.getAnimals.mockResolvedValue([]);
    render(<DogsPageClientSimplified initialDogs={[]} metadata={metadata} initialParams={{ organization_id: "7" }} hideHero hideBreadcrumbs />);

    expect(await screen.findByText("None listed right now")).toBeInTheDocument();
    expect(screen.getByText(/This rescue's list is updated three times a week/)).toBeInTheDocument();
  });

  it("Clear all keeps the rescue", async () => {
    useSearchParams.mockReturnValue(new URLSearchParams("age=Puppy"));
    api.getAnimals.mockResolvedValue([{ id: 1, name: "Rex", slug: "rex-1" }]);
    render(<DogsPageClientSimplified initialDogs={[]} metadata={metadata} initialParams={{ organization_id: "7" }} hideHero hideBreadcrumbs />);

    fireEvent.click(await screen.findByRole("button", { name: "Clear all" }));

    expect(router.replace).toHaveBeenCalledWith("/organizations/some-rescue", { scroll: false });
    await waitFor(() =>
      expect(api.getAnimals).toHaveBeenLastCalledWith(
        expect.not.objectContaining({ age_category: expect.anything() }),
        expect.anything(),
      ),
    );
    expect(api.getAnimals).toHaveBeenLastCalledWith(expect.objectContaining({ organization_id: "7" }), expect.anything());
  });
});

describe("the catalog on a landing page (#502)", () => {
  let router;

  function renderLanding(pathname, query, initialParams) {
    usePathname.mockReturnValue(pathname);
    useSearchParams.mockReturnValue(new URLSearchParams(query));
    return render(
      <DogsPageClientSimplified initialDogs={[]} metadata={{}} initialParams={initialParams} hideHero hideBreadcrumbs />,
    );
  }

  beforeEach(() => {
    jest.clearAllMocks();
    router = { push: jest.fn(), replace: jest.fn() };
    useRouter.mockReturnValue(router);
    api.getAnimals.mockResolvedValue([{ id: 1, name: "Rex", slug: "rex-1" }]);
    api.getFilterCounts.mockResolvedValue({ total: 1 });
    api.getAvailableRegions.mockResolvedValue([]);
  });

  it.each([
    ["/dogs/puppies", { age_category: "Puppy" }],
    ["/dogs/country/uk", { location_country: "UK" }],
  ])("%s does not count its own filter as one the visitor set", async (pathname, initialParams) => {
    renderLanding(pathname, "", initialParams);

    await screen.findByTestId("dog-card");
    expect(screen.getByRole("button", { name: "Open filters" })).toHaveTextContent(/^Filters$/);
  });

  it("counts only the visitor's filters and keeps the page's own out of the URL", async () => {
    renderLanding("/dogs/puppies", "sex=Male&size=Small", { age_category: "Puppy" });

    expect(await screen.findByRole("button", { name: "Open filters (2 active)" })).toHaveTextContent("Filters2");
    // No age to pick on a page that is about one age
    expect(screen.queryByTestId("age-button-grid")).not.toBeInTheDocument();
    const maleChip = screen.getAllByRole("button", { name: /Male/ }).find((button) => !button.dataset.testid);
    fireEvent.click(maleChip);

    await waitFor(() => expect(router.push).toHaveBeenCalled(), { timeout: 1500 });
    expect(router.push.mock.calls.at(-1)[0]).toBe("/dogs/puppies?size=Small");
  });
});

describe("an empty landing page (#502 review)", () => {
  it("says none are listed rather than offering filters to clear", async () => {
    jest.clearAllMocks();
    useRouter.mockReturnValue({ push: jest.fn(), replace: jest.fn() });
    usePathname.mockReturnValue("/dogs/puppies");
    useSearchParams.mockReturnValue(new URLSearchParams(""));
    api.getAnimals.mockResolvedValue([]);
    api.getFilterCounts.mockResolvedValue({ total: 0 });
    api.getAvailableRegions.mockResolvedValue([]);
    render(
      <DogsPageClientSimplified initialDogs={[]} metadata={{}} initialParams={{ age_category: "Puppy" }} hideHero hideBreadcrumbs />,
    );

    expect(await screen.findByText("None listed right now")).toBeInTheDocument();
  });
});
