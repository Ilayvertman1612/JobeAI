# JobeAI - Operating Manual

## 1) Project Vision
The job market is broken.
JobeAI gives people the data to navigate it.
Free. Always.

Target users: junior tech candidates (0-3 years), primarily UK/EU.

## 2) The 5 Pain Points We Solve
1. ATS Black Box -> `Beat the ATS`
2. Ghosting -> `Saved Jobs` application tracker
3. Salary opacity -> `Salary Intel`
4. Application fatigue -> `My Career Match`
5. Experience paradox -> `Skill Gap Advisor`

## 3) Current State
- Jobs: **32,023**
- Pages: **10**
- Extraction: **57%** complete
- Status: **not deployed** (deployment files exist; live production URL not active)

## 4) Architecture Rules (Never Change)
1. `pending_nav` pattern:
   - pages set `st.session_state["pending_nav"] = "<exact PAGES key>"` then `st.rerun()`
   - `app.py` applies pending nav before sidebar widget render
2. Use `strip_html()` for raw descriptions before render.
3. Salary quality guard in queries:
   - `salary_min > SALARY_MIN_FLOOR`
   - `salary_max < SALARY_MAX_CEILING`
   - `salary_min < salary_max`
4. `@cached(ttl=300)` on analytics query functions (except `get_jobs_filtered()`).
5. Every page `render()` is wrapped in `try/except`.

## 5) Navigation Order (Current)
1. `Market Pulse`
2. `Market Intelligence`
3. `Salary Intel`
4. `Company Intel`
5. `Beat the ATS`
6. `Skill Gap Advisor`
7. `Find My Jobs`
8. `My Career Match`
9. `Saved Jobs`
10. `For Companies`

## 6) Design System
### Color tokens (Financial Editorial)
- `BG` `#F7F5F0`
- `CARD` `#FFFFFF`
- `BORDER` `#E7E3DC`
- `INK` `#1C1917`
- `SIGNAL` `#C8102E`
- `GROWTH` `#1D6B48`
- `AMBER` `#B45309`
- `LINK` `#1E40AF`
- `VIOLET` `#6D28D9`
- `OCEAN` `#0C7AB0`

### Fonts
- Display: `Playfair Display, Georgia, serif`
- Body: `Outfit, system-ui, sans-serif`
- Data/mono: `DM Mono, monospace`

### Style rules
- Global styles live in `theme.py` and `layout_shell.css`
- Plotly backgrounds remain transparent (`paper_bgcolor` and `plot_bgcolor`)
- Keep visual tokens centralized in `theme.py`

## 7) Runtime and Environment
- Preferred run command: `run.bat`
- Venv interpreter: `C:\Users\ILY\JobeAI\venv\Scripts\python.exe`
- Never use bare `python` in this repo workflow.
- Do not put `PYTHONPATH` in `.env`.

## 8) Data Layer Rules
- All analytics reads in `jobeai/analytics/queries.py`
- Timestamp column: `jobs.collected_at`
- Skills source: `job_skills` join table
- Median calculations use SQL `PERCENTILE_CONT(0.5)`

## 9) Backlog Priorities
### Week 1 (now)
1. Deploy to Railway
2. Run extraction pipeline on all pending jobs
3. Publish LinkedIn data post for first 100 users

### Week 2 (moat building)
4. Persistent user profiles
5. Email capture for weekly digest
6. Career Match feedback loop and review dashboard

### Month 2 (scale)
7. Reach 100k+ jobs indexed
8. Weekly automated full refresh
9. External API endpoint for job and skill data

### Month 3 (distribution)
10. University career-center partnerships
11. Discord community
12. SEO content from real data trends

## 10) The One Metric That Matters
**Weekly users who complete Career Match**
(upload CV + see match score)

## 11) Important Files
- `jobeai/dashboard/app.py` -> app entrypoint + nav + routing
- `jobeai/dashboard/theme.py` -> design tokens + `GLOBAL_CSS`
- `jobeai/dashboard/google_charts.py` -> Google chart renderers
- `jobeai/analytics/queries.py` -> analytics SQL read layer
- `jobeai/config/settings.py` -> runtime settings + data constants

## 12) Last Updated
2026-05-20 - founder audit and strategic cleanup pass.
