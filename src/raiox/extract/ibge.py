"""Extrator do IPCA por grupos via API SIDRA do IBGE.

Documentação: https://apisidra.ibge.gov.br/home/ajuda

A resposta é uma lista de dicionários. O primeiro item é um cabeçalho que diz o
que cada chave (D1C, D2C, ...) significa; a ordem das dimensões depende da URL,
então o parser localiza as colunas pelo cabeçalho em vez de fixar posições.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx

from raiox.config import SIDRA_GRUPOS, SIDRA_TABELA_IPCA, SIDRA_VARIAVEIS
from raiox.extract.http import get_json

URL_SIDRA = "https://apisidra.ibge.gov.br/values"


@dataclass(frozen=True)
class ObservacaoGrupo:
    periodo: date
    grupo_codigo: int
    grupo_nome: str
    variavel: str
    valor: Decimal


def montar_url(inicio: date, fim: date) -> str:
    variaveis = ",".join(str(v) for v in SIDRA_VARIAVEIS)
    grupos = ",".join(str(g) for g in SIDRA_GRUPOS)
    periodo = f"{inicio:%Y%m}-{fim:%Y%m}"
    return f"{URL_SIDRA}/t/{SIDRA_TABELA_IPCA}/n1/all/v/{variaveis}/p/{periodo}/c315/{grupos}"


def _coluna(cabecalho: dict[str, str], comeca_com: str) -> str:
    for chave, rotulo in cabecalho.items():
        if chave.endswith("C") and rotulo.startswith(comeca_com):
            return chave
    raise ValueError(f"Coluna '{comeca_com}' não encontrada no cabeçalho do SIDRA")


def parse_resposta(payload: list[dict[str, str]]) -> list[ObservacaoGrupo]:
    if not payload:
        return []
    cabecalho, *linhas = payload
    col_variavel = _coluna(cabecalho, "Variável")
    col_mes = _coluna(cabecalho, "Mês")
    col_grupo = _coluna(cabecalho, "Geral, grupo")
    col_grupo_nome = col_grupo[:-1] + "N"

    obs: list[ObservacaoGrupo] = []
    for linha in linhas:
        variavel = SIDRA_VARIAVEIS.get(int(linha[col_variavel]))
        if variavel is None:
            continue
        try:
            valor = Decimal(linha["V"])
        except (InvalidOperation, KeyError):
            continue  # "..." / "-" = dado indisponível
        mes = linha[col_mes]
        obs.append(
            ObservacaoGrupo(
                periodo=date(int(mes[:4]), int(mes[4:6]), 1),
                grupo_codigo=int(linha[col_grupo]),
                grupo_nome=linha.get(col_grupo_nome, ""),
                variavel=variavel,
                valor=valor,
            )
        )
    return obs


def extrair_ipca_grupos(client: httpx.Client, inicio: date, fim: date) -> list[ObservacaoGrupo]:
    try:
        payload = get_json(client, montar_url(inicio, fim))
    except httpx.HTTPStatusError as exc:
        # O SIDRA responde 400 quando o período pedido ainda não tem dados.
        if exc.response.status_code in (400, 404):
            return []
        raise
    return parse_resposta(payload)
