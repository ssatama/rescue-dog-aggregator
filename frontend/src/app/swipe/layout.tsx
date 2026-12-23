import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Swipe Through Rescue Dogs | Rescue Dog Aggregator",
  description:
    "Rescue dogs from across Europe and the UK, one at a time. Swipe for the next dog, tap the heart to save one.",
  robots: { index: false, follow: true },
  openGraph: {
    title: "Swipe Through Rescue Dogs",
    description:
      "Rescue dogs from across Europe and the UK, one at a time.",
    images: ["/swipe-og-image.png"],
  },
};

export default function SwipeLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <div className="min-h-screen bg-[#FDFBF7] dark:bg-gray-950">{children}</div>;
}
