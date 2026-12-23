/**
 * Tests for Schema.org structured data generation utilities
 * Following TDD approach for SEO implementation
 */

import {
  generatePetSchema,
  generateOrganizationSchema,
  generateBreadcrumbSchema,
  validateSchemaData,
  getAvailability,
} from "../schema";

describe("Schema.org Pet Markup", () => {
  const mockDog = {
    id: 1,
    name: "Buddy",
    standardized_breed: "Labrador Retriever",
    breed: "Labrador",
    status: "available", // Add status property
    sex: "male",
    age_text: "Adult",
    age_min_months: 36,
    age_max_months: 48,
    primary_image_url: "https://images.rescuedogs.me/buddy.jpg",
    description: "Friendly dog looking for a loving home.",
    properties: {
      description: "Very active and loves playing fetch.",
      display_location: "Baeza, Spain",
      location_country: "ES",
    },
    organization: {
      name: "Happy Paws Rescue",
      city: "Bühl",
      country: "DE",
      website_url: "https://happypaws.org",
    },
  };

  test("should generate an ItemPage about the dog, not a Product (#443)", () => {
    const schema = generatePetSchema(mockDog);
    const description =
      "Friendly dog looking for a loving home. Very active and loves playing fetch.";

    expect(schema).toEqual({
      "@context": "https://schema.org",
      "@type": "ItemPage",
      name: "Buddy - Labrador Retriever",
      description,
      image: "https://images.rescuedogs.me/buddy.jpg",
      isPartOf: { "@id": "https://www.rescuedogs.me/#website" },
      isBasedOn: {
        "@type": "WebPage",
        url: "https://happypaws.org",
        name: "Happy Paws Rescue",
      },
      about: {
        "@type": "Thing",
        additionalType: "http://dbpedia.org/ontology/Dog",
        name: "Buddy",
        description,
        image: "https://images.rescuedogs.me/buddy.jpg",
        disambiguatingDescription:
          "Age: 3 years, Breed: Labrador Retriever, Gender: Male, Location: Baeza, Spain",
      },
    });
  });

  test.each([
    [{ display_location: "Berlin", location_country: "DE" }, "Berlin, Germany"],
    [{ location_country: "BG" }, "Bulgaria"],
    [{ display_location: "UK", location_country: "UK" }, "UK"],
    [{}, undefined],
  ])("says where the dog is, not where its rescue is (#702): %o", (properties, location) => {
    const schema = generatePetSchema({ ...mockDog, properties });
    const line = schema.about.disambiguatingDescription;

    expect(line.match(/Location: (.*)$/)?.[1]).toBe(location);
  });

  test("should handle missing optional fields gracefully", () => {
    const incompleteDog = {
      id: 2,
      name: "Luna",
      sex: "female",
      organization: {
        name: "City Shelter",
      },
    };

    const schema = generatePetSchema(incompleteDog);

    expect(schema["@type"]).toBe("ItemPage");
    expect(schema.about.additionalType).toBe("http://dbpedia.org/ontology/Dog");
    expect(schema.name).toBe("Luna");
    expect(schema.description).toBeUndefined();
    expect(schema.offers).toBeUndefined();
    expect(schema.isBasedOn.name).toBe("City Shelter");

    // The facts line has Gender but not Age/Breed
    expect(schema.about.disambiguatingDescription).toBe("Gender: Female");
  });

  test("leaves out a breed we don't know", () => {
    const schema = generatePetSchema({ id: 4, name: "Bertin", sex: "male", standardized_breed: "Unknown" });
    expect(schema.about.disambiguatingDescription).toBe("Gender: Male");
    expect(schema.name).toBe("Bertin");
  });

  test("should sanitize and format gender correctly", () => {
    const testCases = [
      { input: "male", expected: "Male" },
      { input: "FEMALE", expected: "Female" },
      { input: "M", expected: "Male" },
      { input: "F", expected: "Female" },
      { input: "unknown", expected: undefined },
    ];

    testCases.forEach(({ input, expected }) => {
      const dog = { ...mockDog, sex: input };
      const schema = generatePetSchema(dog);
      const facts = schema.about.disambiguatingDescription || "";
      const match = /Gender: (\w+)/.exec(facts);
      const genderProperty = match ? { value: match[1] } : undefined;

      if (expected) {
        expect(genderProperty.value).toBe(expected);
      } else {
        expect(genderProperty).toBeUndefined();
      }
    });
  });

  test("should combine description and properties.description", () => {
    const dogWithBothDescriptions = {
      ...mockDog,
      description: "Main description.",
      properties: {
        description: "Additional details.",
      },
    };

    const schema = generatePetSchema(dogWithBothDescriptions);
    expect(schema.description).toBe("Main description. Additional details.");
  });

  test("should include url when dog has slug", () => {
    const dogWithSlug = { ...mockDog, slug: "buddy-labrador-retriever" };
    const schema = generatePetSchema(dogWithSlug);
    expect(schema.url).toBe("https://www.rescuedogs.me/dogs/buddy-labrador-retriever");
  });

  test("should not include url when dog has no slug", () => {
    const schema = generatePetSchema(mockDog);
    expect(schema.url).toBeUndefined();
  });

  test("should handle null or undefined input", () => {
    expect(() => generatePetSchema(null)).not.toThrow();
    expect(() => generatePetSchema(undefined)).not.toThrow();
    expect(generatePetSchema(null)).toBeNull();
  });
});

