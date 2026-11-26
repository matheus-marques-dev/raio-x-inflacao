.PHONY: setup up pipeline demo dashboard dbt docs test lint down

setup:            ## Cria o ambiente virtual e instala as dependências
	python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
	cp -n .env.example .env || true

up:               ## Sobe banco, roda o pipeline e abre o dashboard (Docker)
	docker compose up -d db
	docker compose run --rm pipeline
	docker compose up -d dashboard
	@echo "Dashboard em http://localhost:8501"

pipeline:         ## Roda o pipeline com dados reais (BCB + IBGE)
	PYTHONPATH=src python -m raiox.pipeline

demo:             ## Roda o pipeline com dados sintéticos (sem internet)
	PYTHONPATH=src python scripts/carga_sintetica.py

dashboard:        ## Abre o dashboard local
	PYTHONPATH=src streamlit run dashboard/app.py

dbt:              ## Só as transformações e testes do dbt
	dbt build --project-dir dbt --profiles-dir dbt

docs:             ## Gera e serve a documentação do dbt (linhagem dos dados)
	dbt docs generate --project-dir dbt --profiles-dir dbt
	dbt docs serve --project-dir dbt --profiles-dir dbt

test:             ## Testes unitários
	pytest -q

lint:             ## Lint e formatação
	ruff check . && ruff format --check .

down:
	docker compose down
