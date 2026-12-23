import React from "react";
import { render, screen, fireEvent, within } from "@testing-library/react";
import DogCard, { getDogSummary, getLivesWithFacts, getWhere } from "../DogCard";
import { trackDogCardClicked } from "@/lib/analytics";
import type { Dog } from "@/types/dog";
import { IMAGE_SIZES } from "@/constants/imageSizes";

const mockToggleFavorite = jest.fn();
let mockFavorited = false;

jest.mock("@/hooks/useFavorites", () => ({
  useFavorites: () => ({
    isFavorited: () => mockFavorited,
    toggleFavorite: mockToggleFavorite,
  }),
}));

jest.mock("@/lib/analytics", () => ({ trackDogCardClicked: jest.fn() }));

const mockLinkPrefetch = jest.fn();
jest.mock("next/link", () => {
  const Link = ({
    prefetch,
    children,
    ...props
  }: React.AnchorHTMLAttributes<HTMLAnchorElement> & { prefetch?: boolean }) => {
    mockLinkPrefetch(prefetch);
    return <a {...props}>{children}</a>;
  };
  return { __esModule: true, default: Link };
});
jest.mock("@/lib/monitoring/breadcrumbs", () => ({
  trackDogCardClick: jest.fn(),
  trackFavoriteToggle: jest.fn(),
}));

const fullDog: Dog = {
  id: 7,
  slug: "bella-labrador-7",
  name: "Bella",
  standardized_breed: "Labrador Retriever",
  age_min_months: 18,
  sex: "Female",
  primary_image_url: "https://images.rescuedogs.me/bella.jpg",
  status: "available",
  organization: { name: "Happy Tails", country: "GB", slug: "happy-tails" },
  dog_profiler_data: {
    good_with_dogs: "yes",
    good_with_cats: "no",
    good_with_children: "yes",
  },
};

const nameAndPhotoOnly: Dog = {
  id: 8,
  name: "Max",
  primary_image_url: "https://images.rescuedogs.me/max.jpg",
  status: "available",
};

function loadPhoto(naturalWidth: number, naturalHeight: number, clientWidth = 300) {
  const img = screen.getByAltText(/^(Bella|Max)$/);
  Object.defineProperty(img, "naturalWidth", { value: naturalWidth });
  Object.defineProperty(img, "naturalHeight", { value: naturalHeight });
  Object.defineProperty(img, "clientWidth", { value: clientWidth });
  fireEvent.load(img);
  return img;
}

