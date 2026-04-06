"""
AI Skill Extraction Service.

Uses GPT-4o-mini to enrich every job record with:
  - extracted_skills  : list[str] — technical skills explicitly mentioned
  - extracted_tools   : list[str] — platforms and tools
  - seniority         : str       — fills in where regex missed
  - remote_type       : str       — fills in where regex missed
  - role_category     : str       — normalised role bucket

Runs up to CONCURRENCY requests in parallel using asyncio + AsyncOpenAI.
Skips jobs with descriptions under MIN_DESC_LEN characters (useless for GPT).
Commits every COMMIT_EVERY jobs so a crash never loses the whole run.
"""

import asyncio
import json
import logging
import time
from typing import Optional

from openai import AsyncOpenAI, OpenAI, RateLimitError
from pydantic import BaseModel
from sqlalchemy import func

from jobeai.config.settings import get_settings
from jobeai.db.models import Job, JobSkill, Skill
from jobeai.db.session import get_session

logger = logging.getLogger(__name__)

CONCURRENCY  = 10    # max parallel OpenAI requests
COMMIT_EVERY = 50    # flush to DB every N jobs
MIN_DESC_LEN = 50    # skip jobs shorter than this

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
    job_id:        int
    skills:        list[str]     = []
    tools:         list[str]     = []
    seniority:     Optional[str] = None
    remote_type:   Optional[str] = None
    role_category: Optional[str] = None
    failed:        bool          = False


class ExtractionService:
    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise ValueError(
                "OPENAI_API_KEY is not set. "
                "Add it to your .env file to use AI extraction."
            )
        self._api_key = settings.openai_api_key

    # ── Public API ─────────────────────────────────────────────────────────────

    def run(self) -> dict:
        """
        Process all jobs with extraction_status='pending' using parallel async calls.

        Returns stats: {total_pending, processed, failed}.
        """
        stats: dict = {"total_pending": 0, "processed": 0, "failed": 0}

        with get_session() as session:
            rows = (
                session.query(Job.id, Job.title, Job.description)
                .filter(Job.extraction_status == "pending")
                .order_by(Job.id)
                .all()
            )

        pending = [(r[0], r[1] or "", r[2] or "") for r in rows]
        total   = len(pending)
        stats["total_pending"] = total

        if total == 0:
            logger.info("No pending jobs — nothing to extract")
            return stats

        logger.info("Found %d jobs pending AI extraction (concurrency=%d)", total, CONCURRENCY)
        print(f"\n  Extracting {total:,} jobs with {CONCURRENCY} parallel workers...\n")

        start_time = time.monotonic()

        # Work through the list in chunks of COMMIT_EVERY; within each chunk
        # we fire all API calls concurrently, then write the results to DB.
        for chunk_start in range(0, total, COMMIT_EVERY):
            chunk = pending[chunk_start : chunk_start + COMMIT_EVERY]

            # Run async extraction for the whole chunk concurrently
            results = asyncio.run(self._extract_chunk_async(chunk))

            # Write results to DB in a single transaction
            self._commit_chunk(results, stats)

            done    = stats["processed"] + stats["failed"]
            elapsed = time.monotonic() - start_time
            rate    = done / max(elapsed, 0.001)
            remaining_sec = (total - done) / max(rate, 0.001)
            cost    = done * 0.00002

            print(
                f"  Job {done:>{len(str(total))}}/{total} | "
                f"{rate:.1f} jobs/sec | "
                f"~{remaining_sec / 60:.0f} min left | "
                f"~${cost:.4f} spent"
            )

        return stats

    # ── Async extraction ───────────────────────────────────────────────────────

    async def _extract_chunk_async(
        self, chunk: list[tuple[int, str, str]]
    ) -> list[ExtractionResult]:
        """Fire all jobs in `chunk` concurrently, bounded by CONCURRENCY."""
        client    = AsyncOpenAI(api_key=self._api_key)
        semaphore = asyncio.Semaphore(CONCURRENCY)

        async def _one(job_id: int, title: str, desc: str) -> ExtractionResult:
            # Skip trivially short descriptions
            if len(desc.strip()) < MIN_DESC_LEN:
                return ExtractionResult(job_id=job_id, failed=True)

            async with semaphore:
                for attempt in range(2):
                    try:
                        prompt = _PROMPT.format(
                            title=title,
                            description=desc[:3500],
                        )
                        response = await client.chat.completions.create(
                            model="gpt-4o-mini",
                            messages=[{"role": "user", "content": prompt}],
                            response_format={"type": "json_object"},
                            temperature=0,
                            max_tokens=512,
                        )
                        raw  = response.choices[0].message.content or "{}"
                        data = json.loads(raw)
                        return ExtractionResult(
                            job_id=job_id,
                            skills=[s for s in data.get("skills", []) if isinstance(s, str)],
                            tools=[t for t in data.get("tools",  []) if isinstance(t, str)],
                            seniority=(
                                data.get("seniority")
                                if data.get("seniority") in VALID_SENIORITY else None
                            ),
                            remote_type=(
                                data.get("remote_type")
                                if data.get("remote_type") in VALID_REMOTE else None
                            ),
                            role_category=(
                                data.get("role_category")
                                if data.get("role_category") in VALID_CATEGORY else None
                            ),
                        )
                    except RateLimitError:
                        if attempt == 0:
                            logger.warning("429 rate limit — waiting 30s then retrying")
                            await asyncio.sleep(30)
                        else:
                            logger.warning("429 rate limit again — marking job %d failed", job_id)
                            return ExtractionResult(job_id=job_id, failed=True)
                    except Exception as exc:
                        logger.warning("Extraction error for job %d: %s", job_id, exc)
                        return ExtractionResult(job_id=job_id, failed=True)
                return ExtractionResult(job_id=job_id, failed=True)

        tasks   = [_one(job_id, title, desc) for job_id, title, desc in chunk]
        results = await asyncio.gather(*tasks, return_exceptions=False)
        await client.close()
        return list(results)

    # ── DB write ───────────────────────────────────────────────────────────────

    def _commit_chunk(self, results: list[ExtractionResult], stats: dict) -> None:
        """Apply all extraction results for one chunk in a single transaction."""
        job_ids = [r.job_id for r in results]

        with get_session() as session:
            jobs_by_id = {
                j.id: j
                for j in session.query(Job).filter(Job.id.in_(job_ids)).all()
            }
            for result in results:
                job = jobs_by_id.get(result.job_id)
                if job is None:
                    continue
                if result.failed:
                    job.extraction_status = "failed"
                    stats["failed"] += 1
                else:
                    self._apply(session, job, result)
                    job.extraction_status = "done"
                    stats["processed"] += 1

    @staticmethod
    def _apply(session, job: Job, result: ExtractionResult) -> None:
        """
        Write extraction results back to the job row and upsert skills into
        the job_skills join table.
        """
        job.extracted_skills = result.skills or None
        job.extracted_tools  = result.tools  or None
        job.role_category    = result.role_category

        if result.seniority and not job.seniority:
            job.seniority = result.seniority
        if result.remote_type and not job.remote_type:
            job.remote_type = result.remote_type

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

            skill = (
                session.query(Skill)
                .filter(func.lower(Skill.name) == skill_name.lower())
                .first()
            )
            if not skill:
                skill = Skill(name=skill_name, category="other", mention_count=0)
                session.add(skill)
                session.flush()

            if skill.id not in existing_skill_ids:
                session.add(JobSkill(job_id=job.id, skill_id=skill.id))
                existing_skill_ids.add(skill.id)
