"""Alertas no Telegram quando um novo IPCA é divulgado."""

from __future__ import annotations

import logging

import httpx
import psycopg

log = logging.getLogger(__name__)

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def montar_mensagem(conn: psycopg.Connection) -> str | None:
    row = conn.execute(
        """
        select mes, ipca_mensal, ipca_12m, selic_meta, juro_real_12m
          from marts.fct_indicadores_mensais
         where ipca_mensal is not null
         order by mes desc
         limit 1
        """
    ).fetchone()
    if row is None:
        return None
    mes, ipca, ipca_12m, selic, juro_real = row

    def fmt(v: object, casas: int = 2) -> str:
        return "n/d" if v is None else f"{float(v):.{casas}f}".replace(".", ",")

    linhas = [
        f"📊 *IPCA de {MESES[mes.month - 1]}/{mes.year} divulgado*",
        f"• No mês: *{fmt(ipca)}%*",
        f"• Em 12 meses: *{fmt(ipca_12m)}%*",
        f"• Selic (meta): {fmt(selic)}% a.a.",
        f"• Juro real em 12 meses: {fmt(juro_real)}%",
    ]
    destaques = conn.execute(
        """
        select grupo, variacao_mensal
          from marts.fct_ipca_grupos
         where mes = %s and grupo <> 'Índice geral'
         order by variacao_mensal desc
         limit 2
        """,
        (mes,),
    ).fetchall()
    if destaques:
        linhas.append("🔺 Maiores altas: " + ", ".join(f"{g} ({fmt(v)}%)" for g, v in destaques))
    return "\n".join(linhas)


def enviar_telegram(token: str, chat_id: str, texto: str) -> None:
    resp = httpx.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": texto, "parse_mode": "Markdown"},
        timeout=30,
    )
    resp.raise_for_status()
    log.info("Alerta enviado ao Telegram")
