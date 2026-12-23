import React from "react";
import { renderToString } from "react-dom/server";
import { render, screen } from "@testing-library/react";
import NotFound, { metadata } from "../not-found";
import { getAnimals } from "@/services/animalsService";

jest.mock("@/components/layout/Layout", () => ({
  __esModule: true,
  default: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="site-layout">{children}</div>
  ),
}));

jest.mock("@/services/animalsService", () => ({ getAnimals: jest.fn(() => new Promise(() => {})) }));

describe("branded 404 (#456)", () => {
  beforeEach(() => jest.clearAllMocks());

  it("renders inside the site layout with paths back into the catalogue", () => {
    render(<NotFound />);

    expect(screen.getByTestId("site-layout")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("We couldn't find that page");
    // Dogs vanish from rescue sites for many reasons: never "found a home" (#484)
    expect(document.body).toHaveTextContent("may no longer be listed");
    expect(document.body).not.toHaveTextContent(/found a home|adopted/i);
    for (const href of ["/dogs", "/breeds", "/guides"]) {
      expect(document.querySelector(`a[href="${href}"]`)).toBeInTheDocument();
    }
  });

  // Next renders this file with every route, so a fetch here sets the cache tags
  // and window of every page on the site (#758)
  it("fetches nothing on the server", () => {
    const fetchSpy = jest.spyOn(global, "fetch");
    const page = NotFound();
    expect(page).not.toBeInstanceOf(Promise);
    renderToString(page);
    expect(getAnimals).not.toHaveBeenCalled();
    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });

  it("is noindex so it never contradicts the injected 404 robots tag (#441)", () => {
    expect(metadata.robots).toEqual({ index: false, follow: true });
  });
});
