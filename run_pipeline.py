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
    python run_pipeline.py --source adzuna         # ingest from Adzuna (US + GB only)
    python run_pipeline.py --source adzuna_global  # ingest from all 19 Adzuna countries
    python run_pipeline.py --source jobicy         # ingest from Jobicy worldwide
    python run_pipeline.py --source themuse        # ingest only from The Muse
    python run_pipeline.py --source reed           # ingest only from Reed (requires REED_API_KEY)

Sources
-------
    adzuna          — Adzuna API (US + GB default)    — requires ADZUNA_APP_ID + ADZUNA_APP_KEY
    adzuna_global   — Adzuna API (all 19 countries)   — requires ADZUNA_APP_ID + ADZUNA_APP_KEY
    jobicy          — Jobicy remote jobs worldwide    — no key required
    remotive        — Remotive public API             — no key required
    themuse         — The Muse public API             — no key required (THEMUSE_API_KEY optional)
    reed            — Reed.co.uk API (GB)             — requires REED_API_KEY
    arbeitnow       — Arbeitnow public API            — no key required
    weworkremotely  — We Work Remotely RSS feeds      — no key required
    hn_hiring       — Hacker News Who is Hiring?      — no key required
    wellfound       — Wellfound/AngelList startups    — no key required
    lever           — Lever job boards (20 companies) — no key required
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional

# Allow running from the repo root without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Ensure stdout/stderr handle non-ASCII characters (e.g. German job titles)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("run_pipeline")

from jobeai.collectors.adzuna           import AdzunaCollector, AdzunaGlobalCollector
from jobeai.collectors.remotive         import RemotiveCollector, DEFAULT_CATEGORIES
from jobeai.collectors.themuse          import TheMuseCollector
from jobeai.collectors.reed             import ReedCollector
from jobeai.collectors.arbeitnow        import ArbeitnowCollector
from jobeai.collectors.remoteok         import RemoteOKCollector
from jobeai.collectors.himalayas        import HimalayasCollector
from jobeai.collectors.greenhouse       import GreenhouseCollector
from jobeai.collectors.jobicy           import JobicyCollector
from jobeai.collectors.weworkremotely   import WeWorkRemotelyCollector
from jobeai.collectors.hn_hiring        import HNHiringCollector
from jobeai.collectors.wellfound        import WellfoundCollector
from jobeai.collectors.lever            import LeverCollector
from jobeai.services.ingestion_service  import IngestionService
from jobeai.services.extraction_service import ExtractionService

# ── Helpers ────────────────────────────────────────────────────────────────────

def _bar(char: str = "-", width: int = 50) -> str:
    return char * width


def _section(title: str) -> None:
    logger.info("\n%s\n  %s\n%s", _bar(), title, _bar())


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


def _make_arbeitnow() -> ArbeitnowCollector:
    from jobeai.config.settings import get_settings
    pages = get_settings().arbeitnow_pages
    return ArbeitnowCollector(pages=pages)


def _make_remotive_multi() -> RemotiveCollector:
    return RemotiveCollector(categories=DEFAULT_CATEGORIES)


COLLECTORS = {
    "adzuna":           lambda: AdzunaCollector(),
    "adzuna_global":    lambda: AdzunaGlobalCollector(),
    "jobicy":           lambda: JobicyCollector(),
    "remotive":         _make_remotive_multi,
    "themuse":          _make_themuse,
    "reed":             _make_reed,
    "arbeitnow":        _make_arbeitnow,
    "remoteok":         lambda: RemoteOKCollector(),
    "himalayas":        lambda: HimalayasCollector(),
    "greenhouse":       lambda: GreenhouseCollector(),
    "weworkremotely":   lambda: WeWorkRemotelyCollector(),
    "hn_hiring":        lambda: HNHiringCollector(),
    "wellfound":        lambda: WellfoundCollector(),
    "lever":            lambda: LeverCollector(),
}


def step_ingest(sources: list[str]) -> tuple[dict, list[dict]]:
    total: dict = {"collected": 0, "saved": 0, "skipped": 0, "errors": 0}
    per_source: list[dict] = []

    for name in sources:
        _section(f"Step 1 / Ingestion - {name.upper()}")
        collector = COLLECTORS[name]()
        if collector is None:
            logger.warning("skipped — collector unavailable (missing API key?)")
            per_source.append({"source": name, "collected": 0, "saved": 0,
                               "skipped": 0, "errors": 0, "status": "skipped"})
            continue
        service = IngestionService(collector=collector)
        stats   = service.run()

        for key, val in stats.items():
            logger.info("  %s: %s", key, f"{val:,}")
            total[key] = total.get(key, 0) + val

        per_source.append({"source": name, **stats, "status": "ok"})

    return total, per_source


