import { z } from "zod";

export const ApiDogProfilerDataSchema = z
  .object({
    name: z.string().optional(),
    breed: z.string().optional(),
    tagline: z.string().optional(),
    description: z.string().optional(),
    personalityTraits: z.array(z.string()).optional(),
    favoriteActivities: z.array(z.string()).optional(),
    uniqueQuirk: z.string().optional(),
    energyLevel: z
      .enum(["low", "medium", "high", "very_high"])
      .optional(),
    trainability: z
      .enum(["easy", "moderate", "challenging", "very_challenging"])
      .optional(),
    experienceLevel: z
      .enum(["first_time_ok", "some_experience", "experienced_only"])
      .optional(),
    sociability: z
      .enum([
        "reserved",
        "moderate",
        "social",
        "very_social",
        "independent",
        "needs_work",
        "selective",
      ])
      .optional(),
    confidence: z
      .enum(["shy", "moderate", "confident", "very_confident", "very_shy"])
      .optional(),
    homeType: z
      .enum(["apartment_ok", "house_preferred", "house_required"])
      .optional(),
    exerciseNeeds: z.enum(["minimal", "moderate", "high"]).optional(),
    groomingNeeds: z.enum(["minimal", "weekly", "frequent"]).optional(),
    yardRequired: z.boolean().optional(),
    goodWithDogs: z.enum(["yes", "no", "maybe", "unknown"]).optional(),
    goodWithCats: z.enum(["yes", "no", "maybe", "unknown"]).optional(),
    goodWithChildren: z
      .enum(["yes", "no", "maybe", "unknown"])
      .optional(),
    medicalNeeds: z.string().optional(),
    specialNeeds: z.string().optional(),
    neutered: z.boolean().optional(),
    vaccinated: z.boolean().optional(),
    readyToTravel: z.boolean().optional(),
    adoptionFeeEuros: z.number().optional(),
    confidenceScores: z.record(z.string(), z.number()).optional(),
    qualityScore: z.number().optional(),
    modelUsed: z.string().optional(),
    profiledAt: z.string().optional(),
    profilerVersion: z.string().optional(),
    promptVersion: z.string().optional(),
    processingTimeMs: z.number().optional(),
    sourceReferences: z.record(z.string(), z.string()).optional(),
  })
  .passthrough();

export const ApiOrganizationEmbeddedSchema = z
  .object({
    id: z.number().optional(),
    name: z.string(),
    slug: z.string().optional(),
    logo_url: z.string().optional(),
    website_url: z.string().optional(),
    country: z.string().optional(),
    city: z.string().optional(),
    ships_to: z.array(z.string()).optional(),
  })
  .passthrough();

export const DogImageSchema = z.object({
  url: z.string(),
  width: z.number().optional(),
  height: z.number().optional(),
});

export const ApiDogSchema = z
  .object({
    id: z.union([z.number(), z.string()]),
    name: z.string(),
    external_id: z.string().optional(),
    slug: z.string().optional(),
    breed: z.string().optional(),
    primary_breed: z.string().optional(),
    standardized_breed: z.string().optional(),
    secondary_breed: z.string().optional(),
    age: z.string().optional(),
    age_text: z.string().optional(),
    age_months: z.number().optional(),
    age_min_months: z.number().optional(),
    age_max_months: z.number().optional(),
    sex: z.string().optional(),
    size: z.string().optional(),
    standardized_size: z.string().optional(),
    color: z.string().optional(),
    special_needs: z.boolean().optional(),
    good_with_children: z.boolean().optional(),
    good_with_dogs: z.boolean().optional(),
    good_with_cats: z.boolean().optional(),
    description: z.string().optional(),
    status: z.string().optional(),
    adoption_url: z.string().optional(),
    primary_image_url: z.string().optional(),
    image: z.string().optional(),
    main_image: z.string().optional(),
    images: z.array(DogImageSchema).optional(),
    location: z.string().optional(),
    city: z.string().optional(),
    state: z.string().optional(),
    country: z.string().optional(),
    created_at: z.string().optional(),
    updated_at: z.string().optional(),
    organization: z
      .union([ApiOrganizationEmbeddedSchema, z.string()])
      .optional(),
    dogProfilerData: ApiDogProfilerDataSchema.optional(),
    dog_profiler_data: ApiDogProfilerDataSchema.optional(),
    personality_traits: z.array(z.string()).optional(),
    quality_score: z.number().optional(),
  })
  .passthrough();

export const QualifyingBreedSchema = z
  .object({
    primary_breed: z.string(),
    breed_slug: z.string(),
    breed_type: z.string().optional(),
    breed_group: z.string().optional(),
    count: z.number(),
    average_age_months: z.number().optional(),
    organizations: z.array(z.string()).optional(),
    organization_count: z.number().optional(),
    countries: z.array(z.string()).optional(),
    country_count: z.number().optional(),
  })
  .passthrough();

export const BreedGroupSchema = z
  .object({
    name: z.string(),
    count: z.number(),
    average_age_months: z.number().optional(),
  })
  .passthrough();

