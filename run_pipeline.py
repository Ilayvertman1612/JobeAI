"""
JobeAI — full data pipeline.

Steps
-----
1. Ingest jobs from Adzuna + Remotive + The Muse + Reed (if key set)
2. Run AI extraction on all pending jobs (GPT-4o-mini)
3. Refresh skill mention counts
4. Print a summary

Usage
-----
    python run_pipeline.py                    # all steps, all sources
    python run_pipeline.py --skip-extract     # skip AI extraction (faster / no API cost)
    python run_pipeline.py --source adzuna    # ingest only from Adzuna
    python run_pipeline.py --source themuse   # ingest only from The Muse
    python run_pipeline.py --source reed      # ingest only from Reed (requires REED_API_KEY)

Sources
-------
    adzuna   — Adzuna API (US + GB)       — requires ADZUNA_APP_ID + ADZUNA_APP_KEY
    remotive — Remotive public API        — no key required
    themuse  — The Muse public API        — no key required (THEMUSE_API_KEY optional)
    reed     — Reed.co.uk API (GB)        — requires REED_API_KEY
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional

# Allow running from the repo root without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("run_pipeline")

from jobeai.collectors.adzuna   import AdzunaCollector
from jobeai.collectors.remotive import RemotiveCollector
from jobeai.collectors.themuse  import TheMuseCollector
from jobeai.collectors.reed     import ReedCollector
from jobeai.services.ingestion_service  import IngestionService
from jobeai.services.extraction_service import ExtractionService

# ── Helpers ────────────────────────────────────────────────────────────────────

def _bar(char: str = "-", width: int = 50) -> str:
    return char * width


def _section(title: str) -> None:
    print(f"\n{_bar()}")
    print(f"  {title}")
    print(_bar())


def _update_skill_mention_counts() -> dict:
    """
    Recompute mention_count for EVERY Skill row from the job_skills link table.

    Uses a correlated subquery so skills with zero links are set to 0 (not
    left at a stale value).  Idempotent — safe to run many times.
    """
    from sqlalchemy import text
    from jobeai.db.session import get_engine

    sql = text("""
        UPDATE skills
        SET    mention_count = (
            SELECT COUNT(*)
            FROM   job_skills
            WHERE  job_skills.skill_id = skills.id
        )
    """)
    with get_engine().begin() as conn:
        result = conn.execute(sql)
    return {"updated_skills": result.rowcount}


def _top_skills(n: int = 5) -> list[tuple[str, int]]:
    """Return the top-N skills by mention count for the summary."""
    from sqlalchemy import text
    from jobeai.db.session import get_engine

    sql = text("""
        SELECT name, mention_count
        FROM   skills
        WHERE  mention_count > 0
        ORDER  BY mention_count DESC
        LIMIT  :n
    """)
    with get_engine().connect() as conn:
        rows = conn.execute(sql, {"n": n}).fetchall()
    return [(r[0], r[1]) for r in rows]


# ── Pipeline steps ─────────────────────────────────────────────────────────────

def _make_themuse() -> TheMuseCollector:
    from jobeai.config.settings import get_settings
    return TheMuseCollector(api_key=get_settings().themuse_api_key or None)


def _make_reed() -> Optional[ReedCollector]:
    from jobeai.config.settings import get_settings
    key = get_settings().reed_api_key
    if not key:
        logger.warning("Reed: REED_API_KEY not set — skipping Reed ingestion")
        return None
    return ReedCollector(api_key=key)


COLLECTORS = {
    "adzuna":   lambda: AdzunaCollector(),
    "remotive": lambda: RemotiveCollector(),
    "themuse":  _make_themuse,
    "reed":     _make_reed,
}


def step_ingest(sources: list[str]) -> dict:
    total: dict = {"collected": 0, "saved": 0, "skipped": 0, "errors": 0}

    for name in sources:
        _section(f"Step 1 / Ingestion - {name.upper()}")
        collector = COLLECTORS[name]()
        if collector is None:
            print(f"  skipped — collector unavailable (missing API key?)")
            continue
        service = IngestionService(collector=collector)
        stats   = service.run()

        for key, val in stats.items():
            print(f"  {key:<12}: {val:,}")
            total[key] = total.get(key, 0) + val

    return total


def step_extract() -> dict:
    _section("Step 2 / AI Extraction  (GPT-4o-mini)")
    service = ExtractionService()
    stats   = service.run()
    for key, val in stats.items():
        print(f"  {key:<18}: {val:,}")
    return stats


def step_skill_counts() -> dict:
    _section("Step 3 / Skill mention counts")
    result = _update_skill_mention_counts()
    print(f"  skills updated  : {result['updated_skills']:,}")
    return result


# ── Summary ────────────────────────────────────────────────────────────────────

def print_summary(ingest: dict, extract: Optional[dict], top_skills: list) -> None:
    print(f"\n{'=' * 50}")
    print("  PIPELINE COMPLETE")
    print(f"{'=' * 50}")
    print(f"  Jobs fetched    : {ingest['collected']:,}")
    print(f"  Jobs saved (new): {ingest['saved']:,}")
    print(f"  Duplicates skip : {ingest['skipped']:,}")
    print(f"  Ingest errors   : {ingest['errors']:,}")

    if extract:
        print(f"  AI processed    : {extract['processed']:,}")
        print(f"  AI failed       : {extract['failed']:,}")
        print(f"  Pending before  : {extract['total_pending']:,}")

    if top_skills:
        print(f"\n  Top {len(top_skills)} skills by demand:")
        for rank, (name, count) in enumerate(top_skills, 1):
            print(f"    {rank}. {name:<22} {count:,} jobs")

    print()


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Run the JobeAI data pipeline.")
    parser.add_argument(
        "--source",
        choices=list(COLLECTORS.keys()),
        default=None,
        help="Ingest from a single source only (default: all)",
    )
    parser.add_argument(
        "--skip-extract",
        action="store_true",
        help="Skip the AI extraction step (no OpenAI API calls)",
    )
    parser.add_argument(
        "--extract-only",
        action="store_true",
        help="Run only the AI extraction + skill-count steps (skip ingestion)",
    )
    args = parser.parse_args()

    if args.extract_only:
        extract_stats = step_extract()
        step_skill_counts()
        top = _top_skills(5)
        print_summary({"collected": 0, "saved": 0, "skipped": 0, "errors": 0}, extract_stats, top)
        return

    sources = [args.source] if args.source else list(COLLECTORS.keys())

    ingest_stats  = step_ingest(sources)
    extract_stats = None if args.skip_extract else step_extract()
    step_skill_counts()
    top = _top_skills(5)
    print_summary(ingest_stats, extract_stats, top)


if __name__ == "__main__":
    main()
