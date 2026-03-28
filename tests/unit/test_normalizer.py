import pytest
from jobeai.processing.normalizer import (
    extract_remote_type,
    extract_seniority,
    normalize_location,
    normalize_title,
)


class TestExtractSeniority:
    def test_senior_in_title(self):
        assert extract_seniority("Senior Python Engineer") == "senior"

    def test_sr_abbreviation(self):
        assert extract_seniority("Sr. Software Engineer") == "senior"

    def test_junior(self):
        assert extract_seniority("Junior Developer") == "junior"

    def test_lead_in_description(self):
        assert extract_seniority("Engineer", "Looking for a tech lead") == "lead"

    def test_director(self):
        assert extract_seniority("Director of Engineering") == "director"

    def test_no_match_returns_none(self):
        assert extract_seniority("Python Engineer") is None


class TestExtractRemoteType:
    def test_fully_remote(self):
        assert extract_remote_type("Fully Remote Python Role") == "remote"

    def test_hybrid(self):
        assert extract_remote_type("Hybrid work model") == "hybrid"

    def test_onsite(self):
        assert extract_remote_type("On-site in New York") == "onsite"

    def test_no_match(self):
        assert extract_remote_type("Python Developer") is None


class TestNormalizeLocation:
    def test_strips_city(self):
        assert normalize_location("San Francisco, CA, United States") == "San Francisco"

    def test_single_part(self):
        assert normalize_location("London") == "London"

    def test_empty_string(self):
        assert normalize_location("") == ""


class TestNormalizeTitle:
    def test_strips_weird_chars(self):
        result = normalize_title("Python Engineer @ Company!")
        assert "@" not in result

    def test_collapses_whitespace(self):
        result = normalize_title("Python   Engineer")
        assert "  " not in result
