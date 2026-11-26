{#
  IPCA por grupo de despesa, com contribuição de cada grupo para o índice geral
  e acumulados no ano e em 12 meses.
#}

with base as (
    select * from {{ ref('stg_ibge__ipca_grupos') }}
),

pivotado as (
    select
        mes,
        grupo_codigo,
        grupo,
        ordem,
        max(valor) filter (where variavel = 'variacao_mensal') as variacao_mensal,
        max(valor) filter (where variavel = 'peso_mensal')     as peso_mensal
    from base
    group by mes, grupo_codigo, grupo, ordem
),

acumulados as (
    select
        *,
        (exp(sum(ln(1 + variacao_mensal / 100)) over w_ano) - 1) * 100 as acumulado_ano,
        (exp(sum(ln(1 + variacao_mensal / 100)) over w_12m) - 1) * 100 as acumulado_12m,
        count(variacao_mensal) over w_12m                              as n_meses_12m
    from pivotado
    window
        w_ano as (
            partition by grupo_codigo, date_trunc('year', mes)
            order by mes rows between unbounded preceding and current row
        ),
        w_12m as (
            partition by grupo_codigo
            order by mes rows between 11 preceding and current row
        )
)

select
    mes,
    grupo_codigo,
    grupo,
    ordem,
    round(variacao_mensal, 2)                                  as variacao_mensal,
    round(peso_mensal, 4)                                      as peso_mensal,
    -- pontos percentuais que o grupo adicionou ao IPCA do mês
    round(variacao_mensal * peso_mensal / 100, 4)              as contribuicao_pp,
    round(acumulado_ano, 2)                                    as acumulado_ano,
    round(case when n_meses_12m = 12 then acumulado_12m end, 2) as acumulado_12m
from acumulados
order by mes, ordem
