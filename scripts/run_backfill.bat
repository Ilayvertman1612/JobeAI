@echo off
cd /d "C:\Users\ILY\JobeAI"
set PYTHONIOENCODING=utf-8
python scripts\backfill_skills.py 2>&1
pause
