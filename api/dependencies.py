"""
Shared FastAPI dependencies.

DB access goes through the existing jobeai.analytics.queries layer
(SQLAlchemy engine → connection per call).  This module provides
the api_key dependency alias and any future shared state.
"""

from api.auth import get_api_key  # re-export for convenience

__all__ = ["get_api_key"]
