"use client";

import { Suspense } from "react";
import ExpandableText from "@/components/ui/ExpandableText";
import AdoptableToYouCount from "@/components/location/AdoptableToYouCount";
import { formatAverageAge } from "@/utils/breedMetadata";
import { isBreedType } from "@/utils/breedTypes";
import useShowAdoptable from "@/hooks/dogs/useShowAdoptable";
import type { BreedData } from "@/types/breeds";
import type { FilterCount } from "@/schemas/common";

/** "N adoptable to you", which turns on the list's own "Only dogs I can adopt" */
function ShowAdoptableCount({ options }: { options?: FilterCount[] }) {
  const showAdoptable = useShowAdoptable();
  return <AdoptableToYouCount options={options} onShow={showAdoptable} />;
}

/** "43 dogs · average age 3.6 yrs · Hound group"; what isn't known is left out */
function facts({ count, average_age_months, breed_group, breed_slug, primary_breed }: BreedData): string {
  // On /breeds/mixed, "Mixed group" under "Mixed Breed" would only repeat it,
  // and "Hound group" under "Hound" would claim a breed (#669)
  const hasGroup = breed_group && breed_group !== "Unknown" && breed_slug !== "mixed" && !isBreedType(primary_breed);
  return [
    `${count} ${count === 1 ? "dog" : "dogs"}`,
    average_age_months && `average age ${formatAverageAge(average_age_months)}`,
    hasGroup && `${breed_group} group`,
  ]
    .filter(Boolean)
    .join(" · ");
}

interface BreedInfoProps {
  breedData: BreedData;
  /** The breed's per-country counts, for "adoptable to you" */
  adoptableOptions?: FilterCount[];
  className?: string;
}

export default function BreedInfo({ breedData, adoptableOptions, className = "" }: BreedInfoProps) {
  return (
    <div className={`flex flex-col gap-4 ${className}`}>
      <div>
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-ink sm:text-4xl lg:text-5xl">
          {breedData.primary_breed}
        </h1>
        <p className="mt-2 text-subtle">{facts(breedData)}</p>
      </div>

      {/* Reads the URL, so it alone waits for the browser */}
      <Suspense fallback={null}>
        <ShowAdoptableCount options={adoptableOptions} />
      </Suspense>

      {breedData.description && <ExpandableText text={breedData.description} lines={4} className="max-w-3xl leading-relaxed" />}
    </div>
  );
}
