"""Name cleaning with names seen in production (#505)."""

import pytest

from scrapers.validation.animal_validator import AnimalValidator
from scrapers.validation.name_cleaner import clean_name


@pytest.mark.unit
class TestCleanName:
    @pytest.mark.parametrize(
        ("name", "breed", "expected"),
        [
            ("Ally OVERLOOKED", "Mixed Breed", "Ally"),
            ("Vinnie HOME NEEDED", "Mixed Breed", "Vinnie"),
            ("Max - EXPERIENCED HOME NEEDED", "Mixed Breed", "Max"),
            ("URGENT - Rocco", "Mixed Breed", "Rocco"),
            ("Rex, Husky", "Siberian Husky", "Rex"),
            ("Lola Lab", "Labrador Retriever Cross", "Lola"),
            ("Penny Lab", "Labrador Retriever", "Penny"),
            ("Rocky Husky", "Siberian Husky", "Rocky"),
            ("Charlie Cocker", "Cocker Spaniel", "Charlie"),
            ("Diesel Shepherd", "German Shepherd", "Diesel"),
            ("Rex GSD", "German Shepherd Dog", "Rex"),
            ("Max - URGENT - RESERVED", "Mixed Breed", "Max - RESERVED"),  # the kept label keeps its dash
            ("Max URGENT RESERVED", "Mixed Breed", "Max RESERVED"),
            ("Max - URGENT (Reserved)", "Mixed Breed", "Max (Reserved)"),
            ("Max - URGENT - HOME NEEDED", "Mixed Breed", "Max"),  # labels in a row
            ("Max - OVERLOOKED - URGENT", "Mixed Breed", "Max"),
            ("Max | URGENT | FOSTER NEEDED", "Mixed Breed", "Max"),
            ("Leo SENIOR DOG", "Mixed Breed", "Leo"),  # these five from The Underdog and Tierschutzverein (#838)
            ("Leo SENIOR IN KENNELS", "Mixed Breed", "Leo"),
            ("Aspen IN KENNELS", "Mixed Breed", "Aspen"),
            ("Becky - vermittlungshilfe", "Mixed Breed", "Becky"),
            ("Sadie APPLICATIONS CLOSED", "Mixed Breed", "Sadie APPLICATIONS CLOSED"),  # kept: nothing else says so
        ],
    )
    def test_strips_labels_and_appended_breed_words(self, name, breed, expected):
        assert clean_name(name, breed)[0] == expected

    @pytest.mark.parametrize(
        ("name", "breed"),
        [
            ("German Shepherd", "Mixed Breed"),  # the breed isn't his, so it's his name
            ("Criss Cross", "Chow Chow"),
            ("Max Cross", "Labrador Retriever Cross"),  # generic breed words stay
            ("Long John Silver", "Greyhound"),
            ("Lady Ruby Waggington", "Dutch Shepherd Cross"),
            ("Mr Pepper Pot", "Mixed Breed"),
            ("Husky", "Siberian Husky"),  # never strip a name to nothing
            ("Benji & Dali", "Mixed Breed"),
            ("RAE", "Doberman Pinscher"),
            ("Rex", None),
            ("Snow White", "West Highland White Terrier"),  # colours and names in a breed stay
            ("King Charles", "Cavalier King Charles Spaniel"),
            ("Jack Russell", "Jack Russell Terrier"),
            ("Lady Golden", "Golden Retriever"),
            ("Mr Black", "Black Labrador Retriever"),
            ("Mr Beagle", "Beagle"),  # a title and the breed is the whole name
            ("Big Lab", "Labrador Retriever"),
            ("Mr. Beagle", "Beagle"),
            ("Siberian Husky", "Siberian Husky"),  # listed under the breed name
            ("Golden Retriever", "Golden Retriever"),
            ("Springer Spaniel", "English Springer Spaniel"),
            ("Benji & Lab", "Labrador Retriever"),  # a pair, not an appended breed
            ("Buddy the Beagle", "Beagle"),  # only "Name Breed" is cleaned
            ("Bruno The Boxer", "Boxer"),
            ("Luna (Urgent, Reserved)", "Mixed Breed"),  # would leave "Luna , Reserved)"
            ("Lab Husky", "Labrador Husky"),  # both words are breed
            ("Staffy Terrier", "Staffordshire Bull Terrier"),
            ("Bella *RESERVED*", "Beagle"),  # availability labels stay visible
            ("Max ON HOLD", "Mixed Breed"),
            ("Luna (applications closed)", "Mixed Breed"),
            ("Jerry Springer", "English Springer Spaniel"),  # a pun, not an appended breed
            ("Rocky Boxer", "Boxer"),
        ],
    )
    def test_leaves_real_names_alone(self, name, breed):
        assert clean_name(name, breed)[0] == name

    def test_a_name_that_is_only_a_label_is_kept(self):
        assert clean_name("URGENT", "Mixed Breed")[0] == "URGENT"

    def test_flags_overlooked_dogs(self):
        assert clean_name("Ally OVERLOOKED", "Mixed Breed")[1] is True
        assert clean_name("Vinnie HOME NEEDED", "Mixed Breed")[1] is False


@pytest.mark.unit
class TestValidatorKeepsTheOriginal:
    def _animal(self, **overrides):
        return {"name": "Ally OVERLOOKED", "breed": "Mixed Breed", "external_id": "mt-1", "adoption_url": "https://x", "primary_image_url": "https://x/1.jpg", "sex": "Female", **overrides}

    def test_raw_name_and_overlooked_go_into_properties(self):
        ok, data = AnimalValidator().validate_animal_data(self._animal(properties={"colour": "black"}))

        assert ok
        assert data["name"] == "Ally"
        assert data["properties"] == {"colour": "black", "raw_name": "Ally OVERLOOKED", "overlooked": True}

    def test_existing_raw_name_from_the_scraper_wins(self):
        _, data = AnimalValidator().validate_animal_data(self._animal(properties={"raw_name": "Ally OVERLOOKED (Wales)"}))

        assert data["properties"]["raw_name"] == "Ally OVERLOOKED (Wales)"

    def test_clean_names_leave_properties_untouched(self):
        animal = self._animal(name="Ally", properties={"colour": "black"})
        _, data = AnimalValidator().validate_animal_data(animal)

        assert data["properties"] is animal["properties"]
