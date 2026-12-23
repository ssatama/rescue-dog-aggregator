import { FILTER_DEFAULTS } from "@/constants/filters";
import { formatCount } from "@/utils/formatCount";
import { clampDescription } from "@/utils/seoMeta";
import type { Metadata } from "next";
import { Suspense } from "react";
import AgeLandingClient from "../age/AgeLandingClient";
import Layout from "@/components/layout/Layout";
import ServerDogListing from "@/components/dogs/ServerDogListing";
import AgeStructuredData from "@/components/age/AgeStructuredData";
import { getAnimals, getAllMetadata, getAgeStats, getListCounts } from "@/services/serverAnimalsService";
import { AGE_CATEGORIES } from "@/utils/ageData";

export const revalidate = 86400;

const seniorCategory = AGE_CATEGORIES.senior;

export async function generateMetadata(): Promise<Metadata> {
  const ageStats = await getAgeStats();
  const seniorCategoryStat = ageStats?.ageCategories?.find((c: { slug: string }) => c.slug === "senior");
  const count = seniorCategoryStat?.count || 0;

  return {
    title: `${formatCount(count)} Senior Rescue Dogs for Adoption | 8 Years and Older`,
    description: clampDescription(`${formatCount(count)} senior rescue dogs aged 8 or older, from rescue organizations across Europe and the UK. See photos, size and who they can live with.`),
    keywords: seniorCategory.seoKeywords,
    alternates: {
      canonical: "https://www.rescuedogs.me/dogs/senior",
    },
    openGraph: {
      title: `${formatCount(count)} Senior Rescue Dogs for Adoption`,
      description: `${formatCount(count)} dogs aged 8 or older, from rescues across Europe and the UK.`,
      type: "website",
      images: ["/og-image.png"],
    },
    twitter: {
      card: "summary_large_image",
      title: `${count} Senior Rescue Dogs for Adoption`,
      description: `Browse ${count} senior rescue dogs (8+ years)`,
    },
  };
}


export default async function SeniorDogsPage(): Promise<React.JSX.Element> {
  const [initialDogs, metadata, ageStats, counts] = await Promise.all([
    getAnimals({
      age_category: seniorCategory.apiValue,
      age_known: true,
      sort: FILTER_DEFAULTS.SORT,
      limit: 20,
      offset: 0,
    }),
    getAllMetadata(),
    getAgeStats(),
    getListCounts({ age_category: seniorCategory.apiValue }),
  ]);

  const seniorCategoryStat = ageStats?.ageCategories?.find((c: { slug: string }) => c.slug === "senior");
  const totalCount = seniorCategoryStat?.count || 0;

  return (
    <Layout>
      <AgeStructuredData ageCategory={seniorCategory} dogCount={totalCount} />
      <Suspense fallback={<ServerDogListing title={seniorCategory.title} intro={`${seniorCategory.description}.`} dogs={initialDogs} />}>
        <AgeLandingClient
          ageCategory={seniorCategory}
          initialDogs={initialDogs}
          metadata={metadata}
          totalCount={totalCount}
          adoptableOptions={counts?.available_country_options}
        />
      </Suspense>
    </Layout>
  );
}
