"use client";

import { useEffect, useState } from "react";
import HomeDogRow from "./HomeDogRow";
import { HOME_ROW_DOGS } from "@/constants/layout";
import { getAnimals } from "@/services/animalsService";
import type { ListContext } from "@/types/dogComponents";
import { listedFor } from "@/utils/dogFacts";
import { reportError } from "@/utils/logger";
import type { Dog } from "@/types/dog";

// Kept for the visit, so the row is there at once on the way back from a dog
let lastDogs: Dog[] | null = null;

export function resetWaitingRowForTests(): void {
  lastDogs = null;
}

/**
 * The home page's "Waiting longest" row for pages with nothing of their own to
 * show: the 404 and empty favorites (#842). It loads in the browser only, since
 * a server fetch in the 404 lands on every route (see app/not-found.tsx).
 */
export default function WaitingLongestRow({ listContext }: { listContext: ListContext }): React.JSX.Element {
  const [dogs, setDogs] = useState(lastDogs);

  useEffect(() => {
    if (lastDogs) return;
    const controller = new AbortController();
    getAnimals({ curation_type: "longest_waiting", limit: HOME_ROW_DOGS }, { signal: controller.signal })
      .then((found) => {
        lastDogs = found;
        setDogs(found);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        // The page does without the row
        setDogs([]);
        reportError(error, { context: "waiting_longest_row", page: listContext });
      });
    return () => controller.abort();
  }, [listContext]);

  // Room for the row, so the footer doesn't jump down when it arrives
  if (!dogs) return <div className="min-h-screen" data-testid="waiting-row-loading" />;
  return (
    <HomeDogRow
      id="waiting-longest"
      title="Waiting longest"
      href="/dogs?sort=oldest"
      linkLabel="See all"
      dogs={dogs}
      priority
      notes={dogs.map((dog) => listedFor(dog.created_at))}
      listContext={listContext}
    />
  );
}
