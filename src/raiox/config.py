"""Configuração central, lida de variáveis de ambiente."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Serie:
    """Uma série temporal do SGS (Sistema Gerenciador de Séries) do Banco Central."""

    nome: str
    codigo_sgs: int
    descricao: str
    unidade: str
    periodicidade: str  # "mensal" ou "diaria"


# Catálogo de séries extraídas do Banco Central.
# Códigos consultáveis em https://www3.bcb.gov.br/sgspub
SERIES_BCB: tuple[Serie, ...] = (
    Serie("ipca_mensal", 433, "IPCA - variação mensal", "% a.m.", "mensal"),
    Serie("ipca_12m", 13522, "IPCA - acumulado em 12 meses", "%", "mensal"),
    Serie("inpc_mensal", 188, "INPC - variação mensal", "% a.m.", "mensal"),
    Serie("igpm_mensal", 189, "IGP-M - variação mensal", "% a.m.", "mensal"),
    Serie("selic_mensal", 4390, "Selic acumulada no mês", "% a.m.", "mensal"),
    Serie("selic_meta", 432, "Meta da taxa Selic (Copom)", "% a.a.", "diaria"),
    Serie("dolar_venda", 1, "Dólar comercial (venda)", "R$/US$", "diaria"),
    Serie("salario_minimo", 1619, "Salário mínimo", "R$", "mensal"),
)

# IBGE/SIDRA - tabela 7060: IPCA por grupos (jan/2020 em diante)
SIDRA_TABELA_IPCA = 7060
SIDRA_VARIAVEIS = {63: "variacao_mensal", 66: "peso_mensal"}
SIDRA_GRUPOS = {
    7169: "Índice geral",
    7170: "Alimentação e bebidas",
    7445: "Habitação",
    7486: "Artigos de residência",
    7558: "Vestuário",
    7625: "Transportes",
    7660: "Saúde e cuidados pessoais",
    7712: "Despesas pessoais",
    7766: "Educação",
    7786: "Comunicação",
}
SIDRA_INICIO = date(2020, 1, 1)


def _env(nome: str, padrao: str | None = None) -> str | None:
    valor = os.getenv(nome)
    return valor if valor not in (None, "") else padrao


@dataclass(frozen=True)
class Settings:
    database_url: str
    data_inicial: date
    janela_reprocessamento_dias: int
    telegram_token: str | None
    telegram_chat_id: str | None

    @classmethod
    def from_env(cls) -> Settings:
        url = _env("DATABASE_URL")
        if url is None:
            url = (
                f"postgresql://{_env('POSTGRES_USER', 'raiox')}:{_env('POSTGRES_PASSWORD', 'raiox')}"
                f"@{_env('POSTGRES_HOST', 'localhost')}:{_env('POSTGRES_PORT', '5432')}"
                f"/{_env('POSTGRES_DB', 'raiox')}?sslmode={_env('POSTGRES_SSLMODE', 'prefer')}"
            )
        return cls(
            database_url=url,
            data_inicial=date.fromisoformat(_env("DATA_INICIAL", "2015-01-01")),
            # Reprocessa os últimos N dias a cada execução para capturar revisões dos órgãos.
            janela_reprocessamento_dias=int(_env("JANELA_REPROCESSAMENTO_DIAS", "90")),
            telegram_token=_env("TELEGRAM_BOT_TOKEN"),
            telegram_chat_id=_env("TELEGRAM_CHAT_ID"),
        )
