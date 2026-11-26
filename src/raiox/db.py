"""Camada de persistência: schema `raw` no PostgreSQL com cargas idempotentes (upsert)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date, datetime

import psycopg

from raiox.extract.bcb import Observacao
from raiox.extract.ibge import ObservacaoGrupo

DDL = """
create schema if not exists raw;

create table if not exists raw.bcb_series (
    serie        text        not null,
    data         date        not null,
    valor        numeric     not null,
    carregado_em timestamptz not null default now(),
    primary key (serie, data)
);

create table if not exists raw.ibge_ipca_grupos (
    periodo      date        not null,
    grupo_codigo integer     not null,
    grupo_nome   text        not null,
    variavel     text        not null,
    valor        numeric     not null,
    carregado_em timestamptz not null default now(),
    primary key (periodo, grupo_codigo, variavel)
);

create table if not exists raw.execucoes (
    id           bigserial   primary key,
    fonte        text        not null,
    inicio       timestamptz not null,
    fim          timestamptz,
    linhas       integer,
    status       text        not null,
    erro         text
);
"""


@contextmanager
def conectar(database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url) as conn:
        yield conn


def garantir_schema(conn: psycopg.Connection) -> None:
    conn.execute(DDL)
    conn.commit()


def ultima_data_bcb(conn: psycopg.Connection, serie: str) -> date | None:
    row = conn.execute("select max(data) from raw.bcb_series where serie = %s", (serie,)).fetchone()
    return row[0] if row else None


def ultimo_periodo_ibge(conn: psycopg.Connection) -> date | None:
    row = conn.execute("select max(periodo) from raw.ibge_ipca_grupos").fetchone()
    return row[0] if row else None


def carregar_bcb(conn: psycopg.Connection, obs: Iterable[Observacao]) -> int:
    linhas = [(o.serie, o.data, o.valor) for o in obs]
    if not linhas:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into raw.bcb_series (serie, data, valor) values (%s, %s, %s)
            on conflict (serie, data) do update
               set valor = excluded.valor, carregado_em = now()
             where raw.bcb_series.valor is distinct from excluded.valor
            """,
            linhas,
        )
    conn.commit()
    return len(linhas)


def carregar_ibge(conn: psycopg.Connection, obs: Iterable[ObservacaoGrupo]) -> int:
    linhas = [(o.periodo, o.grupo_codigo, o.grupo_nome, o.variavel, o.valor) for o in obs]
    if not linhas:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into raw.ibge_ipca_grupos (periodo, grupo_codigo, grupo_nome, variavel, valor)
            values (%s, %s, %s, %s, %s)
            on conflict (periodo, grupo_codigo, variavel) do update
               set valor = excluded.valor, grupo_nome = excluded.grupo_nome, carregado_em = now()
             where raw.ibge_ipca_grupos.valor is distinct from excluded.valor
            """,
            linhas,
        )
    conn.commit()
    return len(linhas)


def registrar_execucao(
    conn: psycopg.Connection,
    fonte: str,
    inicio: datetime,
    linhas: int | None,
    status: str,
    erro: str | None = None,
) -> None:
    conn.execute(
        """
        insert into raw.execucoes (fonte, inicio, fim, linhas, status, erro)
        values (%s, %s, now(), %s, %s, %s)
        """,
        (fonte, inicio, linhas, status, erro),
    )
    conn.commit()
