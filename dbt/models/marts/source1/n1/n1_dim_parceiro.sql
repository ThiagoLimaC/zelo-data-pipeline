{# Visão da dimensão no esquema do N1, para quem lê por contrato. #}
{{ config(materialized='view') }}

select
    chave_parceiro,
    id_parceiro
from {{ ref('dim_parceiro') }}
