{# Uma versão de parcela por linha, pela mesma regra de `int_hist_contrato`. A source só entrega a parcela em
   aberto: a que some do snapshot fecha a versão. #}
{{ config(
    incremental_strategy='insert_overwrite',
    tmp_relation_type='table',
    overwrite_columns=[
        'chave_de_versao', 'banco', 'id_parcela', 'id_contrato', 'situacao', 'data_vencimento', 'valor_devido',
        'processamento_origem', 'valid_from', 'valid_to',
    ],
) }}

{% set anterior = this if is_incremental() else none %}
{% set data = data_processamento() %}

with observacoes as (
    select banco, id_parcela, id_contrato, situacao, data_vencimento, valor_devido, data_particao
    from {{ ref('stg_source1_parcelas') }}
    {%- if is_incremental() %}
    where data_particao >= '{{ data }}'::date
    {%- endif %}
),

quarentena as (
    select banco, id_parcela, data_particao from {{ source('quarentena_source1', 'parcelas') }}
),

{# Os dias são os do saldo diário: a parcela se processa junto com o contrato. #}
dias as (
    select distinct data_referencia as dia from {{ ref('int_fato_saldo_diario') }}
),

{{ historico_scd2(
    'observacoes', 'quarentena', 'dias',
    chave=['banco', 'id_parcela'],
    fixas=['id_contrato'],
    versionadas=['situacao', 'data_vencimento', 'valor_devido'],
    data=data,
    anterior=anterior,
) }}

select
    {{ chave_inteira(['banco', 'id_parcela', "to_char(valid_from, 'YYYY-MM-DD')"]) }}::number(38, 0) as chave_de_versao,
    banco,
    id_parcela,
    id_contrato,
    situacao,
    data_vencimento,
    valor_devido,
    processamento_origem,
    valid_from,
    valid_to
from hist_versoes
