{# Nome do esquema = o da camada, sem prefixo do alvo (o Terraform criou STAGING, INT e MART_N0). #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema | trim }}
    {%- else -%}
        {{ custom_schema_name | trim | upper }}
    {%- endif -%}
{%- endmacro %}

{# Nome da tabela = o do modelo sem o prefixo da camada, que o esquema já diz; o `ref` segue pelo nome
   do modelo. Prefixo que não casa com o esquema aborta. `dim_*` não é prefixo de camada e fica. #}
{% macro generate_alias_name(custom_alias_name=none, node=none) -%}
    {%- set camadas = {'stg_': 'STAGING', 'int_': 'INT', 'n1_': 'MART_N1', 'n0_': 'MART_N0', 'mart_n0_': 'MART_N0'} -%}
    {%- set achado = modules.re.match('^(stg_|int_|n1_|n0_|mart_n0_)', node.name) -%}
    {%- if not custom_alias_name and node.resource_type == 'model' and achado -%}
        {%- set prefixo = achado.group(1) -%}
        {%- if node.schema | upper != camadas[prefixo] -%}
            {{ exceptions.raise_compiler_error(
                "o modelo " ~ node.name ~ " tem prefixo de " ~ camadas[prefixo] ~ " e está em " ~ node.schema) }}
        {%- endif -%}
        {{ node.name[prefixo | length:] }}
    {%- else -%}
        {{ default__generate_alias_name(custom_alias_name, node) }}
    {%- endif -%}
{%- endmacro %}

{# Data de processamento, validada no formato ISO antes de entrar no SQL. Sem a variável, aborta. #}
{% macro data_processamento() -%}
    {%- set data = var('data_processamento') | string -%}
    {%- if not modules.re.match('^[0-9]{4}-[0-9]{2}-[0-9]{2}$', data) -%}
        {{ exceptions.raise_compiler_error("data_processamento deve ser AAAA-MM-DD") }}
    {%- endif -%}
    {{ data }}
{%- endmacro %}

{# Teste de chave única sobre várias colunas: falha se alguma combinação aparece mais de uma vez. #}
{% test chave_unica(model, colunas) %}
select {{ colunas | join(', ') }}, count(*) as linhas
from {{ model }}
group by {{ colunas | join(', ') }}
having count(*) > 1
{% endtest %}
