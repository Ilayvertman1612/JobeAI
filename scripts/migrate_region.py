"""
Migration: add `region` column to companies table and populate it.

Run once:
    python scripts/migrate_region.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text
from jobeai.db.session import get_engine

# country (ISO 2-letter upper) → region label
COUNTRY_REGION: dict[str, str] = {
    "US": "North America",
    "CA": "North America",
    "MX": "Latin America",
    "BR": "Latin America",
    "AR": "Latin America",
    "CL": "Latin America",
    "CO": "Latin America",
    "GB": "Europe",
    "DE": "Europe",
    "FR": "Europe",
    "NL": "Europe",
    "BE": "Europe",
    "AT": "Europe",
    "CH": "Europe",
    "IT": "Europe",
    "PL": "Europe",
    "SE": "Europe",
    "NO": "Europe",
    "DK": "Europe",
    "FI": "Europe",
    "ES": "Europe",
    "PT": "Europe",
    "CZ": "Europe",
    "RO": "Europe",
    "HU": "Europe",
    "SK": "Europe",
    "UA": "Europe",
    "AU": "Asia-Pacific",
    "NZ": "Asia-Pacific",
    "SG": "Asia-Pacific",
    "IN": "Asia-Pacific",
    "JP": "Asia-Pacific",
    "CN": "Asia-Pacific",
    "KR": "Asia-Pacific",
    "HK": "Asia-Pacific",
    "TW": "Asia-Pacific",
    "PH": "Asia-Pacific",
    "ID": "Asia-Pacific",
    "MY": "Asia-Pacific",
    "TH": "Asia-Pacific",
    "VN": "Asia-Pacific",
    "ZA": "Africa",
    "NG": "Africa",
    "KE": "Africa",
    "EG": "Africa",
    "IL": "Middle East",
    "AE": "Middle East",
    "SA": "Middle East",
    "TR": "Middle East",
}


def main():
    engine = get_engine()

    with engine.begin() as conn:
        # 1. Add column if it doesn't exist
        conn.execute(text("""
            ALTER TABLE companies
            ADD COLUMN IF NOT EXISTS region VARCHAR(50)
        """))
        print("Column `region` ensured on companies table.")

    # 2. Populate from country mapping
    updated = 0
    skipped = 0
    with engine.begin() as conn:
        for country_code, region in COUNTRY_REGION.items():
            result = conn.execute(
                text("""
                    UPDATE companies
                    SET    region = :region
                    WHERE  UPPER(country) = :country
                      AND  (region IS NULL OR region <> :region)
                """),
                {"region": region, "country": country_code},
            )
            updated += result.rowcount

        # Mark anything still unset as "Other"
        result = conn.execute(
            text("""
                UPDATE companies
                SET    region = 'Other'
                WHERE  region IS NULL
            """)
        )
        skipped += result.rowcount

    print(f"  Updated (mapped)  : {updated:,} companies")
    print(f"  Marked 'Other'    : {skipped:,} companies (unmapped country)")

    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT region, COUNT(*) AS cnt
            FROM   companies
            GROUP  BY region
            ORDER  BY cnt DESC
        """)).fetchall()
    print("\nRegion breakdown:")
    for region, cnt in rows:
        print(f"  {(region or 'NULL'):<20} {cnt:>6,}")


if __name__ == "__main__":
    main()
