import React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { formatCount } from "@/utils/formatCount";
import { rescueReach } from "@/utils/rescueReach";
import RescueLogo from "./RescueLogo";
import type { Dog } from "@/types/dog";

/** The rescue at the end of a dog's page: who, where, how many dogs. Its own page has the rest (#832). */
export default function RescueLine({
  organization,
}: {
  organization: NonNullable<Dog["organization"]> & { logo_url?: string | null; total_dogs?: number };
}): React.ReactElement | null {
  const { name, slug, total_dogs: total = 0 } = organization;
  if (!name || !slug) return null;
  const { basedIn } = rescueReach(organization);
  return (
    <Link
      href={`/organizations/${slug}`}
      className="group flex items-center gap-4 rounded-2xl border border-line bg-surface p-4 transition-colors hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      data-testid="rescue-line"
    >
      <RescueLogo name={name} logoUrl={organization.logo_url} className="h-12 w-12" />
      <span className="min-w-0 flex-1">
        <span className="block truncate font-display text-lg font-bold text-ink">{name}</span>
        <span className="block text-sm text-subtle">
          {[basedIn, total > 0 && `${formatCount(total)} ${total === 1 ? "dog" : "dogs"} listed`].filter(Boolean).join(" · ")}
        </span>
      </span>
      <ArrowRight className="h-5 w-5 shrink-0 text-subtle transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
    </Link>
  );
}
