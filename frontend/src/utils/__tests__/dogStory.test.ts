import { dogStory } from "../dogStory";
import type { Dog, DogProfilerData } from "../../types/dog";

const story = (profile: DogProfilerData, dog: Partial<Dog> = {}) =>
  dogStory({ id: 1, name: "Rufo", dog_profiler_data: profile, ...dog } as Dog);

describe("dogStory", () => {
  it("drops a quirk the tagline or the description already tells", () => {
    expect(story({ tagline: "Soaks up attention like a sponge", unique_quirk: "He soaks up attention like a sponge." }).quirk).toBeNull();
    expect(
      story({
        description: "Cookie enjoys meeting people and travelling brilliantly in the car.",
        unique_quirk: "Travels brilliantly in the car.",
      }).quirk,
    ).toBeNull();
  });

  it("keeps a new quirk, as a sentence", () => {
    expect(story({ tagline: "Loves food", unique_quirk: "has a naturally shortened tail" }).quirk).toBe(
      "Has a naturally shortened tail.",
    );
  });

  it("lists only the traits and likes not told yet, each once", () => {
    const { traits, likes } = story({
      description: "Rufo is an affectionate, playful senior who still enjoys walks.",
      personality_traits: ["Affectionate", "Loyal", "enjoys fuss"],
      favorite_activities: ["Enjoys cuddles.", "Going for walks", "Playing", "Cuddles", "Chasing a Kong"],
    });
    expect(traits).toEqual(["loyal", "enjoys fuss"]);
    expect(likes).toEqual(["cuddles", "chasing a Kong"]);
  });

  it("leaves a trait to Lives with only when that row answers it", () => {
    const traits = ["Friendly with cats", "friendly with people"];
    expect(story({ personality_traits: traits, good_with_cats: "yes" }).traits).toEqual(["friendly with people"]);
    expect(story({ personality_traits: traits }).traits).toEqual(["friendly with cats", "friendly with people"]);
  });

  it("never drops a warning as a repeat", () => {
    // From live dogs: most of the words are shown, the one that matters isn't
    expect(
      story({
        tagline: "Carries his soft toys around",
        unique_quirk: "He carries soft toys around but does not always want people to touch them",
      }).quirk,
    ).toMatch(/does not always want/);
    const trait = (description: string, personality: string) => story({ description, personality_traits: [personality] }).traits;
    expect(trait("She is comfortable around boisterous dogs.", "nervous around other dogs")).toEqual(["nervous around other dogs"]);
    expect(trait("A sweet, scared dog who is taking treats by hand.", "hand shy")).toEqual(["hand shy"]);
    expect(trait("Prefers meeting new people when out on a walk.", "Worried when meeting new people")).toEqual([
      "worried when meeting new people",
    ]);
    expect(trait("Good with other dogs.", "Not good with other dogs")).toEqual(["not good with other dogs"]);
    expect(trait("He enjoys playing with other dogs and children.", "Has bitten children playing with other dogs")).toHaveLength(1);
    // Said once is enough
    expect(trait("He is nervous around new people.", "nervous around people")).toEqual([]);
  });

  it("leaves a trait to Lives with only when it says nothing more", () => {
    const answered = { good_with_children: "yes", good_with_dogs: "yes", good_with_cats: "yes" } as DogProfilerData;
    const conditions = [
      "friendly with children after a proper introduction",
      "good with dog-savvy children",
      "social with dogs and visitors on familiar grounds",
      "usually friendly with cats",
    ];
    for (const trait of conditions) expect(story({ ...answered, personality_traits: [trait] }).traits).toEqual([trait]);
    expect(story({ ...answered, personality_traits: ["Good with other dogs and cats", "dog-friendly"] }).traits).toEqual([]);
  });

  it("leaves out what the profile only guessed", () => {
    const guess = story({
      unique_quirk: "Sings",
      personality_traits: ["gentle"],
      favorite_activities: ["walks", "play"],
      confidence_scores: { unique_quirk: 0.3, personality_traits: 0.5, favorite_activities: 0.3 },
    });
    expect(guess).toEqual({ quirk: null, description: null, traits: [], likes: [] });
  });

  it("uses the rescue's own text for a dog with no profile", () => {
    expect(dogStory({ id: 1, name: "Orly", properties: { description: " <p>Very sweet.</p> " } } as unknown as Dog).description).toBe(
      "<p>Very sweet.</p>",
    );
  });
});
