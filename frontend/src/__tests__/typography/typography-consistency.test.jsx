import React from "react";
import { render, screen } from "../../test-utils";
import DogCard from "../../components/dogs/DogCard";

// Mock Next.js components
jest.mock("next/link", () => {
  return function MockLink({ children, href, className, prefetch, ...props }) {
    // Handle prefetch prop properly to avoid React warnings
    const linkProps = {
      href,
      className,
      ...props,
    };

    // Only add prefetch if it's a string value
    if (typeof prefetch === "string") {
      linkProps.prefetch = prefetch;
    }

    return <a {...linkProps}>{children}</a>;
  };
});

jest.mock("next/image", () => {
  return function MockImage({ src, alt, className, ...props }) {
    return <img src={src} alt={alt} className={className} {...props} />;
  };
});

// Mock API calls
global.fetch = jest.fn();

// Mock useScrollAnimation hook for lazy loading
jest.mock("../../hooks/useScrollAnimation", () => ({
  useScrollAnimation: jest.fn(() => [jest.fn(), true]), // Always visible for tests
}));

describe("Typography Consistency Tests", () => {
  beforeEach(() => {
    fetch.mockClear();
    jest.clearAllMocks();
  });

  describe("Typography Class Usage", () => {
    it("dog card titles use the display face", () => {
      const mockDog = {
        id: 1,
        name: "Test Dog",
        breed: "Test Breed",
        age: "2 years",
        gender: "Male",
        images: ["test-image.jpg"],
        organization: { name: "Test Org" },
        location: { city: "Test City", country: "Test Country" },
      };

      render(<DogCard dog={mockDog} />);

      // Dog names use the display face (docs/technical/design-system.md)
      const dogName = screen.getByRole("heading", { level: 3, name: "Test Dog" });
      expect(dogName).toHaveClass("font-display");
    });

  });

  describe("Font Weight Consistency", () => {
    it("dog card titles are bold", () => {
      const mockDog = {
        id: 1,
        name: "Test Dog",
        breed: "Test Breed",
        age: "2 years",
        gender: "Male",
        images: ["test-image.jpg"],
        organization: { name: "Test Org" },
        location: { city: "Test City", country: "Test Country" },
      };

      render(<DogCard dog={mockDog} />);

      const dogName = screen.getByRole("heading", { level: 3, name: "Test Dog" });
      expect(dogName).toHaveClass("font-bold");
    });

  });

  describe("Spacing Consistency", () => {

    it("should use standardized card padding", () => {
      const mockDog = {
        id: 1,
        name: "Test Dog",
        breed: "Test Breed",
        age: "2 years",
        gender: "Male",
        images: ["test-image.jpg"],
        organization: { name: "Test Org" },
        location: { city: "Test City", country: "Test Country" },
      };

      render(<DogCard dog={mockDog} />);

      const cardContent = screen.getByText("Test Dog").closest(".px-3");
      expect(cardContent).toHaveClass("px-3", "pb-3");
    });
  });

  describe("Typography Hierarchy", () => {
    it("should maintain proper heading hierarchy in components", () => {
      const mockDog = {
        id: 1,
        name: "Test Dog",
        breed: "Test Breed",
        age: "2 years",
        gender: "Male",
        images: ["test-image.jpg"],
        organization: { name: "Test Org" },
        location: { city: "Test City", country: "Test Country" },
      };

      render(<DogCard dog={mockDog} />);

      // Dog name is an h3 inside the card
      expect(screen.getByRole("heading", { level: 3, name: "Test Dog" })).toBeInTheDocument();
    });

  });

  describe("CSS Custom Properties Usage", () => {
    it("should verify custom typography classes are used by components", () => {
      const mockDog = {
        id: 1,
        name: "Test Dog",
        breed: "Test Breed",
        age: "2 years",
        gender: "Male",
        images: ["test-image.jpg"],
        organization: { name: "Test Org" },
        location: { city: "Test City", country: "Test Country" },
      };

      render(<DogCard dog={mockDog} />);

      // The card uses the design system's type tokens
      const dogName = screen.getByRole("heading", { level: 3, name: "Test Dog" });
      expect(dogName).toHaveClass("font-display", "text-ink");
    });
  });

  describe("Accessibility Typography", () => {
    it("should maintain proper color contrast in typography", () => {
      const mockDog = {
        id: 1,
        name: "Test Dog",
        breed: "Test Breed",
        age: "2 years",
        gender: "Male",
        images: ["test-image.jpg"],
        organization: { name: "Test Org" },
        location: { city: "Test City", country: "Test Country" },
      };

      render(<DogCard dog={mockDog} />);

      // Names use the ink token, the highest-contrast text colour
      expect(screen.getByRole("heading", { level: 3, name: "Test Dog" })).toHaveClass("text-ink");
    });

  });
});
