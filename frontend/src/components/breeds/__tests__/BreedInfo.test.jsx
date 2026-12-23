import React from "react";
import { render, screen } from "@testing-library/react";
import "@testing-library/jest-dom";
import BreedInfo from "../BreedInfo";

describe("BreedInfo", () => {
  const mockBreedData = {
    primary_breed: "Golden Retriever",
    breed_slug: "golden-retriever",
    count: 42,
    average_age_months: 36,
  };

  it("shows no 'Updated' date, which was only the render time (#665)", () => {
    render(<BreedInfo breedData={mockBreedData} />);

    expect(screen.queryByText(/Updated/)).not.toBeInTheDocument();
  });

  it("should render breed name as h1", () => {
    render(<BreedInfo breedData={mockBreedData} />);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Golden Retriever",
    );
  });

  it("gives the count, average age and group in one line", () => {
    render(<BreedInfo breedData={{ ...mockBreedData, breed_group: "Sporting" }} />);

    expect(screen.getByText("42 dogs · average age 3 yrs · Sporting group")).toBeInTheDocument();
  });

  it("leaves an unknown age out, never N/A, and says '1 dog'", () => {
    render(<BreedInfo breedData={{ ...mockBreedData, count: 1, average_age_months: null, breed_group: "Unknown" }} />);

    expect(screen.getByText("1 dog")).toBeInTheDocument();
  });

  it("gives a type like Hound no group, which would call it a breed (#669)", () => {
    render(<BreedInfo breedData={{ ...mockBreedData, primary_breed: "Hound", breed_slug: "hound", breed_group: "Hound" }} />);

    expect(screen.queryByText(/Hound group/)).not.toBeInTheDocument();
  });

  it("should render description when available", () => {
    const dataWithDesc = {
      ...mockBreedData,
      description: "Golden Retrievers are wonderful dogs.",
    };
    render(<BreedInfo breedData={dataWithDesc} />);

    expect(screen.getByText("Golden Retrievers are wonderful dogs.")).toBeInTheDocument();
  });

  it("needs no button to the dogs, which follow right below (#839)", () => {
    render(<BreedInfo breedData={mockBreedData} />);

    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("has no 'Mixed group' under 'Mixed Breed'", () => {
    render(<BreedInfo breedData={{ ...mockBreedData, primary_breed: "Mixed Breed", breed_slug: "mixed", breed_group: "Mixed" }} />);

    expect(screen.queryByText(/Mixed group/)).not.toBeInTheDocument();
  });
});
