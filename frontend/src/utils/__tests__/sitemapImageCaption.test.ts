import { buildImageCaption } from "../sitemap";

describe("buildImageCaption", () => {
  const dog = (overrides = {}) =>
    ({ id: 1, name: "Bella", ...overrides }) as Parameters<
      typeof buildImageCaption
    >[0];

  it("prefers the curated profile text", () => {
    const caption = buildImageCaption(
      dog({
        profile_description: "Bella loves long walks.",
        description: "raw scraped text",
      }),
    );

    expect(caption).toBe("Bella loves long walks.");
  });

  it("falls back to the scraped description", () => {
    const caption = buildImageCaption(
      dog({ description: "Found on the streets of Sofia." }),
    );

    expect(caption).toBe("Found on the streets of Sofia.");
  });

  it("names the dog when there is no description at all", () => {
    expect(buildImageCaption(dog())).toBe(
      "Meet Bella, available for adoption",
    );
  });

  it("strips markup and collapses whitespace", () => {
    const caption = buildImageCaption(
      dog({ description: "<p>Bella   is\n\nsweet.</p>" }),
    );

    expect(caption).toBe("Bella is sweet.");
  });

  it("truncates on a word boundary rather than mid-word", () => {
    const caption = buildImageCaption(
      dog({ description: "Bella ".repeat(60) }),
    );

    expect(caption.length).toBeLessThanOrEqual(201);
    expect(caption.endsWith("…")).toBe(true);
    expect(caption).not.toMatch(/Bel…$/);
  });
});