describe("Schema.org Organization Markup", () => {
  const mockOrganization = {
    id: 1,
    name: "Happy Paws Rescue",
    description: "Dedicated to rescuing and rehoming dogs in need.",
    website_url: "https://happypaws.org",
    city: "San Francisco",
    country: "USA",
    logo_url: "https://images.rescuedogs.me/logo.png",
    total_dogs: 25,
    established_year: 2010,
  };

  test("should generate valid Organization schema with LocalBusiness and AnimalShelter types", () => {
    const schema = generateOrganizationSchema(mockOrganization);

    expect(schema).toEqual({
      "@context": "https://schema.org",
      "@type": ["LocalBusiness", "AnimalShelter"],
      name: "Happy Paws Rescue",
      description: "Dedicated to rescuing and rehoming dogs in need.",
      url: "https://happypaws.org",
      logo: "https://images.rescuedogs.me/logo.png",
      foundingDate: "2010",
      address: {
        "@type": "PostalAddress",
        addressLocality: "San Francisco",
        addressCountry: "USA",
      },
      serviceArea: {
        "@type": "Place",
        name: "San Francisco, USA",
      },
      knowsAbout: "Dog rescue and adoption services",
      additionalProperty: {
        "@type": "PropertyValue",
        name: "Available Dogs",
        value: 25,
      },
    });
  });

  test("should handle organization with minimal data", () => {
    const minimalOrg = {
      id: 2,
      name: "Small Rescue",
      website_url: "https://smallrescue.org",
    };

    const schema = generateOrganizationSchema(minimalOrg);

    expect(schema["@type"]).toEqual(["LocalBusiness", "AnimalShelter"]);
    expect(schema.name).toBe("Small Rescue");
    expect(schema.url).toBe("https://smallrescue.org");
    expect(schema.address).toBeUndefined();
    expect(schema.logo).toBeUndefined();
  });

  test("should handle null or undefined organization", () => {
    expect(generateOrganizationSchema(null)).toBeNull();
    expect(generateOrganizationSchema(undefined)).toBeNull();
  });
});

