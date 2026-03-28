"""
Unit tests for jobeai.analytics.coach

All tests are pure Python — no DB, no API calls, no Streamlit.
"""

import pandas as pd

from jobeai.analytics.coach import compute_unlock_gains, match_jobs


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _jobs(*skill_lists) -> pd.DataFrame:
    """Build a minimal jobs DataFrame with the given skill lists."""
    rows = []
    for i, skills in enumerate(skill_lists):
        rows.append({
            "id":           i + 1,
            "title":        f"Job {i + 1}",
            "company_name": "ACME Corp",
            "location":     "Remote",
            "source_url":   f"https://example.com/job/{i + 1}",
            "salary_min":   None,
            "salary_max":   None,
            "remote_type":  "remote",
            "skills_list":  skills,
        })
    return pd.DataFrame(rows)


# ── match_jobs ────────────────────────────────────────────────────────────────

class TestMatchJobs:
    def test_perfect_match_scores_100(self):
        jobs   = _jobs(["Python", "SQL", "Docker"])
        result = match_jobs({"python", "sql", "docker"}, jobs, top_n=1)
        assert result[0]["match_pct"] == 100

    def test_partial_match(self):
        jobs   = _jobs(["Python", "SQL", "Docker", "Kubernetes"])
        result = match_jobs({"python", "sql"}, jobs, top_n=1)
        assert result[0]["match_pct"] == 50  # 2 of 4

    def test_no_skill_tags_scores_zero(self):
        jobs   = _jobs([])
        result = match_jobs({"python"}, jobs, top_n=1)
        assert result[0]["match_pct"] == 0

    def test_top_n_limits_results(self):
        jobs   = _jobs(["Python"], ["SQL"], ["Docker"], ["Go"])
        result = match_jobs({"python", "sql"}, jobs, top_n=2)
        assert len(result) == 2

    def test_results_sorted_descending(self):
        jobs = _jobs(
            ["Python", "SQL"],           # 2/2 = 100%
            ["Python", "SQL", "Go"],     # 2/3 = 67%
            ["Python", "SQL", "Go", "Rust"],  # 2/4 = 50%
        )
        result = match_jobs({"python", "sql"}, jobs, top_n=3)
        pcts = [r["match_pct"] for r in result]
        assert pcts == sorted(pcts, reverse=True)

    def test_case_insensitive_matching(self):
        jobs   = _jobs(["PYTHON", "SQL"])
        result = match_jobs({"python", "sql"}, jobs, top_n=1)
        assert result[0]["match_pct"] == 100

    def test_matched_skills_names_are_returned(self):
        jobs   = _jobs(["Python", "Docker", "Kubernetes"])
        result = match_jobs({"python", "docker"}, jobs, top_n=1)
        matched = {s.lower() for s in result[0]["matched_skills"]}
        assert "python" in matched
        assert "docker" in matched
        assert "kubernetes" not in matched

    def test_empty_jobs_df_returns_empty_list(self):
        result = match_jobs({"python"}, _jobs(), top_n=3)
        assert result == []

    def test_empty_user_skills_scores_zero(self):
        jobs   = _jobs(["Python", "SQL"])
        result = match_jobs(set(), jobs, top_n=1)
        assert result[0]["match_pct"] == 0


# ── compute_unlock_gains ──────────────────────────────────────────────────────

class TestComputeUnlockGains:
    def test_missing_skills_are_returned(self):
        jobs   = _jobs(["Python", "Docker"], ["Python", "Kubernetes"])
        gains  = compute_unlock_gains({"python"}, jobs, top_n=5)
        names  = [g[0].lower() for g in gains]
        assert "docker" in names
        assert "kubernetes" in names

    def test_owned_skills_are_excluded(self):
        jobs   = _jobs(["Python", "Docker"])
        gains  = compute_unlock_gains({"python", "docker"}, jobs, top_n=5)
        names  = [g[0].lower() for g in gains]
        assert "python" not in names
        assert "docker" not in names

    def test_count_reflects_job_frequency(self):
        jobs  = _jobs(["Docker"], ["Docker"], ["Docker"], ["Kubernetes"])
        gains = compute_unlock_gains(set(), jobs, top_n=5)
        d     = {g[0].lower(): g[1] for g in gains}
        assert d["docker"] == 3
        assert d["kubernetes"] == 1

    def test_sorted_by_count_descending(self):
        jobs  = _jobs(["A", "B", "B", "C", "C", "C"])
        gains = compute_unlock_gains(set(), jobs, top_n=5)
        counts = [g[1] for g in gains]
        assert counts == sorted(counts, reverse=True)

    def test_top_n_limits_output(self):
        jobs  = _jobs(["A", "B", "C", "D", "E", "F"])
        gains = compute_unlock_gains(set(), jobs, top_n=3)
        assert len(gains) == 3

    def test_empty_jobs_returns_empty(self):
        gains = compute_unlock_gains({"python"}, _jobs(), top_n=5)
        assert gains == []

    def test_jobs_without_skills_are_skipped(self):
        jobs  = _jobs([], [], ["Docker"])
        gains = compute_unlock_gains(set(), jobs, top_n=5)
        assert len(gains) == 1
        assert gains[0][0].lower() == "docker"
        assert gains[0][1] == 1
