import type { Dog } from "../types/dog";
import { getAnimals } from "./animalsService";
import { pickSimilarDogs, similarDogsQueries } from "../utils/similarDogs";

/** Available dogs like this one, from across rescues (#489, #832). */
export async function getSimilarDogs(dog: Dog): Promise<Dog[]> {
  const found = await Promise.all(similarDogsQueries(dog).map((query) => getAnimals(query)));
  return pickSimilarDogs(dog, found.flat());
}
