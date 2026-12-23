import type { Dog } from "../types/dog";
import { assessedProfileValue, companionAnswer } from "./dogFacts";
import { stripHtml } from "./security";

/**
 * The words of a dog's story, each fact once. The profile's fields overlap: the
 * quirk is often the tagline again and the traits repeat the description, so
 * whatever the page has already said is dropped here (#831).
 */
export interface DogStoryText {
  quirk: string | null;
  /** May hold the rescue's own HTML: sanitize before rendering */
  description: string | null;
  traits: string[];
  likes: string[];
}

const FILLER_WORDS = new Set(
  "about after also always being from gets getting going have having into likes loves enjoys enjoying more other that their them there they this very when with your".split(" "),
);

/** The words that carry meaning, cut to a rough stem so "playful" meets "playing" */
function keyWords(text: string): string[] {
  return (text.toLowerCase().match(/[\p{L}]{4,}/gu) ?? [])
    .filter((word) => !FILLER_WORDS.has(word))
    .map((word) => word.slice(0, 5).replace(/[efisy]$/, ""));
}

/** Whether most of what `text` says is in `shown` already */
function alreadySaid(text: string, shown: string): boolean {
  const words = keyWords(text);
  if (words.length === 0) return false;
  const known = new Set(keyWords(shown));
  return words.filter((word) => known.has(word)).length / words.length >= 0.6;
}

const COMPANIONS = [
  { field: "good_with_children", word: /\b(?:child(?:ren)?|kids?)\b/i },
  { field: "good_with_dogs", word: /\b(?:dogs?|canines?)\b/i },
  { field: "good_with_cats", word: /\bcats?\b/i },
] as const;

/** "Friendly with cats", when "Lives with" on the same page answers it */
function saidByLivesWith(dog: Dog, trait: string): boolean {
  if (!/friendly|good|social|sociable|gets? (?:on|along)|compatible/i.test(trait)) return false;
  const named = COMPANIONS.filter(({ word }) => word.test(trait));
  return named.length > 0 && named.every(({ field }) => companionAnswer(dog, field) !== null);
}

function confidentList(dog: Dog, field: "personality_traits" | "favorite_activities"): string[] {
  // Some responses carry traits at the top level rather than in the profile
  const list = dog.dog_profiler_data?.[field] ?? (field === "personality_traits" ? dog.personality_traits : undefined);
  const confidence = dog.dog_profiler_data?.confidence_scores?.[field];
  if (!Array.isArray(list) || (typeof confidence === "number" && confidence <= 0.5)) return [];
  return list;
}

/** Lower case, as the items run on in one line. "TV" keeps its capitals. */
function listItem(text: string): string {
  const item = text.trim().replace(/\.$/, "");
  return /^\p{Lu}\p{Ll}/u.test(item) ? item[0].toLowerCase() + item.slice(1) : item;
}

function sentence(text: string): string {
  const trimmed = text.trim();
  const capitalized = trimmed[0].toUpperCase() + trimmed.slice(1);
  return /[.!?…]["'”’)]?$/.test(capitalized) ? capitalized : `${capitalized}.`;
}

export function dogStory(dog: Dog): DogStoryText {
  const raw = dog.llm_description || dog.dog_profiler_data?.description || dog.properties?.description || dog.description;
  const description = typeof raw === "string" && raw.trim() ? raw.trim() : null;
  let shown = [dog.llm_tagline ?? dog.dog_profiler_data?.tagline, description && stripHtml(description)]
    .filter(Boolean)
    .join(" ");

  const rawQuirk = dog.dog_profiler_data?.unique_quirk;
  const quirkConfidence = dog.dog_profiler_data?.confidence_scores?.unique_quirk;
  const quirk =
    typeof rawQuirk === "string" &&
    rawQuirk.trim() &&
    !(typeof quirkConfidence === "number" && quirkConfidence <= 0.5) &&
    !alreadySaid(rawQuirk, shown)
      ? sentence(rawQuirk)
      : null;
  if (quirk) shown += ` ${quirk}`;

  const energyShown = assessedProfileValue(dog, "energy_level") !== null;
  const unsaid = (items: string[]): string[] => {
    const kept: string[] = [];
    for (const item of items.map(listItem)) {
      if (!item || alreadySaid(item, shown) || saidByLivesWith(dog, item)) continue;
      if (energyShown && /^(?:very |highly )?(?:energetic|high[- ]energy)$/i.test(item)) continue;
      kept.push(item);
      shown += ` ${item}`;
    }
    return kept;
  };

  return {
    quirk,
    description,
    traits: unsaid(confidentList(dog, "personality_traits")),
    // Under "Likes", "Enjoys cuddles." is just "cuddles"
    likes: unsaid(
      confidentList(dog, "favorite_activities").map((like) => like.trim().replace(/^(?:enjoy|like|lov)(?:s|es|ing)\s+/i, "")),
    ),
  };
}
