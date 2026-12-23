"use client";

import React, { useState } from "react";
import { cn } from "@/lib/utils";
import { sanitizeHtml, stripHtml } from "../../utils/security";

/** Profiles run to 400 characters; only a rescue's own long text is collapsed */
const COLLAPSE_OVER = 900;

/** The whole text is always in the page: collapsing only clips it. */
export default function DogDescription({ description }: { description: string }): React.ReactElement {
  const [expanded, setExpanded] = useState(false);
  const long = stripHtml(description).length > COLLAPSE_OVER;

  return (
    <div>
      <div
        data-testid="description-content"
        className={cn(
          "text-base leading-relaxed text-ink [&_a]:underline [&_p+p]:mt-3",
          long && !expanded && "line-clamp-[12]",
        )}
        dangerouslySetInnerHTML={{ __html: sanitizeHtml(description) }}
      />
      {long && (
        <button
          type="button"
          onClick={() => setExpanded(!expanded)}
          aria-expanded={expanded}
          className="mt-1 inline-flex min-h-11 items-center rounded text-sm font-medium text-orange-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:text-orange-400"
        >
          {expanded ? "Show less" : "Read the rest"}
        </button>
      )}
    </div>
  );
}
