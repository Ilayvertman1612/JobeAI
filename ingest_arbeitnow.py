"""One-shot Arbeitnow ingestion script — run directly."""
import sys, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(__file__))
from dotenv import load_dotenv
load_dotenv()

import logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s",
                    stream=sys.stderr)

from jobeai.collectors.arbeitnow import ArbeitnowCollector
from jobeai.services.ingestion_service import IngestionService
from sqlalchemy import text
from jobeai.db.session import get_engine

print("=== Arbeitnow ingestion (2 pages) ===")
stats = IngestionService(collector=ArbeitnowCollector(pages=2)).run()
print(f"collected : {stats['collected']}")
print(f"saved     : {stats['saved']}")
print(f"skipped   : {stats['skipped']}")
print(f"errors    : {stats['errors']}")

print("\n=== DB check ===")
with get_engine().connect() as conn:
    an    = conn.execute(text("SELECT COUNT(*) FROM jobs WHERE source='arbeitnow'")).scalar()
    total = conn.execute(text("SELECT COUNT(*) FROM jobs")).scalar()
    tags  = conn.execute(text("SELECT COUNT(*) FROM jobs WHERE extraction_status='tags_extracted'")).scalar()
    links = conn.execute(text("SELECT COUNT(*) FROM job_skills WHERE job_id IN (SELECT id FROM jobs WHERE source='arbeitnow')")).scalar()
    dupes = conn.execute(text("SELECT COUNT(*) FROM (SELECT source_url FROM jobs WHERE source='arbeitnow' GROUP BY source_url HAVING COUNT(*)>1) x")).scalar()
    print(f"arbeitnow jobs  : {an}")
    print(f"total jobs      : {total}")
    print(f"tags_extracted  : {tags}")
    print(f"skill links     : {links}")
    print(f"duplicates      : {dupes}")

print("\nDone.")
