"use client";

import dynamic from "next/dynamic";

/**
 * The 404's row of dogs. Next ships the 404 with every route, so the row and its
 * dog cards load only when a 404 is shown: imported directly they added 140 KB
 * of script to pages without a dog on them (#842).
 */
const NotFoundDogs = dynamic(() => import("./WaitingLongestRow"), {
  ssr: false,
  // As tall as the row's own placeholder, so the footer doesn't jump
  loading: () => <div className="min-h-screen" />,
});

export default NotFoundDogs;
