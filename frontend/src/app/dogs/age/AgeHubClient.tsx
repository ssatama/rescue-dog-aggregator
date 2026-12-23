import Link from "next/link";
import { ArrowRight } from "lucide-react";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import HomeDogRow from "@/components/home/HomeDogRow";
import { formatCount } from "@/utils/formatCount";
import type { AgeHubClientProps } from "@/types/pageComponents";

/** /dogs/age (#502, #842): some dogs from each of the two age pages. */
export default function AgeHubClient({ initialStats, puppies, seniors }: AgeHubClientProps) {
  const meta = (slug: string, note: string): string => {
    const count = initialStats?.ageCategories?.find((s) => s.slug?.toLowerCase() === slug)?.count ?? 0;
    return count > 0 ? `${formatCount(count)} ${note}` : note;
  };

  return (
    <div className="mx-auto max-w-7xl py-6 lg:py-8">
      <Breadcrumbs
        items={[
          { name: "Home", url: "/" },
          { name: "Dogs", url: "/dogs" },
          { name: "By Age" },
        ]}
      />

      <h1 className="font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">Puppies and senior dogs</h1>

      <div className="mt-5 grid gap-10 sm:gap-12">
        <HomeDogRow
          id="hub-puppies"
          title="Puppies"
          meta={meta("puppies", "under a year old")}
          href="/dogs/puppies"
          linkLabel="All puppies"
          dogs={puppies}
          priority
          listContext="age-hub"
        />
        <HomeDogRow
          id="hub-seniors"
          title="Seniors"
          meta={meta("senior", "aged 8 or older")}
          href="/dogs/senior"
          linkLabel="All seniors"
          dogs={seniors}
          listContext="age-hub"
        />
      </div>

      <Link
        href="/dogs"
        className="mt-8 inline-flex items-center gap-1.5 text-sm font-semibold text-orange-700 underline-offset-4 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:text-orange-400"
      >
        Browse dogs of every age
        <ArrowRight className="h-4 w-4" aria-hidden="true" />
      </Link>
    </div>
  );
}
