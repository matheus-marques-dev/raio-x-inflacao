select
    serie,
    data,
    date_trunc('month', data)::date as mes,
    valor::numeric(18, 6)            as valor
from {{ source('raw', 'bcb_series') }}
