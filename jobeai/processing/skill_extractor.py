"""
Skill extraction from job descriptions.

Phase 1 (now):  Regex-based matching against a curated skill dictionary.
Phase 2 (next): GPT extraction as a fallback / enrichment pass.

The skill dictionary is the single source of truth — add skills here and
they automatically appear in analytics and the dashboard.
"""

import re
from dataclasses import dataclass

# Category → list of skill names (case-insensitive matching)
SKILL_DICTIONARY: dict[str, list[str]] = {
    "language":  ["Python", "Java", "JavaScript", "TypeScript", "Go", "Rust",
                  "C++", "C#", "Ruby", "Scala", "Kotlin", "Swift", "R"],
    "framework": ["React", "Vue", "Angular", "Node.js", "Django", "FastAPI",
                  "Flask", "Spring", "Rails", "Next.js", "Express"],
    "database":  ["PostgreSQL", "MySQL", "MongoDB", "Redis", "Elasticsearch",
                  "Cassandra", "DynamoDB", "SQLite", "BigQuery", "Snowflake"],
    "cloud":     ["AWS", "Azure", "GCP", "Google Cloud", "Heroku", "Vercel"],
    "devops":    ["Docker", "Kubernetes", "Terraform", "Ansible", "CI/CD",
                  "GitHub Actions", "Jenkins", "Helm", "Prometheus", "Grafana"],
    "data":      ["Spark", "Airflow", "Kafka", "dbt", "Hadoop", "Flink",
                  "Pandas", "NumPy", "Scikit-learn", "TensorFlow", "PyTorch",
                  "Tableau", "Power BI", "Looker"],
    "other":     ["SQL", "Git", "Linux", "REST", "GraphQL", "gRPC", "Agile", "Scrum"],
}


@dataclass
class ExtractedSkill:
    name: str
    category: str


# Pre-compile patterns once at import time
_PATTERNS: list[tuple[re.Pattern, str, str]] = []
for _category, _skills in SKILL_DICTIONARY.items():
    for _skill in _skills:
        _pat = re.compile(rf"\b{re.escape(_skill)}\b", re.IGNORECASE)
        _PATTERNS.append((_pat, _skill, _category))


def extract_skills(text: str) -> list[ExtractedSkill]:
    """Return deduplicated list of skills found in `text`."""
    if not text:
        return []
    seen: set[str] = set()
    found: list[ExtractedSkill] = []
    for pattern, canonical_name, category in _PATTERNS:
        if pattern.search(text) and canonical_name.lower() not in seen:
            seen.add(canonical_name.lower())
            found.append(ExtractedSkill(name=canonical_name, category=category))
    return found
