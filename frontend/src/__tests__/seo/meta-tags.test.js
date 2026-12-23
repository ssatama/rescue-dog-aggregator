/**
 * Tests for SEO meta tags implementation
 */
import { generateMetadata as generateDogMetadata } from "../../app/dogs/[slug]/page";
import { generateMetadata as generateOrgMetadata } from "../../app/organizations/[slug]/page";

// Mock the services
jest.mock("../../services/animalsService", () => ({
  getAnimalBySlug: jest.fn(),
}));

jest.mock("../../services/organizationsService", () => ({
  getOrganizationBySlug: jest.fn(),
}));

import { getAnimalBySlug } from "../../services/animalsService";
import { getOrganizationBySlug } from "../../services/organizationsService";

describe("SEO Meta Tags", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  describe("Dog Detail Page Meta Tags", () => {
    test("leaves the country out of the title when the dog's is unknown (#702)", async () => {
      getAnimalBySlug.mockResolvedValue({
        id: 2,
        slug: "luna-2",
        name: "Luna",
        standardized_breed: "Mixed Breed",
        properties: {},
        organization: { name: "MISIs Rescue", city: "Belgrade", country: "RS" },
      });

      const metadata = await generateDogMetadata({ params: { slug: "luna-2" } });

      expect(metadata.title).toBe("Luna, Mixed Breed for Adoption");
    });

    test("should generate meta tags for dog detail page", async () => {
      const mockDog = {
        id: 1,
        slug: "buddy-labrador-retriever-1",
        name: "Buddy",
        standardized_breed: "Labrador Retriever",
        primary_image_url: "https://example.com/buddy.jpg",
        description:
          "A friendly dog looking for a loving home with lots of space to run and play. This beautiful and energetic dog loves to fetch, go on long walks, and spend time with families. Would be perfect for an active household with children who can provide the attention and exercise this wonderful companion deserves.",
        properties: { display_location: "Romania", location_country: "RO" },
        organization: {
          name: "Happy Paws Rescue",
          city: "Viersen",
          country: "DE",
        },
      };

      getAnimalBySlug.mockResolvedValue(mockDog);

      const metadata = await generateDogMetadata({
        params: { slug: "buddy-labrador-retriever-1" },
      });

      // Name, breed and location first, no site suffix, within 65 characters (#444);
      // the country the dog is in, not where its rescue is (#702)
      expect(metadata.title).toBe("Buddy, Labrador Retriever for Adoption in Romania");
      // The real description, clamped to one line of at most 160 characters
      expect(metadata.description.length).toBeLessThanOrEqual(160);
      expect(metadata.description).not.toMatch(/\n/);
      expect(metadata.description).toMatch(/^A friendly dog looking for a loving home/);

      // Check canonical URL
      expect(metadata.alternates.canonical).toBe(
        "https://www.rescuedogs.me/dogs/buddy-labrador-retriever-1",
      );

      // Check OpenGraph
      expect(metadata.openGraph.title).toBe("Buddy - Available for Adoption");
      expect(metadata.openGraph.description).toBe(
        "A friendly dog looking for a loving home with lots of space to run and play. This beautiful and energetic dog loves to fetch, go on long walks, and spend time with families. Would be perfect for an active household with children who can provide the attention and exercise this wonderful companion ...",
      );
      expect(metadata.openGraph.images).toEqual([
        {
          url: "https://example.com/buddy.jpg",
          alt: "Photo of Buddy, a Labrador Retriever available for adoption",
        },
      ]);
      expect(metadata.openGraph.type).toBe("article");
      expect(metadata.openGraph.siteName).toBe("Rescue Dog Aggregator");
      expect(metadata.openGraph.url).toBe(
        "https://www.rescuedogs.me/dogs/buddy-labrador-retriever-1",
      );

      // Check Twitter
      expect(metadata.twitter.card).toBe("summary_large_image");
      expect(metadata.twitter.title).toBe("Buddy - Available for Adoption");
      expect(metadata.twitter.description).toBe(
        "A friendly dog looking for a loving home with lots of space to run and play. This beautiful and energetic dog loves to fetch, go on long walks, and spend time with families. Would be perfect for an...",
      );
      expect(metadata.twitter.images).toEqual([
        {
          url: "https://example.com/buddy.jpg",
          alt: "Photo of Buddy, a Labrador Retriever available for adoption",
        },
      ]);

      // Note: JSON-LD structured data is now rendered via DogSchema component, not metadata.other
      // See DogSchema.test.tsx for structured data tests
      expect(metadata.other).toBeUndefined();
    });

    test("should generate meta tags for dog without description", async () => {
      const mockDog = {
        id: 2,
        slug: "luna-poodle-2",
        name: "Luna",
        standardized_breed: "Poodle",
        primary_image_url: "https://example.com/luna.jpg",
        organization: {
          name: "Pet Rescue Center",
        },
      };

      getAnimalBySlug.mockResolvedValue(mockDog);

      const metadata = await generateDogMetadata({
        params: { slug: "luna-poodle-2" },
      });

      // Quality-first: dog without quality description uses fallback
      expect(metadata.description).toBe(
        "Luna is a Poodle available for adoption from Pet Rescue Center.",
      );
    });

    test("never writes an unknown breed into the share text", async () => {
      getAnimalBySlug.mockResolvedValue({
        id: 4,
        slug: "bertin-4",
        name: "Bertin",
        standardized_breed: "Unknown",
        primary_image_url: "https://example.com/bertin.jpg",
      });

      const metadata = await generateDogMetadata({ params: { slug: "bertin-4" } });

      expect(metadata.openGraph.images[0].alt).toBe("Photo of Bertin, a dog available for adoption");
      expect(JSON.stringify(metadata)).not.toMatch(/unknown/i);
    });

    test("should handle API errors gracefully", async () => {
      getAnimalBySlug.mockRejectedValue(new Error("Dog not found"));

      const metadata = await generateDogMetadata({
        params: { slug: "unknown-dog-999" },
      });

      expect(metadata).toEqual({
        title: "Error Loading Dog | Rescue Dog Aggregator",
        description:
          "We encountered an error loading this dog's details. Please try again later.",
      });
    });
  });

  describe("Organization Detail Page Meta Tags", () => {
    test("should generate meta tags for organization detail page", async () => {
      const mockOrg = {
        id: 1,
        slug: "happy-paws-rescue-1",
        name: "Happy Paws Rescue",
        description: "Dedicated to rescuing and rehoming dogs in need.",
        city: "San Francisco",
        country: "USA",
        website_url: "https://happypaws.org",
      };

      getOrganizationBySlug.mockResolvedValue(mockOrg);

      const metadata = await generateOrgMetadata({
        params: { slug: "happy-paws-rescue-1" },
      });

      expect(metadata.title).toBe("Happy Paws Rescue: Rescue Dogs for Adoption");
      // A short third-person summary, not the rescue's own blurb (#444)
      expect(metadata.description).toMatch(/available for adoption from Happy Paws Rescue, a rescue in San Francisco/);
      expect(metadata.description.length).toBeLessThanOrEqual(160);

      // Check canonical URL
      expect(metadata.alternates.canonical).toBe(
        "https://www.rescuedogs.me/organizations/happy-paws-rescue-1",
      );

      // Check OpenGraph
      expect(metadata.openGraph.title).toBe(
        "Happy Paws Rescue - Dog Rescue Organization",
      );
      expect(metadata.openGraph.description).toBe(
        "Dogs available for adoption from Happy Paws Rescue, a rescue in San Francisco, USA.",
      );
      expect(metadata.openGraph.type).toBe("website");
      expect(metadata.openGraph.siteName).toBe("Rescue Dog Aggregator");
      expect(metadata.openGraph.url).toBe(
        "https://www.rescuedogs.me/organizations/happy-paws-rescue-1",
      );

      // Check Twitter
      expect(metadata.twitter.card).toBe("summary");
      expect(metadata.twitter.title).toBe(
        "Happy Paws Rescue - Dog Rescue Organization",
      );
      expect(metadata.twitter.description).toBe(
        "Learn about Happy Paws Rescue and their available dogs for adoption.",
      );

      // JSON-LD is now rendered via OrganizationSchema component, not metadata.other
      expect(metadata.other).toBeUndefined();
    });

    test("should only allow valid OpenGraph types", async () => {
      const mockOrg = {
        id: 1,
        slug: "test-org-1",
        name: "Test Org",
        description: "Test description",
      };

      getOrganizationBySlug.mockResolvedValue(mockOrg);

      const metadata = await generateOrgMetadata({
        params: { slug: "test-org-1" },
      });

      // Valid OpenGraph types according to specification
      const validTypes = [
        "website",
        "article",
        "profile",
        "book",
        "video.movie",
        "video.episode",
        "video.tv_show",
        "video.other",
        "music.song",
        "music.album",
        "music.playlist",
        "music.radio_station",
      ];

      expect(validTypes).toContain(metadata.openGraph.type);
      expect(metadata.openGraph.type).toBe("website");
    });
  });

  describe("Static Meta Tags", () => {
    test("should have default meta tags in root layout", async () => {
      // Import the layout metadata
      const { metadata } = await import("../../app/layout");

      expect(metadata.title).toBe(
        "Rescue Dogs for Adoption in Europe and the UK",
      );
      expect(metadata.description).toContain(
        "Rescue dogs from organizations across Europe and the UK",
      );
      expect(metadata.openGraph).toBeDefined();
      expect(metadata.twitter).toBeDefined();
      expect(metadata.keywords).toContain("rescue dogs");
    });

    test("should have proper meta tags for about page", async () => {
      const { metadata } = await import("../../app/about/page");

      expect(metadata.title).toBe("About Us | European Rescue Dog Platform - Rescue Dogs");
      expect(metadata.description).toContain("started with one dog, Harley");
      expect(metadata.openGraph.title).toBe("About Rescue Dog Aggregator");
    });
  });
});
