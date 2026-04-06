# JobeAI — common commands
# Usage: make <target>

.PHONY: help install db pipeline dashboard test lint

help:
	@echo ""
	@echo "  make install    Install dependencies"
	@echo "  make db         Create database tables"
	@echo "  make pipeline   Run the ingestion pipeline"
	@echo "  make dashboard  Launch the Streamlit dashboard"
	@echo "  make test       Run all tests"
	@echo "  make lint       Run ruff linter"
	@echo ""

install:
	pip install -r requirements.txt

db:
	python scripts/init_db.py

pipeline:
	python scripts/run_pipeline.py

dashboard:
	streamlit run jobeai/dashboard/app.py

test:
	pytest tests/ -v

lint:
	ruff check jobeai/ tests/
