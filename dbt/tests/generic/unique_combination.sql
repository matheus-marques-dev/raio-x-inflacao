{# Falha se a combinação de colunas não for única (chave composta). #}
{% test unique_combination(model, columns) %}
select {{ columns | join(', ') }}, count(*) as ocorrencias
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
