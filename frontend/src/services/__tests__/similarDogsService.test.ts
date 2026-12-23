import { getSimilarDogs } from "../similarDogsService";
import { getAnimals } from "../animalsService";
import type { Dog } from "../../types/dog";

jest.mock("../animalsService", () => ({ getAnimals: jest.fn() }));

const dog = { id: 8, name: "Dolly", standardized_size: "Large", age_min_months: 40, primary_breed: "Lurcher" } as Dog;
const found = (ids: number[]) => ids.map((id) => ({ id, name: `Dog ${id}` })) as Dog[];

describe("getSimilarDogs", () => {
  beforeEach(() => jest.clearAllMocks());

  it("asks for the same size and age group, and the same breed, from any rescue", async () => {
    (getAnimals as jest.Mock).mockResolvedValue([]);
    await getSimilarDogs(dog);

    expect(getAnimals).toHaveBeenCalledWith(expect.objectContaining({ standardized_size: "Large", age_category: "Adult", age_known: true }));
    expect(getAnimals).toHaveBeenCalledWith(expect.objectContaining({ primary_breed: "Lurcher" }));
    expect(getAnimals).not.toHaveBeenCalledWith(expect.objectContaining({ organization_id: expect.anything() }));
  });

  it("puts both answers together, without the dog itself or repeats", async () => {
    (getAnimals as jest.Mock).mockImplementation(async (query) => found(query.primary_breed ? [8, 3, 4] : [1, 8, 2, 3]));

    expect((await getSimilarDogs(dog)).map((d) => Number(d.id)).sort()).toEqual([1, 2, 3, 4]);
  });

  it("doesn't query when neither size nor age is known", async () => {
    expect(await getSimilarDogs({ id: 9, name: "Mystery" } as Dog)).toEqual([]);
    expect(getAnimals).not.toHaveBeenCalled();
  });

  it("lets a failed request reach the caller", async () => {
    (getAnimals as jest.Mock).mockRejectedValue(new Error("down"));

    await expect(getSimilarDogs(dog)).rejects.toThrow("down");
  });
});
