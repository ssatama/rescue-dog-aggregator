"use client";

import Link from "next/link";
import { CardPhoto } from "../dogs/DogCard";
import { IMAGE_SIZES } from "@/constants/imageSizes";
import { trackDogCardClicked } from "@/lib/analytics";
import type { Dog } from "@/types/dog";

/** One dog beside the home search, on desktop only (#835). */
export default function HeroDog({ dog }: { dog: Dog }): React.JSX.Element {
  return (
    <Link
      href={`/dogs/${dog.slug}`}
      onClick={() => trackDogCardClicked(String(dog.id), 0, "home-hero")}
      className="hidden w-80 shrink-0 flex-col overflow-hidden rounded-2xl border border-line bg-surface transition-shadow hover:shadow-card focus:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:flex"
      data-testid="home-hero-dog"
    >
      <span className="relative block flex-1 overflow-hidden bg-soft">
        {/* Lazy, so a phone, where it is hidden, never loads it */}
        <CardPhoto dog={dog} alt="" priority={false} sizes={IMAGE_SIZES.HERO_DOG} />
      </span>
      <span className="block px-4 py-3">
        <span className="block font-display text-lg font-bold leading-tight text-ink">{dog.name}</span>
        {dog.llm_tagline && <span className="line-clamp-1 text-sm text-subtle">{dog.llm_tagline}</span>}
      </span>
    </Link>
  );
}
