import type { FilterCountsResponse } from "@/schemas/common";
import { breedFacts } from "@/utils/breedPracticalStats";

/** A sentence or two on the breed's listed dogs; nothing when too few have profiles (#839). */
export default function BreedPracticalStats({ counts }: { counts?: FilterCountsResponse | null }) {
  const facts = breedFacts(counts);
  if (facts.length === 0) return null;

  return (
    <section aria-labelledby="breed-stats-heading" className="mt-10 max-w-3xl">
      <h2 id="breed-stats-heading" className="font-display text-xl font-bold tracking-tight text-ink sm:text-2xl">
        What the rescues say about these dogs
      </h2>
      {facts.map((fact) => (
        <p key={fact} className="mt-3 leading-relaxed text-ink">
          {fact}
        </p>
      ))}
    </section>
  );
}
