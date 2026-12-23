import { formatCount } from "@/utils/formatCount";
import type { Metadata } from "next";
import Layout from "../components/layout/Layout";
import HomeHero from "../components/home/HomeHero";
import AdoptableNowRow from "../components/home/AdoptableNowRow";
import HomeDogRow from "../components/home/HomeDogRow";
import { HOME_ROW_DOGS } from "../constants/layout";
import AgeEntryPoints from "../components/home/AgeEntryPoints";
import RescuesStrip from "../components/home/RescuesStrip";
import GuidesTeaser from "../components/home/GuidesTeaser";
import {
  getAgeStats,
  getAnimals,
  getAnimalsByCuration,
  getStatistics,
} from "../services/serverAnimalsService";
import { getAllGuides } from "../lib/guides";
import { listedFor } from "../utils/dogFacts";
import { forCard } from "../utils/dogPayload";
import { reportError } from "../utils/logger";
import { buildsWithoutApi } from "../utils/serverFetch";

export const revalidate = 21600;

export async function generateMetadata(): Promise<Metadata> {
  let stats: { total_dogs?: number; total_organizations?: number } = {};
  try {
    stats = await getStatistics();
  } catch (e) {
    reportError(e, { context: "metadata_generation", component: "Home" });
  }

  // No invented fallback numbers: this route is ISR-cached for 6 hours, so a made-up
  // "4,500+ dogs" would be served that long. Without live stats, say nothing numeric (#444).
  const totalDogs = stats.total_dogs ?? 0;
  const totalOrgs = stats.total_organizations ?? 0;
  const hasStats = totalDogs > 0 && totalOrgs > 0;

  return {
    title: hasStats
      ? `Find Rescue Dogs | ${formatCount(totalDogs)}+ Dogs Available`
      : "Find Rescue Dogs from Across Europe | rescuedogs.me",
    description: hasStats
      ? `Browse ${formatCount(totalDogs)}+ rescue dogs from ${totalOrgs} European organizations. Filter by breed, size, age and location.`
      : "Browse rescue dogs from verified European organizations. Filter by breed, size, age and location.",
    alternates: {
      canonical: "https://www.rescuedogs.me",
    },
    openGraph: {
      title: "Rescue Dogs for Adoption in Europe and the UK",
      description: hasStats
        ? `${formatCount(totalDogs)}+ dogs from verified rescue organizations across Europe.`
        : "Rescue dogs from verified rescue organizations across Europe.",
      images: ["/og-image.png"],
    },
    twitter: {
      card: "summary_large_image",
      title: "Find Rescue Dogs",
      description: hasStats
        ? `Browse ${formatCount(totalDogs)}+ rescue dogs from ${totalOrgs} European organizations.`
        : "Browse rescue dogs from verified European organizations.",
    },
  };
}

export default async function Home(): Promise<React.JSX.Element> {
  const [statistics, recommended, waitingLongest, ageStats, puppyDogs, seniorDogs, guides] = await Promise.all([
    getStatistics(),
    // Rescues dealt out in turn, so one rescue's latest batch cannot fill the row
    getAnimals({ sort: "recommended", limit: HOME_ROW_DOGS * 2, animal_type: "dog", status: "available" }),
    // Each rescue's longest-listed dog, longest first
    getAnimalsByCuration("longest_waiting", HOME_ROW_DOGS),
    getAgeStats(),
    getAnimals({ sort: "recommended", limit: 1, age_category: "Puppy", age_known: true }),
    getAnimals({ sort: "recommended", limit: 1, age_category: "Senior", age_known: true }),
    getAllGuides(),
  ]);

  // A failed fetch already fails the render (#675). This page is cached for
  // hours, so an API that answers with no dogs or statistics fails it too: ISR
  // keeps serving the last good page, and a Vercel build fails rather than
  // shipping it. Only the GitHub Actions build renders it anyway: a PR must not
  // fail because the API is down.
  if (
    (statistics.total_dogs === 0 || recommended.length === 0 || waitingLongest.length === 0) &&
    !buildsWithoutApi()
  ) {
    throw new Error("Home: no dogs or statistics came back from the API");
  }

  const rescues = statistics.organizations ?? [];
  const age = (slug: string): number =>
    ageStats.ageCategories.find((category) => category.slug === slug)?.count ?? 0;
  const lookingForHomes = recommended.slice(0, HOME_ROW_DOGS);
  const heroDog = recommended.slice(HOME_ROW_DOGS).find((dog) => dog.slug && dog.primary_image_url && dog.dog_profiler_data?.tagline);

  return (
    <Layout>
      <HomeHero
        totalDogs={statistics.total_dogs}
        totalRescues={statistics.total_organizations}
        dog={heroDog && { ...forCard(heroDog), llm_tagline: heroDog.dog_profiler_data?.tagline }}
      />
      <div className="mx-auto grid max-w-7xl gap-10 pt-2 sm:gap-12 sm:px-2 lg:px-4">
        <HomeDogRow
          id="home-dogs"
          title="Dogs looking for homes"
          meta={statistics.total_dogs > 0 ? `${formatCount(statistics.total_dogs)} listed now` : null}
          href="/dogs"
          linkLabel="See all"
          dogs={lookingForHomes.map(forCard)}
          priority
        />
        <AdoptableNowRow rescues={rescues} shown={[...(heroDog ? [heroDog] : []), ...lookingForHomes].map((dog) => dog.id)} />
        <HomeDogRow
          id="home-waiting"
          title="Waiting longest"
          href="/dogs?sort=oldest"
          linkLabel="See all"
          dogs={waitingLongest.map(forCard)}
          notes={waitingLongest.map((dog) => listedFor(dog.created_at))}
        />
        <AgeEntryPoints puppies={age("puppies")} seniors={age("senior")} puppy={puppyDogs.map(forCard)[0]} senior={seniorDogs.map(forCard)[0]} />
        <GuidesTeaser
          guides={guides.map(({ slug, frontmatter }) => ({
            slug,
            title: frontmatter.title,
            description: frontmatter.description,
            readTime: frontmatter.readTime,
          }))}
        />
        <RescuesStrip rescues={rescues} />
      </div>
    </Layout>
  );
}
