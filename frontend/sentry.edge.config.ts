// This file configures the initialization of Sentry for edge features (middleware, edge routes, and so on).
// The config you add here will be used whenever one of the edge features is loaded.
// Note that this config is unrelated to the Vercel Edge Runtime and is also required when running locally.
// https://docs.sentry.io/platforms/javascript/guides/nextjs/

import * as Sentry from "@sentry/nextjs";
import { SENTRY_DATA_COLLECTION } from "@/lib/monitoring/sentryDataCollection";
import { withoutSearchText } from "@/lib/searchText";

// Determine environment
const environment = process.env.VERCEL_ENV || process.env.NODE_ENV || "development";
const isDevelopment = environment === "development";
const isProduction = environment === "production";

// ONLY initialize Sentry in production
if (isProduction) {
  Sentry.init({
    dsn: process.env.SENTRY_DSN || process.env.NEXT_PUBLIC_SENTRY_DSN,

    // Environment configuration
    environment,

    // Release tracking
    release: process.env.SENTRY_RELEASE || process.env.VERCEL_GIT_COMMIT_SHA || "unknown",

    // Performance monitoring - 10% sampling to reduce span volume
    tracesSampleRate: 0.1,

    // Session replay not applicable on edge - explicitly set to 0
    replaysSessionSampleRate: 0,
    replaysOnErrorSampleRate: 0,

    // No user info, IP, cookies or bodies (v10's sendDefaultPii: false)
    dataCollection: SENTRY_DATA_COLLECTION,

    // Breadcrumb configuration
    maxBreadcrumbs: 50,

    // Debug mode disabled (non-debug bundle in use)
    // debug: isDevelopment,

    // Ignore certain errors
    ignoreErrors: [
      "ResizeObserver loop limit exceeded",
      "Non-Error promise rejection captured",
    ],

    // Data scrubbing
    beforeSend(event, hint) {
      // In development, always send events
      if (isDevelopment) {
        return event;
      }

      // Add edge context
      event.contexts = {
        ...event.contexts,
        runtime: {
          name: "edge",
        },
      };

      // Add edge tags
      event.tags = {
        ...event.tags,
        "edge.region": process.env.VERCEL_REGION || "unknown",
        "deployment.type": process.env.VERCEL ? "vercel" : "local",
      };

      return withoutSearchText(event);
    },
    beforeSendSpan: (span) => withoutSearchText(span),

    // Set initial scope
    initialScope: {
      tags: {
        component: "edge",
        runtime: "edge",
      },
    },
  });
} else {
  console.log(`Sentry disabled for ${environment} environment - only enabled in production`);
}