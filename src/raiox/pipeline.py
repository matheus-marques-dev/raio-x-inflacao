"""Fluxo principal: Extract -> Load (raw) -> Transform (dbt) -> Notify.

Execução única:   python -m raiox.pipeline
Agendada:         python -m raiox.serve
"""

from __future__ import annotations

import logging
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
from prefect import flow, get_run_logger, task
from prefect.cache_policies import NO_CACHE

from raiox import db, notify
from raiox.config import SERIES_BCB, SIDRA_INICIO, Serie, Settings
from raiox.extract import bcb, ibge
from raiox.extract.http import novo_cliente

DBT_DIR = Path(__file__).resolve().parents[2] / "dbt"


def inicio_incremental(ultima: date | None, padrao: date, janela_dias: int) -> date:
    """Data inicial da próxima extração.

    Na primeira carga, usa a data padrão. Nas seguintes, volta `janela_dias` antes
    da última data carregada para capturar revisões, sem baixar o histórico todo.
    """
    if ultima is None:
        return padrao
    return max(padrao, ultima - timedelta(days=janela_dias))


@task(retries=2, retry_delay_seconds=30, cache_policy=NO_CACHE)
def extrair_carregar_bcb(settings: Settings, serie: Serie, transport: httpx.BaseTransport | None = None) -> int:
    logger = get_run_logger()
    t0 = datetime.now(UTC)
    with db.conectar(settings.database_url) as conn:
        inicio = inicio_incremental(
            db.ultima_data_bcb(conn, serie.nome),
            settings.data_inicial,
            settings.janela_reprocessamento_dias,
        )
        try:
            with novo_cliente(transport) as client:
                obs = bcb.extrair_serie(client, serie, inicio, date.today())
            linhas = db.carregar_bcb(conn, obs)
            db.registrar_execucao(conn, f"bcb:{serie.nome}", t0, linhas, "sucesso")
        except Exception as exc:
            conn.rollback()
            db.registrar_execucao(conn, f"bcb:{serie.nome}", t0, None, "erro", str(exc)[:500])
            raise
    logger.info("BCB %-15s desde %s: %d linhas", serie.nome, inicio, linhas)
    return linhas


@task(retries=2, retry_delay_seconds=30, cache_policy=NO_CACHE)
def extrair_carregar_ibge(settings: Settings, transport: httpx.BaseTransport | None = None) -> int:
    logger = get_run_logger()
    t0 = datetime.now(UTC)
    with db.conectar(settings.database_url) as conn:
        inicio = inicio_incremental(
            db.ultimo_periodo_ibge(conn),
            max(SIDRA_INICIO, settings.data_inicial),
            settings.janela_reprocessamento_dias,
        )
        try:
            with novo_cliente(transport) as client:
                obs = ibge.extrair_ipca_grupos(client, inicio, date.today())
            linhas = db.carregar_ibge(conn, obs)
            db.registrar_execucao(conn, "ibge:ipca_grupos", t0, linhas, "sucesso")
        except Exception as exc:
            conn.rollback()
            db.registrar_execucao(conn, "ibge:ipca_grupos", t0, None, "erro", str(exc)[:500])
            raise
    logger.info("IBGE ipca_grupos desde %s: %d linhas", inicio, linhas)
    return linhas


@task(cache_policy=NO_CACHE)
def rodar_dbt() -> None:
    """Executa `dbt build` (modelos + testes de qualidade). Falha o fluxo se algum teste falhar."""
    logger = get_run_logger()
    cmd = ["dbt", "build", "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    logger.info(proc.stdout[-4000:])
    if proc.returncode != 0:
        raise RuntimeError(f"dbt build falhou:\n{proc.stdout[-4000:]}\n{proc.stderr[-2000:]}")


@task(cache_policy=NO_CACHE)
def notificar_se_novo_ipca(settings: Settings, mes_anterior: date | None) -> bool:
    logger = get_run_logger()
    with db.conectar(settings.database_url) as conn:
        mes_atual = db.ultima_data_bcb(conn, "ipca_mensal")
        if mes_atual is None or mes_atual == mes_anterior:
            logger.info("Nenhum IPCA novo (último: %s)", mes_atual)
            return False
        if not (settings.telegram_token and settings.telegram_chat_id):
            logger.info("IPCA novo (%s), mas Telegram não configurado", mes_atual)
            return False
        texto = notify.montar_mensagem(conn)
    if texto:
        notify.enviar_telegram(settings.telegram_token, settings.telegram_chat_id, texto)
    return bool(texto)


@flow(name="raio-x-inflacao", log_prints=True)
def pipeline(
    executar_dbt: bool = True,
    notificar: bool = True,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, int]:
    settings = Settings.from_env()
    with db.conectar(settings.database_url) as conn:
        db.garantir_schema(conn)
        ipca_antes = db.ultima_data_bcb(conn, "ipca_mensal")

    resultado = {s.nome: extrair_carregar_bcb(settings, s, transport) for s in SERIES_BCB}
    resultado["ipca_grupos"] = extrair_carregar_ibge(settings, transport)

    if executar_dbt:
        rodar_dbt()
        if notificar:
            notificar_se_novo_ipca(settings, ipca_antes)
    return resultado


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    pipeline()
