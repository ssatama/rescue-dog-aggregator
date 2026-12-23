import React from "react";
import { createPortal } from "react-dom";
import { render, screen, fireEvent, act } from "@testing-library/react";
import "@testing-library/jest-dom";
import { SwipeContainer } from "../SwipeContainer";
import { useFavorites } from "../../../hooks/useFavorites";
import useSwipeFilters from "../../../hooks/useSwipeFilters";
import type { Dog } from "@/types/dog";

jest.mock("../../../hooks/useFavorites");
jest.mock("../../../hooks/useSwipeFilters");
jest.mock("@sentry/nextjs", () => ({
  addBreadcrumb: jest.fn(),
  captureException: jest.fn(),
}));
const mockCreatePortal = createPortal;
const mockStartDrag = jest.fn();
jest.mock("framer-motion", () => ({
  ...jest.requireActual("framer-motion"),
  useDragControls: () => {
    const controls = jest.requireActual("framer-motion").useDragControls();
    controls.start = mockStartDrag;
    return controls;
  },
}));
jest.mock("../SwipeCard", () => ({
  SwipeCard: ({ dog }: { dog: Dog }) => (
    <>
      <div data-testid="swipe-card">{dog.name}</div>
      <div data-no-drag>
        <button type="button">Details</button>
        <a href="#rescue">Meet</a>
      </div>
      {mockCreatePortal(<button type="button">Copy Link</button>, document.body)}
    </>
  ),
}));
jest.mock("../SwipeOnboarding", () => function SwipeOnboarding() {
  return null;
});
jest.mock("../SwipeFilters", () => function SwipeFilters() {
  return <div data-testid="filter-pills" />;
});
jest.mock("../FilterModal", () => ({
  FilterModal: ({ show }: { show: boolean }) => (show ? <div role="dialog" aria-label="Filter dogs" /> : null),
}));

const dogs: Dog[] = [1, 2, 3].map((id) => ({ id, name: `Dog ${id}` }));
const mockToggleFavorite = jest.fn();

function renderStack(props: Partial<React.ComponentProps<typeof SwipeContainer>> = {}) {
  return render(
    <SwipeContainer initialDogs={dogs} fetchDogs={jest.fn(() => Promise.resolve([]))} {...props} />,
  );
}

const current = () => screen.getByTestId("swipe-card").textContent;

