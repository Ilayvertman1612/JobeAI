"""
Single engine and session factory for the whole application.

Usage:
    from jobeai.db.session import get_session

    with get_session() as session:
        jobs = session.query(Job).all()
"""

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import threading

from jobeai.config.settings import get_settings

_engine = None
_SessionLocal = None
_lock = threading.RLock()


def _get_engine():
    global _engine
    if _engine is None:
        with _lock:
            if _engine is None:  # double-checked locking
                settings = get_settings()
                _engine = create_engine(
                    settings.database_url,
                    pool_size=5,
                    max_overflow=10,
                    pool_pre_ping=True,
                    pool_recycle=3600,
                    connect_args={
                        "connect_timeout": 10,
                        "options": "-c statement_timeout=30000",
                    },
                )
    return _engine


def _get_session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        with _lock:
            if _SessionLocal is None:
                _SessionLocal = sessionmaker(bind=_get_engine(), autocommit=False, autoflush=False)
    return _SessionLocal


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Context manager that provides a transactional session.

    Commits on success, rolls back on exception, always closes.

    Example:
        with get_session() as session:
            session.add(job)
    """
    factory = _get_session_factory()
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_engine():
    """Return the shared engine (used for pd.read_sql and analytics queries)."""
    return _get_engine()
