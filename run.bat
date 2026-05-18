@echo off
echo Starting JobeAI...

echo [1/3] Starting PostgreSQL via Docker...
docker compose -f C:\Users\ILY\JobeAI\docker-compose.yml up -d
timeout /t 3 /nobreak > nul

echo [2/3] Setting environment...
set PYTHONPATH=C:\Users\ILY\JobeAI
set PATH=C:\Users\ILY\JobeAI\venv\Scripts;%PATH%

echo [3/3] Launching dashboard...
C:\Users\ILY\JobeAI\venv\Scripts\python.exe -m streamlit run C:\Users\ILY\JobeAI\jobeai\dashboard\app.py --server.port=8501

pause