describe("SwipeContainer (#499)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    localStorage.clear();
    (useFavorites as jest.Mock).mockReturnValue({ toggleFavorite: mockToggleFavorite });
    (useSwipeFilters as jest.Mock).mockReturnValue({
      filters: { country: "UK", sizes: [], ages: [] },
      setFilters: jest.fn(),
      // No refetch: the stack stays the initial dogs
      isValid: false,
      toQueryString: () => "",
      needsOnboarding: false,
      completeOnboarding: jest.fn(),
    });
  });

  it("starts a swipe on the card but never on its buttons or share menu (#841)", () => {
    renderStack();
    fireEvent.pointerDown(screen.getByRole("link", { name: "Meet" }));
    fireEvent.pointerDown(screen.getByRole("button", { name: "Details" }));
    // The share menu is a portal: React still bubbles its events to the card
    fireEvent.pointerDown(screen.getByRole("button", { name: "Copy Link" }));
    expect(mockStartDrag).not.toHaveBeenCalled();
    fireEvent.pointerDown(screen.getByTestId("swipe-card"));
    expect(mockStartDrag).toHaveBeenCalledTimes(1);
  });

  it("labels the controls Back and Next and shows no counter", () => {
    renderStack();
    expect(screen.getByRole("button", { name: "Back" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
    expect(screen.queryByText(/of 3/)).not.toBeInTheDocument();
  });

  it("browses, saves and opens details from the keyboard", () => {
    const onCardExpanded = jest.fn();
    renderStack({ onCardExpanded });

    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(current()).toBe("Dog 2");
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(current()).toBe("Dog 1");

    fireEvent.keyDown(window, { key: "f" });
    expect(mockToggleFavorite).toHaveBeenCalledWith(1, "Dog 1", dogs[0]);

    fireEvent.keyDown(window, { key: "Enter" });
    expect(onCardExpanded).toHaveBeenCalledWith(dogs[0], 0);
  });

  it("leaves Enter on a focused button to that button", () => {
    const onCardExpanded = jest.fn();
    renderStack({ onCardExpanded });
    const next = screen.getByRole("button", { name: "Next" });
    fireEvent.keyDown(next, { key: "Enter" });
    expect(onCardExpanded).not.toHaveBeenCalled();
  });

  it("ignores the keys while the details are open or a modifier is held", () => {
    const { rerender } = renderStack({ keyboardEnabled: false });
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(current()).toBe("Dog 1");

    rerender(<SwipeContainer initialDogs={dogs} fetchDogs={jest.fn(() => Promise.resolve([]))} />);
    fireEvent.keyDown(window, { key: "ArrowRight", metaKey: true });
    expect(current()).toBe("Dog 1");
  });

  it("ends the stack with a friendly state instead of a disabled Next", async () => {
    renderStack();
    for (let i = 0; i < 3; i++) {
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Next" }));
      });
    }
    expect(screen.getByRole("heading", { name: "You've seen every dog here" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start over" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Browse all dogs" })).toHaveAttribute("href", "/dogs");

    fireEvent.click(screen.getByRole("button", { name: "Change filters" }));
    expect(screen.getByRole("dialog", { name: "Filter dogs" })).toBeInTheDocument();
  });

  it("says so when no dogs match at all", () => {
    render(<SwipeContainer initialDogs={[]} fetchDogs={jest.fn(() => Promise.resolve([]))} />);
    expect(screen.getByRole("heading", { name: "No dogs match these filters" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start over" })).not.toBeInTheDocument();
  });

  describe("with a live stack", () => {
    const validFilters = {
      filters: { country: "UK", sizes: [], ages: [] },
      setFilters: jest.fn(),
      isValid: true,
      toQueryString: () => "adoptable_to_country=UK",
      needsOnboarding: false,
      completeOnboarding: jest.fn(),
    };

    beforeEach(() => {
      (useSwipeFilters as jest.Mock).mockReturnValue(validFilters);
    });

    it("loads more as the end nears and drops dogs already in the stack", async () => {
      const fetchDogs = jest
        .fn()
        .mockResolvedValue([])
        .mockResolvedValueOnce(dogs)
        .mockResolvedValueOnce([dogs[2], { id: 4, name: "Dog 4" }]);
      render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");

      await act(async () => {
        fireEvent.keyDown(window, { key: "ArrowRight" });
      });
      expect(fetchDogs).toHaveBeenLastCalledWith("adoptable_to_country=UK&offset=3");

      for (const name of ["Dog 3", "Dog 4"]) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
        expect(current()).toBe(name);
      }
      await act(async () => {
        fireEvent.keyDown(window, { key: "ArrowRight" });
      });
      expect(screen.getByTestId("swipe-end")).toBeInTheDocument();
    });

    it("goes back from the end to the last dog", async () => {
      const fetchDogs = jest.fn().mockResolvedValue(dogs);
      render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      expect(screen.getByTestId("swipe-end")).toBeInTheDocument();

      fireEvent.keyDown(window, { key: "ArrowLeft" });
      expect(current()).toBe("Dog 3");
    });

    it("Start over reloads from the first dog", async () => {
      const fetchDogs = jest.fn().mockResolvedValue(dogs);
      render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }

      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Start over" }));
      });
      expect(fetchDogs).toHaveBeenLastCalledWith("adoptable_to_country=UK");
      expect(current()).toBe("Dog 1");
      expect(localStorage.getItem("swipeCurrentIndex")).toBe("0");
    });

    it("starts new filters at the first dog, even from the end screen", async () => {
      const fetchDogs = jest.fn().mockResolvedValue(dogs);
      const { rerender } = render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      expect(screen.getByTestId("swipe-end")).toBeInTheDocument();

      (useSwipeFilters as jest.Mock).mockReturnValue({ ...validFilters, toQueryString: () => "adoptable_to_country=DE" });
      await act(async () => {
        rerender(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      });
      expect(current()).toBe("Dog 1");
    });

    it("keeps the stack when a request fails instead of saying nothing matches", async () => {
      let loads = 0;
      const fetchDogs = jest.fn((query: string) => {
        if (query.includes("offset=")) return Promise.resolve([]);
        loads += 1;
        return loads === 1 ? Promise.resolve(dogs) : Promise.reject(new Error("down"));
      });
      render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Start over" }));
      });
      expect(current()).toBe("Dog 1");
      expect(screen.queryByText("No dogs match these filters")).not.toBeInTheDocument();
    });

    it("offers to retry when the first load fails", async () => {
      const fetchDogs = jest.fn().mockRejectedValue(new Error("down"));
      await act(async () => {
        render(<SwipeContainer initialDogs={[]} fetchDogs={fetchDogs} />);
      });
      expect(screen.getByRole("heading", { name: "We couldn't load the dogs" })).toBeInTheDocument();
      expect(screen.queryByText("No dogs match these filters")).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    });

    it("drops a load-more response that arrives after the filters changed", async () => {
      let resolveMore: (value: Dog[]) => void = () => {};
      const fetchDogs = jest
        .fn()
        .mockResolvedValue(dogs)
        .mockResolvedValueOnce(dogs)
        .mockImplementationOnce(() => new Promise<Dog[]>((resolve) => (resolveMore = resolve)));
      const { rerender } = render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      await act(async () => {
        fireEvent.keyDown(window, { key: "ArrowRight" });
      });

      (useSwipeFilters as jest.Mock).mockReturnValue({ ...validFilters, toQueryString: () => "adoptable_to_country=DE" });
      await act(async () => {
        rerender(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      });
      await act(async () => {
        resolveMore([{ id: 9, name: "Old filters dog" }]);
      });
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      expect(screen.queryByText("Old filters dog")).not.toBeInTheDocument();
    });

    it("drops a load-more response when the filters changed and changed back", async () => {
      let resolveMore: (value: Dog[]) => void = () => {};
      let pending = true;
      const fetchDogs = jest.fn((query: string) => {
        if (!query.includes("offset=")) return Promise.resolve(dogs);
        if (!pending) return Promise.resolve([]);
        pending = false;
        return new Promise<Dog[]>((resolve) => (resolveMore = resolve));
      });
      const { rerender } = render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      await act(async () => {
        fireEvent.keyDown(window, { key: "ArrowRight" });
      });

      for (const country of ["DE", "UK"]) {
        (useSwipeFilters as jest.Mock).mockReturnValue({
          ...validFilters,
          toQueryString: () => `adoptable_to_country=${country}`,
        });
        await act(async () => {
          rerender(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
        });
      }
      await act(async () => {
        resolveMore([{ id: 9, name: "Stale page dog" }]);
      });
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      expect(screen.queryByText("Stale page dog")).not.toBeInTheDocument();
      expect(screen.getByTestId("swipe-end")).toBeInTheDocument();
    });

    it("ignores a Start over response when the filters changed and changed back", async () => {
      let resolveStartOver: (value: Dog[]) => void = () => {};
      let ukLoads = 0;
      const fetchDogs = jest.fn((query: string) => {
        if (query.includes("offset=") || query.includes("DE")) return Promise.resolve([]);
        ukLoads += 1;
        // The second UK load is Start over, held back; the reload after DE is the third
        return ukLoads === 2 ? new Promise<Dog[]>((resolve) => (resolveStartOver = resolve)) : Promise.resolve(dogs);
      });
      const { rerender } = render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      fireEvent.click(screen.getByRole("button", { name: "Start over" }));

      for (const country of ["DE", "UK"]) {
        (useSwipeFilters as jest.Mock).mockReturnValue({
          ...validFilters,
          toQueryString: () => `adoptable_to_country=${country}`,
        });
        await act(async () => {
          rerender(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
        });
      }
      await act(async () => {
        fireEvent.keyDown(window, { key: "ArrowRight" });
      });
      await act(async () => {
        resolveStartOver([{ id: 9, name: "Stale Start over dog" }]);
      });
      expect(current()).toBe("Dog 2");
    });

    it("starts at the top when the saved position is past the first page", async () => {
      localStorage.setItem("swipeCurrentIndex", "35");
      const fetchDogs = jest.fn().mockResolvedValue(dogs);
      render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      expect(await screen.findByText("Dog 1")).toBeInTheDocument();
      expect(screen.queryByTestId("swipe-end")).not.toBeInTheDocument();
    });

    it("restores a saved position inside the first page", async () => {
      localStorage.setItem("swipeCurrentIndex", "2");
      const fetchDogs = jest.fn().mockResolvedValue(dogs);
      render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      expect(await screen.findByText("Dog 3")).toBeInTheDocument();
    });

    it("clears the old stack when the fetch for new filters fails", async () => {
      const fetchDogs = jest.fn().mockResolvedValueOnce(dogs).mockRejectedValue(new Error("down"));
      const { rerender } = render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");

      (useSwipeFilters as jest.Mock).mockReturnValue({ ...validFilters, toQueryString: () => "adoptable_to_country=DE" });
      await act(async () => {
        rerender(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      });
      expect(screen.queryByTestId("swipe-card")).not.toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "We couldn't load the dogs" })).toBeInTheDocument();
    });

    it("ignores a Start over response that lands after the filters changed", async () => {
      let resolveStartOver: (value: Dog[]) => void = () => {};
      const deDogs: Dog[] = [{ id: 20, name: "DE dog" }];
      let ukLoads = 0;
      const fetchDogs = jest.fn((query: string) => {
        if (query.includes("offset=")) return Promise.resolve([]);
        if (query.includes("DE")) return Promise.resolve(deDogs);
        ukLoads += 1;
        // The first UK load fills the stack; the second is Start over, held back
        return ukLoads === 1 ? Promise.resolve(dogs) : new Promise<Dog[]>((resolve) => (resolveStartOver = resolve));
      });
      const { rerender } = render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      fireEvent.click(screen.getByRole("button", { name: "Start over" }));

      (useSwipeFilters as jest.Mock).mockReturnValue({ ...validFilters, toQueryString: () => "adoptable_to_country=DE" });
      await act(async () => {
        rerender(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      });
      await act(async () => {
        resolveStartOver(dogs);
      });
      expect(current()).toBe("DE dog");
    });

    it("offers a retry, not the end, when the next page fails", async () => {
      const fetchDogs = jest.fn().mockRejectedValue(new Error("down")).mockResolvedValueOnce(dogs);
      render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      expect(screen.getByRole("heading", { name: "We couldn't load the dogs" })).toBeInTheDocument();
      expect(screen.queryByText("You've seen every dog here")).not.toBeInTheDocument();
      // The dogs already loaded stay reachable if the page keeps failing
      expect(screen.getByRole("button", { name: "Start over" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Change filters" })).toBeInTheDocument();

      fetchDogs.mockResolvedValueOnce([{ id: 4, name: "Dog 4" }]);
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Try again" }));
      });
      expect(fetchDogs).toHaveBeenLastCalledWith("adoptable_to_country=UK&offset=3");
      expect(current()).toBe("Dog 4");
    });

    it("keeps loading new filters when an earlier Start over finishes first", async () => {
      let resolveDe: (value: Dog[]) => void = () => {};
      let resolveStartOver: (value: Dog[]) => void = () => {};
      let ukLoads = 0;
      const fetchDogs = jest.fn((query: string) => {
        if (query.includes("offset=")) return Promise.resolve([]);
        if (query.includes("DE")) return new Promise<Dog[]>((resolve) => (resolveDe = resolve));
        ukLoads += 1;
        return ukLoads === 1 ? Promise.resolve(dogs) : new Promise<Dog[]>((resolve) => (resolveStartOver = resolve));
      });
      const { rerender } = render(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      await screen.findByText("Dog 1");
      for (let i = 0; i < 3; i++) {
        await act(async () => {
          fireEvent.keyDown(window, { key: "ArrowRight" });
        });
      }
      fireEvent.click(screen.getByRole("button", { name: "Start over" }));

      (useSwipeFilters as jest.Mock).mockReturnValue({ ...validFilters, toQueryString: () => "adoptable_to_country=DE" });
      await act(async () => {
        rerender(<SwipeContainer initialDogs={dogs} fetchDogs={fetchDogs} />);
      });
      await act(async () => {
        resolveStartOver(dogs);
      });
      expect(screen.getByLabelText("Loading dogs")).toBeInTheDocument();
      expect(screen.queryByTestId("swipe-card")).not.toBeInTheDocument();

      await act(async () => {
        resolveDe([{ id: 20, name: "DE dog" }]);
      });
      expect(current()).toBe("DE dog");
    });
  });
});
