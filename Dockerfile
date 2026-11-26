FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PIP_NO_CACHE_DIR=1 \
    PREFECT_SERVER_ANALYTICS_ENABLED=false

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY src ./src
COPY dbt ./dbt
COPY dashboard ./dashboard
COPY scripts ./scripts

# Instala os pacotes do dbt (se houver) e valida o projeto em tempo de build
RUN dbt parse --project-dir dbt --profiles-dir dbt

CMD ["python", "-m", "raiox.pipeline"]
