import pytest
from jobeai.processing.skill_extractor import extract_skills


def skill_names(text: str) -> set[str]:
    return {s.name for s in extract_skills(text)}


class TestExtractSkills:
    def test_detects_python(self):
        assert "Python" in skill_names("We need a Python developer")

    def test_detects_aws(self):
        assert "AWS" in skill_names("Experience with AWS required")

    def test_case_insensitive(self):
        assert "Python" in skill_names("proficient in python")

    def test_no_partial_match(self):
        # "R" should not match inside "React" or "requirements"
        names = skill_names("requirements: React experience")
        assert "R" not in names

    def test_multiple_skills(self):
        text = "Must know Python, PostgreSQL, Docker, and AWS"
        names = skill_names(text)
        assert {"Python", "PostgreSQL", "Docker", "AWS"}.issubset(names)

    def test_deduplication(self):
        text = "Python Python Python"
        skills = extract_skills(text)
        python_hits = [s for s in skills if s.name == "Python"]
        assert len(python_hits) == 1

    def test_empty_text(self):
        assert extract_skills("") == []

    def test_correct_category(self):
        skills = extract_skills("We use Python")
        python_skill = next(s for s in skills if s.name == "Python")
        assert python_skill.category == "language"
