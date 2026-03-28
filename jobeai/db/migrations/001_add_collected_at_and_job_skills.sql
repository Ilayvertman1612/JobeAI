-- Migration 001: add collected_at to jobs + create job_skills table
-- Safe to re-run (uses IF NOT EXISTS / DO blocks)

-- 1. Add collected_at column (backfill existing rows with NOW())
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'jobs' AND column_name = 'collected_at'
    ) THEN
        ALTER TABLE jobs
            ADD COLUMN collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
    END IF;
END $$;

-- 2. Create job_skills join table
CREATE TABLE IF NOT EXISTS job_skills (
    id        SERIAL PRIMARY KEY,
    job_id    INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    skill_id  INTEGER NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    CONSTRAINT uq_job_skill UNIQUE (job_id, skill_id)
);

CREATE INDEX IF NOT EXISTS ix_job_skills_job_id   ON job_skills(job_id);
CREATE INDEX IF NOT EXISTS ix_job_skills_skill_id ON job_skills(skill_id);

-- 3. Index on collected_at for trend queries
CREATE INDEX IF NOT EXISTS ix_jobs_collected_at ON jobs(collected_at);
