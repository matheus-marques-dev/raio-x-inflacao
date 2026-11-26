{{ config(severity='warn') }}

-- Os pesos dos 9 grupos do IPCA devem somar ~100% em cada mês.
-- Se não somarem, faltou algum grupo na extração.
select mes, sum(peso_mensal) as soma_pesos
from {{ ref('fct_ipca_grupos') }}
where grupo_codigo <> 7169  -- índice geral
group by mes
having abs(sum(peso_mensal) - 100) > 0.5
