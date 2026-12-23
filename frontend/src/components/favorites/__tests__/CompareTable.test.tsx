import React from "react";
import { render, screen, within, fireEvent } from "@testing-library/react";
import "@testing-library/jest-dom";
import CompareTable from "../CompareTable";
import { trackAdoptionLinkClicked } from "@/lib/analytics";
import type { Dog } from "@/types/dog";

jest.mock("@/lib/analytics", () => ({
  ...jest.requireActual("@/lib/analytics"),
  trackAdoptionLinkClicked: jest.fn(),
}));

const luna = {
  id: 1,
  name: "Luna",
  slug: "luna-1",
  breed: "Golden Retriever",
  age_min_months: 36,
  age_max_months: 36,
  standardized_size: "Large",
  primary_image_url: "https://images.rescuedogs.me/luna.jpg",
  status: "available",
  adoption_url: "https://example.com/adopt/luna",
  dog_profiler_data: { energy_level: "medium", good_with_children: "older_children", good_with_cats: "no" },
  organization: { id: 1, name: "Happy Tails", slug: "happy-tails", country: "DE" },
} as unknown as Dog;
const max = { ...luna, id: 2, name: "Max", slug: "max-2", breed: undefined, dog_profiler_data: { good_with_dogs: "yes" } } as unknown as Dog;
const pip = { ...luna, id: 3, name: "Pip", slug: "pip-3" } as unknown as Dog;

const row = (label: string) =>
  within(screen.getByRole("rowheader", { name: label }).closest("tr")!)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);

describe("CompareTable (#840)", () => {
  beforeEach(() => jest.clearAllMocks());

  it("lines the dogs up, one fact per row", () => {
    render(<CompareTable dogs={[luna, max]} onClose={jest.fn()} />);

    expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Luna", "Max"]);
    expect(screen.getByRole("link", { name: "Luna" })).toHaveAttribute("href", "/dogs/luna-1");
    expect(row("Age")).toEqual(["3 years", "3 years"]);
    expect(row("Lives with")).toEqual(["Children: older children✗ Cats: no", "✓ Dogs: yes"]);
    expect(row("Where")).toEqual(["GermanyHappy Tails", "GermanyHappy Tails"]);
  });

  it("keeps the page behind from scrolling, and names a column by its dog alone", () => {
    render(<CompareTable dogs={[luna, max, pip]} onClose={jest.fn()} />);

    expect(document.body).toHaveAttribute("data-scroll-locked");
    expect(screen.getByRole("columnheader", { name: "Luna" })).toBeInTheDocument();
  });

  it("leaves a cell empty for one dog, and a row out when no dog has the fact", () => {
    render(<CompareTable dogs={[luna, max]} onClose={jest.fn()} />);

    expect(row("Breed")).toEqual(["Golden Retriever", ""]);
    expect(row("Energy")).toEqual(["Medium", ""]);
    expect(screen.queryByRole("rowheader", { name: "Experience" })).not.toBeInTheDocument();
    expect(screen.queryByText(/not assessed|unknown/i)).not.toBeInTheDocument();
  });

  it("leaves out an energy level the profile only guessed (#696)", () => {
    const guessed = { ...luna, dog_profiler_data: { energy_level: "high", confidence_scores: { energy_level: 0.4 } } } as unknown as Dog;
    render(<CompareTable dogs={[guessed, max]} onClose={jest.fn()} />);

    expect(screen.queryByRole("rowheader", { name: "Energy" })).not.toBeInTheDocument();
  });

  it("links to each rescue and counts the click as coming from the comparison", () => {
    render(<CompareTable dogs={[luna, max]} onClose={jest.fn()} />);

    const link = screen.getByRole("link", { name: /^Meet Luna/ });
    expect(link).toHaveAttribute("href", "https://example.com/adopt/luna");
    // The referrer is kept: it is the only proof we send rescues traffic
    expect(link).toHaveAttribute("rel", "noopener");
    fireEvent.click(link);
    expect(trackAdoptionLinkClicked).toHaveBeenCalledWith(luna, "comparison", undefined);
  });

  it("has no adopt link for a dog no longer listed or with an unsafe link", () => {
    render(
      <CompareTable dogs={[{ ...luna, status: "unknown" }, { ...max, adoption_url: "javascript:alert(1)" }]} onClose={jest.fn()} />,
    );
    expect(screen.queryByRole("link", { name: /^Meet / })).not.toBeInTheDocument();
  });

  it("can leave dogs out down to two", () => {
    render(<CompareTable dogs={[luna, max, pip]} onClose={jest.fn()} />);

    fireEvent.click(screen.getByRole("button", { name: "Leave Max out" }));
    expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Luna", "Pip"]);
    expect(screen.queryByRole("button", { name: /^Leave / })).not.toBeInTheDocument();
  });

  it("closes on Escape and gives the focus back to the button that opened it", () => {
    const Page = () => {
      const [open, setOpen] = React.useState(false);
      return (
        <>
          <button onClick={() => setOpen(true)}>Compare</button>
          {open && <CompareTable dogs={[luna, max]} onClose={() => setOpen(false)} />}
        </>
      );
    };
    jest.useFakeTimers();
    render(<Page />);
    const button = screen.getByRole("button", { name: "Compare" });
    button.focus();
    fireEvent.click(button);
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    React.act(() => jest.runAllTimers());
    jest.useRealTimers();

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
  });
});
