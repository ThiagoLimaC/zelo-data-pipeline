{# O histórico pela macro do pipeline, com a mesma materialização de `int_hist_contrato`. A fixture não tem
   quarentena. #}
{{ config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    tmp_relation_type='table',
    overwrite_columns=[
        'banco', 'id_contrato', 'data_origem', 'status', 'produto', 'id_parceiro', 'condicoes_renegociadas',
        'quantidade_parcelas', 'processamento_origem', 'valid_from', 'valid_to',
    ],
) }}

{% set anterior = this if is_incremental() else none %}
{% set data = data_processamento() %}

with observacoes as (
    select
        banco, id_contrato, data_origem, status, produto, id_parceiro, condicoes_renegociadas,
        quantidade_parcelas, data_particao
    from {{ ref('bruta_ti24') }}
    {%- if is_incremental() %}
    where data_particao >= '{{ data }}'::date
    {%- endif %}
),

quarentena as (
    select banco, id_contrato, data_particao from {{ ref('bruta_ti24') }} where false
),

dias as (
    select distinct data_particao as dia from {{ ref('bruta_ti24') }} where data_particao <= '{{ data }}'::date
),

{{ historico_scd2(
    'observacoes', 'quarentena', 'dias',
    chave=['banco', 'id_contrato'],
    fixas=['data_origem'],
    versionadas=['status', 'produto', 'id_parceiro', 'condicoes_renegociadas', 'quantidade_parcelas'],
    data=data,
    anterior=anterior,
) }}

select
    banco, id_contrato, data_origem, status, produto, id_parceiro, condicoes_renegociadas, quantidade_parcelas,
    processamento_origem, valid_from, valid_to
from hist_versoes
