import { getAllGuides, getGuideDogs } from "@/lib/guides";
import { GuideCard } from "@/components/guides/GuideCard";
import { BreadcrumbSchema } from "@/components/seo";
import Layout from "@/components/layout/Layout";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import type { Metadata } from "next";

// The cards show real listed dogs, which change daily
export const revalidate = 86400;

const collectionSchema = {
  "@context": "https://schema.org",
  "@type": "CollectionPage",
  name: "Adoption Guides",
  description:
    "Guides to adopting a rescue dog in the UK or Europe: the law, the costs and the first months.",
  url: "https://www.rescuedogs.me/guides",
};

export const metadata: Metadata = {
  title: "Adoption Guides | Rescue Dog Aggregator",
  description:
    "Guides to adopting a rescue dog from Europe: first-time owner preparation, costs and budgets, and the rules and logistics of bringing a dog home.",
  alternates: {
    canonical: "https://www.rescuedogs.me/guides",
  },
  openGraph: {
    title: "Adoption Guides",
    description:
      "What the law asks, what it costs, and what the first months are like when you adopt a rescue dog in the UK or Europe.",
    images: ["/og-image.png"],
  },
  twitter: {
    card: "summary_large_image",
    title: "Adoption Guides",
    description:
      "What the law asks, what it costs, and what the first months are like when you adopt a rescue dog in the UK or Europe.",
  },
};

export default async function GuidesPage() {
  const guides = await getAllGuides();
  const cards = await Promise.all(
    guides.map(async ({ slug, frontmatter }) => ({ slug, frontmatter, dogs: await getGuideDogs(frontmatter) })),
  );

  return (
    <Layout>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(collectionSchema).replace(/</g, "\\u003c") }}
      />
      <BreadcrumbSchema
        items={[
          { name: "Home", url: "/" },
          { name: "Guides" },
        ]}
      />

      <div className="mx-auto max-w-7xl py-6 lg:py-8">
        {/* BreadcrumbSchema above is this page's BreadcrumbList */}
        <Breadcrumbs items={[{ name: "Home", url: "/" }, { name: "Guides" }]} schema={false} />

        <h1 className="font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">Adoption guides</h1>
        <p className="mt-2 max-w-2xl text-base text-subtle">
          What the law asks, what it costs, and what the first months are like when you adopt a rescue dog in the UK or
          Europe.
        </p>

        <ul className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3 lg:gap-6">
          {cards.map((guide) => (
            <li key={guide.slug}>
              <GuideCard guide={guide} />
            </li>
          ))}
        </ul>
      </div>
    </Layout>
  );
}
