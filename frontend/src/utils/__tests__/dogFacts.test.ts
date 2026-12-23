import { adoptionDomain, companionAnswer, dogLocation, isNeutered, isVaccinated, listedAgo, listedFor, medicalNote, shareText } from "../dogFacts";
import type { Dog } from "../../types/dog";

const dog = (properties: Record<string, unknown>): Dog =>
  ({ id: 1, name: "Dolly", properties }) as Dog;

describe("shareText", () => {
  it("names the dog, breed and rescue, leaving out what is unknown", () => {
    const sharko = { ...dog({}), name: "Sharko", standardized_breed: "Mixed Breed", organization: { name: "Daisy Family Rescue e.V." } } as unknown as Dog;
    expect(shareText(sharko)).toBe("Sharko, Mixed Breed, listed for adoption by Daisy Family Rescue e.V.");
    expect(shareText(dog({}))).toBe("Dolly, listed for adoption");
  });
});

describe("dogLocation", () => {
  it("uses the scraper's display location", () => {
    expect(dogLocation(dog({ display_location: "Baeza, Spain", Aufenthaltsort: "Tierheim Baeza" }))).toBe("Baeza, Spain");
  });

  it("ignores the raw per-rescue fields", () => {
    expect(dogLocation(dog({ location: "Evesham (Worcestershire) (Evesham)", current_location: "Hannover" }))).toBeNull();
  });

  it("is null when no rescue says", () => {
    expect(dogLocation(dog({}))).toBeNull();
    expect(dogLocation({ id: 1, name: "Dolly" } as Dog)).toBeNull();
  });
});

describe("isNeutered", () => {
  it.each([
    [{ neutered_spayed: "Yes" }, true],
    [{ neutered_spayed: "Scheduled" }, false],
    [{ spayed_neutered: "true" }, true],
    [{ spayed_neutered: true }, true],
    [{ medical_status: "neutered, vaccinated and chipped" }, true],
    [{ medical_status: "vaccinated and chipped" }, false],
    [{ medical_issues: "I am spayed and ready to find my forever home." }, true],
    [{ medical_issues: "I have been neutered and am ready for my forever home." }, true],
    [{ medical_issues: "I will be spayed before finding my forever home." }, false],
    [{}, false],
  ])("%p → %p", (properties, expected) => {
    expect(isNeutered(dog(properties))).toBe(expected);
  });
});

describe("isVaccinated", () => {
  it.each([
    [{ medical_status: "vaccinated and chipped" }, true],
    [{ medical_issues: "I'm fully vaccinated and will be spayed before adoption." }, true],
    [{ medical_issues: "I've started my vaccinations and will be spayed before adoption." }, false],
    [{}, false],
  ])("%p → %p", (properties, expected) => {
    expect(isVaccinated(dog(properties))).toBe(expected);
  });
});

describe("medicalNote", () => {
  it("keeps a real Many Tears medical note", () => {
    expect(medicalNote(dog({ medical_issues: "I have Grade 3 bilateral luxating patellas." }))).toBe(
      "I have Grade 3 bilateral luxating patellas.",
    );
  });

  it.each([
    "I will be spayed before going to my forever home!",
    "Please read my information below.",
    "I've started my vaccinations and will be neutered before adoption.",
  ])("drops routine text %p", (text) => {
    expect(medicalNote(dog({ medical_issues: text }))).toBeNull();
  });

  it.each([
    "I have a Grade 2 heart murmur & I will be spayed.",
    "I have a fused hind leg, please read more info below.",
    "I am being treated for sore ears and will be neutered before adoption.",
    "I’m fully vaccinated and neutered. I have received treatment for an ear infection.",
  ])("keeps a real note that also mentions routine care %p", (text) => {
    expect(medicalNote(dog({ medical_issues: text }))).toBe(text);
  });

  it("turns the Dogs Trust flag into a short note", () => {
    expect(medicalNote(dog({ medical_care: "Medical care" }))).toBe("Has ongoing medical care");
  });

  it("is null without medical data", () => {
    expect(medicalNote(dog({}))).toBeNull();
  });
});

