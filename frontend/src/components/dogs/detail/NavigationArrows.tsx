import React from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { cn } from "@/lib/utils";

export interface NavigationArrowsProps {
  onPrev: () => void;
  onNext: () => void;
  hasPrev: boolean;
  hasNext: boolean;
  isLoading?: boolean;
}

/**
 * Previous and next dog, at the edges of the screen. Square tiles that name the
 * dog, so they don't read as a second set of the gallery's round photo arrows.
 * The words need the side margin of a wide screen; on
 * anything narrower only the tile fits clear of the photo (#489).
 */
const NavigationArrows: React.FC<NavigationArrowsProps> = ({
  onPrev,
  onNext,
  hasPrev,
  hasNext,
  isLoading = false,
}) => {
  const arrow = (direction: "prev" | "next") => {
    const prev = direction === "prev";
    const Arrow = prev ? ArrowLeft : ArrowRight;
    return (
      <button
        type="button"
        data-testid={`nav-arrow-${direction}`}
        onClick={prev ? onPrev : onNext}
        disabled={isLoading}
        aria-label={prev ? "Previous dog" : "Next dog"}
        title={`Go to ${prev ? "previous" : "next"} dog (or use ${prev ? "left" : "right"} arrow key)`}
        className={cn(
          "fixed top-1/2 z-50 hidden min-h-12 min-w-12 -translate-y-1/2 items-center justify-center gap-2 rounded-lg border border-line bg-surface text-sm font-semibold text-ink transition-colors hover:bg-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50 md:flex min-[1400px]:px-3",
          prev ? "left-2" : "right-2 flex-row-reverse",
        )}
      >
        <Arrow className="h-5 w-5" aria-hidden="true" />
        <span className="hidden min-[1400px]:inline">{prev ? "Previous dog" : "Next dog"}</span>
      </button>
    );
  };

  return (
    <>
      {hasPrev && arrow("prev")}
      {hasNext && arrow("next")}
    </>
  );
};

export default NavigationArrows;
