# JobeAI — Job Market Intelligence Platform

> Real-time intelligence on **4,320+ tech job postings**, powered by AI extraction.
> Built for individual job seekers who want data, not noise.

[![Python](https://img.shields.io/badge/Python-3.11+-3776ab?style=flat&logo=python&logoColor=white)](https://python.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?style=flat&logo=postgresql&logoColor=white)](https://postgresql.org)
[![OpenAI](https://img.shields.io/badge/OpenAI-GPT--4o--mini-412991?style=flat&logo=openai&logoColor=white)](https://openai.com)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.x-ff4b4b?style=flat&logo=streamlit&logoColor=white)](https://streamlit.io)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ed?style=flat&logo=docker&logoColor=white)](https://docker.com)

---

## What it does

JobeAI collects thousands of job postings from 8 live sources, runs GPT-4o-mini extraction on every posting, and surfaces market intelligence no individual job seeker could discover manually:

- **Which skills are most demanded** — ranked by real mention counts across 4,320 jobs
- **What you're missing** — personalized skill gap analysis with salary boost data per skill
- **What skills pay more** — demand × salary scatter showing which to learn first
- **Where to apply** — filtered, searchable jobs with salary, seniority, and remote data
- **Which companies are hiring most** — live leaderboard with remote % and avg salary

---

## Architecture

```
8 Data Sources → Collectors → PostgreSQL 16 → AI Extraction (GPT-4o-mini)
                                    ↓
                            Analytics Layer (SQLAlchemy + pandas)
                                    ↓
                            Streamlit Dashboard (15 pages)
```

```mermaid
graph LR
    A[Adzuna API] --> C[Ingestion Service]
    B[Remotive API] --> C
    D[Greenhouse API] --> C
    E[Himalayas API] --> C
    F[RemoteOK API] --> C
    G[Arbeitnow API] --> C
    H[The Muse API] --> C
    I[Reed API] --> C
    C --> J[(PostgreSQL)]
    J --> K[AI Extraction]
    K --> J
    J --> L[Analytics Queries]
    L --> M[Streamlit Dashboard]
```

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Data collection | Python, httpx | 8 API sources, async-ready |
| Database | PostgreSQL 16 (Docker) | Jobs, companies, skills, job_skills |
| AI extraction | OpenAI GPT-4o-mini | Role category, seniority, skills, remote type |
| Analytics | SQLAlchemy, pandas | 30+ parameterised queries |
| Dashboard | Streamlit 1.x, Plotly | 15-page dark-navy UI |
| Config | Pydantic BaseSettings | Type-safe env management |
| CI/Deploy | Docker Compose | One-command local setup |

---

## Key Stats (live from DB)

| Metric | Value |
|--------|-------|
| Job postings indexed | **4,320+** |
| Companies tracked | **589** |
| Unique skills tracked | **6,500+** |
| AI extraction coverage | **91%** |
| Data sources | **8** |

---

## Dashboard Pages

| Page | What it shows |
|------|---------------|
| **Overview** | Hero stats, top skills leaderboard, role breakdown, market snapshot |
| **Ask JobeAI** | Natural-language Q&A — every answer is DB-backed with numeric evidence |
| **Salary Insights** | Salary by seniority, skills-that-pay scatter, role salary bars |
| **Skills & AI** | Skill demand chart, AI exposure radar, skill-salary correlation |
| **Market Trends** | Real hiring pulse, skill velocity (30-day delta), role demand by country |
| **Company Intel** | Top companies ranked by openings, remote %, avg salary |
| **Company Profile** | Deep-dive per company with URL routing (`?company=stripe`) |
| **AI Impact Radar** | Which roles AI threatens most — backed by job description analysis |
| **Career Coach** | Paste your CV → weighted job matching (skills + seniority + role + salary) |
| **Skill Gap** | Compare your CV against market demand with salary boost per missing skill |
| **Get Hired: 60 Days** | Personalised 60-day plan based on target role and current skills |
| **Weekly Report** | Exportable market snapshot (download / copy / tweet) |
| **Browse Jobs** | Filterable job list with clickable company profiles and apply buttons |
| **Pipeline Status** | Data freshness, AI extraction progress, DB health metrics |

---

## Quick Start

```bash
# 1. Clone
git clone https://github.com/ilayvertman/JobeAI-.git
cd JobeAI

# 2. Start PostgreSQL
docker compose up -d

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env: set DATABASE_URL, OPENAI_API_KEY, ADZUNA_APP_ID, ADZUNA_APP_KEY

# 5. Run the ingestion pipeline (collects ~4,000+ jobs)
python run_pipeline.py

# 6. Start the dashboard
streamlit run jobeai/dashboard/app.py
```

Open [http://localhost:8501](http://localhost:8501)

---

## Project Structure

```
jobeai/
├── collectors/          # 8 data source adapters
│   ├── adzuna.py        # Adzuna Jobs API
│   ├── remotive.py      # Remotive (multi-category mode)
│   ├── greenhouse.py    # Greenhouse public boards (20 companies)
│   ├── himalayas.py     # Himalayas.app paginated API
│   ├── remoteok.py      # RemoteOK public API
│   ├── arbeitnow.py     # Arbeitnow (EU focused)
│   ├── themuse.py       # The Muse API
│   └── reed.py          # Reed.co.uk API
│
├── db/
│   ├── models.py        # SQLAlchemy: Job, Company, Skill, JobSkill
│   └── session.py       # Engine + session factory (threading.RLock fix)
│
├── analytics/
│   ├── queries.py       # 30+ typed query functions
│   └── insights.py      # Narrative insight generator
│
├── services/
│   └── ingestion_service.py   # Dedup, persist, skill extraction
│
├── dashboard/
│   ├── app.py           # Entry point + st.navigation + sidebar
│   ├── theme.py         # Dark navy design system + Plotly helpers
│   └── pages/           # 15 Streamlit pages
│
└── config/
    └── settings.py      # Pydantic BaseSettings
```

---

## What I Learned Building This

**1. Threading deadlock in SQLAlchemy session management**
When building the multi-threaded ingestion pipeline, I hit an infinite hang on the Arbeitnow collector — 200 jobs collected, 0 inserted. Root cause: `threading.Lock()` in `session.py` is non-reentrant. `_get_session_factory()` acquires the lock and calls `_get_engine()`, which also tries to acquire the same lock — deadlock. Fix: `threading.RLock()` (reentrant lock). This bug was invisible in single-threaded runs and only manifested in the background subprocess.

**2. SQLAlchemy SAVEPOINT isolation for batch inserts**
Inserting 4,000+ jobs in one session means a single flush error (e.g., a VARCHAR overflow on one row) rolls back the entire batch. Fixed by wrapping each job's insert in `session.begin_nested()` — creates a PostgreSQL SAVEPOINT per record so one failure doesn't poison the session for subsequent records. Went from 0/200 inserted to 198/200 on the first real run.

**3. Building a deduplication system across 8 sources**
The same job can appear on Greenhouse, Remotive, and Himalayas simultaneously. Deduplication by `source_url` prevents triple-counting but requires normalizing URLs across APIs (some include query params, some use redirects). Added a `UNIQUE` constraint on `source_url` so the DB itself enforces deduplication as a last line of defence, catching any edge cases the Python layer misses.

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | ✅ | PostgreSQL connection string |
| `OPENAI_API_KEY` | ✅ | For AI extraction + skill gap analysis |
| `ADZUNA_APP_ID` | optional | Adzuna API credentials (salary data) |
| `ADZUNA_APP_KEY` | optional | Adzuna API credentials |
| `THEMUSE_API_KEY` | optional | The Muse API key (higher rate limits) |
| `REED_API_KEY` | optional | Reed.co.uk API key |

---

*Built by Ilay Vertman · MIS Student · 2026*
*[github.com/ilayvertman/JobeAI-](https://github.com/ilayvertman/JobeAI-)*