describe("DogCard", () => {
  beforeEach(() => {
    mockFavorited = false;
    jest.clearAllMocks();
  });

  it("shows name, breed · age · sex and where the dog is", () => {
    render(<DogCard dog={fullDog} />);

    expect(screen.getByRole("link", { name: "Bella" })).toHaveAttribute(
      "href",
      "/dogs/bella-labrador-7",
    );
    expect(screen.getByText("Labrador Retriever · Young · Female")).toBeInTheDocument();
    expect(screen.getByText("United Kingdom · Happy Tails")).toBeInTheDocument();
  });

  it("renders cleanly for a dog with only a name and a photo", () => {
    const { container } = render(<DogCard dog={nameAndPhotoOnly} />);

    expect(screen.getByRole("link", { name: "Max" })).toBeInTheDocument();
    expect(screen.getByAltText("Max")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Lives with" })).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/unknown|not yet assessed|undefined|null/i);
  });

  it("shows a quiet placeholder when there is no photo", () => {
    render(<DogCard dog={{ ...nameAndPhotoOnly, primary_image_url: undefined }} />);

    expect(screen.getByTestId("dog-photo-missing")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Max" })).not.toBeInTheDocument();
  });

  it("falls back to the placeholder when the photo fails to load", () => {
    render(<DogCard dog={fullDog} />);

    fireEvent.error(screen.getByAltText("Bella"));

    expect(screen.getByTestId("dog-photo-missing")).toBeInTheDocument();
    expect(screen.queryByAltText("Bella")).not.toBeInTheDocument();
  });

  it("shows at most two known lives-with facts, good ones first", () => {
    render(<DogCard dog={fullDog} />);

    const items = within(screen.getByRole("list", { name: "Lives with" })).getAllByRole(
      "listitem",
    );
    expect(items.map((li) => li.textContent)).toEqual([
      "✓ Children: yes",
      "✓ Dogs: yes",
    ]);
  });

  it("leaves out unknown and maybe compatibility", () => {
    expect(
      getLivesWithFacts({
        ...nameAndPhotoOnly,
        dog_profiler_data: {
          good_with_dogs: "maybe",
          good_with_cats: "unknown",
          good_with_children: "no",
        },
      }),
    ).toEqual([{ label: "Children", good: false }]);
  });

  it("reads compatibility from scraped properties when there is no profile", () => {
    expect(
      getLivesWithFacts({ ...nameAndPhotoOnly, properties: { good_with_cats: true } }),
    ).toEqual([{ label: "Cats", good: true }]);
  });

  it("puts the country first, so a narrow card never cuts it off (#834)", () => {
    const at = (organization: Partial<Dog["organization"]>) => getWhere({ ...nameAndPhotoOnly, organization } as Dog);
    expect(at({ name: "Animal Rescue Bosnia", country: "BA" })).toBe("Bosnia & Herzegovina · Animal Rescue Bosnia");
    expect(at({ name: "REAN" })).toBe("REAN");
    expect(getWhere(nameAndPhotoOnly)).toBeNull();
  });

  it("builds the summary from whatever is known", () => {
    expect(getDogSummary(nameAndPhotoOnly)).toBe("");
    expect(getDogSummary({ ...nameAndPhotoOnly, sex: "m", standardized_breed: "Unknown" })).toBe(
      "Male",
    );
  });

  describe("photo fit", () => {
    it("fills the frame with a landscape photo", () => {
      render(<DogCard dog={fullDog} />);
      expect(loadPhoto(1200, 900)).toHaveAttribute("data-fit", "fill");
    });

    it("fills the frame with a square photo", () => {
      render(<DogCard dog={fullDog} />);
      expect(loadPhoto(600, 600, 139)).toHaveAttribute("data-fit", "fill");
    });

    it("fills the frame with an upright phone photo, but not a 9:16 one (#834)", () => {
      const { unmount } = render(<DogCard dog={fullDog} />);
      expect(loadPhoto(900, 1200)).toHaveAttribute("data-fit", "fill");
      unmount();
      render(<DogCard dog={fullDog} />);
      expect(loadPhoto(900, 1600)).toHaveAttribute("data-fit", "whole");
    });

    it("shows a very tall photo whole over a blurred copy", () => {
      render(<DogCard dog={fullDog} />);
      expect(loadPhoto(600, 1200)).toHaveAttribute("data-fit", "whole");
      expect(screen.getAllByRole("presentation", { hidden: true }).length).toBeGreaterThan(0);
    });

    it("shows a very wide photo whole", () => {
      render(<DogCard dog={fullDog} />);
      expect(loadPhoto(1600, 500)).toHaveAttribute("data-fit", "whole");
    });

    it("does not call a photo small just because a narrower copy was requested", () => {
      render(<DogCard dog={fullDog} />);
      const img = screen.getByAltText("Bella");
      Object.defineProperty(img, "currentSrc", {
        value: "https://images.rescuedogs.me/rescue_dogs/x/bella_w640.webp",
      });
      const probe = { naturalWidth: 640, naturalHeight: 480, onload: null as null | (() => void), src: "" };
      const ImageSpy = jest.spyOn(window, "Image").mockImplementation(() => probe as unknown as HTMLImageElement);
      Object.defineProperty(img, "clientWidth", { value: 670 });

      fireEvent.load(img);
      probe.onload?.();

      expect(img).toHaveAttribute("data-fit", "fill");
      ImageSpy.mockRestore();
    });

    it("asks for a photo the size of a DOG_GRID column unless told otherwise (#506)", () => {
      const { rerender } = render(<DogCard dog={fullDog} />);
      expect(screen.getByAltText("Bella")).toHaveAttribute("data-sizes", IMAGE_SIZES.CATALOG_CARD);

      rerender(<DogCard dog={fullDog} sizes={IMAGE_SIZES.GUIDE_CARD} />);
      expect(screen.getByAltText("Bella")).toHaveAttribute("data-sizes", IMAGE_SIZES.GUIDE_CARD);
    });

    it("fetches only a tiny copy for the blurred backdrop (#506)", () => {
      const { container } = render(<DogCard dog={fullDog} />);
      loadPhoto(600, 1200);
      const backdrop = container.querySelector('img[aria-hidden="true"]');
      expect(backdrop).toHaveAttribute("data-sizes", "64px");
    });

    it("never stretches a photo smaller than the frame", () => {
      render(<DogCard dog={fullDog} />);
      expect(loadPhoto(160, 120, 300)).toHaveAttribute("data-fit", "whole");
    });

    it("never stretches a wide photo that is lower than the frame", () => {
      render(<DogCard dog={fullDog} />);
      Object.defineProperty(screen.getByAltText("Bella"), "clientHeight", { value: 298 });
      expect(loadPhoto(300, 225, 298)).toHaveAttribute("data-fit", "whole");
    });
  });

  describe("favorite heart", () => {
    it("toggles the favorite without following the card link", () => {
      render(<DogCard dog={fullDog} />);

      fireEvent.click(screen.getByRole("button", { name: "Add Bella to favorites" }));

      expect(mockToggleFavorite).toHaveBeenCalledWith(7, "Bella", expect.objectContaining({ id: 7 }));
    });

    it("reflects a saved dog", () => {
      mockFavorited = true;
      render(<DogCard dog={fullDog} />);

      expect(screen.getByRole("button", { name: "Remove Bella from favorites" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });

    it("is left out of the compact size", () => {
      render(<DogCard dog={fullDog} size="compact" />);

      expect(screen.queryByRole("button", { name: /favorites/ })).not.toBeInTheDocument();
      expect(screen.getByTestId("dog-card-7")).toHaveAttribute("data-size", "compact");
    });
  });

  describe("opening a dog", () => {
    it("tracks the click with its position and list", () => {
      render(<DogCard dog={fullDog} position={3} listContext="breed-page" />);

      fireEvent.click(screen.getByRole("link", { name: "Bella" }));

      expect(trackDogCardClicked).toHaveBeenCalledWith("7", 3, "breed-page");
    });

    it("hands a plain click to onOpen instead of navigating", () => {
      const onOpen = jest.fn();
      render(<DogCard dog={fullDog} onOpen={onOpen} />);

      const plainClick = fireEvent.click(screen.getByRole("link", { name: "Bella" }));

      expect(onOpen).toHaveBeenCalledWith(fullDog);
      expect(plainClick).toBe(false); // default prevented
    });

    it("does not prefetch the dog page when a tap opens a modal", () => {
      const { rerender } = render(<DogCard dog={fullDog} onOpen={jest.fn()} />);
      expect(mockLinkPrefetch).toHaveBeenLastCalledWith(false);

      rerender(<DogCard dog={fullDog} />);
      expect(mockLinkPrefetch).toHaveBeenLastCalledWith(undefined);
    });

    it("lets a new-tab click follow the link", () => {
      const onOpen = jest.fn();
      render(<DogCard dog={fullDog} onOpen={onOpen} />);

      fireEvent.click(screen.getByRole("link", { name: "Bella" }), { metaKey: true });

      expect(onOpen).not.toHaveBeenCalled();
    });
  });

  describe("compact row with actions and a notice (#498)", () => {
    it("renders the actions above the card link", () => {
      render(<DogCard dog={fullDog} size="compact" actions={<button type="button">Remove</button>} />);

      const remove = screen.getByRole("button", { name: "Remove" });
      expect(remove.parentElement).toHaveClass("relative", "z-[2]");
    });

    it("replaces the facts with the notice and greys the row", () => {
      render(<DogCard dog={fullDog} size="compact" notice={<p>No longer listed</p>} />);

      expect(screen.getByText("No longer listed")).toBeInTheDocument();
      expect(screen.queryByText(/Labrador/)).not.toBeInTheDocument();
      expect(screen.getByTestId("dog-card-7")).toHaveClass("border-dashed");
      expect(screen.getByRole("link", { name: "Bella" })).toBeInTheDocument();
    });

    it("does not link a dog known only from its snapshot", () => {
      render(<DogCard dog={{ id: 8, name: "Narla" }} size="compact" notice={<p>No longer listed</p>} />);

      expect(screen.getByRole("heading", { name: "Narla" })).toBeInTheDocument();
      expect(screen.queryByRole("link")).not.toBeInTheDocument();
    });
  });
});
