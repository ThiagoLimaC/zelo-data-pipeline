{# O instante do snapshot é a data de processamento, e não o relógio: sem isso o `dbt_valid_from` não se compara com
   o `valid_from` do histórico derivado. O dbt procura a macro no projeto antes da do adaptador. #}
{% macro snowflake__snapshot_get_time() -%}
    to_timestamp_ntz('{{ data_processamento() }}')
{%- endmacro %}
