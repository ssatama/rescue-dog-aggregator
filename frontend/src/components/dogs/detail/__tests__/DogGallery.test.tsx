import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import "@testing-library/jest-dom";
import DogGallery from "../DogGallery";
import { trackGalleryPhotoViewed } from "@/lib/analytics";
import { reportError } from "@/utils/logger";
import type { DogImage } from "@/types/dog";

jest.mock("@/lib/analytics", () => ({
  trackGalleryPhotoViewed: jest.fn(),
}));
jest.mock("@/utils/logger", () => ({
  reportError: jest.fn(),
}));

const CDN = "https://images.rescuedogs.me/rescue_dogs/test";
const photos = (n: number): DogImage[] =>
  Array.from({ length: n }, (_, i) => ({ url: `${CDN}/p${i + 1}.jpg`, width: 1200, height: 900 }));

function renderGallery(images: DogImage[]) {
  return render(<DogGallery dogId={7} dogName="Dolly" images={images} />);
}

describe("DogGallery", () => {
  beforeEach(() => jest.clearAllMocks());

  it("shows a single photo without any gallery chrome", () => {
    renderGallery(photos(1));

    expect(screen.getByAltText("Dolly")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Next photo" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("gallery-thumbs")).not.toBeInTheDocument();
    expect(screen.queryByTestId("gallery-dots")).not.toBeInTheDocument();
    expect(screen.getByTestId("dog-gallery")).not.toHaveAttribute("aria-roledescription");
  });

  it("renders nothing without photos", () => {
    const { container } = renderGallery([]);
    expect(container).toBeEmptyDOMElement();
  });

  it("steps through photos with the arrows and announces the position", () => {
    renderGallery(photos(4));
    const prev = screen.getByRole("button", { name: "Previous photo" });
    const next = screen.getByRole("button", { name: "Next photo" });

    expect(screen.getByText("1 / 4")).toBeInTheDocument();
    expect(prev).toHaveAttribute("aria-disabled", "true");

    fireEvent.click(next);
    expect(screen.getByText("2 / 4")).toBeInTheDocument();
    expect(screen.getByText("2 / 4").closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
    expect(prev).not.toHaveAttribute("aria-disabled");
  });

  it("moves with the arrow, Home and End keys", () => {
    renderGallery(photos(5));
    const gallery = screen.getByTestId("dog-gallery");

    fireEvent.keyDown(gallery, { key: "End" });
    expect(screen.getByText("5 / 5")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next photo" })).toHaveAttribute("aria-disabled", "true");

    fireEvent.keyDown(gallery, { key: "ArrowLeft" });
    expect(screen.getByText("4 / 5")).toBeInTheDocument();

    fireEvent.keyDown(gallery, { key: "Home" });
    expect(screen.getByText("1 / 5")).toBeInTheDocument();
  });

  it("shows at most six thumbnails, the last one counting the rest", () => {
    renderGallery(photos(11));
    const thumbs = within(screen.getByTestId("gallery-thumbs")).getAllByRole("button");

    expect(thumbs).toHaveLength(6);
    expect(thumbs[5]).toHaveAccessibleName("View all 11 photos full screen");
    expect(thumbs[5]).toHaveTextContent("+6");

    fireEvent.click(thumbs[2]);
    expect(thumbs[2]).toHaveAttribute("aria-current", "true");
    expect(screen.getByText("3 / 11")).toBeInTheDocument();
  });

  it("never draws a photo larger than its stored size", () => {
    renderGallery([{ url: `${CDN}/tiny.jpg`, width: 300, height: 300 }]);

    const box = screen.getByTestId("gallery-photo-box");
    expect(box).toHaveStyle({ maxWidth: "300px", maxHeight: "300px" });
    expect(within(box).getByRole("img")).toHaveClass("object-contain");
  });

  it("uses object-scale-down for a photo without a stored size", () => {
    renderGallery([{ url: `${CDN}/hero.jpg` }]);

    const box = screen.getByTestId("gallery-photo-box");
    expect(box).not.toHaveAttribute("style");
    expect(within(box).getByRole("img")).toHaveClass("object-scale-down");
  });

  it("reports each photo view once, after the frame settles", () => {
    jest.useFakeTimers();
    try {
      renderGallery(photos(3));
      const next = screen.getByRole("button", { name: "Next photo" });

      fireEvent.click(next);
      fireEvent.click(next);
      act(() => jest.advanceTimersByTime(500));
      // Photo 2 was passed on the way to photo 3, so only photo 3 counts
      expect(trackGalleryPhotoViewed).toHaveBeenCalledTimes(1);
      expect(trackGalleryPhotoViewed).toHaveBeenCalledWith(7, 2, 3);

      fireEvent.click(screen.getByRole("button", { name: "Previous photo" }));
      fireEvent.click(next);
      act(() => jest.advanceTimersByTime(500));
      expect(trackGalleryPhotoViewed).toHaveBeenCalledTimes(1);
    } finally {
      jest.useRealTimers();
    }
  });

  it("opens full screen on the clicked photo and moves one photo per key press", () => {
    renderGallery(photos(4));

    fireEvent.click(screen.getByRole("button", { name: "View photo 1 of Dolly full screen" }));
    const dialog = screen.getByRole("dialog", { name: "Photos of Dolly" });
    expect(within(dialog).getByAltText("Dolly, photo 1 of 4")).toBeInTheDocument();

    fireEvent.keyDown(dialog, { key: "ArrowRight" });
    expect(within(dialog).getByAltText("Dolly, photo 2 of 4")).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Close full screen" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText("2 / 4")).toBeInTheDocument();
  });

  it("keeps the target photo while its smooth scroll passes the others", () => {
    renderGallery(photos(3));
    const track = screen.getByTestId("dog-gallery").querySelector(".snap-x") as HTMLDivElement;
    let left = 0;
    Object.defineProperty(track, "clientWidth", { value: 400 });
    Object.defineProperty(track, "scrollLeft", { get: () => left });
    track.scrollTo = jest.fn();

    fireEvent.click(screen.getByRole("button", { name: "Next photo" }));
    // Mid-way the frame is nearer photo 1; the counter must not go back
    left = 150;
    fireEvent.scroll(track);
    expect(screen.getByText("2 / 3")).toBeInTheDocument();

    // A second click during the scroll still moves on from photo 2
    fireEvent.click(screen.getByRole("button", { name: "Next photo" }));
    expect(screen.getByText("3 / 3")).toBeInTheDocument();

    left = 800;
    fireEvent.scroll(track);
    expect(screen.getByText("3 / 3")).toBeInTheDocument();

    // After arriving, a swipe updates it again
    left = 400;
    fireEvent.scroll(track);
    expect(screen.getByText("2 / 3")).toBeInTheDocument();
  });

  it("changes photo in full screen without scrolling the page frame behind it", () => {
    renderGallery(photos(3));
    const track = screen.getByTestId("dog-gallery").querySelector(".snap-x") as HTMLDivElement;
    track.scrollTo = jest.fn();

    fireEvent.click(screen.getByRole("button", { name: "View photo 1 of Dolly full screen" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.keyDown(dialog, { key: "ArrowRight" });
    fireEvent.keyDown(dialog, { key: "ArrowRight" });

    expect(within(dialog).getByAltText("Dolly, photo 3 of 3")).toBeInTheDocument();
    expect(track.scrollTo).not.toHaveBeenCalled();
  });

  it("keeps arrow keys from the page while a single photo is full screen", () => {
    renderGallery(photos(1));
    const gallery = screen.getByTestId("dog-gallery");

    // Closed: the page's prev/next-dog keys still work
    expect(fireEvent.keyDown(gallery, { key: "ArrowRight" })).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "View photo 1 of Dolly full screen" }));
    expect(fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowRight" })).toBe(false);
  });

  it("moves keyboard focus with the photo, so Enter opens the one shown", () => {
    renderGallery(photos(3));
    const first = screen.getByRole("button", { name: "View photo 1 of Dolly full screen" });
    first.focus();

    fireEvent.keyDown(first, { key: "ArrowRight" });
    const second = screen.getByRole("button", { name: "View photo 2 of Dolly full screen" });
    expect(second).toHaveFocus();
    expect(second).toHaveAttribute("tabindex", "0");
  });

  describe("swiping past the first or last photo", () => {
    const swipe = (el: Element, dx: number, dy = 0) => {
      fireEvent.touchStart(el, { touches: [{ clientX: 200, clientY: 100 }] });
      fireEvent.touchEnd(el, { changedTouches: [{ clientX: 200 + dx, clientY: 100 + dy }] });
    };

    function setup() {
      const onSwipePastStart = jest.fn();
      const onSwipePastEnd = jest.fn();
      render(
        <DogGallery
          dogId={7}
          dogName="Dolly"
          images={photos(3)}
          onSwipePastStart={onSwipePastStart}
          onSwipePastEnd={onSwipePastEnd}
        />,
      );
      const track = screen.getByTestId("dog-gallery").querySelector(".snap-x") as HTMLDivElement;
      return { track, onSwipePastStart, onSwipePastEnd };
    }

    it("goes to the previous dog from the first photo", () => {
      const { track, onSwipePastStart, onSwipePastEnd } = setup();
      swipe(track, 120);
      expect(onSwipePastStart).toHaveBeenCalledTimes(1);
      expect(onSwipePastEnd).not.toHaveBeenCalled();
    });

    it("goes to the next dog from the last photo only", () => {
      const { track, onSwipePastEnd } = setup();
      swipe(track, -120);
      expect(onSwipePastEnd).not.toHaveBeenCalled();

      fireEvent.keyDown(screen.getByTestId("dog-gallery"), { key: "End" });
      swipe(track, -120);
      expect(onSwipePastEnd).toHaveBeenCalledTimes(1);
    });

    it("ignores short and mostly vertical swipes", () => {
      const { track, onSwipePastStart } = setup();
      swipe(track, 30);
      swipe(track, 80, 200);
      expect(onSwipePastStart).not.toHaveBeenCalled();
    });
  });

  it("returns focus to the photo shown when full screen closes", async () => {
    renderGallery(photos(3));
    fireEvent.click(screen.getByRole("button", { name: "View photo 1 of Dolly full screen" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.keyDown(dialog, { key: "ArrowRight" });
    fireEvent.keyDown(dialog, { key: "ArrowRight" });

    fireEvent.keyDown(dialog, { key: "Escape" });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    // Radix restores focus on a timer after the dialog unmounts
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "View photo 3 of Dolly full screen" })).toHaveFocus(),
    );
  });

  describe("clicking and swiping in full screen", () => {
    const open = (n: number, at = 1) => {
      renderGallery(photos(n));
      fireEvent.click(screen.getByRole("button", { name: `View photo ${at} of Dolly full screen` }));
      return screen.getByRole("dialog");
    };
    const swipe = (el: HTMLElement, from: [number, number], to: [number, number]) => {
      const start = [{ clientX: from[0], clientY: from[1] }];
      fireEvent.touchStart(el, { touches: start, changedTouches: start });
      fireEvent.touchEnd(el, { touches: [], changedTouches: [{ clientX: to[0], clientY: to[1] }] });
    };

    it("closes on the background and returns focus to the photo", async () => {
      fireEvent.click(open(3, 2));
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      await waitFor(() =>
        expect(screen.getByRole("button", { name: "View photo 2 of Dolly full screen" })).toHaveFocus(),
      );
    });

    it("shows the next photo on a photo click, and the first after the last", () => {
      const dialog = open(2);
      fireEvent.click(within(dialog).getByRole("img"));
      expect(within(dialog).getByText("2 / 2")).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole("img"));
      expect(within(dialog).getByText("1 / 2")).toBeInTheDocument();
    });

    it("closes on a photo click when there is only one", () => {
      fireEvent.click(within(open(1)).getByRole("img"));
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("keeps the arrows' own clicks", () => {
      const dialog = open(3);
      fireEvent.click(within(dialog).getByRole("button", { name: "Next photo" }));
      expect(within(dialog).getByText("2 / 3")).toBeInTheDocument();
    });

    it("keeps clicks on an arrow hidden at the end from reaching the background", () => {
      const prev = within(open(3)).getByRole("button", { name: "Previous photo" });
      expect(prev).toHaveAttribute("aria-disabled", "true");
      // jsdom doesn't hit-test, so the class is what can be checked
      expect(prev).toHaveClass("aria-disabled:pointer-events-auto");
      expect(prev).not.toHaveClass("aria-disabled:pointer-events-none");
      fireEvent.click(prev);
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    it("stays open when the photo is opened with a double click", () => {
      fireEvent.click(within(open(1)).getByRole("img"), { detail: 2 });
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    it("swipes between photos, stopping at both ends", () => {
      const dialog = open(2);
      swipe(dialog, [100, 300], [300, 300]);
      expect(within(dialog).getByText("1 / 2")).toBeInTheDocument();
      swipe(dialog, [300, 300], [100, 310]);
      expect(within(dialog).getByText("2 / 2")).toBeInTheDocument();
      swipe(dialog, [300, 300], [100, 310]);
      expect(within(dialog).getByText("2 / 2")).toBeInTheDocument();
      swipe(dialog, [100, 300], [300, 300]);
      expect(within(dialog).getByText("1 / 2")).toBeInTheDocument();
    });

    it("ignores vertical swipes", () => {
      const dialog = open(2);
      swipe(dialog, [300, 100], [220, 400]);
      expect(within(dialog).getByText("1 / 2")).toBeInTheDocument();
    });
  });

  it("reports a photo that fails to load", () => {
    renderGallery([{ url: `${CDN}/broken.jpg`, width: 800, height: 600 }]);

    fireEvent.error(screen.getByAltText("Dolly"));

    expect(screen.getByTestId("gallery-photo-missing")).toBeInTheDocument();
    expect(reportError).toHaveBeenCalledWith(expect.any(Error), { imageUrl: `${CDN}/broken.jpg` });
  });

  it("doesn't hold the index when asked for the photo already shown", () => {
    renderGallery(photos(3));
    const track = screen.getByTestId("dog-gallery").querySelector(".snap-x") as HTMLDivElement;
    let left = 0;
    Object.defineProperty(track, "clientWidth", { value: 400 });
    Object.defineProperty(track, "scrollLeft", { get: () => left });
    track.scrollTo = jest.fn();

    // Home on the first photo: nothing to scroll
    fireEvent.keyDown(screen.getByTestId("dog-gallery"), { key: "Home" });
    expect(track.scrollTo).not.toHaveBeenCalled();

    // so a swipe right after is counted at once
    left = 400;
    fireEvent.scroll(track);
    expect(screen.getByText("2 / 3")).toBeInTheDocument();
  });

  it("keeps focus on an arrow that reaches the end, so keys stay with the gallery", () => {
    renderGallery(photos(2));
    const next = screen.getByRole("button", { name: "Next photo" });
    next.focus();

    fireEvent.click(next);
    expect(screen.getByText("2 / 2")).toBeInTheDocument();
    expect(next).toHaveFocus();
    expect(next).toHaveAttribute("aria-disabled", "true");

    // A click at the end does nothing; ← still goes back a photo
    fireEvent.click(next);
    expect(screen.getByText("2 / 2")).toBeInTheDocument();
    expect(fireEvent.keyDown(next, { key: "ArrowLeft" })).toBe(false);
    expect(screen.getByText("1 / 2")).toBeInTheDocument();
  });

  it("never treats a pinch as a swipe past the end", () => {
    const onSwipePastStart = jest.fn();
    render(<DogGallery dogId={7} dogName="Dolly" images={photos(3)} onSwipePastStart={onSwipePastStart} />);
    const track = screen.getByTestId("dog-gallery").querySelector(".snap-x") as HTMLDivElement;

    fireEvent.touchStart(track, { touches: [{ clientX: 100, clientY: 100 }] });
    fireEvent.touchStart(track, { touches: [{ clientX: 100, clientY: 100 }, { clientX: 200, clientY: 100 }] });
    // One finger lifts far to the right while the other is still down
    fireEvent.touchEnd(track, { touches: [{ clientX: 90, clientY: 100 }], changedTouches: [{ clientX: 300, clientY: 100 }] });
    fireEvent.touchEnd(track, { touches: [], changedTouches: [{ clientX: 90, clientY: 100 }] });

    expect(onSwipePastStart).not.toHaveBeenCalled();
  });

  it("reverses a scroll still under way", () => {
    renderGallery(photos(3));
    const track = screen.getByTestId("dog-gallery").querySelector(".snap-x") as HTMLDivElement;
    Object.defineProperty(track, "clientWidth", { value: 400 });
    Object.defineProperty(track, "scrollLeft", { get: () => 0 });
    track.scrollTo = jest.fn();
    const gallery = screen.getByTestId("dog-gallery");

    fireEvent.keyDown(gallery, { key: "ArrowRight" });
    // Before the frame has moved, go back
    fireEvent.keyDown(gallery, { key: "ArrowLeft" });

    expect(track.scrollTo).toHaveBeenLastCalledWith(expect.objectContaining({ left: 0 }));
    expect(screen.getByText("1 / 3")).toBeInTheDocument();
  });
});
