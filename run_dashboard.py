"""
JobeAI Streamlit dashboard runner.

Usage:
    python run_dashboard.py
"""

import subprocess
import sys
from pathlib import Path

# Ensure we always run from the project root regardless of CWD
project_root = Path(__file__).resolve().parent
app_path = project_root / "jobeai" / "dashboard" / "app.py"

if not app_path.exists():
    print(f"ERROR: Dashboard entry point not found: {app_path}")
    sys.exit(1)

print(f"\n  JobeAI Dashboard starting…")
print(f"  Open: http://localhost:8501\n")

subprocess.run(
    [sys.executable, "-m", "streamlit", "run", str(app_path)],
    cwd=str(project_root),
)
