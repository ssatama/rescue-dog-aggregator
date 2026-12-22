/**
 * @jest-environment node
 *
 * The dog sitemaps through the real service and route, with only the network
 * faked: a failed request must never be published as a shorter sitemap (#852).
 */
import { GET as getDogSitemap } from "../../app/sitemap-dogs.xml/route";
import { GET as getImageSitemap } from "../../app/sitemap-images.xml/route";

const dog = (id, overrides = {}) => ({
  id,
  slug: `dog-${id}`,
  name: `Dog ${id}`,
  breed: null,
  primary_image_url: `https://images.example.org/${id}.jpg`,
  created_at: "2026-12-01T10:00:00",
  updated_at: null,
  profile_description: null,
  description: null,
  ...overrides,
});

const respond = (status, body) => ({
  ok: status < 400,
  status,
  statusText: "",
  headers: new Headers(),
  json: async () => body,
});

const locations = (xml) => [...xml.matchAll(/<loc>(.*?)<\/loc>/g)].map((m) => m[1].split("/dogs/")[1]);

describe.each([
  ["sitemap-dogs.xml", getDogSitemap],
  ["sitemap-images.xml", getImageSitemap],
])("%s", (_name, GET) => {
  const realFetch = global.fetch;

  beforeEach(() => {
    global.fetch = jest.fn();
    jest.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    global.fetch = realFetch;
    jest.restoreAllMocks();
  });

  it("lists every dog from one request and is cached for a day", async () => {
    const dogs = Array.from({ length: 1500 }, (_, i) => dog(i + 1));
    global.fetch.mockResolvedValue(respond(200, dogs));

    const response = await GET();

    expect(locations(await response.text())).toEqual(dogs.map((d) => d.slug));
    expect(response.headers.get("Cache-Control")).toContain("s-maxage=86400");
    expect(global.fetch).toHaveBeenCalledTimes(1);
    expect(global.fetch.mock.calls[0][0]).toMatch(/\/api\/animals\/sitemap$/);
  });

  it.each([
    ["the API answers with an error", () => Promise.resolve(respond(500, { detail: "down" }))],
    ["the network fails", () => Promise.reject(new Error("connection reset"))],
    ["the answer has the wrong shape", () => Promise.resolve(respond(200, [dog(1), { id: 2 }]))],
  ])("is not cached for a day when %s", async (_case, answer) => {
    global.fetch.mockImplementation(answer);

    const response = await GET();

    expect(locations(await response.text())).toEqual([]);
    expect(response.headers.get("Cache-Control")).toBe("public, max-age=300");
  });
});
