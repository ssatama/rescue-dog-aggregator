"use client";

import { useState } from "react";
import { promptInstall, useInstallMethod, type InstallMethod } from "@/lib/installApp";
import { trackAppInstallClicked, type InstallSurface } from "@/lib/analytics";
// A plain import: next/dynamic is preloaded on every page anyway, and a
// missing lazy chunk would throw in render and reload the page (ErrorBoundary)
import InstallInstructions from "./InstallInstructions";

const LABELS: Record<InstallMethod, string> = {
  prompt: "Install app",
  ios: "Add to Home Screen",
  "mac-safari": "Add to Dock",
};

interface InstallAppButtonProps {
  surface: InstallSurface;
  className?: string;
  /** Shown before the label. Props only, no render function: the footer is a
   * server component. */
  icon?: React.ReactNode;
}

/** Installs the site as an app. Renders nothing where that is not possible,
 * including when the site is already running as the installed app. */
export default function InstallAppButton({
  surface,
  className,
  icon,
}: InstallAppButtonProps) {
  const method = useInstallMethod();
  const [stepsOpen, setStepsOpen] = useState(false);

  if (!method) return null;

  const handleClick = () => {
    trackAppInstallClicked(surface, method);
    if (method === "prompt") void promptInstall();
    else setStepsOpen(true);
  };

  return (
    <>
      <button type="button" onClick={handleClick} className={className}>
        {icon}
        {LABELS[method]}
      </button>
      {stepsOpen && method !== "prompt" && (
        <InstallInstructions method={method} onClose={() => setStepsOpen(false)} />
      )}
    </>
  );
}
