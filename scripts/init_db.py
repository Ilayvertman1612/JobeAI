"""
Create all database tables.

Run once when setting up a new environment:
    python scripts/init_db.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobeai.db.models import Base
from jobeai.db.session import get_engine


def main():
    engine = get_engine()
    Base.metadata.create_all(engine)
    print("All tables created successfully.")


if __name__ == "__main__":
    main()
