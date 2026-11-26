{#
  Uma linha por mês com todos os indicadores lado a lado.

  - Séries diárias (dólar, meta Selic) são resumidas por mês (média e último valor).
  - Os acumulados usam produto de fatores: exp(sum(ln(1 + x))) é o jeito SQL de fazer
    (1 + x1) * (1 + x2) * ... dentro de uma window function.
#}

with series as (
    select * from {{ ref('stg_bcb__series') }}
),

calendario as (
    select generate_series(min(mes), max(mes), interval '1 month')::date as mes
    from series
    where serie = 'ipca_mensal'
),

mensais as (
    select
        mes,
        max(valor) filter (where serie = 'ipca_mensal')    as ipca_mensal,
        max(valor) filter (where serie = 'ipca_12m')       as ipca_12m,
        max(valor) filter (where serie = 'inpc_mensal')    as inpc_mensal,
        max(valor) filter (where serie = 'igpm_mensal')    as igpm_mensal,
        max(valor) filter (where serie = 'selic_mensal')   as selic_mensal,
        max(valor) filter (where serie = 'salario_minimo') as salario_minimo
    from series
    where serie in ('ipca_mensal', 'ipca_12m', 'inpc_mensal', 'igpm_mensal', 'selic_mensal', 'salario_minimo')
    group by mes
),

diarias as (
    select
        mes,
        avg(valor) filter (where serie = 'dolar_venda')                               as dolar_medio,
        (array_agg(valor order by data desc) filter (where serie = 'dolar_venda'))[1] as dolar_fim_mes,
        (array_agg(valor order by data desc) filter (where serie = 'selic_meta'))[1]  as selic_meta
    from series
    where serie in ('dolar_venda', 'selic_meta')
    group by mes
),

unido as (
    select
        calendario.mes,
        mensais.ipca_mensal,
        mensais.ipca_12m,
        mensais.inpc_mensal,
        mensais.igpm_mensal,
        mensais.selic_mensal,
        diarias.selic_meta,
        diarias.dolar_medio,
        diarias.dolar_fim_mes,
        mensais.salario_minimo
    from calendario
    left join mensais using (mes)
    left join diarias using (mes)
),

acumulados as (
    select
        *,
        -- Número-índice do IPCA (base 100 = mês anterior ao início da série)
        100 * exp(sum(ln(1 + ipca_mensal / 100)) over w_historico) as ipca_indice,
        (exp(sum(ln(1 + selic_mensal / 100)) over w_12m) - 1) * 100 as selic_12m,
        (exp(sum(ln(1 + igpm_mensal / 100)) over w_12m) - 1) * 100  as igpm_12m,
        count(selic_mensal) over w_12m                              as n_meses_selic,
        count(igpm_mensal) over w_12m                               as n_meses_igpm
    from unido
    window
        w_historico as (order by mes rows between unbounded preceding and current row),
        w_12m       as (order by mes rows between 11 preceding and current row)
),

final as (
    select
        mes,
        round(ipca_mensal, 2)                                         as ipca_mensal,
        round(ipca_12m, 2)                                            as ipca_12m,
        round(inpc_mensal, 2)                                         as inpc_mensal,
        round(igpm_mensal, 2)                                         as igpm_mensal,
        round(case when n_meses_igpm = 12 then igpm_12m end, 2)       as igpm_12m,
        round(selic_mensal, 4)                                        as selic_mensal,
        round(case when n_meses_selic = 12 then selic_12m end, 2)     as selic_12m,
        round(selic_meta, 2)                                          as selic_meta,
        round(dolar_medio, 4)                                         as dolar_medio,
        round(dolar_fim_mes, 4)                                       as dolar_fim_mes,
        salario_minimo,
        case when ipca_mensal is not null then round(ipca_indice, 4) end as ipca_indice,
        -- Juro real: quanto a Selic rendeu acima da inflação nos últimos 12 meses
        round(
            case when n_meses_selic = 12 and ipca_12m is not null
                then ((1 + selic_12m / 100) / (1 + ipca_12m / 100) - 1) * 100
            end, 2
        )                                                             as juro_real_12m
    from acumulados
)

select
    final.*,
    -- Salário mínimo de cada mês trazido a valores do último IPCA disponível
    round(
        salario_minimo
        * (select ipca_indice from final where ipca_indice is not null order by mes desc limit 1)
        / nullif(ipca_indice, 0),
        2
    ) as salario_minimo_real
from final
order by mes
