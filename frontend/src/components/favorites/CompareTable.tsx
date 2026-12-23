"use client";

import React, { useState } from "react";
import Link from "next/link";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { CardPhoto } from "@/components/dogs/DogCard";
import { AdoptLink, ENERGY, EXPERIENCE, canAdopt, livesWithChips } from "@/components/dogs/detail/DogFactsPanel";
import { getCountryName } from "@/utils/countryNames";
import { assessedProfileValue, dogLocation } from "@/utils/dogFacts";
import { formatBreed, formatCurrentAge, formatSize } from "@/utils/dogHelpers";
import type { Dog } from "@/types/dog";

function where(dog: Dog): React.ReactNode {
  const org = dog.organization;
  const place = dogLocation(dog) ?? (org?.country ? getCountryName(org.country) : null);
  if (!place && !org?.name) return null;
  return (
    <>
      {place}
      {org?.name && <span className="block text-subtle">{org.name}</span>}
    </>
  );
}

// Each answers null when the dog has no such fact
const ROWS: { label: string; value: (dog: Dog) => React.ReactNode }[] = [
  { label: "Breed", value: formatBreed },
  { label: "Age", value: formatCurrentAge },
  { label: "Size", value: formatSize },
  {
    label: "Lives with",
    value: (dog) => {
      const chips = livesWithChips(dog);
      return chips.length > 0 ? <ul className="flex flex-wrap gap-1">{chips}</ul> : null;
    },
  },
  {
    label: "Energy",
    value: (dog) => ENERGY[assessedProfileValue(dog, "energy_level") ?? ""]?.replace(" energy", "") ?? null,
  },
  { label: "Experience", value: (dog) => EXPERIENCE[assessedProfileValue(dog, "experience_level") ?? ""] ?? null },
  { label: "Where", value: where },
];

const LABEL =
  "sticky left-0 z-10 w-20 min-w-20 bg-background py-3 pr-2 text-left align-top text-xs font-semibold text-subtle sm:w-28 sm:min-w-28 sm:text-sm";
// On phones two dogs fill what the row names (5rem) and the table's own padding leave
const CELL =
  "w-[calc((100vw-98px)/2)] min-w-[calc((100vw-98px)/2)] max-w-[calc((100vw-98px)/2)] px-1.5 py-3 align-top text-sm text-ink sm:w-60 sm:min-w-60 sm:max-w-60 sm:px-3";

/**
 * The saved dogs side by side (#840): a row per fact, two dogs across on a
 * phone and the rest a sideways scroll away. A row none of them has is left out.
 */
export default function CompareTable({ dogs, onClose }: { dogs: Dog[]; onClose: () => void }): React.ReactElement {
  const [leftOut, setLeftOut] = useState<ReadonlySet<Dog["id"]>>(() => new Set());
  // The button that opened this gets the focus back
  const [opener] = useState(() => document.activeElement);
  const compared = dogs.filter((dog) => !leftOut.has(dog.id));
  const rows = ROWS.map(({ label, value }) => ({ label, cells: compared.map(value) })).filter(({ cells }) =>
    cells.some(Boolean),
  );

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        {/* The overlay is what stops the page behind from scrolling, which brought the bottom bar up over this */}
        <Dialog.Overlay className="fixed inset-0 z-50 bg-background" />
        <Dialog.Content
          aria-describedby={undefined}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            if (opener instanceof HTMLElement) opener.focus();
          }}
          className="fixed inset-0 z-50 flex flex-col bg-background focus:outline-none"
        >
          <div className="flex items-center justify-between border-b border-line px-4 py-2">
            <Dialog.Title className="font-display text-xl font-bold text-ink">Compare saved dogs</Dialog.Title>
            <Dialog.Close
              aria-label="Close comparison"
              className="grid h-11 w-11 place-items-center rounded-full text-ink hover:bg-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </Dialog.Close>
          </div>

          <div className="flex-1 overflow-auto overscroll-contain pb-8">
            <table className="mx-auto border-separate border-spacing-0 pl-3 pr-1.5 sm:px-4">
              <thead>
                <tr>
                  <td className={LABEL} />
                  {compared.map((dog) => (
                    <th key={dog.id} scope="col" aria-label={dog.name} className={`${CELL} text-left font-normal`}>
                      <div className="relative">
                        <Link
                          href={`/dogs/${dog.slug}`}
                          className="block rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          <span className="relative block aspect-square overflow-hidden rounded-xl bg-soft">
                            <CardPhoto dog={dog} alt="" priority={false} sizes="(max-width: 640px) 45vw, 256px" />
                          </span>
                          <span className="mt-2 block font-display text-lg font-bold leading-tight text-ink">{dog.name}</span>
                        </Link>
                        {compared.length > 2 && (
                          <button
                            type="button"
                            onClick={() => setLeftOut((current) => new Set(current).add(dog.id))}
                            aria-label={`Leave ${dog.name} out`}
                            className="absolute right-0 top-0 grid h-11 w-11 place-items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            <span className="grid h-8 w-8 place-items-center rounded-full bg-surface text-ink shadow-sm">
                              <X className="h-4 w-4" aria-hidden="true" />
                            </span>
                          </button>
                        )}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map(({ label, cells }) => (
                  <tr key={label}>
                    <th scope="row" className={`${LABEL} border-t border-line`}>
                      {label}
                    </th>
                    {cells.map((cell, index) => (
                      <td key={compared[index].id} className={`${CELL} border-t border-line`}>
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
                {compared.some(canAdopt) && (
                  <tr>
                    <td className={`${LABEL} border-t border-line`} />
                    {compared.map((dog) => (
                      <td key={dog.id} className={`${CELL} border-t border-line`}>
                        {canAdopt(dog) && <AdoptLink dog={dog} source="comparison" short className="w-full px-2 text-sm" />}
                      </td>
                    ))}
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
