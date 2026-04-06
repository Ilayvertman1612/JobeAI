"""
Batch Extraction Service — Anthropic Message Batches API.

Replaces the OpenAI one-by-one approach with Anthropic batch processing:
  - 50% cheaper than standard API pricing
  - No rate limits (async, fire-and-forget)
  - Up to 100,000 requests per batch
  - Most batches complete in under 1 hour

Usage:
    from jobeai.services.batch_extraction_service import BatchExtractionService
    service = BatchExtractionService()
    service.run(limit=5000)

Or via run_pipeline.py:
    python run_pipeline.py --batch-extract
    python run_pipeline.py --batch-extract --batch-limit 1000

To resume a previously submitted batch after closing the terminal:
    service = BatchExtractionService()
    service.resume("msgbatch_abc123")
"""

import json
import logging
import time
from pathlib import Path
from typing import Optional

import anthropic
from sqlalchemy import func, text

from jobeai.config.settings import get_settings
from jobeai.db.models import Job, JobSkill, Skill
from jobeai.db.session import get_session

logger = logging.getLogger(__name__)

# Cheapest Claude model — $0.40/$2.00 per MTok (batch pricing, 50% off standard)
BATCH_MODEL   = "claude-haiku-4-5-20251001"
BATCH_ID_FILE = Path(__file__).resolve().parent.parent.parent / "last_batch_id.txt"

# Reuse the same validation sets as extraction_service.py
VALID_SENIORITY = {"intern", "junior", "mid", "senior", "staff", "principal"}
VALID_REMOTE    = {"remote", "hybrid", "onsite", "unknown"}
VALID_CATEGORY  = {
    "software_engineering", "data", "devops", "ai_ml",
    "product", "design", "security", "other",
}

# Identical prompt to extraction_service.py for consistent results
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


