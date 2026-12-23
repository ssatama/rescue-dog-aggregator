import { getAnimalBySlug } from "../serverAnimalsService";

jest.mock("../../utils/logger", () => ({
  logger: { log: jest.fn(), error: jest.fn(), warn: jest.fn() },
  reportError: jest.fn(),
}));

global.fetch = jest.fn();

describe("getAnimalBySlug with LLM enhancement", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (global.fetch as jest.Mock).mockReset();
  });

  const respondWith = (animal: Record<string, unknown>) =>
    (global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => animal });

  const bella = { id: 123, name: "Bella", breed: "Labrador", slug: "bella-123" };

  it("reads the profile text from the dog's own response, in one request", async () => {
    respondWith({
      ...bella,
      dog_profiler_data: {
        description: "Bella is a gentle soul who loves cuddles.",
        tagline: "Your new best friend awaits!",
      },
    });

    const result = await getAnimalBySlug("bella-123");

    expect(result).toMatchObject({
      ...bella,
      llm_description: "Bella is a gentle soul who loves cuddles.",
      llm_tagline: "Your new best friend awaits!",
    });
    expect(global.fetch).toHaveBeenCalledTimes(1);
  });

  it.each([undefined, null])("keeps the description of a dog without a tagline (%s)", async (tagline) => {
    respondWith({ ...bella, dog_profiler_data: { description: "Bella is gentle.", tagline } });

    const result = await getAnimalBySlug("bella-123");

    expect(result!.llm_description).toBe("Bella is gentle.");
    expect(result).not.toHaveProperty("llm_tagline");
  });

  it.each([
    ["no profile", {}],
    ["an empty profile", { dog_profiler_data: {} }],
    [
      "a retired dog",
      { active: false, dog_profiler_data: { description: "Bella is gentle.", tagline: "Hello!" } },
    ],
  ])("adds no profile text for %s", async (_, extra) => {
    respondWith({ ...bella, ...extra });

    const result = await getAnimalBySlug("bella-123");

    expect(result).toMatchObject(bella);
    expect(result!.llm_description).toBeUndefined();
    expect(result!.llm_tagline).toBeUndefined();
  });

  it("should return null for animal not found", async () => {
    (global.fetch as jest.Mock).mockResolvedValueOnce({
      ok: false,
      status: 404,
      headers: new Headers(),
    });

    const result = await getAnimalBySlug("non-existent");
    expect(result).toBeNull();
  });

  it("should throw for non-404 HTTP errors once retries are exhausted", async () => {
    (global.fetch as jest.Mock).mockResolvedValue({
      ok: false,
      status: 500,
    });

    await expect(getAnimalBySlug("some-slug")).rejects.toThrow(
      "Failed to fetch animal: HTTP 500",
    );
  });
});
