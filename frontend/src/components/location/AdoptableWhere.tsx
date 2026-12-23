"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { useVisitorLocation } from "@/lib/visitorLocation";
import { getAnimals } from "@/services/animalsService";
import { isAdoptableTo } from "@/utils/adoptability";
import { normalizeCountryCode, countryInSentence } from "@/utils/countryNames";
import { joinNames, NAMED_COUNTRIES_MAX } from "@/utils/rescueReach";
import type { Dog } from "@/types/dog";

const LINK_TEXT = "Dogs adoptable to you";

/** One question per country, however many of these lines a page has */
const asked = new Map<string, Promise<boolean>>();

function hasDogs(country: string): Promise<boolean> {
  const answer =
    asked.get(country) ??
    getAnimals({ available_to_country: country, limit: 1 })
      .then((dogs) => dogs.length > 0)
      .catch(() => {
        // The line stands without its link; the next dog page asks again
        asked.delete(country);
        return false;
      });
  asked.set(country, answer);
  return answer;
}

/** The API's spelling of `country` when some dog is adoptable there, else null */
function useCountryWithDogs(country: string | null): string | null {
  const [found, setFound] = useState<string | null>(null);
  // Rescues are configured with "UK", which the API matches literally
  const value = country && (normalizeCountryCode(country) === "GB" ? "UK" : country);
  useEffect(() => {
    if (!value) return;
    let current = true;
    void hasDogs(value).then((some) => current && some && setFound(value));
    return () => {
      current = false;
    };
  }, [value]);
  return found === value ? found : null;
}

/**
 * Where the dog's rescue adopts out to (#833), so a visitor learns it at the
 * adopt button and not at the rescue. The page is cached for everyone: it
 * starts with the countries, and the words change once the visitor's country
 * is known. An unseen ::before with the longest wording holds the height, so
 * the link keeps the line's own weight: a bolder one can wrap a row later.
 */
export default function AdoptableWhere({
  dog,
  className,
}: {
  dog: Pick<Dog, "organization">;
  className?: string;
}): React.JSX.Element | null {
  const { country } = useVisitorLocation();
  const codes = [...new Set((dog.organization?.ships_to ?? []).map(normalizeCountryCode).filter(Boolean))];
  const here = isAdoptableTo(dog, country);
  const elsewhere = country !== null && codes.length > 0 && !here;
  const target = useCountryWithDogs(elsewhere ? country : null);
  if (codes.length === 0) return null;

  const many = codes.length > NAMED_COUNTRIES_MAX;
  const names = many ? `${codes.length} countries` : joinNames(codes.map(countryInSentence).sort((a, b) => a.localeCompare(b, "en")));
  const only = codes.length === 1 ? `Adoptable in ${names} only` : `Adoptable only in ${names}`;

  return (
    <p
      data-testid="adoptable-where"
      data-longest={many ? "" : `${only} · ${LINK_TEXT}`}
      className={cn(
        "text-sm text-subtle before:invisible before:col-start-1 before:row-start-1 before:content-[attr(data-longest)]",
        className,
      )}
    >
      <span className="col-start-1 row-start-1">
        {here ? (
          <span className="font-semibold text-good">
            <span aria-hidden="true">✓</span> Adoptable to you in {countryInSentence(country)}
          </span>
        ) : elsewhere ? (
          <>
            {many ? `Adoptable in ${names}, but not in ${countryInSentence(country)}` : only}
            {target && (
              <>
                {" · "}
                <Link
                  href={`/dogs?available_country=${encodeURIComponent(target)}`}
                  className="text-ink underline decoration-line underline-offset-2 hover:text-orange-700"
                >
                  {LINK_TEXT}
                </Link>
              </>
            )}
          </>
        ) : (
          `Adoptable in ${names}`
        )}
      </span>
    </p>
  );
}
