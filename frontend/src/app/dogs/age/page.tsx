import { formatCount } from "@/utils/formatCount";
import type { Metadata } from "next";
import AgeHubClient from "./AgeHubClient";
import Layout from "@/components/layout/Layout";
import AgeStructuredData from "@/components/age/AgeStructuredData";
import { getAgeStats, getAnimals } from "@/services/serverAnimalsService";
import { HOME_ROW_DOGS } from "@/constants/layout";
import { forCard } from "@/utils/dogPayload";

export const revalidate = 604800;

export async function generateMetadata(): Promise<Metadata> {
  const stats = await getAgeStats();
  const totalDogs = stats?.total || 1200;
  const puppyCount = stats?.ageCategories?.find((c: { slug: string }) => c.slug === "puppies")?.count || 600;
  const seniorCount = stats?.ageCategories?.find((c: { slug: string }) => c.slug === "senior")?.count || 500;

  return {
    title: `Rescue Dogs by Age | ${formatCount(puppyCount)} Puppies & ${formatCount(seniorCount)} Seniors`,
    description: `${formatCount(puppyCount)} rescue puppies under a year old and ${formatCount(seniorCount)} senior dogs aged 8 or older, from rescues across Europe and the UK.`,
    keywords:
      "rescue puppies, senior rescue dogs, adopt puppy, adopt senior dog, older dogs for adoption, young rescue dogs",
    alternates: {
      canonical: "https://www.rescuedogs.me/dogs/age",
    },
    openGraph: {
      title: "Rescue Dogs by Age",
      description: `${formatCount(puppyCount)} puppies and ${formatCount(seniorCount)} senior dogs listed by rescues now`,
      type: "website",
      images: ["/og-image.png"],
    },
  };
}

export default async function AgeHubPage(): Promise<React.JSX.Element> {
  const [ageStats, puppies, seniors] = await Promise.all([
    getAgeStats(),
    getAnimals({ sort: "recommended", limit: HOME_ROW_DOGS, age_category: "Puppy", age_known: true }),
    getAnimals({ sort: "recommended", limit: HOME_ROW_DOGS, age_category: "Senior", age_known: true }),
  ]);

  return (
    <Layout>
      <AgeStructuredData stats={ageStats} pageType="index" />
      <AgeHubClient initialStats={ageStats} puppies={puppies.map(forCard)} seniors={seniors.map(forCard)} />
    </Layout>
  );
}
