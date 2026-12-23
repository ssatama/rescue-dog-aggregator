"use client";

import { useEffect, useMemo, useState } from "react";
import HomeDogRow from "./HomeDogRow";
import { HOME_ROW_DOGS } from "@/constants/layout";
import { getAnimals } from "@/services/animalsService";
import { useVisitorLocation } from "@/lib/visitorLocation";
import { catalogCountryValue } from "@/utils/adoptability";
import { getCountryName, normalizeCountryCode } from "@/utils/countryNames";
import { formatCount } from "@/utils/formatCount";
import { reportError } from "@/utils/logger";
import type { Dog } from "@/types/dog";

export interface RescueReach {
  ships_to?: string[];
  dog_count?: number;
}

interface AdoptableNowRowProps {
  rescues: RescueReach[];
  /** Dogs already on the page, not to be repeated here. */
  shown: Dog["id"][];
}

interface Adoptable {
  target: string;
  dogs: Dog[];
}

// Kept for the visit: on the way back from a dog's page the row has to be there
// at once, or the browser restores the scroll position on a page without it
let lastAdoptable: Adoptable | null = null;

export function resetAdoptableRowForTests(): void {
  lastAdoptable = null;
}

/** Dogs adoptable where the visitor lives (#497). The page is cached for
 * everyone, so this row can only come once the country is known. It is a row of
 * its own under the mixed one: swapping that one's dogs moved the page and
 * loaded the first photos twice (#835). Nothing else on the page is narrowed. */
export default function AdoptableNowRow({ rescues, shown }: AdoptableNowRowProps): React.JSX.Element | null {
  const { country } = useVisitorLocation();
  const target = useMemo(
    () => catalogCountryValue([...new Set(rescues.flatMap((rescue) => rescue.ships_to ?? []))], country),
    [rescues, country],
  );
  const [adoptable, setAdoptable] = useState(lastAdoptable);

  useEffect(() => {
    if (!target || lastAdoptable?.target === target) return;
    const controller = new AbortController();
    getAnimals(
      { sort: "recommended", available_to_country: target, limit: HOME_ROW_DOGS + shown.length },
      { signal: controller.signal },
    )
      .then((found) => {
        lastAdoptable = { target, dogs: found.filter((dog) => !shown.includes(dog.id)) };
        setAdoptable(lastAdoptable);
      })
      .catch((error: unknown) => {
        // The page does without the row
        if (!controller.signal.aborted) reportError(error, { context: "home_adoptable_row", country: target });
      });
    return () => controller.abort();
  }, [target, shown]);

  if (!target || adoptable?.target !== target) return null;
  const reachable = rescues
    .filter((rescue) => rescue.ships_to?.some((code) => normalizeCountryCode(code) === normalizeCountryCode(target)))
    .reduce((sum, rescue) => sum + (rescue.dog_count ?? 0), 0);
  return (
    <HomeDogRow
      id="home-adoptable"
      title="Adoptable to you now"
      meta={reachable > 0 ? `${formatCount(reachable)} in ${getCountryName(country)}` : null}
      href={`/dogs?available_country=${encodeURIComponent(target)}`}
      linkLabel="See all"
      dogs={adoptable.dogs}
      adoptableBadge={false}
    />
  );
}
