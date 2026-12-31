"use client";

import { SpeedInsights as VercelSpeedInsights } from "@vercel/speed-insights/next";
import { withoutSearchText } from "@/lib/searchText";

export default function SpeedInsights(): React.ReactElement | null {
  const isProduction = process.env.NODE_ENV === "production";
  const isVercelEnvironment =
    process.env.VERCEL_ENV === "production" ||
    process.env.VERCEL_ENV === "preview";

  if (!isProduction && !isVercelEnvironment) {
    return null;
  }

  return <VercelSpeedInsights beforeSend={withoutSearchText} />;
}
