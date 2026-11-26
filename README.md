# 📊 Raio-X da Inflação

[![CI](https://github.com/matheus-marques-dev/raio-x-inflacao/actions/workflows/ci.yml/badge.svg)](https://github.com/matheus-marques-dev/raio-x-inflacao/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![dbt](https://img.shields.io/badge/dbt-1.10-orange)
![Prefect](https://img.shields.io/badge/prefect-3-1F2937)
![PostgreSQL](https://img.shields.io/badge/postgres-16-336791)

Pipeline de dados **automatizado** que coleta todo dia indicadores oficiais de custo de vida no Brasil
(inflação, juros, câmbio e salário mínimo), trata os dados em um data warehouse e responde a perguntas reais
num dashboard:

- 💸 **Quanto o meu salário perdeu de poder de compra desde uma data?**
- 🛒 **Quais grupos de despesa mais subiram este ano?** (alimentação, transportes, saúde, ...)
- 📈 **A Selic está ganhando da inflação?** (juro real em 12 meses)
- 💼 **O salário mínimo teve ganho real?**

![Dashboard](docs/img/dashboard-visao-geral.png)

> As capturas de tela foram feitas com a carga de demonstração (dados sintéticos). Rodando o pipeline normal, o
> dashboard mostra os dados oficiais.

---

## 🏗️ Arquitetura

```mermaid
flowchart LR
    subgraph Fontes públicas
        BCB[Banco Central<br/>API SGS]
        IBGE[IBGE<br/>API SIDRA]
    end
    subgraph Extract & Load - Python
        EXT[Extratores<br/>httpx + retry]
        RAW[(PostgreSQL<br/>schema raw)]
    end
    subgraph Transform - dbt
        STG[(staging<br/>views)]
        MART[(marts<br/>tabelas)]
        T{{28 testes de<br/>qualidade}}
    end
    DASH[Dashboard<br/>Streamlit]
    TG[Alerta<br/>Telegram]

    BCB --> EXT
    IBGE --> EXT
    EXT -->|upsert incremental| RAW --> STG --> MART
    MART --- T
    MART --> DASH
    MART --> TG

    PREFECT[[Prefect / GitHub Actions<br/>todo dia às 10h]] -.orquestra.-> EXT
```

| Etapa | O que acontece | Tecnologia |
|---|---|---|
| **Extract** | Baixa 8 séries do Banco Central e o IPCA por grupo do IBGE, com retry e backoff exponencial | Python, httpx |
| **Load** | Grava no schema `raw` com *upsert*; a carga é **incremental** e **idempotente** | PostgreSQL, psycopg |
| **Transform** | Limpa, padroniza, junta as fontes e calcula acumulados, número-índice e juro real | dbt |
| **Test** | Unicidade, nulos, faixas de valor, meses faltando, pesos somando 100% e reconciliação entre IBGE e BCB | dbt tests |
| **Orchestrate** | Execução diária com retries por tarefa e log de auditoria em `raw.execucoes` | Prefect, GitHub Actions |
| **Serve** | Dashboard interativo e alerta automático quando sai um IPCA novo | Streamlit, Plotly, Telegram |

## 📚 Fontes de dados

| Indicador | Fonte | Código |
|---|---|---|
| IPCA (mensal e 12 meses) | BCB/SGS | 433, 13522 |
| INPC, IGP-M | BCB/SGS | 188, 189 |
| Selic (meta e acumulada no mês) | BCB/SGS | 432, 4390 |
| Dólar comercial (venda) | BCB/SGS | 1 |
| Salário mínimo | BCB/SGS | 1619 |
| IPCA por grupo (variação e peso) | IBGE/SIDRA | tabela 7060 |

## 🧠 Decisões técnicas

- **Carga incremental com janela de reprocessamento.** Cada execução busca só a partir de *última data carregada
  − 90 dias*. Isso evita baixar 10 anos de dados todo dia e ainda captura revisões que os órgãos fazem em dados
  recentes. O *upsert* (`on conflict do update`) torna a carga idempotente: rodar duas vezes não duplica nada,
  e o CI verifica isso.
- **Fatiamento de consultas.** A API do Banco Central limita séries diárias a janelas de 10 anos, por isso o
  extrator divide o período em janelas de 5 anos (`extract/bcb.py`).
- **Parser do SIDRA guiado pelo cabeçalho.** A ordem das colunas da API do IBGE muda conforme a URL, então o
  parser localiza as colunas pelo cabeçalho em vez de usar posições fixas.
- **Acumulados em SQL puro.** `exp(sum(ln(1 + x)))` sobre uma *window function* calcula o produto
  `(1 + x₁)(1 + x₂)…`, o que dá IPCA em 12 meses, acumulado no ano e número-índice sem sair do banco.
- **Testes de dados, não só de código.** Além dos testes unitários, o dbt valida faixas plausíveis (pega erro de
  escala como 0,45 → 45), verifica se há meses faltando e **reconcilia duas fontes diferentes** (o IPCA geral do
  IBGE precisa bater com o do Banco Central).
- **CI sem depender de rede.** Um simulador (`raiox/sintetico.py`) responde no formato exato das APIs reais,
  então o CI roda o pipeline inteiro (HTTP → parser → Postgres → dbt) de forma determinística.

## 🚀 Como rodar

### Com Docker (mais simples)

```bash
cp .env.example .env
make up        # sobe o Postgres, roda o pipeline e abre o dashboard em http://localhost:8501
```

Para deixar rodando todo dia às 10h: `docker compose --profile agendado up -d scheduler`

### Local

```bash
make setup                 # cria .venv e instala dependências
source .venv/bin/activate
docker compose up -d db    # ou aponte o .env para outro Postgres
make pipeline              # dados reais do BCB e IBGE
make dashboard
```

Sem internet? `make demo` carrega dados sintéticos pelo mesmo pipeline.

### Outros comandos

```bash
make test     # testes unitários (pytest)
make lint     # ruff
make dbt      # só transformações + testes de qualidade
make docs     # documentação do dbt com a linhagem dos dados
```

## ☁️ Rodando 100% na nuvem (grátis)

1. Crie um Postgres gratuito no [Neon](https://neon.tech) ou no [Supabase](https://supabase.com).
2. No GitHub, em **Settings → Secrets and variables → Actions**, cadastre `POSTGRES_HOST`, `POSTGRES_USER`,
   `POSTGRES_PASSWORD` e `POSTGRES_DB` (e, se quiser, `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`).
3. O workflow [`pipeline.yml`](.github/workflows/pipeline.yml) passa a rodar o ETL todo dia às 10h. Também dá
   para disparar manualmente em **Actions → Pipeline diário → Run workflow**.
4. Publique o dashboard no [Streamlit Community Cloud](https://streamlit.io/cloud) apontando para
   `dashboard/app.py` e cole as mesmas variáveis em **Secrets**.

## 📁 Estrutura

```
├── src/raiox/
│   ├── extract/          # clientes das APIs (BCB, IBGE) + HTTP com retry
│   ├── db.py             # DDL do schema raw e cargas com upsert
│   ├── pipeline.py       # fluxo Prefect: extract → load → dbt → alerta
│   ├── serve.py          # agendamento diário
│   ├── notify.py         # mensagem do Telegram
│   └── sintetico.py      # simulador das APIs para CI/demo
├── dbt/
│   ├── models/staging/   # tipagem e padronização
│   ├── models/marts/     # fct_indicadores_mensais, fct_ipca_grupos
│   ├── seeds/            # de-para dos grupos do IPCA
│   └── tests/            # testes de qualidade genéricos e específicos
├── dashboard/app.py      # Streamlit
├── tests/                # pytest
└── .github/workflows/    # CI + pipeline agendado
```

## 📸 Mais telas

| O que mais subiu | Calculadora de poder de compra |
|---|---|
| ![Grupos](docs/img/dashboard-grupos.png) | ![Calculadora](docs/img/dashboard-calculadora.png) |

## 🗺️ Próximos passos

- [ ] Cesta básica por capital (DIEESE)
- [ ] IPCA por região metropolitana
- [ ] Previsão do IPCA com base no Boletim Focus
- [ ] Migrar a orquestração para Airflow como comparação

---

Dados públicos do Banco Central do Brasil e do IBGE. Projeto sob licença MIT.
