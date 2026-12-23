import type { Dog } from "../types/dog";
import { SIZE_API_MAPPING } from "../constants/filters";
import { assessedProfileValue } from "./dogFacts";
import { getAgeCategory, sizeCategory } from "./dogHelpers";

/** A full grid at two and four columns; the three-column one shows six */
export const SIMILAR_COUNT = 8;

const AGES = ["Puppy", "Young", "Adult", "Senior"];
const SIZES = ["Small", "Medium", "Large", "Giant"];

type SimilarQuery = {
  standardized_size?: string;
  age_category?: string;
  age_known?: boolean;
  primary_breed?: string;
  sort: "recommended";
  limit: number;
};

/** The breed, when it narrows anything down */
function realBreed(dog: Dog): string | null {
  const breed = dog.primary_breed;
  return breed && !/^(?:mixed breed|unknown)$/i.test(breed) ? breed : null;
}

/**
 * Where to look for "Similar dogs": the same size and age, and the same breed.
 * Every dog of that size and age, or of that breed, asks the same question, so
 * the answers are cached across dog pages. "Recommended" takes turns between
 * rescues. Empty when nothing is known, since that would match every dog.
 */
export function similarDogsQueries(dog: Dog): SimilarQuery[] {
  // On the catalog's scale: the API's Small includes Tiny, and Giant is XLarge
  const scale = sizeCategory(dog);
  const size = scale ? SIZE_API_MAPPING[scale] : null;
  const age = getAgeCategory(dog);
  const breed = realBreed(dog);
  const ask = (query: Omit<SimilarQuery, "sort">): SimilarQuery => ({ ...query, sort: "recommended" });
  // Same age group means a known age: dogs without one match every group
  const sameAge = age !== "Unknown" && { age_category: age, age_known: true };

  const queries: SimilarQuery[] = [];
  if (scale === "Giant") {
    // Only a handful are listed: every giant, and large dogs to fill the row
    queries.push(ask({ standardized_size: "XLarge", limit: 12 }), ask({ standardized_size: "Large", ...sameAge, limit: 30 }));
  } else if (size || sameAge) {
    queries.push(ask({ ...(size && { standardized_size: size }), ...sameAge, limit: 30 }));
  }
  if (breed) queries.push(ask({ primary_breed: breed, limit: 12 }));
  return queries;
}

/** Steps apart on a scale, or null when either is unknown */
function steps(scale: string[], a: string | null, b: string | null): number | null {
  const [i, j] = [scale.indexOf(a ?? ""), scale.indexOf(b ?? "")];
  return i < 0 || j < 0 ? null : Math.abs(i - j);
}

function likeness(dog: Dog, other: Dog): number {
  let score = 0;

  const breed = realBreed(dog);
  if (breed && breed === realBreed(other)) score += 4;
  else if (breed && dog.breed_group && dog.breed_group === other.breed_group && !/^(?:mixed|unknown)$/i.test(dog.breed_group)) score += 1.5;

  const age = steps(AGES, getAgeCategory(dog), getAgeCategory(other));
  if (age === 0) score += 3;
  else if (age === 1) score += 1;
  else if (age !== null) score -= 2;
  // A dog of unknown age is hardly ever a puppy: rescues say so
  else if (getAgeCategory(other) === "Puppy") score -= 3;

  const size = steps(SIZES, sizeCategory(dog), sizeCategory(other));
  if (size === 0) score += 2;
  else if (size === 1) score += 1;

  const energy = assessedProfileValue(dog, "energy_level");
  if (energy && energy === assessedProfileValue(other, "energy_level")) score += 1;

  return score;
}

/** 0 to 1, always the same for these two dogs */
function shuffle(dog: Dog, other: Dog): number {
  const x = Math.sin((Number(dog.id) || 0) * 12.9898 + (Number(other.id) || 0) * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

/**
 * The candidates most like this dog. Each dog already picked from a rescue
 * makes the next one from it less likely, and this dog's own rescue starts one
 * behind, so the row is not "More from {rescue}". Near-equals are shuffled by
 * the two dogs' ids: pages differ, but one page always shows the same (#520).
 */
export function pickSimilarDogs(dog: Dog, candidates: Dog[]): Dog[] {
  const pool = [...new Map(candidates.filter((other) => other.id !== dog.id).map((other) => [other.id, other])).values()].map(
    (other) => ({ other, score: likeness(dog, other) + shuffle(dog, other) }),
  );
  const picked: Dog[] = [];
  const perRescue = new Map([[dog.organization_id, 1]]);
  const value = ({ other, score }: (typeof pool)[number]): number => score - 1.5 * (perRescue.get(other.organization_id) ?? 0);
  while (picked.length < SIMILAR_COUNT && pool.length > 0) {
    const best = pool.reduce((a, b) => (value(b) > value(a) ? b : a));
    pool.splice(pool.indexOf(best), 1);
    picked.push(best.other);
    perRescue.set(best.other.organization_id, (perRescue.get(best.other.organization_id) ?? 0) + 1);
  }
  return picked;
}
