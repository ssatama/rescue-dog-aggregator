import type { FilterCountsResponse } from "@/schemas/common";

/** A fact shows only when at least this many dogs have the value (#500) */
export const MIN_SAMPLE = 5;

interface Share {
  /** Dogs with a positive value */
  count: number;
  /** Dogs whose profile records the value at all: the sample */
  known: number;
}

type Options = { value: unknown; label?: string; count: number }[] | undefined;

function countOf(options: Options, label: string): number {
  return options?.find((option) => String(option.label ?? option.value) === label)?.count ?? 0;
}

/** "28 of 29", "all 7", "none of 12" */
function share({ count, known }: Share): string {
  if (count === known) return `all ${known}`;
  return `${count || "none"} of ${known}`;
}

/** "a", "a and b", "a, b and c" */
function list(parts: string[]): string {
  return parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

function sentence(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
}

/**
 * What adopters ask about a breed, in plain sentences: who the dogs can live
 * with, then size, energy and age. Always counts, never percentages, and a
 * fact fewer than MIN_SAMPLE dogs have is left out (#839). So is "suits a
 * first-time owner": the profiles rarely say yes, and "none of 23 Labradors"
 * is their caution, not what the rescues say.
 */
export function breedFacts(counts: FilterCountsResponse | null | undefined): string[] {
  const lifestyle = counts?.lifestyle;
  let livesWith = "";
  const build: string[] = [];

  if (lifestyle) {
    // The counts include dogs that need training first, so "can live with"
    const company = (
      [
        [lifestyle.good_with_dogs, "other dogs"],
        [lifestyle.good_with_kids, "children"],
        [lifestyle.good_with_cats, "cats"],
      ] as const
    )
      .filter(([stat]) => stat.known >= MIN_SAMPLE)
      .map(([stat, who], index) => `${share(stat)} ${index === 0 ? "dogs assessed can live " : ""}with ${who}`);
    if (company.length > 0) livesWith = sentence(list(company));
  }

  const sizes = ["Small", "Medium", "Large", "Giant"]
    .map((label) => ({ label: label.toLowerCase(), count: countOf(counts?.size_options, label) }))
    .filter((size) => size.count > 0)
    .toSorted((a, b) => b.count - a.count);
  const sized = sizes.reduce((sum, size) => sum + size.count, 0);
  if (sized >= MIN_SAMPLE) {
    build.push(
      sizes.length === 1
        ? sentence(`all ${sized} are ${sizes[0].label}`)
        : sentence(list(sizes.map(({ label, count }, index) => `${count}${index === 0 ? (count === 1 ? " is" : " are") : ""} ${label}`))),
    );
  }

  // The three bands read one profile key, so they share one known count
  if (lifestyle && lifestyle.energy_low.known >= MIN_SAMPLE) {
    const [level, top] = (
      [
        ["high", lifestyle.energy_high],
        ["medium", lifestyle.energy_medium],
        ["low", lifestyle.energy_low],
      ] as const
    ).reduce((best, band) => (band[1].count > best[1].count ? band : best));
    if (top.count > 1) build.push(sentence(`${share(top)} have ${level} energy`));
  }

  // A dog whose estimated age spans two groups counts in both, so these are
  // counts, never shares. The largest group alone must reach the sample.
  const largestGroup = Math.max(0, ...(counts?.age_options ?? []).map((option) => option.count));
  if (largestGroup >= MIN_SAMPLE) {
    const ages = (
      [
        [countOf(counts?.age_options, "Puppy"), "is a puppy", "are puppies"],
        [countOf(counts?.age_options, "Senior"), "is a senior", "are seniors"],
      ] as const
    )
      .filter(([count]) => count > 0)
      .map(([count, one, many]) => `${count} ${count === 1 ? one : many}`);
    if (ages.length > 0) build.push(sentence(list(ages)));
  }

  return [livesWith, build.join(" ")].filter(Boolean);
}
