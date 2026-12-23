"""Breed statistics for the breed pages."""

import logging

from psycopg2.extras import RealDictCursor

from api.exceptions import APIException
from api.services.animal_service import assessed, companion_answer
from api.utils.availability import publicly_available
from utils.breed_utils import QUALIFYING_BREED_MIN_COUNT, generate_breed_slug

logger = logging.getLogger(__name__)


class BreedService:
    """Numbers and sample dogs per breed."""

    def __init__(self, cursor: RealDictCursor):
        self.cursor = cursor

    def get_breed_stats(self) -> dict:
        """
        Get breed statistics aggregated by primary_breed.

        Returns data structure for /api/breeds/stats endpoint including:
        - Total dogs
        - Unique breeds count
        - Breed groups distribution
        - Qualifying breeds (see QUALIFYING_BREED_MIN_COUNT) with details
        """
        try:
            # Get total dog count
            self.cursor.execute(
                f"""
                SELECT COUNT(*) as total
                FROM animals a
                JOIN organizations o ON a.organization_id = o.id
                WHERE a.animal_type = 'dog'
                AND {publicly_available("a")}
                AND o.active = TRUE
            """
            )
            total_dogs = self.cursor.fetchone()["total"]

            # Get unique breed count (where primary_breed is not null)
            self.cursor.execute(
                f"""
                SELECT COUNT(DISTINCT primary_breed) as count
                FROM animals a
                JOIN organizations o ON a.organization_id = o.id
                WHERE a.animal_type = 'dog'
                AND {publicly_available("a")}
                AND o.active = TRUE
                AND a.primary_breed IS NOT NULL
            """
            )
            unique_breeds = self.cursor.fetchone()["count"]

            # Get breed groups distribution
            self.cursor.execute(
                f"""
                SELECT
                    COALESCE(breed_group, 'Unknown') as group_name,
                    COUNT(*) as count,
                    ROUND(AVG((a.age_min_months + a.age_max_months) / 2.0) FILTER (WHERE a.age_min_months IS NOT NULL AND a.age_max_months IS NOT NULL)) as average_age_months
                FROM animals a
                JOIN organizations o ON a.organization_id = o.id
                WHERE a.animal_type = 'dog'
                AND {publicly_available("a")}
                AND o.active = TRUE
                GROUP BY COALESCE(breed_group, 'Unknown')
                ORDER BY count DESC
            """
            )
            # The group's own average age, over the same dogs as its count
            # (the Mixed page shows both), worked out as each breed's is
            breed_groups = [{"name": row["group_name"], "count": row["count"], "average_age_months": row.get("average_age_months")} for row in self.cursor.fetchall()]

            # Get qualifying breeds with organization distribution
            self.cursor.execute(
                f"""
                WITH breed_stats AS (
                    SELECT
                        a.primary_breed,
                        a.breed_slug,
                        CASE
                            WHEN bool_or(a.breed_type = 'purebred') THEN 'purebred'
                            WHEN bool_or(a.breed_type = 'crossbreed') THEN 'crossbreed'
                            ELSE MIN(a.breed_type)
                        END AS breed_type,
                        COUNT(*) FILTER (WHERE a.breed_type = 'purebred') AS purebred_count,
                        COUNT(*) FILTER (WHERE a.breed_type = 'crossbreed') AS crossbreed_count,
                        a.breed_group,
                        COUNT(*) as count,
                        -- Calculate average age in months
                        ROUND(AVG((a.age_min_months + a.age_max_months) / 2.0) FILTER (WHERE a.age_min_months IS NOT NULL AND a.age_max_months IS NOT NULL)) as average_age_months,
                        COUNT(DISTINCT a.organization_id) as org_count,
                        ARRAY_AGG(DISTINCT o.name ORDER BY o.name) as organizations,
                        -- Age distribution
                        COUNT(*) FILTER (WHERE a.age_max_months < 12) as puppy_count,
                        COUNT(*) FILTER (WHERE a.age_min_months >= 12 AND a.age_max_months <= 36) as young_count,
                        COUNT(*) FILTER (WHERE a.age_min_months >= 36 AND a.age_max_months <= 96) as adult_count,
                        COUNT(*) FILTER (WHERE a.age_min_months >= 96) as senior_count,
                        -- Size distribution
                        COUNT(*) FILTER (WHERE a.standardized_size = 'Tiny') as tiny_count,
                        COUNT(*) FILTER (WHERE a.standardized_size = 'Small') as small_count,
                        COUNT(*) FILTER (WHERE a.standardized_size = 'Medium') as medium_count,
                        COUNT(*) FILTER (WHERE a.standardized_size = 'Large') as large_count,
                        COUNT(*) FILTER (WHERE a.standardized_size = 'XLarge') as xlarge_count,
                        -- Experience level distribution: the profile's own answers, guesses left out (#696)
                        COUNT(*) FILTER (WHERE {assessed("experience_level")} = 'first_time_ok') as first_time_ok_count,
                        COUNT(*) FILTER (WHERE {assessed("experience_level")} = 'some_experience') as some_experience_count,
                        COUNT(*) FILTER (WHERE {assessed("experience_level")} = 'experienced_only') as experienced_count,
                        -- Sex distribution
                        COUNT(*) FILTER (WHERE a.sex = 'Male') as male_count,
                        COUNT(*) FILTER (WHERE a.sex = 'Female') as female_count,
                        -- Personality metrics for bar charts
                        COUNT(*) FILTER (WHERE a.dog_profiler_data IS NOT NULL) as total_with_profiler_data,
                        -- Energy Level
                        COUNT(*) FILTER (WHERE {assessed("energy_level")} = 'low') as energy_low_count,
                        COUNT(*) FILTER (WHERE {assessed("energy_level")} = 'medium') as energy_medium_count,
                        COUNT(*) FILTER (WHERE {assessed("energy_level")} IN ('high', 'very_high')) as energy_high_count,
                        -- Confidence (as proxy for trainability/independence)
                        COUNT(*) FILTER (WHERE {assessed("confidence")} IN ('very_confident', 'confident')) as confidence_high_count,
                        COUNT(*) FILTER (WHERE {assessed("confidence")} = 'moderate') as confidence_moderate_count,
                        COUNT(*) FILTER (WHERE {assessed("confidence")} IN ('shy', 'very_shy')) as confidence_low_count,
                        -- Good with dogs (as proxy for affection/sociability), as the dog's card answers it (#658)
                        COUNT(*) FILTER (WHERE {companion_answer("good_with_dogs")} = 'yes') as good_with_dogs_yes_count,
                        COUNT(*) FILTER (WHERE {companion_answer("good_with_dogs")} = 'selective') as good_with_dogs_sometimes_count,
                        COUNT(*) FILTER (WHERE {companion_answer("good_with_dogs")} = 'no') as good_with_dogs_no_count
                    FROM animals a
                    JOIN organizations o ON a.organization_id = o.id
                    WHERE a.animal_type = 'dog'
                    AND {publicly_available("a")}
                    AND o.active = TRUE
                    AND a.primary_breed IS NOT NULL
                    GROUP BY a.primary_breed, a.breed_slug, a.breed_group
                    HAVING COUNT(*) >= %s
                ),
                breed_traits AS (
                    -- LLM profiles vary the case of a trait ("Affectionate" / "affectionate"),
                    -- so count case-insensitively and show one sentence-case spelling
                    SELECT
                        a.primary_breed,
                        UPPER(LEFT(LOWER(trait), 1)) || SUBSTRING(LOWER(trait) FROM 2) as trait,
                        COUNT(*) as trait_count
                    FROM animals a
                    JOIN organizations o ON a.organization_id = o.id
                    CROSS JOIN LATERAL jsonb_array_elements_text(
                        COALESCE(a.dog_profiler_data->'personality_traits', '[]'::jsonb)
                    ) AS trait
                    WHERE a.animal_type = 'dog'
                    AND {publicly_available("a")}
                    AND o.active = TRUE
                    AND a.primary_breed IS NOT NULL
                    AND a.dog_profiler_data IS NOT NULL
                    AND a.dog_profiler_data != '{{}}'::jsonb
                    AND jsonb_typeof(a.dog_profiler_data->'personality_traits') = 'array'
                    GROUP BY a.primary_breed, LOWER(trait)
                ),
                top_traits AS (
                    SELECT
                        primary_breed,
                        ARRAY_AGG(trait ORDER BY row_num) FILTER (WHERE row_num <= 5) as top_personality_traits
                    FROM (
                        SELECT
                            primary_breed,
                            trait,
                            trait_count,
                            ROW_NUMBER() OVER (PARTITION BY primary_breed ORDER BY trait_count DESC, trait) as row_num
                        FROM breed_traits
                    ) ranked_traits
                    GROUP BY primary_breed
                )
                SELECT
                    bs.*,
                    COALESCE(tt.top_personality_traits, ARRAY[]::text[]) as personality_traits
                FROM breed_stats bs
                LEFT JOIN top_traits tt ON bs.primary_breed = tt.primary_breed
                ORDER BY bs.count DESC
            """,
                (QUALIFYING_BREED_MIN_COUNT,),
            )

            qualifying_breeds = []
            for row in self.cursor.fetchall():
                # Use stored breed_slug or generate if missing
                breed_slug = row["breed_slug"] or generate_breed_slug(row["primary_breed"])

                # Calculate personality metrics percentages
                total_with_data = row["total_with_profiler_data"] or 0
                personality_metrics = None

                if total_with_data > 0:
                    # Energy level calculation - convert to 0-100 scale
                    energy_total = row["energy_low_count"] + row["energy_medium_count"] + row["energy_high_count"]
                    if energy_total > 0:
                        # Weight: low=1, medium=2, high=3, then scale to 0-100
                        energy_weighted = row["energy_low_count"] * 1 + row["energy_medium_count"] * 2 + row["energy_high_count"] * 3
                        energy_percentage = int((energy_weighted / (energy_total * 3)) * 100)
                    else:
                        energy_percentage = 50  # Default to medium if no data

                    # Affection (using good_with_dogs as proxy) - higher is more affectionate
                    dogs_total = row["good_with_dogs_yes_count"] + row["good_with_dogs_sometimes_count"] + row["good_with_dogs_no_count"]
                    if dogs_total > 0:
                        # Weight: yes=3, sometimes=2, no=1, then scale to 0-100
                        affection_weighted = row["good_with_dogs_yes_count"] * 3 + row["good_with_dogs_sometimes_count"] * 2 + row["good_with_dogs_no_count"] * 1
                        affection_percentage = int((affection_weighted / (dogs_total * 3)) * 100)
                    else:
                        affection_percentage = 70  # Default to high affection if no data

                    # Trainability (using confidence as proxy) - higher confidence = better trainability
                    confidence_total = row["confidence_high_count"] + row["confidence_moderate_count"] + row["confidence_low_count"]
                    if confidence_total > 0:
                        # Weight: high=3, moderate=2, low=1, then scale to 0-100
                        trainability_weighted = row["confidence_high_count"] * 3 + row["confidence_moderate_count"] * 2 + row["confidence_low_count"] * 1
                        trainability_percentage = int((trainability_weighted / (confidence_total * 3)) * 100)
                    else:
                        trainability_percentage = 60  # Default to moderate if no data

                    # Independence (inverse of confidence - lower confidence = more independent)
                    # We'll invert the trainability score
                    independence_percentage = 100 - trainability_percentage

                    # Create labels based on percentages
                    def get_energy_label(percentage):
                        if percentage <= 33:
                            return "Low"
                        elif percentage <= 50:
                            return "Low-Medium"
                        elif percentage <= 66:
                            return "Medium"
                        elif percentage <= 83:
                            return "Medium-High"
                        else:
                            return "High"

                    def get_level_label(percentage):
                        if percentage <= 20:
                            return "Very Low"
                        elif percentage <= 40:
                            return "Low"
                        elif percentage <= 60:
                            return "Moderate"
                        elif percentage <= 80:
                            return "High"
                        else:
                            return "Very High"

                    def get_trainability_label(percentage):
                        if percentage <= 40:
                            return "Challenging"
                        elif percentage <= 60:
                            return "Moderate"
                        elif percentage <= 80:
                            return "Good"
                        else:
                            return "Excellent"

                    personality_metrics = {
                        "energy_level": {
                            "percentage": energy_percentage,
                            "label": get_energy_label(energy_percentage),
                        },
                        "affection": {
                            "percentage": affection_percentage,
                            "label": get_level_label(affection_percentage),
                        },
                        "trainability": {
                            "percentage": trainability_percentage,
                            "label": get_trainability_label(trainability_percentage),
                        },
                        "independence": {
                            "percentage": independence_percentage,
                            "label": get_level_label(independence_percentage),
                        },
                    }

                breed_data = {
                    "primary_breed": row["primary_breed"],
                    "breed_slug": breed_slug,
                    "breed_type": row["breed_type"],
                    "breed_group": row["breed_group"],
                    "count": row["count"],
                    # The page covers the breed and its crosses; expose the
                    # split so the heading can say so instead of implying all
                    # of them are purebred.
                    "purebred_count": row["purebred_count"],
                    "crossbreed_count": row["crossbreed_count"],
                    "average_age_months": row["average_age_months"],  # Add actual average age
                    "organization_count": row["org_count"],
                    "organizations": row["organizations"][:5] if row["organizations"] else [],  # Limit to top 5 orgs
                    "age_distribution": {
                        "puppy": row["puppy_count"],
                        "young": row["young_count"],
                        "adult": row["adult_count"],
                        "senior": row["senior_count"],
                    },
                    "size_distribution": {
                        "tiny": row["tiny_count"],
                        "small": row["small_count"],
                        "medium": row["medium_count"],
                        "large": row["large_count"],
                        "xlarge": row["xlarge_count"],
                    },
                    "sex_distribution": {
                        "male": row["male_count"],
                        "female": row["female_count"],
                    },
                    "personality_traits": row["personality_traits"] if row["personality_traits"] else [],
                    "experience_distribution": {
                        "first_time_ok": row["first_time_ok_count"],
                        "some_experience": row["some_experience_count"],
                        "experienced": row["experienced_count"],
                    },
                }

                # Only add personality_metrics if we have data
                if personality_metrics:
                    breed_data["personality_metrics"] = personality_metrics

                qualifying_breeds.append(breed_data)

            # Get purebred and crossbreed counts
            self.cursor.execute(
                f"""
                SELECT
                    COUNT(*) FILTER (WHERE breed_type = 'purebred') as purebred_count,
                    COUNT(*) FILTER (WHERE breed_type = 'crossbreed') as crossbreed_count
                FROM animals a
                JOIN organizations o ON a.organization_id = o.id
                WHERE a.animal_type = 'dog'
                AND {publicly_available("a")}
                AND o.active = TRUE
            """
            )
            breed_type_counts = self.cursor.fetchone()

            # Breeds without a page of their own, so the hub can still link
            # each one to the catalog (#668). Mixes are the Mixed page's.
            self.cursor.execute(
                f"""
                SELECT a.primary_breed, COUNT(*) as count
                FROM animals a
                JOIN organizations o ON a.organization_id = o.id
                WHERE a.animal_type = 'dog'
                AND {publicly_available("a")}
                AND o.active = TRUE
                AND a.primary_breed IS NOT NULL
                AND a.primary_breed <> 'Unknown'
                AND a.breed_type IS DISTINCT FROM 'mixed'
                AND a.breed_group IS DISTINCT FROM 'Mixed'
                GROUP BY a.primary_breed
                ORDER BY a.primary_breed
            """
            )
            with_page = {breed["primary_breed"] for breed in qualifying_breeds}
            other_breeds = [{"primary_breed": row["primary_breed"], "count": row["count"]} for row in self.cursor.fetchall() if row["primary_breed"] not in with_page]

            return {
                "total_dogs": total_dogs,
                "unique_breeds": unique_breeds,
                "breed_groups": breed_groups,
                "purebred_count": breed_type_counts["purebred_count"] or 0,
                "crossbreed_count": breed_type_counts["crossbreed_count"] or 0,
                "qualifying_breeds": qualifying_breeds,
                "other_breeds": other_breeds,
            }

        except Exception as e:
            logger.error(f"Error in get_breed_stats: {e}")
            raise APIException(
                status_code=500,
                detail="Failed to fetch breed statistics",
                error_code="INTERNAL_ERROR",
            )

    def get_breeds_with_images(
        self,
        breed_type: str = None,
        breed_group: str = None,
        min_count: int = 0,
        limit: int = 10,
    ) -> list[dict]:
        """Get breeds with sample dog images for the breeds overview page."""
        try:
            # Build WHERE conditions for counting ALL dogs (not just with images)
            count_conditions = [
                "a.animal_type = 'dog'",
                publicly_available("a"),
                "o.active = TRUE",
            ]

            # Build WHERE conditions for sample dogs (must have images)
            sample_conditions = [
                "a.animal_type = 'dog'",
                publicly_available("a"),
                "o.active = TRUE",
                "a.primary_image_url IS NOT NULL",
            ]
            # One list per WHERE: the SQL reads the counts' filters, then
            # min_count and limit, then the sample dogs' filters
            filter_params = []

            if breed_type:
                if breed_type == "mixed":
                    count_conditions.append("a.breed_group = 'Mixed'")
                    sample_conditions.append("a.breed_group = 'Mixed'")
                else:
                    count_conditions.append("a.breed_type = %s")
                    sample_conditions.append("a.breed_type = %s")
                    filter_params.append(breed_type)

            if breed_group:
                count_conditions.append("a.breed_group = %s")
                sample_conditions.append("a.breed_group = %s")
                filter_params.append(breed_group)

            if breed_type != "mixed":
                # A breed the rescue didn't state is NULL since #568, not a breed group
                count_conditions.append("a.primary_breed IS NOT NULL")

            count_where_clause = " AND ".join(count_conditions)
            sample_where_clause = " AND ".join(sample_conditions)

            # Get breeds with counts and sample dogs
            # For mixed breeds, group by breed_group instead of primary_breed
            if breed_type == "mixed":
                query = f"""
                WITH breed_counts AS (
                    SELECT
                        'Mixed Breed' as primary_breed,
                        'mixed-breed' as breed_slug,
                        'mixed' as breed_type,
                        'Mixed' as breed_group,
                        COUNT(DISTINCT a.id) as count
                    FROM animals a
                    JOIN organizations o ON a.organization_id = o.id
                    WHERE {count_where_clause}
                    HAVING COUNT(DISTINCT a.id) >= %s
                    LIMIT %s
                ),
                sample_dogs AS (
                    SELECT DISTINCT ON (a.id)
                        a.id,
                        a.name,
                        a.slug,
                        a.primary_image_url,
                        a.age_text,
                        CASE
                            WHEN a.age_min_months < 12 THEN 'Puppy'
                            WHEN a.age_min_months < 36 THEN 'Young'
                            WHEN a.age_min_months < 84 THEN 'Adult'
                            ELSE 'Senior'
                        END as age_group,
                        a.sex,
                        a.dog_profiler_data->'personality_traits' as personality_traits,
                        ROW_NUMBER() OVER (
                            ORDER BY
                                CASE WHEN a.primary_image_url IS NOT NULL THEN 0 ELSE 1 END,
                                a.created_at DESC
                        ) as rn
                    FROM animals a
                    JOIN organizations o ON a.organization_id = o.id
                    WHERE {sample_where_clause}
                )
                SELECT
                    bc.primary_breed,
                    bc.breed_slug,
                    bc.breed_type,
                    bc.breed_group,
                    bc.count,
                    COALESCE(
                        json_agg(
                            json_build_object(
                                'name', sd.name,
                                'slug', sd.slug,
                                'primary_image_url', sd.primary_image_url,
                                'age_text', sd.age_text,
                                'age_group', sd.age_group,
                                'sex', sd.sex,
                                'personality_traits', COALESCE(sd.personality_traits, '[]'::jsonb)
                            ) ORDER BY sd.rn
                        ) FILTER (WHERE sd.rn <= 5 AND sd.name IS NOT NULL),
                        '[]'::json
                    ) as sample_dogs
                FROM breed_counts bc
                LEFT JOIN sample_dogs sd ON sd.rn <= 5
                GROUP BY bc.primary_breed, bc.breed_slug, bc.breed_type, bc.breed_group, bc.count
                ORDER BY bc.count DESC
            """
            else:
                query = f"""
                WITH breed_counts AS (
                    SELECT
                        a.primary_breed,
                        a.breed_slug,
                        CASE
                            WHEN bool_or(a.breed_type = 'purebred') THEN 'purebred'
                            WHEN bool_or(a.breed_type = 'crossbreed') THEN 'crossbreed'
                            ELSE MIN(a.breed_type)
                        END AS breed_type,
                        COUNT(*) FILTER (WHERE a.breed_type = 'purebred') AS purebred_count,
                        COUNT(*) FILTER (WHERE a.breed_type = 'crossbreed') AS crossbreed_count,
                        a.breed_group,
                        COUNT(DISTINCT a.id) as count
                    FROM animals a
                    JOIN organizations o ON a.organization_id = o.id
                    WHERE {count_where_clause}
                    GROUP BY a.primary_breed, a.breed_slug, a.breed_group
                    HAVING COUNT(DISTINCT a.id) >= %s
                    ORDER BY COUNT(DISTINCT a.id) DESC
                    LIMIT %s
                ),
                sample_dogs AS (
                    SELECT DISTINCT ON (a.primary_breed, a.id)
                        a.primary_breed,
                        a.id,
                        a.name,
                        a.slug,
                        a.primary_image_url,
                        a.age_text,
                        CASE
                            WHEN a.age_min_months < 12 THEN 'Puppy'
                            WHEN a.age_min_months < 36 THEN 'Young'
                            WHEN a.age_min_months < 84 THEN 'Adult'
                            ELSE 'Senior'
                        END as age_group,
                        a.sex,
                        a.dog_profiler_data->'personality_traits' as personality_traits,
                        ROW_NUMBER() OVER (
                            PARTITION BY a.primary_breed
                            ORDER BY
                                CASE WHEN a.primary_image_url IS NOT NULL THEN 0 ELSE 1 END,
                                a.created_at DESC
                        ) as rn
                    FROM animals a
                    JOIN organizations o ON a.organization_id = o.id
                    JOIN breed_counts bc ON a.primary_breed = bc.primary_breed
                    WHERE {sample_where_clause}
                )
                SELECT
                    bc.primary_breed,
                    bc.breed_slug,
                    bc.breed_type,
                    bc.breed_group,
                    bc.count,
                    COALESCE(
                        json_agg(
                            json_build_object(
                                'name', sd.name,
                                'slug', sd.slug,
                                'primary_image_url', sd.primary_image_url,
                                'age_text', sd.age_text,
                                'age_group', sd.age_group,
                                'sex', sd.sex,
                                'personality_traits', COALESCE(sd.personality_traits, '[]'::jsonb)
                            ) ORDER BY sd.rn
                        ) FILTER (WHERE sd.rn <= 5 AND sd.name IS NOT NULL),
                        '[]'::json
                    ) as sample_dogs
                FROM breed_counts bc
                LEFT JOIN sample_dogs sd ON bc.primary_breed = sd.primary_breed AND sd.rn <= 5
                GROUP BY bc.primary_breed, bc.breed_slug, bc.breed_type, bc.breed_group, bc.count
                ORDER BY bc.count DESC
            """

            params = [*filter_params, min_count, limit, *filter_params]
            self.cursor.execute(query, params)
            results = self.cursor.fetchall()

            breeds_with_images = []
            for row in results:
                breeds_with_images.append(
                    {
                        "primary_breed": row["primary_breed"],
                        "breed_slug": row["breed_slug"],
                        "breed_type": row["breed_type"],
                        "breed_group": row["breed_group"],
                        "count": row["count"],
                        "sample_dogs": row["sample_dogs"] if row["sample_dogs"] else [],
                    }
                )

            return breeds_with_images

        except Exception as e:
            logger.error(f"Error in get_breeds_with_images: {e}")
            raise APIException(
                status_code=500,
                detail="Failed to fetch breeds with images",
                error_code="INTERNAL_ERROR",
            )
