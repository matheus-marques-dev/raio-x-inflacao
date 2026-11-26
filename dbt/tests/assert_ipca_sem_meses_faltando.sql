-- Toda a série do IPCA, do primeiro ao último mês carregado, deve estar completa.
-- Um buraco indicaria falha de extração e distorceria todos os acumulados.
select mes
from {{ ref('fct_indicadores_mensais') }}
where ipca_mensal is null
  and mes < (select max(mes) from {{ ref('fct_indicadores_mensais') }} where ipca_mensal is not null)
