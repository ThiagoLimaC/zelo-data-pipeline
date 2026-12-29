{# Visão da dimensão no esquema do N1, para quem lê por contrato. #}
{{ config(materialized='view') }}

select
    chave_produto,
    codigo_produto
from {{ ref('dim_produto') }}
