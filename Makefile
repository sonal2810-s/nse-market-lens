.PHONY: up down logs ingest model analytics pipeline app test

PYTHON := .venv/Scripts/python.exe

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f postgres

ingest:
	$(PYTHON) -m ingestion.ingest

model:
	$(PYTHON) -m analytics.build_models

analytics:
	$(PYTHON) -m analytics.run_analytics

pipeline: ingest model analytics

app:
	$(PYTHON) -m streamlit run app/main.py

test:
	$(PYTHON) -m pytest -v
