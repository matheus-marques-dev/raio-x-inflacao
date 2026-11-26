"""Dashboard do Raio-X da Inflação (Streamlit).

Uso local: streamlit run dashboard/app.py
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import create_engine, text

# Permite importar o pacote `raiox` (em src/) também no Streamlit Cloud
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

st.set_page_config(page_title="Raio-X da Inflação", page_icon="📊", layout="wide")

# No Streamlit Cloud as credenciais vêm de st.secrets; localmente, de variáveis de ambiente.
try:
    for chave, valor in st.secrets.items():
        os.environ.setdefault(chave, str(valor))
except Exception:  # sem secrets.toml: segue com as variáveis de ambiente
    pass

from raiox.config import Settings  # noqa: E402

AZUL, LARANJA, CINZA = "#2563eb", "#ea580c", "#64748b"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def br(valor: float | None, casas: int = 2, prefixo: str = "", sufixo: str = "") -> str:
    if valor is None or pd.isna(valor):
        return "–"
    texto = f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{prefixo}{texto}{sufixo}"


def nome_mes(d: date) -> str:
    return f"{MESES[d.month - 1]}/{d.year}"


@st.cache_resource
def engine():
    url = Settings.from_env().database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


@st.cache_data(ttl=3600)
def carregar(sql: str) -> pd.DataFrame:
    with engine().connect() as conn:
        df = pd.read_sql(text(sql), conn)
    # Colunas numeric do Postgres chegam como Decimal; converte para float
    for col in df.columns:
        if col not in ("mes", "grupo") and df[col].dtype == object:
            df[col] = pd.to_numeric(df[col])
    if "mes" in df:
        df["mes"] = pd.to_datetime(df["mes"])
    return df


try:
    ind = carregar("select * from marts.fct_indicadores_mensais order by mes")
    grp = carregar("select * from marts.fct_ipca_grupos order by mes, ordem")
    atualizacao = carregar("select max(fim) as fim from raw.execucoes where status = 'sucesso'")["fim"].iloc[0]
except Exception as exc:  # banco vazio ou indisponível
    st.error("Não consegui ler os dados. Rode o pipeline primeiro: `python -m raiox.pipeline`.")
    st.exception(exc)
    st.stop()

ind_ipca = ind.dropna(subset=["ipca_mensal"])
ultimo = ind_ipca.iloc[-1]
anterior = ind_ipca.iloc[-2]

# --------------------------------------------------------------------------- cabeçalho
st.title("📊 Raio-X da Inflação")
st.caption(
    f"Custo de vida no Brasil com dados oficiais do Banco Central e do IBGE · "
    f"último IPCA: **{nome_mes(ultimo.mes.date())}** · "
    f"atualizado em {pd.to_datetime(atualizacao):%d/%m/%Y %H:%M} (UTC)"
)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric(
    "IPCA no mês",
    br(ultimo.ipca_mensal, sufixo="%"),
    br(ultimo.ipca_mensal - anterior.ipca_mensal, sufixo=" p.p."),
    delta_color="inverse",
)
c2.metric(
    "IPCA em 12 meses",
    br(ultimo.ipca_12m, sufixo="%"),
    br(ultimo.ipca_12m - anterior.ipca_12m, sufixo=" p.p."),
    delta_color="inverse",
)
c3.metric("Selic (meta)", br(ultimo.selic_meta, sufixo="% a.a."))
c4.metric("Juro real 12m", br(ultimo.juro_real_12m, sufixo="%"))
c5.metric("Dólar (média do mês)", br(ultimo.dolar_medio, prefixo="R$ "))

aba_visao, aba_grupos, aba_calc, aba_salario = st.tabs(
    ["📈 Inflação x Juros", "🛒 O que mais subiu", "🧮 Calculadora", "💼 Salário mínimo"]
)

# --------------------------------------------------------------------------- inflação x juros
with aba_visao:
    st.subheader("A Selic está ganhando da inflação?")
    df = ind.dropna(subset=["ipca_12m"])
    fig = go.Figure()
    fig.add_scatter(x=df.mes, y=df.ipca_12m, name="IPCA 12 meses", line=dict(color=LARANJA, width=3))
    fig.add_scatter(x=df.mes, y=df.selic_12m, name="Selic 12 meses", line=dict(color=AZUL, width=3))
    fig.add_bar(x=df.mes, y=df.juro_real_12m, name="Juro real", marker_color=CINZA, opacity=0.35)
    fig.update_layout(
        hovermode="x unified",
        yaxis_ticksuffix="%",
        legend=dict(orientation="h", y=1.1),
        margin=dict(t=30, l=0, r=0, b=0),
        height=420,
    )
    st.plotly_chart(fig, width="stretch")
    st.caption("Juro real = quanto a Selic acumulada em 12 meses rendeu acima do IPCA no mesmo período.")

    st.subheader("Inflação mês a mês: IPCA x INPC x IGP-M")
    janela = ind.dropna(subset=["ipca_mensal"]).tail(36)
    longo = janela.melt(
        id_vars="mes",
        value_vars=["ipca_mensal", "inpc_mensal", "igpm_mensal"],
        var_name="indice",
        value_name="variacao",
    )
    longo["indice"] = longo["indice"].map({"ipca_mensal": "IPCA", "inpc_mensal": "INPC", "igpm_mensal": "IGP-M"})
    fig = px.bar(longo, x="mes", y="variacao", color="indice", barmode="group", height=360)
    fig.update_layout(yaxis_ticksuffix="%", xaxis_title=None, yaxis_title=None, legend_title=None)
    st.plotly_chart(fig, width="stretch")

# --------------------------------------------------------------------------- grupos
with aba_grupos:
    if grp.empty:
        st.info("Sem dados de grupos ainda.")
    else:
        anos = sorted(grp.mes.dt.year.unique(), reverse=True)
        ano = st.selectbox("Ano", anos, index=0)
        do_ano = grp[(grp.mes.dt.year == ano) & (grp.grupo_codigo != 7169)]
        ultimo_mes = do_ano.mes.max()
        ranking = do_ano[do_ano.mes == ultimo_mes].sort_values("acumulado_ano")

        st.subheader(f"Inflação acumulada por grupo em {ano} (até {nome_mes(ultimo_mes.date())})")
        fig = px.bar(
            ranking,
            x="acumulado_ano",
            y="grupo",
            orientation="h",
            text=ranking.acumulado_ano.map(lambda v: br(v, sufixo="%")),
            color="acumulado_ano",
            color_continuous_scale=["#93c5fd", "#fdba74", "#dc2626"],
            height=420,
        )
        fig.update_layout(coloraxis_showscale=False, xaxis_ticksuffix="%", xaxis_title=None, yaxis_title=None)
        st.plotly_chart(fig, width="stretch")

        st.subheader("Quem puxou o IPCA de cada mês")
        st.caption("Contribuição em pontos percentuais = variação do grupo x peso dele na cesta.")
        fig = px.bar(do_ano, x="mes", y="contribuicao_pp", color="grupo", height=420)
        fig.update_layout(xaxis_title=None, yaxis_title="p.p.", legend_title=None)
        st.plotly_chart(fig, width="stretch")

# --------------------------------------------------------------------------- calculadora
with aba_calc:
    st.subheader("Quanto o seu dinheiro perdeu de poder de compra?")
    base = ind.dropna(subset=["ipca_indice"])
    col_a, col_b = st.columns(2)
    valor = col_a.number_input("Valor (R$)", min_value=0.0, value=3000.0, step=100.0, format="%.2f")
    opcoes = list(base.mes.dt.date)
    data_ini = col_b.selectbox(
        "A partir de",
        opcoes,
        index=max(0, len(opcoes) - 61),
        format_func=nome_mes,
    )
    linha_ini = base[base.mes.dt.date == data_ini].iloc[0]
    # O índice de um mês já inclui a inflação daquele mês; corrigimos a partir do mês anterior.
    pos = base.index.get_loc(linha_ini.name)
    indice_ini = base.iloc[pos - 1].ipca_indice if pos > 0 else 100.0
    fator = ultimo.ipca_indice / indice_ini
    corrigido = valor * fator
    perda = 1 - 1 / fator

    m1, m2, m3 = st.columns(3)
    m1.metric("Valor corrigido hoje", br(corrigido, prefixo="R$ "))
    m2.metric("Inflação acumulada", br((fator - 1) * 100, sufixo="%"))
    m3.metric("Poder de compra perdido", br(perda * 100, sufixo="%"))
    st.info(
        f"O que custava **{br(valor, prefixo='R$ ')}** em {nome_mes(data_ini)} custa hoje "
        f"**{br(corrigido, prefixo='R$ ')}**. Se o valor não foi reajustado, ele compra "
        f"{br(perda * 100, 1, sufixo='%')} menos."
    )

    serie = base[base.mes.dt.date >= data_ini].copy()
    serie["poder_de_compra"] = valor * indice_ini / serie.ipca_indice
    fig = px.area(serie, x="mes", y="poder_de_compra", height=320)
    fig.update_traces(line_color=AZUL)
    fig.update_layout(xaxis_title=None, yaxis_title="R$ de poder de compra", yaxis_tickprefix="R$ ")
    st.plotly_chart(fig, width="stretch")

# --------------------------------------------------------------------------- salário mínimo
with aba_salario:
    st.subheader("Salário mínimo: valor nominal x valor real (corrigido pelo IPCA)")
    sm = ind.dropna(subset=["salario_minimo", "salario_minimo_real"])
    fig = go.Figure()
    fig.add_scatter(x=sm.mes, y=sm.salario_minimo, name="Nominal", line=dict(color=CINZA, dash="dot"))
    fig.add_scatter(x=sm.mes, y=sm.salario_minimo_real, name="Em reais de hoje", line=dict(color=AZUL, width=3))
    fig.update_layout(hovermode="x unified", yaxis_tickprefix="R$ ", legend=dict(orientation="h", y=1.1), height=400)
    st.plotly_chart(fig, width="stretch")
    st.caption(
        "A linha azul mostra quanto cada salário mínimo do passado valeria hoje. Se ela sobe, o mínimo teve ganho real."
    )

st.divider()
st.caption(
    "Fontes: Banco Central do Brasil (SGS) e IBGE (SIDRA, tabela 7060). "
    "Pipeline: Python → PostgreSQL → dbt → Streamlit, orquestrado com Prefect."
)
