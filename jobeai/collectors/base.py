"""
Abstract base for all job collectors.

Adding a new source (LinkedIn, Indeed, etc.) means implementing this
interface — the rest of the pipeline stays unchanged.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class RawJob:
    """Normalised raw job record produced by any collector.

    All fields are optional except title, source, and source_url.
    The ingestion service validates and persists these.
    """
    title:       str
    source:      str
    source_url:  str
    company:     str = "Unknown"
    country:     str = ""
    location:    str = ""
    description: str = ""
    salary_min:  Optional[float] = None
    salary_max:  Optional[float] = None
    posted_date: Optional[datetime] = None
    extra:       dict = field(default_factory=dict)  # source-specific fields
    role_category: Optional[str] = None             # pre-computed category (overridden by AI later)
    seniority:     Optional[str] = None             # pre-computed level (overridden by AI later)


class BaseCollector(ABC):
    """Every collector must implement `collect()`.

    The method yields RawJob objects — use a generator so callers can
    process records incrementally without loading everything into memory.
    """

    @abstractmethod
    def collect(self, **kwargs) -> list[RawJob]:
        """Fetch jobs and return a list of RawJob instances."""
        ...
