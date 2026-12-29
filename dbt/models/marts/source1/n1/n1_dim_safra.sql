{# Visão da dimensão no esquema do N1, para quem lê por contrato. #}
{{ config(materialized='view') }}

select
    chave_safra,
    mes_origem,
    ano,
    mes
from {{ ref('dim_safra') }}