def step_extract() -> dict:
    _section("Step 2 / AI Extraction  (GPT-4o-mini)")
    service = ExtractionService()
    stats   = service.run()
    for key, val in stats.items():
        logger.info("  %s: %s", key, f"{val:,}")
    return stats


def step_batch_extract(limit: int = 5000) -> dict:
    _section("Step 2 / Batch AI Extraction  (Anthropic Haiku - 50pct cheaper)")
    from jobeai.services.batch_extraction_service import BatchExtractionService
    service = BatchExtractionService()
    stats   = service.run(limit=limit)
    logger.info("  submitted: %s", f"{stats['submitted']:,}")
    logger.info("  saved: %s", f"{stats['saved']:,}")
    logger.info("  failed: %s", f"{stats['failed']:,}")
    if stats.get("batch_id"):
        logger.info("  batch_id: %s", stats['batch_id'])
    return stats


def step_skill_counts() -> dict:
    _section("Step 3 / Skill mention counts")
    result = _update_skill_mention_counts()
    logger.info("  skills updated: %s", f"{result['updated_skills']:,}")
    return result


# ── Summary ────────────────────────────────────────────────────────────────────

def print_summary(
    ingest: dict,
    extract: Optional[dict],
    top_skills: list,
    per_source: Optional[list[dict]] = None,
) -> None:
    # Per-source breakdown table
    if per_source:
        W = 45
        lines = [
            f"\n{'=' * W}",
            f"  {'Source':<13} {'Fetched':>7} {'Saved':>7} {'Skipped':>7}",
            f"{'=' * W}",
        ]
        for row in per_source:
            src = row["source"]
            lines.append(
                f"  {src:<13} {row.get('collected', 0):>7,}"
                f" {row.get('saved', 0):>7,} {row.get('skipped', 0):>7,}"
            )
        lines.append(f"  {'-' * (W - 2)}")
        lines.append(
            f"  {'TOTAL':<13} {ingest['collected']:>7,}"
            f" {ingest['saved']:>7,} {ingest['skipped']:>7,}"
        )
        lines.append(f"{'=' * W}")
        logger.info("\n".join(lines))

    summary = [
        f"\n{'=' * 50}",
        "  PIPELINE COMPLETE",
        f"{'=' * 50}",
        f"  Jobs fetched    : {ingest['collected']:,}",
        f"  Jobs saved (new): {ingest['saved']:,}",
        f"  Duplicates skip : {ingest['skipped']:,}",
        f"  Ingest errors   : {ingest['errors']:,}",
    ]

    if extract:
        summary.append(f"  AI processed    : {extract['processed']:,}")
        summary.append(f"  AI failed       : {extract['failed']:,}")
        summary.append(f"  Pending before  : {extract['total_pending']:,}")

    if top_skills:
        summary.append(f"\n  Top {len(top_skills)} skills by demand:")
        for rank, (name, count) in enumerate(top_skills, 1):
            summary.append(f"    {rank}. {name:<22} {count:,} jobs")

    # Final DB total
    try:
        from sqlalchemy import text
        from jobeai.db.session import get_engine
        with get_engine().connect() as conn:
            total_db = conn.execute(text("SELECT COUNT(*) FROM jobs")).scalar()
        summary.append(f"\n  Total jobs in DB: {total_db:,}")
    except Exception:
        pass

    logger.info("\n".join(summary))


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
    parser.add_argument(
        "--batch-extract",
        action="store_true",
        help="Use Anthropic Batch API for extraction (50%% cheaper, no rate limits)",
    )
    parser.add_argument(
        "--batch-limit",
        type=int,
        default=5000,
        help="Max jobs per batch when using --batch-extract (default: 5000)",
    )
    parser.add_argument(
        "--batch-resume",
        metavar="BATCH_ID",
        default=None,
        help="Resume a previously submitted Anthropic batch by ID",
    )
    args = parser.parse_args()

    # Resume a previously submitted batch
    if args.batch_resume:
        _section("Resuming Anthropic Batch Extraction")
        from jobeai.services.batch_extraction_service import BatchExtractionService
        BatchExtractionService().resume(args.batch_resume)
        step_skill_counts()
        return

    if args.extract_only:
        if args.batch_extract:
            extract_stats = step_batch_extract(limit=args.batch_limit)
        else:
            extract_stats = step_extract()
        step_skill_counts()
        top = _top_skills(5)
        print_summary({"collected": 0, "saved": 0, "skipped": 0, "errors": 0}, extract_stats, top)
        return

    sources = [args.source] if args.source else list(COLLECTORS.keys())

    ingest_stats, per_source = step_ingest(sources)

    if args.skip_extract:
        extract_stats = None
    elif args.batch_extract:
        extract_stats = step_batch_extract(limit=args.batch_limit)
    else:
        extract_stats = step_extract()

    step_skill_counts()
    top = _top_skills(5)
    print_summary(ingest_stats, extract_stats, top, per_source)


if __name__ == "__main__":
    main()
