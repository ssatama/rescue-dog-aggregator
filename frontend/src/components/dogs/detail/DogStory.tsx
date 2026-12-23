import React from "react";
import type { Dog } from "@/types/dog";
import { dogStory } from "@/utils/dogStory";
import DogDescription from "../DogDescription";

function TextRow({ label, items }: { label: string; items: string[] }): React.ReactElement | null {
  if (items.length === 0) return null;
  const list = items.join(items.some((item) => item.includes(",")) ? "; " : ", ");
  return (
    <div>
      <dt className="text-sm font-semibold text-subtle">{label}</dt>
      <dd className="text-ink">{list[0].toUpperCase() + list.slice(1)}</dd>
    </div>
  );
}

/**
 * The dog in words: the description, the quirk, then character and likes as
 * plain text. One story, used by the dog page and swipe's details (#831).
 * The best quirk is the tagline above the story; one still unsaid here is
 * often a fault ("barks when left alone"), so it doesn't lead.
 */
export default function DogStory({ dog }: { dog: Dog }): React.ReactElement | null {
  const { quirk, description, traits, likes } = dogStory(dog);
  if (!quirk && !description && traits.length === 0 && likes.length === 0) return null;
  return (
    <section aria-label={`About ${dog.name}`} data-testid="about-section" className="grid max-w-prose gap-4">
      <h2 className="font-display text-2xl font-semibold text-ink">About {dog.name}</h2>
      {description && <DogDescription key={dog.id} description={description} />}
      {quirk && (
        <p className="leading-relaxed text-ink" data-testid="dog-quirk">
          {quirk}
        </p>
      )}
      {(traits.length > 0 || likes.length > 0) && (
        <dl className="grid gap-3">
          <TextRow label="Character" items={traits} />
          <TextRow label="Likes" items={likes} />
        </dl>
      )}
    </section>
  );
}
