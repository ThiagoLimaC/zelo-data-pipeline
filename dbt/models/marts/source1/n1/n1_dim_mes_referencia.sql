{# Visão da dimensão no esquema do N1, para quem lê por contrato. #}
{{ config(materialized='view') }}

select
    chave_mes,
    mes_referencia,
    ano,
    mes
from {{ ref('dim_mes_referencia') }}
