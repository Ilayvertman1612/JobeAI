# JobeAI — Claude Code Instructions

## Project Overview
JobeAI is a job-market intelligence dashboard built with Streamlit + PostgreSQL.
Target user: junior tech candidates (0–3 yrs experience) in the UK/EU market.

**North star:** The market truth. Free. Always.

## How to Run

### Quick start (recommended)
```
run.bat
```
This starts Docker (PostgreSQL), sets PYTHONPATH, and launches Streamlit on port 8501.

### Manual
```bash
docker compose -f C:\Users\ILY\JobeAI\docker-compose.yml up -d
set PYTHONPATH=C:\Users\ILY\JobeAI
C:\Users\ILY\JobeAI\venv\Scripts\python.exe -m streamlit run jobeai\dashboard\app.py --server.port=8501
```

## Python Environment
- Venv: `C:\Users\ILY\JobeAI\venv\` (Python 3.14, rebuilt 2026-04-13)
- Base interpreter: `C:\Python314\python.exe`
- **Never use** `python` or `streamlit` bare — always use the full venv path above.
- If venv breaks again: `C:\Python314\python.exe -m venv venv` then `venv\Scripts\python.exe -m pip install -r requirements.txt`
- **PYTHONPATH must NOT be in `.env`** — pydantic-settings reads `.env` and rejects unknown fields with `ValidationError: Extra inputs are not permitted`, silently breaking all DB queries. Set PYTHONPATH only in `run.bat` or the shell.

## Architecture

### Entry point
`jobeai/dashboard/app.py` — custom sidebar radio navigation (not `st.navigation()`).

**app.py sections (in order):**
1. Imports
2. `st.set_page_config(...)`
3. Inject `GLOBAL_CSS` from `theme.py`
4. `PAGES` dict
5. `pending_nav` session redirect (must run before sidebar widgets)
6. Sidebar (logo, live counter, radio nav, refresh, footer)
7. Render selected page (`PAGES[selected]()`)

### Navigation — 9 pages (sidebar order)
| # | Label | Module |
|---|-------|--------|
| 1 | 📊 Market Pulse | `overview.py` |
| 2 | 📡 Market Intelligence | `market_intelligence.py` |
| 3 | 💰 Salary Intel | `salary.py` |
| 4 | 🏢 Company Intel | `companies.py` |
| 5 | 🎯 Skill Gap Advisor | `skill_advisor.py` |
| 6 | 🔍 Find My Jobs | `browse_jobs.py` |
| 7 | 🎯 My Career Match | `career_intelligence.py` |
| 8 | 🔖 Saved Jobs | `saved_jobs.py` |
| 9 | 🏭 For Companies | `company_portal.py` |

**Hidden from nav** (still importable): `ask.py`, `coach.py`, `search.py`, `trends.py`, and other legacy pages in `pages/`.

### File structure
```
jobeai/
├── collectors/       # data sources (adzuna, greenhouse, remoteok, …)
├── db/               # models.py, session.py
├── analytics/        # queries.py (all reads), ask_engine.py, coach.py
├── services/         # extraction_service, ingestion_service, batch_extraction
├── processing/       # normalizer, skill_extractor
├── config/           # settings.py
└── dashboard/
    ├── app.py            # entry point only
    ├── theme.py          # colors, GLOBAL_CSS, page_header(), chart()
    ├── layout_shell.css  # Streamlit shell overrides (merged into GLOBAL_CSS)
    ├── utils.py          # get_flag(), strip_html()
    ├── google_charts.py  # 8 Google Charts via st.components.v1.html()
    └── pages/            # one file per page, each exposes render()
