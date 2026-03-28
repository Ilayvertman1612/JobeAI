"""
AI Skill Extraction Service.

Uses GPT-4o-mini to enrich every job record with:
  - extracted_skills  : list[str] — technical skills explicitly mentioned
  - extracted_tools   : list[str] — platforms and tools
  - seniority         : str       — fills in where regex missed
  - remote_type       : str       — fills in where regex missed
  - role_category     : str       — normalised role bucket

Only jobs with extraction_status == "pending" are processed.
Commits every BATCH_SIZE jobs so a crash never loses the whole run.

AI-extracted skills are also written into the job_skills join table so that
_update_skill_mention_counts() (which reads from job_skills) picks them up.
"""

import json
import logging
from typing import Optional

from openai import OpenAI
from pydantic import BaseModel
from sqlalchemy import func

from jobeai.config.settings import get_settings
from jobeai.db.models import Job, JobSkill, Skill
from jobeai.db.session import get_engine, get_session

logger = logging.getLogger(__name__)

BATCH_SIZE = 20

VALID_SENIORITY = {"intern", "junior", "mid", "senior", "staff", "principal"}
VALID_REMOTE    = {"remote", "hybrid", "onsite", "unknown"}
VALID_CATEGORY  = {
    "software_engineering", "data", "devops", "ai_ml",
    "product", "design", "security", "other",
}

_PROMPT = """\
You are a job market analyst. Extract structured data from this job description.
Return ONLY valid JSON with no extra text. Be conservative — only include explicitly mentioned items.

Job Title: {title}
Description: {description}

Return a JSON object with these keys:
- "skills": list of technical skills (Python, SQL, AWS, React, etc.)
- "tools": list of platforms and tools (Jira, Docker, Figma, GitHub, etc.)
- "seniority": one of ["intern","junior","mid","senior","staff","principal"] or null
- "remote_type": one of ["remote","hybrid","onsite","unknown"] or null
- "role_category": one of ["software_engineering","data","devops","ai_ml","product","design","security","other"] or null
"""


class ExtractionResult(BaseModel):
    skills:        list[str]      = []
    tools:         list[str]      = []
    seniority:     Optional[str]  = None
    remote_type:   Optional[str]  = None
    role_category: Optional[str]  = None


class ExtractionService:
    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise ValueError(
                "OPENAI_API_KEY is not set. "
                "Add it to your .env file to use AI extraction."
            )
        self._client = OpenAI(api_key=settings.openai_api_key)

    # ── Public API ─────────────────────────────────────────────────────────────

    def run(self) -> dict:
        """
        Process all jobs with extraction_status='pending'.

        Commits every BATCH_SIZE jobs — a crash mid-run keeps the work already
        done instead of rolling back everything.

        Returns stats: {total_pending, processed, failed}.
        """
        stats: dict = {"total_pending": 0, "processed": 0, "failed": 0}

        # Load the list of pending job IDs in one short query, then close
        with get_session() as session:
            pending_ids: list[int] = [
                row[0]
                for row in session.query(Job.id)
                .filter(Job.extraction_status == "pending")
                .all()
            ]

        stats["total_pending"] = len(pending_ids)
        logger.info("Found %d jobs pending AI extraction", len(pending_ids))

        for batch_start in range(0, len(pending_ids), BATCH_SIZE):
            batch_ids = pending_ids[batch_start : batch_start + BATCH_SIZE]
            self._process_batch(batch_ids, stats)
            logger.info(
                "Extraction progress %d/%d — processed: %d  failed: %d",
                min(batch_start + BATCH_SIZE, len(pending_ids)),
                len(pending_ids),
                stats["processed"],
                stats["failed"],
            )

        return stats

    # ── Internal ───────────────────────────────────────────────────────────────

    def _process_batch(self, job_ids: list[int], stats: dict) -> None:
        """Extract and commit one batch.  Each batch is its own transaction."""
        with get_session() as session:
            jobs = session.query(Job).filter(Job.id.in_(job_ids)).all()
            for job in jobs:
                try:
                    result = self._extract_one(job.title, job.description or "")
                    self._apply(session, job, result)
                    job.extraction_status = "done"
                    stats["processed"] += 1
                except Exception as exc:
                    logger.warning(
                        "Extraction failed for job %d ('%s'): %s",
                        job.id, job.title, exc,
                    )
                    job.extraction_status = "failed"
                    stats["failed"] += 1
            # Session commits (or rolls back) here at the end of the `with` block

    def _extract_one(self, title: str, description: str) -> ExtractionResult:
        """Call GPT-4o-mini and parse the structured JSON response."""
        prompt = _PROMPT.format(
            title=title,
            description=description[:3500],   # ~900 tokens safety cap
        )
        response = self._client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=512,
        )
        raw = response.choices[0].message.content or "{}"
        data = json.loads(raw)

        return ExtractionResult(
            skills=[s for s in data.get("skills", []) if isinstance(s, str)],
            tools=[t for t in data.get("tools", []) if isinstance(t, str)],
            seniority=(
                data.get("seniority")
                if data.get("seniority") in VALID_SENIORITY
                else None
            ),
            remote_type=(
                data.get("remote_type")
                if data.get("remote_type") in VALID_REMOTE
                else None
            ),
            role_category=(
                data.get("role_category")
                if data.get("role_category") in VALID_CATEGORY
                else None
            ),
        )

    @staticmethod
    def _apply(session, job: Job, result: ExtractionResult) -> None:
        """
        Write extraction results back to the job row and upsert skills into
        the job_skills join table.

        Skills are stored in both:
          - job.extracted_skills  (JSON list, for reference / GPT context)
          - job_skills join table (so mention_count refresh picks them up)
        """
        job.extracted_skills = result.skills or None
        job.extracted_tools  = result.tools  or None
        job.role_category    = result.role_category

        # Only backfill seniority/remote if regex didn't catch it
        if result.seniority and not job.seniority:
            job.seniority = result.seniority
        if result.remote_type and not job.remote_type:
            job.remote_type = result.remote_type

        # Insert AI-extracted skills into job_skills so mention_count refresh works.
        # Pre-fetch the set of skill_ids already linked to this job (regex-added).
        existing_skill_ids: set[int] = {
            link.skill_id for link in job.job_skills
        }

        all_skill_names = list(dict.fromkeys(
            (result.skills or []) + (result.tools or [])
        ))

        for skill_name in all_skill_names:
            skill_name = skill_name.strip()
            if not skill_name:
                continue

            # Case-insensitive lookup — normalise to existing canonical name
            skill = (
                session.query(Skill)
                .filter(func.lower(Skill.name) == skill_name.lower())
                .first()
            )
            if not skill:
                # New skill not in regex dictionary — create it
                skill = Skill(name=skill_name, category="other", mention_count=0)
                session.add(skill)
                session.flush()  # get skill.id

            if skill.id not in existing_skill_ids:
                session.add(JobSkill(job_id=job.id, skill_id=skill.id))
                existing_skill_ids.add(skill.id)
