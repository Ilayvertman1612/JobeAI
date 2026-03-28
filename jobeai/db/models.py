"""
SQLAlchemy ORM models.

Design decisions:
- `source_url` has a unique index — it's the deduplication key.
- `collected_at` is set server-side so it's always UTC and never
  accidentally overwritten by application code.
- `JobSkill` is a many-to-many link table, so skills are linked to
  individual jobs (not just global skill counts).
- `UniqueConstraint` on JobSkill prevents duplicate skill rows per job.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    id      = Column(Integer, primary_key=True, autoincrement=True)
    name    = Column(String(255), nullable=False, unique=True)
    country = Column(String(100), nullable=False)

    jobs = relationship("Job", back_populates="company", lazy="select")

    def __repr__(self) -> str:
        return f"<Company {self.name} ({self.country})>"


class Job(Base):
    __tablename__ = "jobs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    title        = Column(String(255), nullable=False)
    company_id   = Column(Integer, ForeignKey("companies.id"), nullable=False)
    location     = Column(String(255))
    description  = Column(Text)
    salary_min   = Column(Float)
    salary_max   = Column(Float)
    seniority    = Column(String(50))   # junior / mid / senior / lead / director
    remote_type  = Column(String(50))   # remote / hybrid / onsite
    posted_date  = Column(DateTime(timezone=True))
    source       = Column(String(50), nullable=False)         # e.g. "adzuna"
    source_url   = Column(String(1000), nullable=False, unique=True)
    collected_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # AI extraction fields (populated by ExtractionService)
    extracted_skills  = Column(JSON)                                      # ["Python","SQL",...]
    extracted_tools   = Column(JSON)                                      # ["Docker","Jira",...]
    role_category     = Column(String(100))                               # software_engineering, data, ...
    extraction_status = Column(String(20), default="pending")             # pending | done | failed

    company = relationship("Company", back_populates="jobs")
    job_skills = relationship("JobSkill", back_populates="job", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_jobs_title",             "title"),
        Index("ix_jobs_company_id",        "company_id"),
        Index("ix_jobs_collected_at",      "collected_at"),
        Index("ix_jobs_extraction_status", "extraction_status"),
        Index("ix_jobs_role_category",     "role_category"),
        Index("ix_jobs_remote_type",       "remote_type"),
        Index("ix_jobs_seniority",         "seniority"),
    )

    def __repr__(self) -> str:
        return f"<Job {self.title} @ {self.company_id}>"


class Skill(Base):
    __tablename__ = "skills"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    name          = Column(String(100), nullable=False, unique=True)
    category      = Column(String(100))  # e.g. "language", "cloud", "framework"
    mention_count = Column(Integer, default=0)

    job_skills = relationship("JobSkill", back_populates="skill")

    def __repr__(self) -> str:
        return f"<Skill {self.name}>"


class JobSkill(Base):
    """Many-to-many link between Job and Skill."""
    __tablename__ = "job_skills"

    id       = Column(Integer, primary_key=True, autoincrement=True)
    job_id   = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    skill_id = Column(Integer, ForeignKey("skills.id"), nullable=False)

    job   = relationship("Job", back_populates="job_skills")
    skill = relationship("Skill", back_populates="job_skills")

    __table_args__ = (
        UniqueConstraint("job_id", "skill_id", name="uq_job_skill"),
        Index("ix_job_skills_skill_id", "skill_id"),
    )