```

### Color system — Financial Editorial
| Token | Hex | Use |
|-------|-----|-----|
| BG | `#F7F5F0` | warm parchment base |
| CARD | `#FFFFFF` | cards |
| BORDER | `#E7E3DC` | borders |
| INK | `#1C1917` | primary text |
| SIGNAL | `#C8102E` | FT red — primary accent |
| GROWTH | `#1D6B48` | salary / positive |
| AMBER | `#B45309` | warnings / trends |
| LINK | `#1E40AF` | links / info |
| VIOLET | `#6D28D9` | secondary |
| OCEAN | `#0C7AB0` | data / remote |

Legacy aliases kept in `theme.py`: `INDIGO`→LINK, `GREEN`→GROWTH, `CYAN`→OCEAN, `ROSE`→SIGNAL.

### Font system
- Display: `Playfair Display, Georgia, serif`
- Body: `Outfit, system-ui, sans-serif`
- Data/mono: `DM Mono, monospace`

Constants: `FONT_DISPLAY`, `FONT_BODY`, `FONT_MONO` in `theme.py`.

### Google Charts (used on Market Intelligence + Career Match)
`skills_bar_chart`, `salary_range_chart`, `role_donut_chart`, `remote_bar_chart`, `companies_bar_chart`, `bubble_chart`, `timeline_area_chart`, `gauge_chart`

Colors in `google_charts.py` import from `theme.py` — never drift.

### Data quality constants (`config/settings.py`)
```python
SALARY_MIN_FLOOR      = 5_000
SALARY_MAX_CEILING    = 400_000
CACHE_TTL_DEFAULT     = 300
CACHE_TTL_SLOW        = 3600
TOP_SKILLS_DEFAULT    = 15
TOP_COMPANIES_DEFAULT = 15
```

All salary SQL in `queries.py` filters: `salary_min > SALARY_MIN_FLOOR AND salary_max < SALARY_MAX_CEILING AND salary_min < salary_max`.

## Code Style Rules
- **No CSS classes in page files** — styling via inline `style=` in `st.markdown(..., unsafe_allow_html=True)`; global/component CSS lives in `theme.py` + `layout_shell.css`
- **No CARD bgcolor on Plotly charts** — `plot_bgcolor="rgba(0,0,0,0)"` and `paper_bgcolor="rgba(0,0,0,0)"`
- **All pages** must have `page_header(title, subtitle, icon)` as first call in `_render_content()`
- **All `render()` functions** wrap an inner `_render_content()` (or `_render_*()`) in try/except
- **No print()** — use `logging.getLogger(__name__)`
- **No hardcoded job counts or salary numbers** in page files — always query `analytics/queries.py`
- **`pending_nav` pattern:** pages set `st.session_state["pending_nav"] = "<exact PAGES key>"` then `st.rerun()`; `app.py` applies it before sidebar renders

## Database
- PostgreSQL via Docker Compose (`docker-compose.yml` at repo root)
- Timestamp column on `jobs` table: `collected_at` (not `posted_at`)
- Skills: use `job_skills` JOIN table (not `extracted_skills` JSON column)
- Salary median: `PERCENTILE_CONT(0.5)` in a single SQL round-trip
- All analytics reads go through `jobeai/analytics/queries.py` with `@cached(ttl=300)` except `get_jobs_filtered()` (user-specific, never cached)

## Key Files
| File | Purpose |
|------|---------|
| `jobeai/dashboard/app.py` | Streamlit entrypoint, sidebar nav, welcome gate |
| `jobeai/dashboard/theme.py` | `GLOBAL_CSS`, `page_header()`, `chart()`, color constants |
| `jobeai/dashboard/google_charts.py` | Google Charts HTML components |
| `jobeai/dashboard/utils.py` | `get_flag()`, `strip_html()` |
| `jobeai/analytics/queries.py` | All DB query functions |
| `jobeai/config/settings.py` | Pydantic settings + data-quality constants |
| `jobeai/dashboard/pages/` | One file per nav page, each with `render()` |

## Last cleaned
2026-05-18 — codebase arrangement pass (structure, nav, theme, queries, CLAUDE.md).
