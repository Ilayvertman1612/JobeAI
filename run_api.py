"""
JobeAI REST API runner.

Usage:
    python run_api.py              # default: port 8001, reload on
    python run_api.py --port 8080
    python run_api.py --no-reload  # production mode
"""

import argparse
import sys
from pathlib import Path

# Ensure project root is on sys.path so `api` and `jobeai` are importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the JobeAI REST API.")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8001, help="Bind port (default: 8001)")
    parser.add_argument("--no-reload", action="store_true", help="Disable auto-reload")
    args = parser.parse_args()

    print(f"\n  JobeAI API starting on http://localhost:{args.port}")
    print(f"  Docs:  http://localhost:{args.port}/docs")
    print(f"  ReDoc: http://localhost:{args.port}/redoc\n")

    uvicorn.run(
        "api.main:app",
        host=args.host,
        port=args.port,
        reload=not args.no_reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
