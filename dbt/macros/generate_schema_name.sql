{#
  Usa o nome do schema configurado (staging, marts) diretamente,
  em vez do padrão do dbt de prefixar com o schema do target (ex.: public_marts).
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
