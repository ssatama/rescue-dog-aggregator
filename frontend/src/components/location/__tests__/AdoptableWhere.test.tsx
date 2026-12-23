import React from "react";
import { renderToString } from "react-dom/server";
import { render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom";
import AdoptableWhere from "../AdoptableWhere";
import { ANYWHERE, resetVisitorLocationForTests, setVisitorCountry } from "@/lib/visitorLocation";
import { getAnimals } from "@/services/animalsService";
import type { Dog } from "@/types/dog";

jest.mock("@/services/animalsService", () => ({ getAnimals: jest.fn() }));
jest.mock("@/lib/analytics", () => ({ trackLocationSet: jest.fn() }));

const THIRTY = "UK CH NO AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split(" ");
const from = (ships_to: string[]) => ({ organization: { name: "Rescue", ships_to } }) as Dog;
const line = () => screen.getByTestId("adoptable-where");

describe("AdoptableWhere", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    resetVisitorLocationForTests();
    (getAnimals as jest.Mock).mockResolvedValue([{ id: 1 }]);
  });

  it("names the visitor's country when the dog is adoptable there", () => {
    setVisitorCountry("GB");
    render(<AdoptableWhere dog={from(["UK"])} />);

    expect(line()).toHaveTextContent("✓ Adoptable to you in the UK");
    expect(getAnimals).not.toHaveBeenCalled();
  });

  it("says where else it is, and links to dogs the visitor can adopt", async () => {
    setVisitorCountry("FI");
    render(<AdoptableWhere dog={from(["UK"])} />);

    expect(line()).toHaveTextContent("Adoptable in the UK only");
    expect(await screen.findByRole("link", { name: "Dogs adoptable to you" })).toHaveAttribute(
      "href",
      "/dogs?available_country=FI",
    );
  });

  it("asks once for the two copies on a dog page (panel and phone)", async () => {
    setVisitorCountry("SE");
    render(
      <>
        <AdoptableWhere dog={from(["UK"])} />
        <AdoptableWhere dog={from(["UK"])} />
      </>,
    );

    expect(await screen.findAllByRole("link")).toHaveLength(2);
    expect(getAnimals).toHaveBeenCalledTimes(1);
  });

  it("spells the UK in the link as the API does", async () => {
    setVisitorCountry("GB");
    render(<AdoptableWhere dog={from(["DE", "NL", "BE"])} />);

    expect(line()).toHaveTextContent("Adoptable only in Belgium, Germany and the Netherlands");
    expect(await screen.findByRole("link")).toHaveAttribute("href", "/dogs?available_country=UK");
  });

  it("has no link where no rescue adopts out to, rather than one to an empty list", async () => {
    (getAnimals as jest.Mock).mockResolvedValue([]);
    setVisitorCountry("US");
    render(<AdoptableWhere dog={from(THIRTY)} />);

    await waitFor(() => expect(getAnimals).toHaveBeenCalled());
    expect(line()).toHaveTextContent("Adoptable in 30 countries, but not in the US");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("just says where the rescue rehomes when the country isn't known", () => {
    setVisitorCountry(ANYWHERE);
    const { rerender } = render(<AdoptableWhere dog={from(["DE", "UK"])} />);
    expect(line()).toHaveTextContent(/^Adoptable in Germany and the UK$/);

    rerender(<AdoptableWhere dog={from(THIRTY)} />);
    expect(line()).toHaveTextContent(/^Adoptable in 30 countries$/);
  });

  it("is the same for everyone in the cached page, wherever the visitor lives", () => {
    setVisitorCountry("GB");
    expect(renderToString(<AdoptableWhere dog={from(["UK"])} />)).toContain("Adoptable in the UK<");
  });

  it("asks again on the next page after a failed request", async () => {
    (getAnimals as jest.Mock).mockRejectedValueOnce(new Error("down"));
    setVisitorCountry("NO");
    const { unmount } = render(<AdoptableWhere dog={from(["UK"])} />);
    await waitFor(() => expect(getAnimals).toHaveBeenCalledTimes(1));
    expect(line()).toHaveTextContent("Adoptable in the UK only");
    unmount();

    render(<AdoptableWhere dog={from(["UK"])} />);
    expect(await screen.findByRole("link")).toHaveAttribute("href", "/dogs?available_country=NO");
  });

  it("holds room for its longest wording from the start, so nothing moves", () => {
    setVisitorCountry(ANYWHERE);
    render(<AdoptableWhere dog={from(["UK"])} />);
    expect(line()).toHaveAttribute("data-longest", "Adoptable in the UK only · Dogs adoptable to you");
  });

  it("says nothing without the rescue's countries", () => {
    const { container } = render(<AdoptableWhere dog={from([])} />);
    expect(container).toBeEmptyDOMElement();
  });
});
