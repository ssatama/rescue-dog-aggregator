# api/models/responses.py

"""
Response models for API endpoints.

This module contains Pydantic models for API response structures.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class FilterOption(BaseModel):
    """
    Model for a single filter option with count.

    Used in filter counts response to show each available option
    along with how many animals match that option.
    """

    value: str = Field(..., description="The filter value (e.g., 'Large', 'Puppy')")
    label: str = Field(..., description="Human-readable label for the option")
    count: int = Field(..., description="Number of animals matching this option", ge=0)


class LifestyleCount(BaseModel):
    """A lifestyle filter's counts, given every other active filter."""

    count: int = Field(..., ge=0, description="Dogs the filter would show")
    known: int = Field(..., ge=0, description="Dogs whose profile records this at all")


class LifestyleCounts(BaseModel):
    """Counts for the catalog's "Lives well with" and "Suits" filters."""

    good_with_kids: LifestyleCount
    good_with_dogs: LifestyleCount
    good_with_cats: LifestyleCount
    first_time_friendly: LifestyleCount
    energy_low: LifestyleCount
    energy_medium: LifestyleCount
    energy_high: LifestyleCount


class FilterCountsResponse(BaseModel):
    """
    Response model for filter counts endpoint.

    Provides counts for each filter option based on current filter context.
    Only includes options that have at least one matching animal.
    """

    total: int = Field(default=0, ge=0, description="Dogs matching every filter in the request, as the list returns them")
    size_options: list[FilterOption] = Field(default_factory=list, description="Available size options with counts")
    age_options: list[FilterOption] = Field(default_factory=list, description="Available age options with counts")
    sex_options: list[FilterOption] = Field(default_factory=list, description="Available sex options with counts")
    breed_options: list[FilterOption] = Field(default_factory=list, description="Available breed options with counts")
    organization_options: list[FilterOption] = Field(default_factory=list, description="Available organization options with counts")
    location_country_options: list[FilterOption] = Field(
        default_factory=list,
        description="Available location country options with counts",
    )
    available_country_options: list[FilterOption] = Field(
        default_factory=list,
        description="Available adoption country options with counts",
    )
    available_region_options: list[FilterOption] = Field(
        default_factory=list,
        description="Available adoption region options with counts",
    )
    lifestyle: LifestyleCounts | None = Field(default=None, description="Counts for the lifestyle filters")

    model_config = ConfigDict(
        # Add custom encoders if needed in the future
        # json_encoders can be replaced with custom serializers in v2
    )


class BreedGroupStats(BaseModel):
    """Model for breed group statistics."""

    name: str = Field(..., description="Breed group name")
    count: int = Field(..., description="Number of dogs in this breed group", ge=0)
    average_age_months: int | None = Field(None, description="Average age of the group's dogs with a known age")


class AgeDistribution(BaseModel):
    """Model for age distribution of a breed."""

    puppy: int = Field(..., description="Number of puppies (< 12 months)", ge=0)
    young: int = Field(..., description="Number of young dogs (12-36 months)", ge=0)
    adult: int = Field(..., description="Number of adult dogs (36-96 months)", ge=0)
    senior: int = Field(..., description="Number of senior dogs (96+ months)", ge=0)


class SizeDistribution(BaseModel):
    """Model for size distribution of a breed."""

    tiny: int = Field(..., description="Number of tiny dogs", ge=0)
    small: int = Field(..., description="Number of small dogs", ge=0)
    medium: int = Field(..., description="Number of medium dogs", ge=0)
    large: int = Field(..., description="Number of large dogs", ge=0)
    xlarge: int = Field(..., description="Number of extra large dogs", ge=0)


class ExperienceDistribution(BaseModel):
    """Model for experience level distribution of a breed."""

    first_time_ok: int = Field(..., description="Number suitable for first-time owners", ge=0)
    some_experience: int = Field(..., description="Number requiring some experience", ge=0)
    experienced: int = Field(..., description="Number requiring experienced owners", ge=0)


class SexDistribution(BaseModel):
    """Model for sex distribution of a breed."""

    male: int = Field(..., description="Number of male dogs", ge=0)
    female: int = Field(..., description="Number of female dogs", ge=0)


class PersonalityMetric(BaseModel):
    """Model for a single personality metric with percentage and label."""

    percentage: int = Field(..., description="Percentage value (0-100)", ge=0, le=100)
    label: str = Field(..., description="Human-readable label for the percentage")


