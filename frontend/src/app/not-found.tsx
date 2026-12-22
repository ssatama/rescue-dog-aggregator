import type { Metadata } from "next";
import Layout from "@/components/layout/Layout";
import WayBack from "@/components/ui/WayBack";

// Next injects <meta name="robots" content="noindex"> on every 404. Without this the
// root layout's `robots: { index: true }` added a contradictory "index, follow" (#441).
export const metadata: Metadata = {
  title: "Page Not Found",
  robots: { index: false, follow: true },
};

/**
 * Branded 404 (#456): the site's one way-back pattern.
 *
 * Never fetch here. Next renders this file as part of every route, so its
 * fetches put their cache tags and window on those pages. A "recently listed"
 * row (#503) gave dog pages the "animals" tag and a 6-hour window: every scrape
 * expired all of them, the largest share of the site's ISR writes.
 */
export default function NotFound() {
  return (
    <Layout>
      <WayBack
        eyebrow="404"
        title="We couldn't find that page"
        message="The link may be old, or the dog it pointed to may no longer be listed. Plenty more are still waiting."
      />
    </Layout>
  );
}
