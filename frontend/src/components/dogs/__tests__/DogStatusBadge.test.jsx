import React from "react";
import { render, screen } from "@testing-library/react";
import "@testing-library/jest-dom";
import DogStatusBadge from "../DogStatusBadge";

describe("DogStatusBadge", () => {
  it.each([
    ["unknown", "Checking availability"],
    ["reserved", "Reserved"],
    ["adopted", "No longer listed"],
  ])("labels %s as %s", (status, label) => {
    render(<DogStatusBadge status={status} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("uses the theme tokens, so it reads in dark mode too", () => {
    render(<DogStatusBadge status="reserved" />);
    expect(screen.getByText("Reserved")).toHaveClass("bg-soft", "text-ink");
  });

  it("never claims a dog was adopted", () => {
    const { container } = render(<DogStatusBadge status="adopted" />);
    expect(container.textContent).not.toMatch(/adopt|forever home/i);
  });

  it.each(["available", undefined, "invalid"])("says nothing for %s: every listed dog is available", (status) => {
    const { container } = render(<DogStatusBadge status={status} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("merges a custom className", () => {
    render(<DogStatusBadge status="reserved" className="ml-2" />);
    expect(screen.getByText("Reserved")).toHaveClass("ml-2");
  });
});
