import { breedFacts, MIN_SAMPLE } from "../breedPracticalStats";
import type { FilterCountsResponse } from "@/schemas/common";

const none = { count: 0, known: 0 };
const noLifestyle = {
  good_with_kids: none,
  good_with_dogs: none,
  good_with_cats: none,
  first_time_friendly: none,
  energy_low: none,
  energy_medium: none,
  energy_high: none,
};

function counts(overrides: Partial<FilterCountsResponse> = {}, lifestyle: Partial<typeof noLifestyle> = {}): FilterCountsResponse {
  return { total: 40, size_options: [], age_options: [], lifestyle: { ...noLifestyle, ...lifestyle }, ...overrides };
}

const options = (values: Record<string, number>) => Object.entries(values).map(([label, count]) => ({ value: label, label, count }));
const energy = (low: number, medium: number, high: number, known: number) => ({
  energy_low: { count: low, known },
  energy_medium: { count: medium, known },
  energy_high: { count: high, known },
});

describe("breedFacts (#839)", () => {
  it("says who the dogs can live with, in counts, and nothing on first-time owners", () => {
    const facts = breedFacts(
      counts(
        {},
        {
          good_with_dogs: { count: 28, known: 29 },
          good_with_kids: { count: 6, known: 7 },
          good_with_cats: { count: 5, known: 10 },
          first_time_friendly: { count: 2, known: 41 },
        },
      ),
    );
    expect(facts).toEqual([
      "28 of 29 dogs assessed can live with other dogs, 6 of 7 with older children and 5 of 10 with cats.",
    ]);
  });

  it("words all and none, whichever fact comes first", () => {
    expect(breedFacts(counts({}, { good_with_kids: { count: 7, known: 7 }, good_with_cats: { count: 0, known: 12 } }))).toEqual([
      "All 7 dogs assessed can live with older children and none of 12 with cats.",
    ]);
    expect(breedFacts(counts({}, { good_with_cats: { count: 0, known: 6 } }))).toEqual(["None of 6 dogs assessed can live with cats."]);
  });

  it("leaves out a fact fewer than five dogs have, even when all of them are a yes", () => {
    expect(
      breedFacts(
        counts(
          { size_options: options({ Large: 4 }), age_options: options({ Puppy: 4 }) },
          {
            good_with_kids: { count: 4, known: MIN_SAMPLE - 1 },
            good_with_cats: { count: 2, known: MIN_SAMPLE },
            ...energy(1, 2, 0, 3),
          },
        ),
      ),
    ).toEqual(["2 of 5 dogs assessed can live with cats."]);
  });

  it("gives sizes from the most common, the main energy level, and puppies and seniors", () => {
    expect(
      breedFacts(
        counts(
          { size_options: options({ Small: 4, Medium: 29, Large: 10 }), age_options: options({ Puppy: 8, Young: 14, Adult: 16, Senior: 1 }) },
          energy(3, 7, 21, 31),
        ),
      ),
    ).toEqual(["29 are medium, 10 large and 4 small. 21 of 31 have high energy. 8 are puppies and 1 is a senior."]);
  });

  it("reads well when every dog is one size, and for a breed that is mostly calm", () => {
    expect(breedFacts(counts({ size_options: options({ Large: 6 }) }, energy(5, 1, 0, 6)))).toEqual(["All 6 are large. 5 of 6 have low energy."]);
  });

  it("names no energy level when two are level", () => {
    expect(breedFacts(counts({}, energy(7, 7, 7, 21)))).toEqual([]);
  });

  it("says nothing without profiles or counts", () => {
    expect(breedFacts(counts({ lifestyle: null }))).toEqual([]);
    expect(breedFacts(null)).toEqual([]);
  });
});
