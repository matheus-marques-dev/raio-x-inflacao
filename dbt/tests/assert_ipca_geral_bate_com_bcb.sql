{{ config(severity='warn') }}

-- Reconciliação entre fontes: o IPCA geral do IBGE deve bater com a série do Banco Central.
select g.mes, g.variacao_mensal as ibge, i.ipca_mensal as bcb
from {{ ref('fct_ipca_grupos') }} g
join {{ ref('fct_indicadores_mensais') }} i using (mes)
where g.grupo_codigo = 7169
  and abs(g.variacao_mensal - i.ipca_mensal) > 0.01
