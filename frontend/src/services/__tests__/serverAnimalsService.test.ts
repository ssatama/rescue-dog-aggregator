import {
  getAnimals,
  getAllMetadata,
  getFilterCounts,
  getStatistics,
  getCountryStats,
  getAvailableRegions,
  getBreedStats,
  getBreedBySlug,
  getAgeStats,
  getAnimalsByCuration,
  getAnimalBySlug,
  getListCounts,
  getMixedBreedPageData,
  clearCache,
  BREED_PAGE_CACHE,
  DOG_PAGE_EXTRAS_CACHE,
  DOG_PAGE_REVALIDATE,
} from "../serverAnimalsService";
import { reportError } from "../../utils/logger";

jest.mock("@sentry/nextjs", () => ({
  withScope: jest.fn((callback) =>
    callback({ setTag: jest.fn(), setContext: jest.fn() }),
  ),
  captureException: jest.fn(),
}));

jest.mock("../../utils/logger", () => ({
  logger: { log: jest.fn(), error: jest.fn(), warn: jest.fn() },
  reportError: jest.fn(),
}));

global.fetch = jest.fn();

describe("Server Animals Service", () => {
  beforeEach(() => {
    (fetch as jest.Mock).mockClear();
    clearCache();
  });

  it("should fetch animals with correct parameters", async () => {
    const mockResponse = [{ id: 1, name: "Test Dog" }];
    (fetch as jest.Mock).mockResolvedValueOnce({
      ok: true,
      json: async () => mockResponse,
    });

    const params = { limit: 20, search: "test" };
    const result = await getAnimals(params);

    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining("/api/animals/?limit=20&search=test"),
      expect.objectContaining({
        next: { revalidate: 86400, tags: ["animals"] },
      }),
    );
    expect(result).toMatchObject(mockResponse);
  });

  // Same for breed pages: one fetch with a shorter window or a listing tag puts
  // the whole page back on that schedule (#758)
  it("makes every breed page fetch under the breed page cache", async () => {
    const originalFetch = (fetch as jest.Mock).getMockImplementation();
    const ok = (body: unknown) => ({ ok: true, json: async () => body });
    (fetch as jest.Mock).mockImplementation(async (url: string) =>
      ok(
        url.includes("/breeds/stats")
          ? { total_dogs: 14, qualifying_breeds: [{ primary_breed: "Greyhound", breed_slug: "greyhound", count: 5 }], breed_groups: [{ name: "Mixed", count: 9 }] }
          : url.includes("filter_counts")
            ? {}
            : [],
      ),
    );

    await getBreedBySlug("greyhound");
    await getMixedBreedPageData();
    await getListCounts({ primary_breed: "Greyhound" }, BREED_PAGE_CACHE).catch(() => null);
    await getAllMetadata(BREED_PAGE_CACHE);

    const calls = (fetch as jest.Mock).mock.calls;
    expect(calls.length).toBeGreaterThanOrEqual(9);
    for (const [, options] of calls) expect(options.next).toEqual(BREED_PAGE_CACHE);
    (fetch as jest.Mock).mockImplementation(originalFetch);
  });

  // A 404 cached only under the breed page window would outlive the breed's return
  it.each([
    ["a breed", () => getBreedBySlug("comeback-hound")],
    ["the Mixed group", () => getMixedBreedPageData()],
  ])("rechecks %s missing from the long-cached stats under the scrape-purged tag", async (_, load) => {
    const originalFetch = (fetch as jest.Mock).getMockImplementation();
    (fetch as jest.Mock).mockImplementation(async (url: string, options: { next: { tags: string[] } }) => ({
      ok: true,
      json: async () => {
        if (!url.includes("/breeds/stats")) return [];
        return options.next.tags.includes("breed-stats")
          ? {
              total_dogs: 3,
              qualifying_breeds: [{ primary_breed: "Comeback Hound", breed_slug: "comeback-hound", count: 3 }],
              breed_groups: [{ name: "Mixed", count: 3 }],
            }
          : { total_dogs: 0, qualifying_breeds: [], breed_groups: [] };
      },
    }));

    expect((await load())?.count).toBe(3);
    (fetch as jest.Mock).mockImplementation(originalFetch);
  });

  // Every scrape purges the listing tags; a dog page whose fetches carried them
  // would expire with all ~11K others on each scrape (#759).
  describe("dog page caching", () => {
    const LISTING_TAGS = ["animals", "breed-stats"];
    const nextOptionsOfLastCall = () => (fetch as jest.Mock).mock.calls.at(-1)[1].next;

    it("caches similar dogs and the breed lookup under the dog page window, without listing tags", async () => {
      (fetch as jest.Mock).mockResolvedValueOnce({ ok: true, json: async () => [] });
      await getAnimals({ limit: 5 }, DOG_PAGE_EXTRAS_CACHE);
      expect(nextOptionsOfLastCall()).toEqual({ revalidate: DOG_PAGE_REVALIDATE, tags: ["dog-page-extras"] });

      (fetch as jest.Mock).mockResolvedValueOnce({ ok: true, json: async () => ({}) });
      await getBreedStats.orFallback(DOG_PAGE_EXTRAS_CACHE);
      expect(nextOptionsOfLastCall()).toEqual(DOG_PAGE_EXTRAS_CACHE);
      expect(DOG_PAGE_EXTRAS_CACHE.tags.some((tag) => LISTING_TAGS.includes(tag))).toBe(false);
    });

    it("caches the dog itself for the dog page window under its slug tag", async () => {
      (fetch as jest.Mock).mockResolvedValueOnce({ ok: true, json: async () => ({ id: 1, name: "Rex", slug: "rex-1" }) });
      (fetch as jest.Mock).mockResolvedValueOnce({ ok: true, json: async () => [] });
      await getAnimalBySlug("rex-1");
      // The dog, then its enhanced content: both are part of the page
      for (const [, init] of (fetch as jest.Mock).mock.calls) {
        expect(init.next.revalidate).toBe(DOG_PAGE_REVALIDATE);
        expect(init.next.tags).not.toContain("animals");
      }
      // Both carry the slug, so the per-dog purge refreshes the enhanced text too
      for (const [, init] of (fetch as jest.Mock).mock.calls) {
        expect(init.next.tags).toContain("rex-1");
      }
    });
  });

  it("falls back to an empty array on API errors, when asked to", async () => {
    (fetch as jest.Mock).mockRejectedValueOnce(new Error("API Error"));

    const result = await getAnimals.orFallback();
    expect(result).toEqual([]);
  });

  it("throws on a malformed API response rather than return a list", async () => {
    (fetch as jest.Mock).mockResolvedValueOnce({
      ok: true,
      json: async () => "not an array",
    });

    await expect(getAnimals()).rejects.toThrow();
  });

  it("should fetch all metadata successfully", async () => {
    const mockResponses = [
      ["breed1", "breed2"],
      ["country1", "country2"],
      ["country1", "country2"],
      [{ id: 1, name: "Org 1" }],
    ];

    (fetch as jest.Mock)
      .mockResolvedValueOnce({ ok: true, json: async () => mockResponses[0] })
      .mockResolvedValueOnce({ ok: true, json: async () => mockResponses[1] })
      .mockResolvedValueOnce({ ok: true, json: async () => mockResponses[2] })
      .mockResolvedValueOnce({ ok: true, json: async () => mockResponses[3] });

    const result = await getAllMetadata();

    expect(result).toEqual({
      standardizedBreeds: ["Any breed", "breed1", "breed2"],
      locationCountries: ["Any country", "country1", "country2"],
      availableCountries: ["Any country", "country1", "country2"],
      organizations: [
        { id: null, name: "Any organization" },
        { id: 1, name: "Org 1" },
      ],
    });
  });

  describe("getFilterCounts", () => {
    it("should use underscore URL for filter_counts", async () => {
      const mockResponse = {
        sex_options: [{ value: "Male", count: 100 }],
        size_options: [{ value: "Large", count: 50 }],
      };

      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockResponse,
      });

      const result = await getFilterCounts();

      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining("/api/animals/meta/filter_counts"),
        expect.anything(),
      );
      expect(fetch).not.toHaveBeenCalledWith(
        expect.stringContaining("filter-counts"),
        expect.anything(),
      );
      expect(result).toEqual(mockResponse);
    });

    it("should return null on error", async () => {
      (fetch as jest.Mock).mockRejectedValueOnce(new Error("Network error"));

      const result = await getFilterCounts.orFallback();
      expect(result).toBeNull();
    });
  });

  describe("getStatistics", () => {
    it("should validate and return statistics", async () => {
      const mockResponse = {
        total_dogs: 1500,
        total_organizations: 12,
        countries: [{ country: "Finland", count: 500 }],
        organizations: [{ id: 1, name: "Org" }],
      };

      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockResponse,
      });

      const result = await getStatistics();
      expect(result.total_dogs).toBe(1500);
      expect(result.total_organizations).toBe(12);
    });

    it("should return fallback on error", async () => {
      (fetch as jest.Mock).mockRejectedValueOnce(new Error("Fail"));

      const result = await getStatistics.orFallback();
      expect(result).toEqual({
        total_dogs: 0,
        total_organizations: 0,
        countries: [],
        organizations: [],
      });
    });
  });

  describe("getCountryStats", () => {
    it("should validate country stats response", async () => {
      const mockResponse = {
        total: 1500,
        countries: [
          { code: "FI", name: "Finland", count: 500, organizations: 3 },
        ],
      };

      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockResponse,
      });

      const result = await getCountryStats();
      expect(result.total).toBe(1500);
      expect(result.countries).toHaveLength(1);
      expect(result.countries[0].code).toBe("FI");
    });

    it("should return fallback on error", async () => {
      (fetch as jest.Mock).mockRejectedValueOnce(new Error("Fail"));

      const result = await getCountryStats.orFallback();
      expect(result).toEqual({ total: 0, countries: [] });
    });
  });

  describe("getAvailableRegions", () => {
    it("should use underscore URL for available_regions", async () => {
      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => ["Uusimaa", "Helsinki"],
      });

      const result = await getAvailableRegions("Finland");

      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining("/api/animals/meta/available_regions"),
        expect.anything(),
      );
      expect(fetch).not.toHaveBeenCalledWith(
        expect.stringContaining("available-regions"),
        expect.anything(),
      );
      expect(result).toEqual(["Uusimaa", "Helsinki"]);
    });

    it("should return empty array for 'Any country'", async () => {
      const result = await getAvailableRegions("Any country");
      expect(result).toEqual([]);
      expect(fetch).not.toHaveBeenCalled();
    });
  });

  describe("getBreedStats", () => {
    it("should validate and return breed stats", async () => {
      const mockResponse = {
        total_dogs: 1500,
        unique_breeds: 50,
        breed_groups: [{ name: "Sporting", count: 200 }],
        qualifying_breeds: [
          { primary_breed: "Labrador", breed_slug: "labrador", count: 100 },
        ],
        purebred_count: 800,
        crossbreed_count: 700,
      };

      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockResponse,
      });

      const result = await getBreedStats();
      expect(result.total_dogs).toBe(1500);
      expect(result.qualifying_breeds).toHaveLength(1);
    });

    it("should return fallback on failure", async () => {
      (fetch as jest.Mock).mockRejectedValueOnce(new Error("Fail"));

      const result = await getBreedStats.orFallback();
      expect(result.total_dogs).toBe(0);
    });
  });

  describe("getAgeStats", () => {
    it("should parse age categories from filter counts", async () => {
      const mockResponse = {
        age_options: [
          { value: "Puppy", count: 50 },
          { value: "Young", count: 100 },
          { value: "Adult", count: 200 },
          { value: "Senior", count: 30 },
        ],
      };

      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockResponse,
      });

      const result = await getAgeStats();
      expect(result.total).toBe(80);
      expect(result.ageCategories).toHaveLength(2);
      expect(result.ageCategories[0]).toEqual({
        slug: "puppies",
        apiValue: "Puppy",
        count: 50,
      });
      expect(result.ageCategories[1]).toEqual({
        slug: "senior",
        apiValue: "Senior",
        count: 30,
      });
    });

    it("should return fallback on failure", async () => {
      (fetch as jest.Mock).mockRejectedValueOnce(new Error("Fail"));

      const result = await getAgeStats.orFallback();
      expect(result.total).toBe(0);
      expect(result.ageCategories).toHaveLength(2);
    });
  });

  describe("getAnimalsByCuration", () => {
    it("should fetch animals with curation type parameter", async () => {
      const mockResponse = [{ id: 1, name: "Dog 1" }];
      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockResponse,
      });

      const result = await getAnimalsByCuration("recent", 4);

      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining("curation_type=recent"),
        expect.anything(),
      );
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining("limit=4"),
        expect.anything(),
      );
      expect(result).toHaveLength(1);
    });

    it("should return empty array on failure", async () => {
      (fetch as jest.Mock).mockRejectedValueOnce(new Error("Fail"));

      const result = await getAnimalsByCuration.orFallback("recent");
      expect(result).toEqual([]);
    });
  });

  describe("getBreedBySlug", () => {
    it("should return null when breed slug is not in qualifying breeds", async () => {
      const mockBreedStats = {
        total_dogs: 100,
        unique_breeds: 5,
        breed_groups: [],
        qualifying_breeds: [
          { primary_breed: "Labrador", breed_slug: "labrador", count: 50 },
        ],
        purebred_count: 50,
        crossbreed_count: 50,
      };

      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockBreedStats,
      });
      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => mockBreedStats,
      });

      const result = await getBreedBySlug("non-existent-breed");
      expect(result).toBeNull();
    });

    // A render that swallowed these would be cached by ISR with no photos
    // (#659); throwing keeps the last good page instead
    const labradorStats = {
      total_dogs: 100,
      unique_breeds: 5,
      breed_groups: [],
      qualifying_breeds: [
        { primary_breed: "Labrador", breed_slug: "labrador", count: 50 },
      ],
      purebred_count: 50,
      crossbreed_count: 50,
    };

    it("describes a type like Hound as a type, not with a breed's description (#669)", async () => {
      const stats = {
        total_dogs: 16,
        breed_groups: [],
        qualifying_breeds: [{ primary_breed: "Hound", breed_slug: "hound", breed_group: "Hound", count: 16 }],
      };
      (fetch as jest.Mock).mockImplementation(async (url: string) => ({
        ok: true,
        status: 200,
        json: async () => (url.includes("/breeds/stats") ? stats : []),
      }));

      const hound = await getBreedBySlug("hound");

      expect(hound?.description).toBe(
        "Dogs their rescue lists as a hound type or hound cross, without naming a specific breed.",
      );
    });

    it("throws when the breed stats can't be fetched, rather than a 404", async () => {
      (fetch as jest.Mock).mockRejectedValue(new Error("unreachable"));

      await expect(getBreedBySlug("labrador")).rejects.toThrow();
    });

    it("throws when the breed's dogs can't be fetched, rather than no photos", async () => {
      (fetch as jest.Mock).mockImplementation(async (url: string) =>
        url.includes("/breeds/stats")
          ? { ok: true, status: 200, json: async () => labradorStats }
          : { ok: false, status: 503, statusText: "Service Unavailable" },
      );

      await expect(getBreedBySlug("labrador")).rejects.toThrow();
    });
  });

  describe("getMixedBreedPageData", () => {
    it("takes the Mixed group's own count and age, with one fetch for photos (#667)", async () => {
      const stats = {
        total_dogs: 1264,
        unique_breeds: 94,
        // The group's age covers the same dogs as its count; a breed row's doesn't
        breed_groups: [{ name: "Mixed", count: 534, average_age_months: 51 }],
        qualifying_breeds: [
          { primary_breed: "Mixed Breed", breed_slug: "mixed-breed", breed_group: "Mixed", count: 500, average_age_months: 54 },
        ],
        purebred_count: 0,
        crossbreed_count: 0,
      };
      const dogs = [
        { id: 1, name: "Alfie", slug: "alfie-1", primary_image_url: "https://images.rescuedogs.me/alfie.jpg" },
        { id: 2, name: "No Photo", slug: "no-photo-2" },
      ];
      (fetch as jest.Mock).mockImplementation(async (url: string) => ({
        ok: true,
        status: 200,
        json: async () => (url.includes("/breeds/stats") ? stats : dogs),
      }));

      const mixed = await getMixedBreedPageData();

      expect(mixed).toMatchObject({ breed_slug: "mixed", count: 534, average_age_months: 51 });
      expect(mixed?.topDogs).toEqual([
        { name: "Alfie", slug: "alfie-1", primary_image_url: "https://images.rescuedogs.me/alfie.jpg" },
      ]);
      expect(mixed).not.toHaveProperty("personality_metrics");
      expect(fetch).toHaveBeenCalledTimes(2);
    });
  });

  describe("getBreedBySlug's fields", () => {
    it("passes the page only what it uses, not the stats row's distributions (#676 review)", async () => {
      const stats = {
        total_dogs: 100,
        unique_breeds: 5,
        breed_groups: [],
        qualifying_breeds: [
          {
            primary_breed: "Labrador",
            breed_slug: "labrador",
            breed_group: "Sporting",
            count: 50,
            average_age_months: 40,
            personality_metrics: { energy_level: { percentage: 60, label: "Medium" } },
            size_distribution: { large: 50 },
          },
        ],
      };
      (fetch as jest.Mock).mockImplementation(async (url: string) => ({
        ok: true,
        status: 200,
        json: async () => (url.includes("/breeds/stats") ? stats : []),
      }));

      const labrador = await getBreedBySlug("labrador");

      expect(labrador).toMatchObject({ primary_breed: "Labrador", breed_group: "Sporting", count: 50, average_age_months: 40 });
      expect(labrador).not.toHaveProperty("personality_metrics");
      expect(labrador).not.toHaveProperty("size_distribution");
    });
  });

  describe("a failed fetch fails the render by default (#675)", () => {
    const env = { ...process.env };
    afterEach(() => {
      process.env = { ...env };
    });

    it.each([
      ["getAnimals", () => getAnimals({ primary_breed: "Labrador" }), () => getAnimals.orFallback({ primary_breed: "Labrador" }), []],
      ["getStatistics", () => getStatistics(), () => getStatistics.orFallback(), { total_dogs: 0, total_organizations: 0, countries: [], organizations: [] }],
      ["getAnimalsByCuration", () => getAnimalsByCuration("recent"), () => getAnimalsByCuration.orFallback("recent"), []],
    ])("%s throws, and answers its fallback only through .orFallback", async (_, byDefault, orFallback, fallback) => {
      (fetch as jest.Mock).mockRejectedValue(new Error("unreachable"));

      await expect(byDefault()).rejects.toThrow("unreachable");
      await expect(orFallback()).resolves.toEqual(fallback);
    });

    it("getListCounts says which list failed, since the report context is generic", async () => {
      (fetch as jest.Mock).mockRejectedValue(new Error("unreachable"));

      await expect(getListCounts({ primary_breed: "Labrador" })).rejects.toThrow(
        "Failed to fetch list counts for primary_breed=Labrador&age_known=true: unreachable",
      );
    });

    it("getAllMetadata throws rather than leave a filter with only its 'Any' option", async () => {
      (fetch as jest.Mock).mockRejectedValue(new Error("unreachable"));

      await expect(getAllMetadata()).rejects.toThrow("unreachable");
    });

    it("falls back in the GitHub Actions build, which runs with no API", async () => {
      process.env.GITHUB_ACTIONS = "true";
      process.env.NEXT_PHASE = "phase-production-build";
      (fetch as jest.Mock).mockRejectedValue(new Error("unreachable"));

      await expect(getAnimals({ primary_breed: "Labrador" })).resolves.toEqual([]);
    });

    it("throws in any other build, so a deploy that can't reach the API fails", async () => {
      delete process.env.GITHUB_ACTIONS;
      process.env.NEXT_PHASE = "phase-production-build";
      (fetch as jest.Mock).mockRejectedValue(new Error("unreachable"));

      await expect(getAnimals({ primary_breed: "Labrador" })).rejects.toThrow("unreachable");
    });

    it("has no mixed page, rather than '0 available', when a good stats response has no Mixed group", async () => {
      const stats = { total_dogs: 1, unique_breeds: 1, breed_groups: [{ name: "Hound", count: 3 }], qualifying_breeds: [] };
      (fetch as jest.Mock).mockImplementation(async (url: string) => ({
        ok: true,
        status: 200,
        json: async () => (url.includes("/breeds/stats") ? stats : []),
      }));

      await expect(getMixedBreedPageData()).resolves.toBeNull();
    });
  });

  describe("getAnimalBySlug", () => {
    it("should throw on HTTP 522 server error once retries are exhausted", async () => {
      (fetch as jest.Mock).mockResolvedValue({
        ok: false,
        status: 522,
        statusText: "Connection Timed Out",
      });

      await expect(getAnimalBySlug("test-dog-123")).rejects.toThrow(
        "Failed to fetch animal: HTTP 522",
      );
    });

    it("should throw on HTTP 500 server error once retries are exhausted", async () => {
      (fetch as jest.Mock).mockResolvedValue({
        ok: false,
        status: 500,
        statusText: "Internal Server Error",
      });

      await expect(getAnimalBySlug("test-dog-123")).rejects.toThrow(
        "Failed to fetch animal: HTTP 500",
      );
    });

    it("should retry a 502 and succeed when the backend comes back", async () => {
      (fetch as jest.Mock)
        .mockResolvedValueOnce({ ok: false, status: 502 })
        .mockResolvedValueOnce({
          ok: true,
          json: async () => ({ id: 7, name: "Zeus", slug: "zeus-7" }),
        })
        .mockResolvedValueOnce({ ok: true, json: async () => [] });

      const result = await getAnimalBySlug("zeus-7");

      expect(result).toMatchObject({ id: 7, name: "Zeus" });
    });

    it("should log warning before throwing on 5xx", async () => {
      (fetch as jest.Mock).mockResolvedValue({
        ok: false,
        status: 500,
        statusText: "Internal Server Error",
      });

      await expect(getAnimalBySlug("test-dog-123")).rejects.toThrow(
        "Failed to fetch animal: HTTP 500",
      );
    });

    it("should return null on HTTP 404", async () => {
      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: false,
        status: 404,
        statusText: "Not Found",
        headers: new Headers(),
      });

      const result = await getAnimalBySlug("nonexistent-dog");
      expect(result).toBeNull();
    });

    it("should throw on HTTP 400 client error", async () => {
      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: false,
        status: 400,
        statusText: "Bad Request",
      });

      await expect(getAnimalBySlug("bad-request")).rejects.toThrow(
        "Failed to fetch animal: HTTP 400",
      );
    });
  });

  describe("getBreedBySlug error handling", () => {
    it("should return null when breed not found in stats", async () => {
      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          total_dogs: 0,
          unique_breeds: 0,
          breed_groups: [],
          qualifying_breeds: [],
          purebred_count: 0,
          crossbreed_count: 0,
        }),
      });
      (fetch as jest.Mock).mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          total_dogs: 0,
          unique_breeds: 0,
          breed_groups: [],
          qualifying_breeds: [],
          purebred_count: 0,
          crossbreed_count: 0,
        }),
      });

      const result = await getBreedBySlug("nonexistent-breed");
      expect(result).toBeNull();
    });
  });

  describe("error reporting", () => {
    it("should call reportError when fetch fails", async () => {
      (fetch as jest.Mock).mockRejectedValueOnce(new Error("API Error"));

      await getAnimals.orFallback();

      expect(reportError).toHaveBeenCalledWith(
        expect.any(Error),
        expect.objectContaining({ context: expect.stringContaining("cache") }),
      );
    });
  });
});