describe("listedAgo", () => {
  const now = new Date("2026-09-24T12:00:00Z");
  it.each([
    ["2026-09-24T08:00:00Z", "listed today"],
    ["2026-09-23T08:00:00Z", "listed 1 day ago"],
    ["2026-09-19T12:00:00Z", "listed 5 days ago"],
    ["2026-09-03T12:00:00Z", "listed 3 weeks ago"],
    ["2026-06-01T12:00:00Z", "listed 3 months ago"],
    ["2025-01-01T12:00:00Z", "listed over a year ago"],
  ])("%p → %p", (createdAt, expected) => {
    expect(listedAgo(createdAt, now)).toBe(expected);
  });

  it("is null without a usable date", () => {
    expect(listedAgo(undefined, now)).toBeNull();
    expect(listedAgo("not a date", now)).toBeNull();
  });
});

describe("adoptionDomain", () => {
  it("drops www and the path", () => {
    expect(adoptionDomain("https://www.dogstrust.org.uk/rehoming/dogs/1")).toBe("dogstrust.org.uk");
  });
  it("is null for a missing or broken URL", () => {
    expect(adoptionDomain(undefined)).toBeNull();
    expect(adoptionDomain("not a url")).toBeNull();
  });
});

describe("companionAnswer", () => {
  it("trusts the AI profile over a scraped property", () => {
    const d = { properties: { good_with_dogs: true }, dog_profiler_data: { good_with_dogs: "no" } } as unknown as Dog;
    expect(companionAnswer(d, "good_with_dogs")).toBe("no");
  });

  it("falls back to the scraped property when the profile has no value", () => {
    expect(companionAnswer(dog({ good_with_cats: "true" }), "good_with_cats")).toBe("yes");
  });

  it("keeps a rescue's qualifier in plain words", () => {
    expect(companionAnswer(dog({ good_with_children: "older_children" }), "good_with_children")).toBe("older children");
  });

  it("treats a low-confidence AI answer as not assessed (#517)", () => {
    const d = {
      properties: {},
      dog_profiler_data: { good_with_cats: "no", confidence_scores: { good_with_cats: 0.5 } },
    } as unknown as Dog;
    expect(companionAnswer(d, "good_with_cats")).toBeNull();
  });

  it("keeps an AI answer scored above 0.5", () => {
    const d = {
      dog_profiler_data: { good_with_cats: "no", confidence_scores: { good_with_cats: 0.6 } },
    } as unknown as Dog;
    expect(companionAnswer(d, "good_with_cats")).toBe("no");
  });

  it("lets the rescue's answer fill in behind an AI unknown (#629)", () => {
    const d = { properties: { good_with_dogs: true }, dog_profiler_data: { good_with_dogs: "unknown" } } as unknown as Dog;
    expect(companionAnswer(d, "good_with_dogs")).toBe("yes");
  });

  it("lets the rescue's answer stand in for a low-confidence AI answer (#629, #517)", () => {
    const d = {
      properties: { good_with_cats: true },
      dog_profiler_data: { good_with_cats: "no", confidence_scores: { good_with_cats: 0.4 } },
    } as unknown as Dog;
    expect(companionAnswer(d, "good_with_cats")).toBe("yes");
  });

  it("treats exactly 0.5 as a guess the rescue's answer replaces", () => {
    const d = {
      properties: { good_with_dogs: true },
      dog_profiler_data: { good_with_dogs: "no", confidence_scores: { good_with_dogs: 0.5 } },
    } as unknown as Dog;
    expect(companionAnswer(d, "good_with_dogs")).toBe("yes");
  });

  it("shows the rescue's no behind a low-confidence AI yes", () => {
    const d = {
      properties: { good_with_cats: false },
      dog_profiler_data: { good_with_cats: "yes", confidence_scores: { good_with_cats: 0.3 } },
    } as unknown as Dog;
    expect(companionAnswer(d, "good_with_cats")).toBe("no");
  });

  it("is null when neither source assessed it", () => {
    expect(companionAnswer(dog({ good_with_dogs: "Unknown" }), "good_with_dogs")).toBeNull();
  });
});

describe("listedFor", () => {
  const now = new Date("2026-12-23T12:00:00Z");
  it("counts whole months since the dog first appeared here", () => {
    expect(listedFor("2025-10-20T10:00:00", now)).toBe("Listed here for 14 months");
    expect(listedFor("2026-11-20T10:00:00", now)).toBe("Listed here for 1 month");
  });
  it("says nothing under a month, or without a usable date", () => {
    expect(listedFor("2026-12-01T10:00:00", now)).toBeNull();
    expect(listedFor(undefined, now)).toBeNull();
    expect(listedFor("soon", now)).toBeNull();
  });
});
