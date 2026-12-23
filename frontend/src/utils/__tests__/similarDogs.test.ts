import { pickSimilarDogs, similarDogsQueries } from "../similarDogs";
import type { Dog } from "../../types/dog";

const make = (id: number, over: Partial<Dog> = {}) =>
  ({ id, name: `Dog ${id}`, organization_id: id, standardized_size: "Medium", age_min_months: 40, ...over }) as Dog;
const ids = (dogs: Dog[]) => dogs.map((d) => d.id);

describe("similarDogsQueries", () => {
  it("asks for the same size and age, and the same breed", () => {
    expect(similarDogsQueries({ standardized_size: "Large", age_min_months: 40, primary_breed: "Lurcher" } as Dog)).toEqual([
      { standardized_size: "Large", age_category: "Adult", age_known: true, sort: "recommended", limit: 30 },
      { primary_breed: "Lurcher", sort: "recommended", limit: 12 },
    ]);
  });

  it("uses whatever is known, on the catalog's size scale (#550)", () => {
    expect(similarDogsQueries({ age_min_months: 6, primary_breed: "Mixed Breed" } as Dog)).toEqual([
      { age_category: "Puppy", age_known: true, sort: "recommended", limit: 30 },
    ]);
    expect(similarDogsQueries({ standardized_size: "Tiny" } as Dog)).toEqual([
      { standardized_size: "Small", sort: "recommended", limit: 30 },
    ]);
  });

  it("looks among large dogs for a giant one, as few giants are listed", () => {
    expect(similarDogsQueries({ standardized_size: "XLarge", age_min_months: 40 } as Dog).map((q) => q.standardized_size)).toEqual([
      "XLarge",
      "Large",
    ]);
  });

  it("asks nothing when nothing is known, rather than matching every dog", () => {
    expect(similarDogsQueries({ standardized_size: "Unknown" } as Dog)).toEqual([]);
  });
});

describe("pickSimilarDogs", () => {
  it("puts the same breed, age, size and energy first", () => {
    const me = make(1, { primary_breed: "Lurcher", dog_profiler_data: { energy_level: "low" } });
    const twin = make(2, { primary_breed: "Lurcher", dog_profiler_data: { energy_level: "low" } });
    const sameBreed = make(3, { primary_breed: "Lurcher", standardized_size: "Large", age_min_months: 30 });
    const puppy = make(4, { age_min_months: 3 });
    expect(ids(pickSimilarDogs(me, [puppy, sameBreed, twin]))).toEqual([2, 3, 4]);
  });

  it("doesn't fill the row with puppies when the dog's age is unknown", () => {
    const me = make(1, { age_min_months: undefined });
    const puppies = [2, 3, 4, 5].map((id) => make(id, { age_min_months: 4 }));
    const grown = [12, 13, 14, 15, 16, 17, 18, 19].map((id) => make(id));
    expect(ids(pickSimilarDogs(me, [...puppies, ...grown])).every((id) => Number(id) > 10)).toBe(true);
  });

  it("spreads equal dogs over the rescues, this dog's own last", () => {
    const me = make(1, { organization_id: 1 });
    const pool = [10, 11, 12].flatMap((n) => [1, 2, 3].map((org) => make(n * 10 + org, { organization_id: org })));
    const orgs = pickSimilarDogs(me, pool).map((d) => d.organization_id);
    expect(orgs).toHaveLength(8);
    expect(orgs.slice(0, 2).sort()).toEqual([2, 3]);
    expect(orgs.filter((org) => org === 1)).toHaveLength(2);
  });

  it("shows different dogs on different pages, and the same ones on each visit (#520)", () => {
    const pool = Array.from({ length: 30 }, (_, i) => make(i + 100));
    const rows = [1, 2, 3].map((id) => ids(pickSimilarDogs(make(id), pool)).join());
    expect(new Set(rows).size).toBe(3);
    expect(ids(pickSimilarDogs(make(1), pool)).join()).toBe(rows[0]);
  });

  it("never shows the dog itself, or a dog found by both questions twice", () => {
    const me = make(1);
    expect(ids(pickSimilarDogs(me, [me, make(2), make(2)]))).toEqual([2]);
    expect(pickSimilarDogs(me, [])).toEqual([]);
  });
});
