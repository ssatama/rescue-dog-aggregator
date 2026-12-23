import { render, screen } from "@testing-library/react";
import DogStory from "../DogStory";
import { GoodToKnow } from "../DogFactsPanel";
import type { Dog } from "@/types/dog";

const dog = (profile?: Dog["dog_profiler_data"]) => ({ id: 1, name: "Pip", dog_profiler_data: profile }) as Dog;

describe("DogStory (#831)", () => {
  it("tells the dog in plain text under one heading", () => {
    render(
      <DogStory
        dog={dog({
          description: "Pip came from a farm.",
          unique_quirk: "Sleeps upside down",
          personality_traits: ["gentle", "curious"],
          favorite_activities: ["Going for walks, mostly at dawn", "Swimming"],
        })}
      />,
    );
    expect(screen.getAllByRole("heading")).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "About Pip" })).toBeInTheDocument();
    expect(screen.getByText("Sleeps upside down.")).toBeInTheDocument();
    expect(screen.getByText("Gentle, curious")).toBeInTheDocument();
    expect(screen.getByText("Going for walks, mostly at dawn; swimming")).toBeInTheDocument();
  });

  it("shows nothing for a dog nothing is known about", () => {
    const { container } = render(<DogStory dog={dog()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("training under Good to know", () => {
  it.each([
    ["easy", "Easy to train"],
    ["challenging", "Training takes patience"],
    ["very_challenging", "Training takes patience"],
  ] as const)("puts %s in words", (trainability, words) => {
    render(<GoodToKnow dog={dog({ trainability })} />);
    expect(screen.getByText(words)).toBeInTheDocument();
  });

  it("leaves out the middle answer and a guess", () => {
    const { container, rerender } = render(<GoodToKnow dog={dog({ trainability: "moderate" })} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GoodToKnow dog={dog({ trainability: "easy", confidence_scores: { trainability: 0.4 } })} />);
    expect(container).toBeEmptyDOMElement();
  });
});
