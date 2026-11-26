with fonte as (
    select * from {{ source('raw', 'ibge_ipca_grupos') }}
),

grupos as (
    select * from {{ ref('grupos_ipca') }}
)

select
    fonte.periodo                                                   as mes,
    fonte.grupo_codigo,
    -- nome limpo vindo do seed; se o IBGE criar um grupo novo, usa o nome da API sem o prefixo "1."
    coalesce(grupos.grupo, regexp_replace(fonte.grupo_nome, '^\d+\.', '')) as grupo,
    coalesce(grupos.ordem, 99)                                      as ordem,
    fonte.variavel,
    fonte.valor::numeric(18, 6)                                     as valor
from fonte
left join grupos using (grupo_codigo)
