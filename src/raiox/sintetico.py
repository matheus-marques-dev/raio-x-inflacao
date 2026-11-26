"""Simulador das APIs do BCB e do IBGE com dados SINTÉTICOS.

Usado no CI e na demonstração offline: responde exatamente no formato das APIs
reais, então o pipeline inteiro (HTTP -> parser -> Postgres -> dbt) é exercitado
sem depender de rede. Os números são gerados aleatoriamente (semente fixa) e
NÃO representam dados oficiais.
"""

from __future__ import annotations

import json
import random
import re
from datetime import date, datetime, timedelta
from functools import cache

import httpx

from raiox.config import SERIES_BCB, SIDRA_GRUPOS

INICIO = date(2015, 1, 1)
PESOS_BASE = {
    7170: 21.5,
    7445: 15.2,
    7486: 3.8,
    7558: 4.5,
    7625: 20.8,
    7660: 13.6,
    7712: 10.4,
    7766: 6.0,
    7786: 4.2,
}


def _meses(inicio: date, fim: date) -> list[date]:
    meses, atual = [], inicio.replace(day=1)
    while atual <= fim:
        meses.append(atual)
        atual = date(atual.year + atual.month // 12, atual.month % 12 + 1, 1)
    return meses


@cache
def _base(hoje: date) -> dict:
    rng = random.Random(42)
    # Último mês "divulgado": o IPCA sai no mês seguinte ao de referência.
    ultimo = (hoje.replace(day=1) - timedelta(days=1)).replace(day=1)
    meses = _meses(INICIO, ultimo)

    grupos: dict[date, dict[int, tuple[float, float]]] = {}
    ipca: dict[date, float] = {}
    for m in meses:
        pesos = {g: p * rng.uniform(0.97, 1.03) for g, p in PESOS_BASE.items()}
        total = sum(pesos.values())
        pesos = {g: round(p * 100 / total, 4) for g, p in pesos.items()}
        variacoes = {g: round(rng.gauss(0.35, 0.45), 2) for g in PESOS_BASE}
        geral = round(sum(variacoes[g] * pesos[g] / 100 for g in PESOS_BASE), 2)
        grupos[m] = {g: (variacoes[g], pesos[g]) for g in PESOS_BASE}
        grupos[m][7169] = (geral, 100.0)
        ipca[m] = geral

    series: dict[str, list[tuple[date, float]]] = {s.nome: [] for s in SERIES_BCB}
    meta, dolar, salario = 12.0, 3.0, 788.0
    for i, m in enumerate(meses):
        series["ipca_mensal"].append((m, ipca[m]))
        if i >= 11:
            fator = 1.0
            for mm in meses[i - 11 : i + 1]:
                fator *= 1 + ipca[mm] / 100
            series["ipca_12m"].append((m, round((fator - 1) * 100, 2)))
        series["inpc_mensal"].append((m, round(ipca[m] + rng.gauss(0, 0.08), 2)))
        series["igpm_mensal"].append((m, round(rng.gauss(0.5, 0.9), 2)))
        if m.month in (1, 3, 5, 6, 8, 9, 11, 12):  # reuniões do Copom
            meta = min(15.0, max(2.0, round(meta + rng.choice([-0.5, -0.25, 0, 0.25, 0.5]), 2)))
        series["selic_mensal"].append((m, round(((1 + meta / 100) ** (1 / 12) - 1) * 100, 4)))
        if m.month == 1:
            salario = round(salario * rng.uniform(1.04, 1.09))
        series["salario_minimo"].append((m, salario))

    dia, meta_dia = INICIO, 12.0
    selic_por_mes = {m: v for m, v in series["selic_mensal"]}
    while dia <= hoje:
        if dia.weekday() < 5:
            dolar = max(2.5, dolar * (1 + rng.gauss(0.0002, 0.008)))
            series["dolar_venda"].append((dia, round(dolar, 4)))
            mensal = selic_por_mes.get(dia.replace(day=1))
            if mensal is not None:
                meta_dia = round(((1 + mensal / 100) ** 12 - 1) * 100, 2)
            series["selic_meta"].append((dia, meta_dia))
        dia += timedelta(days=1)

    return {"series": series, "grupos": grupos}


def _resposta_sgs(codigo: int, params: httpx.QueryParams, hoje: date) -> httpx.Response:
    serie = next((s for s in SERIES_BCB if s.codigo_sgs == codigo), None)
    if serie is None:
        return httpx.Response(404)
    ini = datetime.strptime(params["dataInicial"], "%d/%m/%Y").date()
    fim = datetime.strptime(params["dataFinal"], "%d/%m/%Y").date()
    dados = [
        {"data": d.strftime("%d/%m/%Y"), "valor": f"{v}"}
        for d, v in _base(hoje)["series"][serie.nome]
        if ini <= d <= fim
    ]
    if not dados:
        return httpx.Response(404, json={"erro": "sem dados"})
    return httpx.Response(200, json=dados)


def _resposta_sidra(path: str, hoje: date) -> httpx.Response:
    m = re.search(r"/p/(\d{6})-(\d{6})/", path)
    if not m:
        return httpx.Response(400)
    ini, fim = m.group(1), m.group(2)
    cabecalho = {
        "NC": "Nível Territorial (Código)",
        "NN": "Nível Territorial",
        "V": "Valor",
        "D1C": "Brasil (Código)",
        "D1N": "Brasil",
        "D2C": "Variável (Código)",
        "D2N": "Variável",
        "D3C": "Mês (Código)",
        "D3N": "Mês",
        "D4C": "Geral, grupo, subgrupo, item e subitem (Código)",
        "D4N": "Geral, grupo, subgrupo, item e subitem",
    }
    linhas = [cabecalho]
    for mes, grupos in _base(hoje)["grupos"].items():
        codigo_mes = f"{mes:%Y%m}"
        if not (ini <= codigo_mes <= fim) or mes < date(2020, 1, 1):
            continue
        for g, (variacao, peso) in grupos.items():
            for var_cod, valor in ((63, variacao), (66, peso)):
                linhas.append(
                    {
                        "NC": "1",
                        "NN": "Brasil",
                        "V": f"{valor}",
                        "D1C": "1",
                        "D1N": "Brasil",
                        "D2C": str(var_cod),
                        "D2N": "IPCA",
                        "D3C": codigo_mes,
                        "D3N": codigo_mes,
                        "D4C": str(g),
                        "D4N": SIDRA_GRUPOS[g],
                    }
                )
    if len(linhas) == 1:
        return httpx.Response(400, text="Período inválido")
    return httpx.Response(200, content=json.dumps(linhas).encode())


def transporte_sintetico(hoje: date | None = None) -> httpx.MockTransport:
    hoje = hoje or date.today()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.bcb.gov.br":
            codigo = int(re.search(r"sgs\.(\d+)", request.url.path).group(1))
            return _resposta_sgs(codigo, request.url.params, hoje)
        if request.url.host == "apisidra.ibge.gov.br":
            return _resposta_sidra(request.url.path, hoje)
        return httpx.Response(404)

    return httpx.MockTransport(handler)
