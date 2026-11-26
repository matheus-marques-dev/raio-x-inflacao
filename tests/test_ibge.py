from datetime import date
from decimal import Decimal

from raiox.extract import ibge

# Formato real do SIDRA: o primeiro item descreve as colunas.
# Aqui as dimensões estão em ordem diferente da URL padrão de propósito,
# para garantir que o parser usa o cabeçalho e não posições fixas.
PAYLOAD = [
    {
        "NC": "Nível Territorial (Código)",
        "V": "Valor",
        "D1C": "Brasil (Código)",
        "D2C": "Mês (Código)",
        "D2N": "Mês",
        "D3C": "Variável (Código)",
        "D3N": "Variável",
        "D4C": "Geral, grupo, subgrupo, item e subitem (Código)",
        "D4N": "Geral, grupo, subgrupo, item e subitem",
    },
    {"NC": "1", "V": "0.56", "D1C": "1", "D2C": "202410", "D3C": "63", "D4C": "7169", "D4N": "Índice geral"},
    {"NC": "1", "V": "1.06", "D1C": "1", "D2C": "202410", "D3C": "63", "D4C": "7170", "D4N": "1.Alimentação"},
    {"NC": "1", "V": "21.74", "D1C": "1", "D2C": "202410", "D3C": "66", "D4C": "7170", "D4N": "1.Alimentação"},
    {"NC": "1", "V": "...", "D1C": "1", "D2C": "202410", "D3C": "63", "D4C": "7786", "D4N": "9.Comunicação"},
    {"NC": "1", "V": "1.0", "D1C": "1", "D2C": "202410", "D3C": "2265", "D4C": "7169", "D4N": "Índice geral"},
]


def test_parse_resposta_usa_cabecalho():
    obs = ibge.parse_resposta(PAYLOAD)
    assert len(obs) == 3  # "..." e variável fora do catálogo são descartados
    alimentacao = [o for o in obs if o.grupo_codigo == 7170]
    assert {o.variavel: o.valor for o in alimentacao} == {
        "variacao_mensal": Decimal("1.06"),
        "peso_mensal": Decimal("21.74"),
    }
    assert all(o.periodo == date(2024, 10, 1) for o in obs)


def test_parse_resposta_vazia():
    assert ibge.parse_resposta([]) == []


def test_montar_url():
    url = ibge.montar_url(date(2024, 1, 1), date(2024, 12, 31))
    assert "/t/7060/" in url
    assert "/v/63,66/" in url
    assert "/p/202401-202412/" in url
    assert url.endswith("/c315/7169,7170,7445,7486,7558,7625,7660,7712,7766,7786")
