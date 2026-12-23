"use client";
import React, { useEffect, useMemo, useState } from "react";
import DogCard from "./DogCard";
import { DOG_GRID } from "@/constants/layout";
import { cn } from "@/lib/utils";
import { useVisitorLocation } from "@/lib/visitorLocation";
import { isAdoptableTo } from "@/utils/adoptability";
import { getSimilarDogs } from "../../services/similarDogsService";
import { SIMILAR_COUNT, similarDogsQueries } from "../../utils/similarDogs";
import { reportError } from "../../utils/logger";
import { useScrollAnimation } from "../../hooks/useScrollAnimation";
import type { Dog } from "@/types/dog";
import type { SimilarDogsSectionProps } from "@/types/dogComponents";

/** Six where the grid has three columns, so no row is left short */
const GRID = cn(DOG_GRID, "sm:max-xl:[&>:nth-child(n+7)]:hidden");

/**
 * Dogs like this one in breed, age, size and energy, from any rescue (#489,
 * #832), the ones the visitor can adopt first. Server-provided
 * dogs render straight into the HTML; otherwise they are fetched on scroll. Like
 * every section on the page, it hides itself when there is nothing to show.
 */
export default function SimilarDogsSection({
  dog,
  initialDogs,
}: SimilarDogsSectionProps): React.ReactElement | null {
  const [dogs, setDogs] = useState<Dog[] | null>(initialDogs ?? null);
  const [sectionRef, isVisible] = useScrollAnimation({
    threshold: 0.1,
    rootMargin: "200px",
    triggerOnce: true,
  });
  const searchable = similarDogsQueries(dog).length > 0;

  useEffect(() => {
    if (!isVisible || dogs !== null || !searchable) return;
    let cancelled = false;
    getSimilarDogs(dog)
      .then((found) => !cancelled && setDogs(found))
      .catch((err) => {
        reportError(err, { context: "SimilarDogsSection", dogId: dog.id });
        if (!cancelled) setDogs([]);
      });
    return () => {
      cancelled = true;
    };
  }, [isVisible, dogs, searchable, dog]);

  // Only the order: nothing is hidden, and the badge says which is which
  const { country } = useVisitorLocation();
  const ordered = useMemo(
    () => dogs && [...dogs].sort((a, b) => Number(isAdoptableTo(b, country)) - Number(isAdoptableTo(a, country))),
    [dogs, country],
  );

  if (!searchable || dogs?.length === 0) return null;

  return (
    <section ref={sectionRef} aria-labelledby="similar-dogs-heading" data-testid="similar-dogs-section">
      <h2 id="similar-dogs-heading" className="mb-4 font-display text-2xl font-semibold text-ink">
        Similar dogs
      </h2>

      {ordered === null ? (
        <div data-testid="similar-dogs-loading" className={GRID} aria-hidden="true">
          {Array.from({ length: SIMILAR_COUNT }, (_, i) => (
            <div key={i} className="aspect-square animate-pulse rounded-2xl bg-soft" />
          ))}
        </div>
      ) : (
        <div data-testid="similar-dogs-grid" className={GRID}>
          {ordered.map((similar, i) => (
            <DogCard key={similar.id} dog={similar} position={i} listContext="similar" />
          ))}
        </div>
      )}
    </section>
  );
}
