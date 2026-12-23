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
  "about after all also always and any are being but can for from get gets getting going had has have having her him his how into its likes loves enjoys enjoying more one other out our own see she some that the their them there they this too very was what when who will with you your".split(" "),
);

/** The words that carry meaning, cut to a rough stem so "playful" meets "playing" */
function keyWords(text: string): string[] {
  return (text.toLowerCase().match(/[\p{L}]{3,}/gu) ?? [])
    .filter((word) => !FILLER_WORDS.has(word))
    .map((word) => (word.length > 3 ? word.slice(0, 5).replace(/[efisy]$/, "") : word));
}

/** Words that turn a fact into a warning. A safe-looking repeat may hide one. */
const CAUTION =
  /\b(?:(?:not|no|never|only|unless|until|without|\p{L}+n't|cannot|bit(?:e|es|ing|ten)?)\b|nerv|anxi|worr|shy|fear|scare|afraid|wary|wari|cautio|timid|reserv|suspic|insecur|unsure|bossy|domina|selectiv|guard|possessi|jealous|snap|growl|bark|howl|chew|destr|chas|prey|hunt|escap|jump|pull|lung|react|aggress|stress|overwhelm|strang|alone|separat|need|pain|blind|deaf)/giu;

const cautions = (text: string): string[] => text.toLowerCase().replaceAll("’", "'").match(CAUTION) ?? [];

/** Whether one of the sentences shown already says most of `text`, and every warning in it */
function alreadySaid(text: string, shown: string[]): boolean {
  const words = keyWords(text);
  if (words.length === 0) return false;
  return shown.some((said) => {
    const known = new Set(keyWords(said));
    const warned = cautions(said);
    return (
      words.filter((word) => known.has(word)).length / words.length >= 0.6 &&
      cautions(text).every((caution) => warned.includes(caution))
    );
  });
}

const COMPANIONS = [
  { field: "good_with_children", word: /\b(?:child(?:ren)?|kids?)\b/i },
  { field: "good_with_dogs", word: /\b(?:dogs?|canines?)\b/i },
  { field: "good_with_cats", word: /\bcats?\b/i },
] as const;

const COMPANION = "(?:other )?(?:children|child|kids|dogs|dog|canines|cats|cat)";
/** Nothing but the claim: "good with children over 12" and "usually friendly with dogs" say more */
const BARE_CLAIM = new RegExp(
  `^(?:(?:very )?(?:friendly|good|great|social|sociable|compatible|gets? (?:on|along)(?: well)?) (?:with|towards?) ${COMPANION}(?:(?:, | and |, and )${COMPANION})*|${COMPANION}[- ](?:friendly|social))$`,
  "i",
);

/** "Friendly with cats", when "Lives with" on the same page answers it */
function saidByLivesWith(dog: Dog, trait: string): boolean {
  return (
    BARE_CLAIM.test(trait) &&
    COMPANIONS.filter(({ word }) => word.test(trait)).every(({ field }) => companionAnswer(dog, field) !== null)
  );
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
  const shown = [dog.llm_tagline ?? dog.dog_profiler_data?.tagline, description && stripHtml(description)]
    .flatMap((text) => (text ?? "").split(/[.!?;\n]+/))
    .filter((said) => said.trim());

  const rawQuirk = dog.dog_profiler_data?.unique_quirk;
  const quirkConfidence = dog.dog_profiler_data?.confidence_scores?.unique_quirk;
  const quirk =
    typeof rawQuirk === "string" &&
    rawQuirk.trim() &&
    !(typeof quirkConfidence === "number" && quirkConfidence <= 0.5) &&
    !alreadySaid(rawQuirk, shown)
      ? sentence(rawQuirk)
      : null;
  if (quirk) shown.push(quirk);

  const energyShown = assessedProfileValue(dog, "energy_level") !== null;
  const unsaid = (items: string[]): string[] => {
    const kept: string[] = [];
    for (const item of items.map(listItem)) {
      if (!item || alreadySaid(item, shown) || saidByLivesWith(dog, item)) continue;
      if (energyShown && /^(?:very |highly )?(?:energetic|high[- ]energy)$/i.test(item)) continue;
      kept.push(item);
      shown.push(item);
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
