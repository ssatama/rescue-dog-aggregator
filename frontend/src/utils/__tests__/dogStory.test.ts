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
