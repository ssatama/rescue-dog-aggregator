import { withoutSearchText } from "../searchText";

describe("withoutSearchText", () => {
  it.each([
    ["https://www.rescuedogs.me/dogs?search=my+words", "https://www.rescuedogs.me/dogs?search=[removed]"],
    ["/dogs?sex=Male&search=o'brien%20x&age=Puppy#top", "/dogs?sex=Male&search=[removed]&age=Puppy#top"],
    ["https://api.rescuedogs.me/api/search/suggest?q=my%20words&limit=5", "https://api.rescuedogs.me/api/search/suggest?q=[removed]&limit=5"],
    ["/dogs?breed=my+words&breed_group=Hound", "/dogs?breed=[removed]&breed_group=Hound"],
    ["search=words&limit=5", "search=[removed]&limit=5"],
    ['a:href="/dogs?search=words"nth-child="1"', 'a:href="/dogs?search=[removed]"nth-child="1"'],
    ["GET /api/animals/?search=words 500", "GET /api/animals/?search=[removed] 500"],
  ])("removes the typed text from %s", (url, expected) => {
    expect(withoutSearchText(url)).toBe(expected);
  });

  it.each(["/dogs?sex=Male&faq=1", "/dogs/bella-mix-12", "Search for dogs"])("leaves %s alone", (text) => {
    expect(withoutSearchText(text)).toBe(text);
  });

  it("cleans nested values and keys without changing the original", () => {
    const event = { properties: { $current_url: "/dogs?search=a", $heatmap_data: { "/dogs?search=a": [1] } }, list: ["?q=b"] };
    expect(withoutSearchText(event)).toEqual({
      properties: { $current_url: "/dogs?search=[removed]", $heatmap_data: { "/dogs?search=[removed]": [1] } },
      list: ["?q=[removed]"],
    });
    expect(event.properties.$current_url).toBe("/dogs?search=a");
  });

  it("keeps class instances and survives cycles", () => {
    const timestamp = new Date();
    const event: Record<string, unknown> = { timestamp, url: "?search=a" };
    event.self = event;
    const cleaned = withoutSearchText(event);
    expect(cleaned.timestamp).toBe(timestamp);
    expect(cleaned.self).toBe(cleaned);
    expect(cleaned.url).toBe("?search=[removed]");
  });
});
