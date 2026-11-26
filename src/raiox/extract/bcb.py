"""Extrator de séries do SGS (Banco Central do Brasil).

Catálogo de séries: https://www3.bcb.gov.br/sgspub
Endpoint: https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json

A API limita consultas de séries diárias a janelas de no máximo 10 anos, por isso
o intervalo pedido é sempre fatiado em janelas menores.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from raiox.config import Serie
from raiox.extract.http import get_json

URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
JANELA_MAXIMA_ANOS = 5


@dataclass(frozen=True)
class Observacao:
    serie: str
    data: date
    valor: Decimal


def janelas(inicio: date, fim: date, anos: int = JANELA_MAXIMA_ANOS) -> Iterator[tuple[date, date]]:
    """Divide [inicio, fim] em janelas contíguas de até `anos` anos."""
    if inicio > fim:
        return
    atual = inicio
    while atual <= fim:
        try:
            limite = atual.replace(year=atual.year + anos) - timedelta(days=1)
        except ValueError:  # 29/02 em ano não bissexto
            limite = atual.replace(year=atual.year + anos, day=28) - timedelta(days=1)
        yield atual, min(limite, fim)
        atual = min(limite, fim) + timedelta(days=1)


def parse_resposta(serie: str, payload: list[dict]) -> list[Observacao]:
    """Converte a resposta do SGS ([{"data": "dd/mm/aaaa", "valor": "1,23"}]) em observações."""
    obs: list[Observacao] = []
    for item in payload:
        bruto = str(item.get("valor", "")).strip().replace(",", ".")
        if bruto in ("", "-", "null", "None"):
            continue
        try:
            valor = Decimal(bruto)
        except InvalidOperation:
            continue
        data = datetime.strptime(item["data"], "%d/%m/%Y").date()
        obs.append(Observacao(serie=serie, data=data, valor=valor))
    return obs


def extrair_serie(client: httpx.Client, serie: Serie, inicio: date, fim: date) -> list[Observacao]:
    resultado: list[Observacao] = []
    for ini, fi in janelas(inicio, fim):
        try:
            payload = get_json(
                client,
                URL_SGS.format(codigo=serie.codigo_sgs),
                params={
                    "formato": "json",
                    "dataInicial": ini.strftime("%d/%m/%Y"),
                    "dataFinal": fi.strftime("%d/%m/%Y"),
                },
            )
        except httpx.HTTPStatusError as exc:
            # O SGS responde 404 quando não há dados na janela (ex.: mês ainda não divulgado).
            if exc.response.status_code == 404:
                continue
            raise
        if isinstance(payload, list):
            resultado.extend(parse_resposta(serie.nome, payload))
    return resultado
