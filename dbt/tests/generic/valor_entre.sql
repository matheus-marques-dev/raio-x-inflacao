{#
  Falha se algum valor não nulo da coluna estiver fora de [minimo, maximo].
  Serve para pegar erros de escala vindos da fonte (ex.: 0,45 virando 45).
#}
{% test valor_entre(model, column_name, minimo, maximo) %}
select {{ column_name }}
from {{ model }}
where {{ column_name }} is not null
  and ({{ column_name }} < {{ minimo }} or {{ column_name }} > {{ maximo }})
{% endtest %}