export const BreedStatsSchema = z
  .object({
    total_dogs: z.number(),
    total_breeds: z.number().optional(),
    breed_groups: z.array(BreedGroupSchema).optional(),
    qualifying_breeds: z.array(QualifyingBreedSchema).optional(),
    // Too few dogs for a page of their own (#668)
    other_breeds: z.array(z.object({ primary_breed: z.string(), count: z.number() })).optional(),
  })
  .passthrough();

export const CountryStatItemSchema = z
  .object({
    country: z.string(),
    count: z.number(),
  })
  .passthrough();

export const StatisticsOrganizationSchema = z
  .object({
    id: z.number(),
    name: z.string(),
    slug: z.string().optional(),
    dog_count: z.number().optional(),
    total_dogs: z.number().optional(),
    ships_to: z.array(z.string()).optional(),
    service_regions: z.array(z.string()).optional(),
    recent_dogs: z
      .array(
        z
          .object({
            id: z.union([z.number(), z.string()]),
            name: z.string(),
            thumbnail_url: z.string().optional(),
            primary_image_url: z.string().optional(),
          })
          .passthrough(),
      )
      .optional(),
    new_this_week: z.number().optional(),
    social_media: z.record(z.string(), z.string()).optional(),
    logo_url: z.string().nullable().optional(),
    country: z.string().nullable().optional(),
    city: z.string().nullable().optional(),
  })
  .passthrough();

export const StatisticsSchema = z
  .object({
    total_dogs: z.number(),
    total_organizations: z.number(),
    countries: z.array(CountryStatItemSchema).optional(),
    organizations: z.array(StatisticsOrganizationSchema).optional(),
  })
  .passthrough();

export const CountryStatsItemSchema = z
  .object({
    code: z.string(),
    name: z.string(),
    count: z.number(),
    organizations: z.number().optional(),
  })
  .passthrough();

export const CountryStatsResponseSchema = z
  .object({
    total: z.number(),
    countries: z.array(CountryStatsItemSchema),
  })
  .passthrough();

export const SitemapDogSchema = z.object({
  id: z.number(),
  slug: z.string(),
  name: z.string(),
  breed: z.string().optional(),
  primary_image_url: z.string().optional(),
  created_at: z.string().optional(),
  updated_at: z.string().optional(),
  /** The AI-written story */
  profile_description: z.string().optional(),
  /** The rescue's own text, only when there is no AI-written story */
  description: z.string().optional(),
});

export const BreedWithImagesSchema = z
  .object({
    primary_breed: z.string(),
    breed_slug: z.string().optional(),
    breed_group: z.string().optional(),
    breed_type: z.string().optional(),
    count: z.number().optional(),
    /** A breed page covers the breed and its crosses; these split the count. */
    purebred_count: z.number().optional(),
    crossbreed_count: z.number().optional(),
    /** Aggregated across the breed, not taken from one sample dog. */
    personality_traits: z.array(z.string()).optional(),
    sample_dogs: z
      .array(
        z
          .object({
            name: z.string().optional(),
            slug: z.string().optional(),
            primary_image_url: z.string().optional(),
            age_group: z.string().optional(),
            age_text: z.string().optional(),
            sex: z.string().optional(),
            personality_traits: z.array(z.string()).optional(),
          })
          .passthrough(),
      )
      .optional(),
  })
  .passthrough();

export const SwipeApiDogSchema = z
  .object({
    id: z.number(),
    name: z.string(),
    breed: z.string().optional(),
    age: z.string().optional(),
    age_min_months: z.number().optional(),
    age_max_months: z.number().optional(),
    image_url: z.string().optional(),
    primary_image_url: z.string().optional(),
    main_image: z.string().optional(),
    image: z.string().optional(),
    organization_name: z.string().optional(),
    organization: z
      .union([z.object({ name: z.string().optional() }).passthrough(), z.string()])
      .optional(),
    location: z.string().optional(),
    slug: z.string().optional(),
    tagline: z.string().optional(),
    description: z.string().optional(),
    personality_traits: z.array(z.string()).optional(),
    energy_level: z.union([z.number(), z.string()]).optional(),
    unique_quirk: z.string().optional(),
    special_characteristic: z.string().optional(),
    quality_score: z.number().optional(),
    created_at: z.string().optional(),
  })
  .passthrough();

export const SwipeResponseSchema = z
  .object({
    dogs: z.array(SwipeApiDogSchema),
    hasMore: z.boolean().optional(),
    nextOffset: z.number().optional(),
    total: z.number().optional(),
  })
  .passthrough();

export type SitemapDog = z.infer<typeof SitemapDogSchema>;
export type BreedStats = z.infer<typeof BreedStatsSchema>;
export type Statistics = z.infer<typeof StatisticsSchema>;
export type StatisticsOrganization = z.infer<
  typeof StatisticsOrganizationSchema
>;
export type BreedWithImages = z.infer<typeof BreedWithImagesSchema>;
export type CountryStatsResponse = z.infer<typeof CountryStatsResponseSchema>;
