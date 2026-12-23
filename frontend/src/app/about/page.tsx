import type { Metadata } from "next";
import Layout from "../../components/layout/Layout";
import Breadcrumbs from "../../components/ui/Breadcrumbs";
import { PersonSchema } from "../../components/seo";
import HarleyStory from "../../components/about/HarleyStory";
import EuropeMap from "../../components/about/EuropeMap";
import ContactSection from "../../components/about/ContactSection";

export const metadata: Metadata = {
  title: "About Us | European Rescue Dog Platform - Rescue Dogs",
  description:
    "This site started with one dog, Harley, who was hard to find on cluttered rescue pages. It lists dogs from rescues in the UK and Europe.",
  alternates: {
    canonical: "https://www.rescuedogs.me/about",
  },
  openGraph: {
    title: "About Rescue Dog Aggregator",
    description:
      "This site started with one dog, Harley, who was hard to find on cluttered rescue pages. It lists dogs from rescues in the UK and Europe.",
    type: "website",
    siteName: "Rescue Dog Aggregator",
  },
  twitter: {
    card: "summary",
    title: "About Rescue Dog Aggregator",
    description:
      "This site started with one dog, Harley, who was hard to find on cluttered rescue pages. It lists dogs from rescues in the UK and Europe.",
  },
};

export default function AboutPage(): React.JSX.Element {
  const breadcrumbItems = [{ name: "Home", url: "/" }, { name: "About" }];

  return (
    <Layout>
      <PersonSchema
        name="Sampo Satama"
        jobTitle="Founder"
        organization={{ name: "Rescue Dog Aggregator", url: "https://www.rescuedogs.me" }}
        sameAs={[
          "https://www.linkedin.com/in/sampo-satama-data-scientist/",
          "https://github.com/ssatama",
        ]}
      />
      <div className="mx-auto max-w-3xl py-6 lg:py-8">
        <Breadcrumbs items={breadcrumbItems} />

        <h1 className="font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">
          About Rescue Dog Aggregator
        </h1>

        <div className="mt-6 space-y-14">
          <HarleyStory />

          <EuropeMap />

          <ContactSection />
        </div>
      </div>
    </Layout>
  );
}
