import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { CardPhoto } from "../dogs/DogCard";
import { IMAGE_SIZES } from "@/constants/imageSizes";
import { formatCount } from "@/utils/formatCount";
import type { Dog } from "@/types/dog";

interface AgeEntryPointsProps {
  /** Dogs with a known age only: these pages promise one. */
  puppies: number;
  seniors: number;
  /** A puppy and a senior to show on the tiles */
  puppy?: Dog;
  senior?: Dog;
  /** Link an age even with no count (a hub whose stats failed), leaving the count out */
  keepEmpty?: boolean;
}

export default function AgeEntryPoints({ puppies, seniors, puppy, senior, keepEmpty = false }: AgeEntryPointsProps): React.JSX.Element | null {
  const entries = [
    { title: "Puppies", note: "Under a year old", count: puppies, dog: puppy, href: "/dogs/puppies" },
    { title: "Seniors", note: "Calm company, often overlooked", count: seniors, dog: senior, href: "/dogs/senior" },
  ].filter((entry) => keepEmpty || entry.count > 0);
  if (entries.length === 0) return null;

  return (
    <nav aria-label="Browse by age" className="grid gap-3 sm:grid-cols-2 sm:gap-4">
      {entries.map((entry) => (
        <Link
          key={entry.href}
          href={entry.href}
          className="group flex items-center gap-4 rounded-2xl border border-line bg-surface p-4 transition-colors hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:p-5"
        >
          {entry.dog && (
            <span className="relative h-20 w-20 shrink-0 overflow-hidden rounded-xl bg-soft">
              <CardPhoto dog={entry.dog} alt="" priority={false} sizes={IMAGE_SIZES.THUMBNAIL} />
            </span>
          )}
          <span className="min-w-0 flex-1">
            <span className="block font-display text-lg font-bold text-ink sm:text-xl">{entry.title}</span>
            <span className="block text-sm text-subtle">
              {entry.count > 0 && `${formatCount(entry.count)} dogs · `}
              {entry.note}
            </span>
          </span>
          <ArrowRight className="h-5 w-5 shrink-0 text-subtle transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
        </Link>
      ))}
    </nav>
  );
}