class PersonalityMetrics(BaseModel):
    """Model for personality metrics from dog_profiler_data aggregation."""

    energy_level: PersonalityMetric = Field(..., description="Energy level metric")
    affection: PersonalityMetric = Field(..., description="Affection/sociability metric")
    trainability: PersonalityMetric = Field(..., description="Trainability metric")
    independence: PersonalityMetric = Field(..., description="Independence metric")


class QualifyingBreed(BaseModel):
    """Model for a qualifying breed with detailed statistics."""

    primary_breed: str = Field(..., description="Primary breed name")
    breed_slug: str = Field(..., description="URL-friendly breed slug")
    breed_type: str | None = Field(
        None,
        description="Breed type (purebred, mixed, crossbreed, unknown)",
    )
    breed_group: str | None = Field(None, description="Breed group classification")
    count: int = Field(..., description="Total number of dogs of this breed", ge=0)
    purebred_count: int = Field(default=0, description="How many of the count are purebred", ge=0)
    crossbreed_count: int = Field(default=0, description="How many of the count are crosses of this breed", ge=0)
    average_age_months: int | None = Field(None, description="Average age in months for this breed")
    organization_count: int = Field(..., description="Number of organizations with this breed", ge=0)
    organizations: list[str] = Field(default_factory=list, description="List of organization names (top 5)")
    age_distribution: AgeDistribution = Field(..., description="Age distribution for this breed")
    size_distribution: SizeDistribution = Field(..., description="Size distribution for this breed")
    sex_distribution: SexDistribution | None = Field(None, description="Sex distribution for this breed")
    personality_traits: list[str] = Field(default_factory=list, description="Top 5 personality traits from LLM analysis")
    experience_distribution: ExperienceDistribution = Field(..., description="Experience level distribution for this breed")
    personality_metrics: PersonalityMetrics | None = Field(None, description="Personality metrics from dog_profiler_data aggregation")


class OtherBreed(BaseModel):
    """A breed with too few dogs for a page of its own."""

    primary_breed: str = Field(..., description="Primary breed name")
    count: int = Field(..., description="Number of available dogs", ge=1)


class BreedStatsResponse(BaseModel):
    """
    Response model for breed statistics endpoint.

    Provides comprehensive breed statistics including total counts,
    breed group distribution, and detailed information for qualifying breeds.
    """

    total_dogs: int = Field(..., description="Total number of available dogs", ge=0)
    unique_breeds: int = Field(..., description="Number of unique breeds", ge=0)
    breed_groups: list[BreedGroupStats] = Field(default_factory=list, description="Distribution of dogs by breed group")
    qualifying_breeds: list[QualifyingBreed] = Field(default_factory=list, description="Breeds meeting the qualifying threshold")
    other_breeds: list[OtherBreed] = Field(default_factory=list, description="Breeds below the threshold, which have no page (mixes excluded)")
    purebred_count: int = Field(default=0, description="Number of purebred dogs", ge=0)
    crossbreed_count: int = Field(default=0, description="Number of crossbreed dogs", ge=0)


class SitemapDog(BaseModel):
    """A dog as the website's sitemaps need it."""

    id: int
    slug: str
    name: str
    breed: str | None = None
    primary_image_url: HttpUrl | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    profile_description: str | None = Field(None, description="The AI-written story")
    description: str | None = Field(None, description="The rescue's own text, only when there is no AI-written story")


class DogNeighbor(BaseModel):
    """Just enough of a dog to link to it and prefetch its photo."""

    slug: str
    name: str
    primary_image_url: str | None = None


class NeighborsResponse(BaseModel):
    """The previous and next dog in the list, or None when there is none."""

    prev: DogNeighbor | None = None
    next: DogNeighbor | None = None


class SuggestBreed(BaseModel):
    name: str
    slug: str
    count: int
    matched_synonym: str | None = None


class SuggestRescue(BaseModel):
    id: int
    name: str
    slug: str
    count: int


class SuggestDog(BaseModel):
    name: str
    slug: str
    breed: str | None = None
    rescue: str
    image: str | None = None


class SuggestFilter(BaseModel):
    label: str
    params: dict[str, str]


class SuggestResponse(BaseModel):
    """Search-box suggestions, grouped by what a result would open (#491)."""

    breeds: list[SuggestBreed]
    rescues: list[SuggestRescue]
    dogs: list[SuggestDog]
    filters: list[SuggestFilter]
