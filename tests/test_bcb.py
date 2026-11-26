from datetime import date
from decimal import Decimal

import httpx
import pytest

from raiox.config import SERIES_BCB
from raiox.extract import bcb
from raiox.extract.http import novo_cliente


def test_parse_resposta_converte_virgula_e_ignora_vazios():
    payload = [
        {"data": "01/01/2024", "valor": "0.42"},
        {"data": "01/02/2024", "valor": "0,83"},
        {"data": "01/03/2024", "valor": ""},
        {"data": "01/04/2024", "valor": "-"},
    ]
    obs = bcb.parse_resposta("ipca_mensal", payload)
    assert [(o.data, o.valor) for o in obs] == [
        (date(2024, 1, 1), Decimal("0.42")),
        (date(2024, 2, 1), Decimal("0.83")),
    ]


def test_janelas_cobre_intervalo_sem_sobreposicao():
    partes = list(bcb.janelas(date(2010, 3, 15), date(2026, 11, 26), anos=5))
    assert partes[0][0] == date(2010, 3, 15)
    assert partes[-1][1] == date(2026, 11, 26)
    for (_, fim_a), (ini_b, _) in zip(partes, partes[1:], strict=False):
        assert (ini_b - fim_a).days == 1
    assert len(partes) == 4


def test_janelas_trata_29_de_fevereiro():
    partes = list(bcb.janelas(date(2020, 2, 29), date(2026, 1, 1), anos=5))
    assert partes[0] == (date(2020, 2, 29), date(2025, 2, 27))


def test_janelas_intervalo_invertido_vazio():
    assert list(bcb.janelas(date(2025, 1, 1), date(2024, 1, 1))) == []


def test_extrair_serie_envia_datas_e_ignora_404():
    chamadas = []

    def handler(request: httpx.Request) -> httpx.Response:
        chamadas.append(dict(request.url.params))
        if request.url.params["dataInicial"] == "01/01/2020":
            return httpx.Response(200, json=[{"data": "01/06/2020", "valor": "0.26"}])
        return httpx.Response(404)

    serie = next(s for s in SERIES_BCB if s.nome == "ipca_mensal")
    with novo_cliente(httpx.MockTransport(handler)) as client:
        obs = bcb.extrair_serie(client, serie, date(2020, 1, 1), date(2026, 1, 1))

    assert len(chamadas) == 2
    assert chamadas[0]["formato"] == "json"
    assert [o.valor for o in obs] == [Decimal("0.26")]


def test_extrair_serie_propaga_erro_nao_retentavel():
    transport = httpx.MockTransport(lambda r: httpx.Response(403))
    serie = SERIES_BCB[0]
    with novo_cliente(transport) as client, pytest.raises(httpx.HTTPStatusError):
        bcb.extrair_serie(client, serie, date(2024, 1, 1), date(2024, 2, 1))


def test_get_json_retenta_erro_503(monkeypatch):
    monkeypatch.setattr("raiox.extract.http.time.sleep", lambda s: None)
    respostas = iter([httpx.Response(503), httpx.Response(200, json=[])])
    transport = httpx.MockTransport(lambda r: next(respostas))
    serie = SERIES_BCB[0]
    with novo_cliente(transport) as client:
        assert bcb.extrair_serie(client, serie, date(2024, 1, 1), date(2024, 2, 1)) == []
