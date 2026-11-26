from datetime import date

from raiox.config import SERIES_BCB
from raiox.extract import bcb, ibge
from raiox.extract.http import novo_cliente
from raiox.pipeline import inicio_incremental
from raiox.sintetico import transporte_sintetico


def test_inicio_incremental_primeira_carga_usa_padrao():
    assert inicio_incremental(None, date(2015, 1, 1), 90) == date(2015, 1, 1)


def test_inicio_incremental_volta_janela_de_reprocessamento():
    assert inicio_incremental(date(2026, 10, 1), date(2015, 1, 1), 90) == date(2026, 7, 3)


def test_inicio_incremental_nunca_antes_do_padrao():
    assert inicio_incremental(date(2015, 2, 1), date(2015, 1, 1), 90) == date(2015, 1, 1)


def test_extratores_funcionam_contra_simulador():
    hoje = date(2026, 11, 26)
    with novo_cliente(transporte_sintetico(hoje)) as client:
        serie = next(s for s in SERIES_BCB if s.nome == "dolar_venda")
        dolar = bcb.extrair_serie(client, serie, date(2015, 1, 1), hoje)
        grupos = ibge.extrair_ipca_grupos(client, date(2020, 1, 1), hoje)

    assert dolar[0].data >= date(2015, 1, 1)
    assert dolar[-1].data <= hoje
    meses = {o.periodo for o in grupos}
    assert min(meses) == date(2020, 1, 1)
    assert max(meses) == date(2026, 10, 1)
    # 10 grupos x 2 variáveis por mês
    assert len(grupos) == len(meses) * 20
