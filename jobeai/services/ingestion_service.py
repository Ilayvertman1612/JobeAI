"""
IngestionService — the only place that knows about the full pipeline.

Flow:
    collect() → process() → persist()

Nothing else in the codebase coordinates these steps.  Scripts and tests
call IngestionService; they do not wire up collectors/processors manually.
"""

import logging

from jobeai.collectors.base import BaseCollector, RawJob
from jobeai.collectors.adzuna import AdzunaCollector
from jobeai.db.models import Company, Job, JobSkill, Skill
from jobeai.db.session import get_session
from jobeai.processing.normalizer import (
    extract_remote_type,
    extract_seniority,
    normalize_location,
    normalize_title,
)
from jobeai.processing.skill_extractor import extract_skills

logger = logging.getLogger(__name__)


class IngestionService:
    def __init__(self, collector: BaseCollector | None = None):
        self.collector = collector or AdzunaCollector()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    COMMIT_EVERY = 50   # commit after this many jobs to limit transaction size

    def run(self, **collector_kwargs) -> dict:
        """Full pipeline: collect → process → persist.  Returns a stats dict.

        Commits every COMMIT_EVERY jobs so a crash mid-run doesn't lose
        all previously processed work.
        """
        raw_jobs = self.collector.collect(**collector_kwargs)
        logger.info("Collected %d raw jobs", len(raw_jobs))

        stats = {"collected": len(raw_jobs), "saved": 0, "skipped": 0, "errors": 0}

        for batch_start in range(0, len(raw_jobs), self.COMMIT_EVERY):
            batch = raw_jobs[batch_start : batch_start + self.COMMIT_EVERY]
            with get_session() as session:
                for raw in batch:
                    try:
                        with session.begin_nested():  # SAVEPOINT per job
                            saved = self._persist_one(session, raw)
                        if saved:
                            stats["saved"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as e:
                        stats["errors"] += 1
                        logger.warning("Failed to persist job '%s': %s", raw.source_url, e)

        logger.info(
            "Pipeline complete — saved: %d, skipped (dup): %d, errors: %d",
            stats["saved"], stats["skipped"], stats["errors"],
        )
        return stats

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _persist_one(self, session, raw: RawJob) -> bool:
        """Return True if a new record was created, False if skipped as duplicate."""
        # Dedup by source_url
        exists = session.query(Job).filter_by(source_url=raw.source_url).first()
        if exists:
            return False

        # Get or create company
        company = session.query(Company).filter_by(name=raw.company).first()
        if not company:
            company = Company(name=raw.company, country=raw.country)
            session.add(company)
            session.flush()  # get company.id before creating job

        # Enrich fields
        title     = normalize_title(raw.title)[:255]
        location  = normalize_location(raw.location)[:255]
        # Prefer source-provided seniority (e.g. Muse levels) over regex fallback
        seniority = raw.seniority or extract_seniority(raw.title, raw.description)
        remote    = extract_remote_type(raw.title, raw.description)

        job = Job(
            title         = title,
            company_id    = company.id,
            location      = location,
            description   = raw.description,
            salary_min    = raw.salary_min,
            salary_max    = raw.salary_max,
            seniority     = seniority,
            remote_type   = remote,
            posted_date   = raw.posted_date,
            source        = raw.source,
            source_url    = raw.source_url,
            role_category = raw.role_category,
        )
        session.add(job)
        session.flush()  # get job.id before inserting skills

        # Extract and link skills via regex dictionary
        self._attach_skills(session, job, raw.description)
        session.flush()  # flush skill links so _attach_tags can see them via job.job_skills

        # Link explicit API tags (e.g. Arbeitnow) — richer than regex alone
        api_tags = [t for t in raw.extra.get("tags", []) if isinstance(t, str) and t.strip()]
        if api_tags:
            self._attach_tags(session, job, api_tags)
            job.extraction_status = "tags_extracted"

        # Override remote_type if the source API explicitly flags it
        if raw.extra.get("is_remote") and not job.remote_type:
            job.remote_type = "remote"

        return True

    @staticmethod
    def _attach_skills(session, job: Job, description: str) -> None:
        if not description:
            return

        for extracted in extract_skills(description):
            # Get or create the canonical Skill row
            skill = session.query(Skill).filter_by(name=extracted.name).first()
            if not skill:
                skill = Skill(name=extracted.name, category=extracted.category)
                session.add(skill)
                session.flush()

            link = JobSkill(job_id=job.id, skill_id=skill.id)
            session.add(link)

    @staticmethod
    def _attach_tags(session, job: Job, tags: list[str]) -> None:
        """Link explicit API tag strings directly to job_skills (case-insensitive upsert)."""
        from sqlalchemy import func
        existing_skill_ids: set[int] = {link.skill_id for link in job.job_skills}
        for tag in tags:
            tag = tag.strip()
            if not tag:
                continue
            skill = (
                session.query(Skill)
                .filter(func.lower(Skill.name) == tag.lower())
                .first()
            )
            if not skill:
                skill = Skill(name=tag, category="other")
                session.add(skill)
                session.flush()
            if skill.id not in existing_skill_ids:
                session.add(JobSkill(job_id=job.id, skill_id=skill.id))
                existing_skill_ids.add(skill.id)