describe("Schema.org Breadcrumb Markup", () => {
  test("should generate valid BreadcrumbList schema for dog detail page", () => {
    const breadcrumbData = {
      items: [
        { name: "Home", url: "/" },
        { name: "Dogs", url: "/dogs" },
        { name: "Buddy", url: "/dogs/1" },
      ],
    };

    const schema = generateBreadcrumbSchema(breadcrumbData);

    expect(schema).toEqual({
      "@context": "https://schema.org",
      "@type": "BreadcrumbList",
      itemListElement: [
        {
          "@type": "ListItem",
          position: 1,
          name: "Home",
          item: "https://www.rescuedogs.me/",
        },
        {
          "@type": "ListItem",
          position: 2,
          name: "Dogs",
          item: "https://www.rescuedogs.me/dogs",
        },
        {
          "@type": "ListItem",
          position: 3,
          name: "Buddy",
          item: "https://www.rescuedogs.me/dogs/1",
        },
      ],
    });
  });

  test("should handle breadcrumbs without URLs (current page)", () => {
    const breadcrumbData = {
      items: [
        { name: "Home", url: "/" },
        { name: "Organizations", url: "/organizations" },
        { name: "Happy Paws Rescue" }, // No URL for current page
      ],
    };

    const schema = generateBreadcrumbSchema(breadcrumbData);
    const lastItem = schema.itemListElement[2];

    expect(lastItem.name).toBe("Happy Paws Rescue");
    expect(lastItem.item).toBeUndefined();
  });

  test("should double-prefix when absolute URLs are passed (callers must use relative paths)", () => {
    const breadcrumbData = {
      items: [
        { name: "Home", url: "https://www.rescuedogs.me" },
        { name: "Guides", url: "https://www.rescuedogs.me/guides" },
      ],
    };

    const schema = generateBreadcrumbSchema(breadcrumbData);

    expect(schema.itemListElement[0].item).toBe(
      "https://www.rescuedogs.mehttps://www.rescuedogs.me",
    );
    expect(schema.itemListElement[1].item).toBe(
      "https://www.rescuedogs.mehttps://www.rescuedogs.me/guides",
    );
  });
});

describe("Schema Validation Utilities", () => {
  test("should validate required Pet schema fields", () => {
    const validPet = {
      name: "Buddy",
      "@type": "ItemPage",
      about: { additionalType: "http://dbpedia.org/ontology/Dog" },
    };
    const invalidPet = { "@type": "ItemPage" }; // Missing name and about

    expect(validateSchemaData("Pet", validPet)).toBe(true);
    expect(validateSchemaData("Pet", invalidPet)).toBe(false);
  });

  test("should validate required Organization schema fields", () => {
    const validOrg = {
      name: "Happy Paws",
      "@type": ["LocalBusiness", "AnimalShelter"],
    };
    const invalidOrg = { "@type": ["LocalBusiness"] }; // Missing name

    expect(validateSchemaData("Organization", validOrg)).toBe(true);
    expect(validateSchemaData("Organization", invalidOrg)).toBe(false);
  });

  test("should validate JSON-LD format", () => {
    const validJsonLd = {
      "@context": "https://schema.org",
      "@type": "Pet",
      name: "Buddy",
    };

    const invalidJsonLd = {
      type: "Pet", // Missing @ prefix
      name: "Buddy",
    };

    expect(validateSchemaData("JsonLD", validJsonLd)).toBe(true);
    expect(validateSchemaData("JsonLD", invalidJsonLd)).toBe(false);
  });
});

describe("Status Availability Mapping", () => {
  test("should map available status to InStock", () => {
    const availability = getAvailability("available");
    expect(availability).toBe("https://schema.org/InStock");
  });

  test("should map adopted status to OutOfStock", () => {
    const availability = getAvailability("adopted");
    expect(availability).toBe("https://schema.org/OutOfStock");
  });

  test("should map reserved status to LimitedAvailability", () => {
    const availability = getAvailability("reserved");
    expect(availability).toBe("https://schema.org/LimitedAvailability");
  });

  test("should map unknown status to InStock", () => {
    const availability = getAvailability("unknown");
    expect(availability).toBe("https://schema.org/InStock");
  });

  test("should handle undefined status", () => {
    const availability = getAvailability(undefined);
    expect(availability).toBe("https://schema.org/InStock");
  });

  test("should handle null status", () => {
    const availability = getAvailability(null);
    expect(availability).toBe("https://schema.org/InStock");
  });

  test("should handle invalid status values", () => {
    const availability = getAvailability("invalid");
    expect(availability).toBe("https://schema.org/InStock");
  });
});

describe("the dog's age in JSON-LD (#635)", () => {
  const ageOf = (dog) =>
    generatePetSchema({ id: 3, name: "Pip", ...dog }).about.disambiguatingDescription;

  test("is the current age from the refreshed months, not the text as first read", () => {
    expect(ageOf({ age_text: "3 months", age_min_months: 15, age_max_months: 27 })).toBe("Age: 1 year");
  });

  test("is left out when only text is recorded", () => {
    expect(ageOf({ age_text: "3 months", sex: "female" })).toBe("Gender: Female");
  });
});
