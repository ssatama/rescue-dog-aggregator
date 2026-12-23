import React from "react";
import { render, screen } from "@testing-library/react";
import "@testing-library/jest-dom";
import BreedPracticalStats from "../BreedPracticalStats";

describe("BreedPracticalStats", () => {
  it("puts the facts under one heading, with no percentages (#839)", () => {
    const { container } = render(
      <BreedPracticalStats counts={{ size_options: [{ value: "Large", label: "Large", count: 6 }], age_options: [], lifestyle: null } as never} />,
    );

    expect(screen.getByRole("heading", { name: "What the rescues say about these dogs" })).toBeInTheDocument();
    expect(screen.getByText("All 6 are large.")).toBeInTheDocument();
    expect(container).not.toHaveTextContent("%");
  });

  it("renders nothing for a breed without enough profiled dogs", () => {
    const { container } = render(<BreedPracticalStats counts={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});