class BatchExtractionService:
    """
    Submits pending jobs to Anthropic Message Batches API, polls until
    complete, then writes results to the database.
    """

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.anthropic_api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY is not set. "
                "Add it to your .env file: ANTHROPIC_API_KEY=sk-ant-..."
            )
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    # ── Public API ─────────────────────────────────────────────────────────────

    def run(self, limit: int = 5000, poll_interval: int = 60) -> dict:
        """
        Full pipeline: load pending jobs → submit batch → poll → save results.

        Args:
            limit:         Max jobs to include in this batch.
            poll_interval: Seconds between status checks while polling.

        Returns:
            stats dict: {submitted, saved, failed, batch_id}
        """
        jobs = self._load_pending(limit)
        if not jobs:
            logger.info("No pending jobs — nothing to batch extract")
            print("  No pending jobs found.")
            return {"submitted": 0, "saved": 0, "failed": 0, "batch_id": None}

        tokens_in  = len(jobs) * 500
        tokens_out = len(jobs) * 150
        est_cost   = tokens_in * 0.0000004 + tokens_out * 0.000002
        print(f"  Jobs to extract : {len(jobs):,}")
        print(f"  Model           : {BATCH_MODEL}")
        print(f"  Estimated cost  : ${est_cost:.4f} (Haiku batch pricing)")
        print()

        batch_id = self._submit(jobs)
        self._save_batch_id(batch_id)

        print(f"  Batch ID        : {batch_id}")
        print(f"  Saved to        : {BATCH_ID_FILE}")
        print(f"  Polling every {poll_interval}s  (Ctrl+C to stop and resume later)")
        print()

        self._poll(batch_id, poll_interval)
        saved, failed = self._save_results(batch_id)

        return {"submitted": len(jobs), "saved": saved, "failed": failed, "batch_id": batch_id}

    def resume(self, batch_id: Optional[str] = None, poll_interval: int = 60) -> dict:
        """
        Resume a previously submitted batch.  If batch_id is None,
        reads the last known ID from last_batch_id.txt.
        """
        if batch_id is None:
            if not BATCH_ID_FILE.exists():
                raise FileNotFoundError(
                    f"No batch ID provided and {BATCH_ID_FILE} does not exist. "
                    "Pass batch_id explicitly."
                )
            batch_id = BATCH_ID_FILE.read_text().strip()

        batch = self._client.messages.batches.retrieve(batch_id)
        print(f"  Batch           : {batch_id}")
        print(f"  Status          : {batch.processing_status}")
        print(f"  Counts          : {batch.request_counts}")

        if batch.processing_status != "ended":
            print(f"  Still processing — polling every {poll_interval}s ...")
            self._poll(batch_id, poll_interval)

        saved, failed = self._save_results(batch_id)
        return {"saved": saved, "failed": failed, "batch_id": batch_id}

    # ── Internal steps ─────────────────────────────────────────────────────────

    def _load_pending(self, limit: int) -> list[dict]:
        """Return jobs that need extraction, capped at `limit`."""
        with get_session() as s:
            rows = (
                s.query(Job.id, Job.title, Job.description)
                .filter(
                    Job.extraction_status.in_(["pending", "failed"]),
                    Job.description.isnot(None),
                    func.length(Job.description) > 50,
                )
                .order_by(Job.id)
                .limit(limit)
                .all()
            )
        return [{"id": r[0], "title": r[1] or "", "description": r[2] or ""} for r in rows]

    def _submit(self, jobs: list[dict]) -> str:
        """Build and submit a batch; return the batch ID."""
        requests = [
            {
                "custom_id": f"job_{job['id']}",
                "params": {
                    "model": BATCH_MODEL,
                    "max_tokens": 512,
                    "messages": [
                        {
                            "role": "user",
                            "content": _PROMPT.format(
                                title=job["title"],
                                description=job["description"][:3500],
                            ),
                        }
                    ],
                },
            }
            for job in jobs
        ]

        print(f"  Submitting {len(requests):,} requests to Anthropic Batches API...")
        batch = self._client.messages.batches.create(requests=requests)
        logger.info("Batch submitted: %s  status=%s", batch.id, batch.processing_status)
        return batch.id

    def _poll(self, batch_id: str, interval: int) -> None:
        """Block until the batch status is 'ended'."""
        while True:
            batch  = self._client.messages.batches.retrieve(batch_id)
            counts = batch.request_counts
            total  = counts.processing + counts.succeeded + counts.errored + counts.canceled + counts.expired
            done   = counts.succeeded + counts.errored

            print(
                f"  [{batch.processing_status}]  "
                f"done={done}/{total}  "
                f"ok={counts.succeeded}  "
                f"err={counts.errored}"
            )

            if batch.processing_status == "ended":
                print("  Batch complete.")
                return

            time.sleep(interval)

    def _save_results(self, batch_id: str) -> tuple[int, int]:
        """Stream batch results and write to DB; return (saved, failed)."""
        print(f"\n  Saving results for {batch_id}...")
        saved = failed = 0

        with get_session() as s:
            for result in self._client.messages.batches.results(batch_id):
                job_id = int(result.custom_id.replace("job_", ""))

                if result.result.type == "succeeded":
                    content = result.result.message.content
                    text_out = content[0].text if content else ""
                    data = self._parse_json(text_out)

                    if data:
                        job = s.query(Job).filter(Job.id == job_id).first()
                        if job:
                            self._apply(s, job, data)
                            job.extraction_status = "done"
                            saved += 1
                    else:
                        self._mark_failed(s, job_id)
                        failed += 1

                elif result.result.type == "errored":
                    logger.warning(
                        "Batch error for job %d: %s",
                        job_id,
                        getattr(result.result, "error", "unknown"),
                    )
                    self._mark_failed(s, job_id)
                    failed += 1

                if (saved + failed) % 200 == 0 and (saved + failed) > 0:
                    s.flush()
                    print(f"    saved={saved}  failed={failed}")

        print(f"  Done — saved={saved}  failed={failed}")
        logger.info("Batch results saved: saved=%d  failed=%d", saved, failed)
        return saved, failed

    # ── DB helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _coerce_str(val) -> Optional[str]:
        """Return val as a plain string; unwrap single-element lists the model sometimes returns."""
        if val is None:
            return None
        if isinstance(val, list):
            val = val[0] if val else None
        return str(val).strip().lower() if val is not None else None

    @staticmethod
    def _apply(session, job: Job, data: dict) -> None:
        """Write extraction data to the job row and upsert into skills tables."""
        skills = [s for s in data.get("skills", []) if isinstance(s, str)]
        tools  = [t for t in data.get("tools",  []) if isinstance(t, str)]

        job.extracted_skills = skills or None
        job.extracted_tools  = tools  or None

        raw_category = BatchExtractionService._coerce_str(data.get("role_category"))
        if raw_category in VALID_CATEGORY:
            job.role_category = raw_category

        raw_seniority = BatchExtractionService._coerce_str(data.get("seniority"))
        if raw_seniority in VALID_SENIORITY and not job.seniority:
            job.seniority = raw_seniority

        raw_remote = BatchExtractionService._coerce_str(data.get("remote_type"))
        if raw_remote in VALID_REMOTE and not job.remote_type:
            job.remote_type = raw_remote

        existing_skill_ids: set[int] = {link.skill_id for link in job.job_skills}
        all_skill_names = list(dict.fromkeys(skills + tools))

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

    @staticmethod
    def _mark_failed(session, job_id: int) -> None:
        session.execute(
            text("UPDATE jobs SET extraction_status = 'failed' WHERE id = :id"),
            {"id": job_id},
        )

    @staticmethod
    def _parse_json(raw: str) -> Optional[dict]:
        """Extract and parse a JSON object from a model response string."""
        if not raw:
            return None
        try:
            start = raw.find("{")
            end   = raw.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(raw[start:end])
        except (json.JSONDecodeError, ValueError):
            pass
        return None

    @staticmethod
    def _save_batch_id(batch_id: str) -> None:
        try:
            BATCH_ID_FILE.write_text(batch_id)
        except OSError as exc:
            logger.warning("Could not save batch ID to file: %s", exc)
