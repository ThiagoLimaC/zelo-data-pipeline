{# Uma versão de contrato por linha, refeita da data informada em diante. O `insert_overwrite` troca a tabela
   inteira, e a tabela temporária faz a consulta que lê a própria tabela terminar antes da troca. O identificador
   substituto fica na `stg`: aqui só a chave. #}
{{ config(
    incremental_strategy='insert_overwrite',
    tmp_relation_type='table',
    overwrite_columns=[
        'chave_de_versao', 'banco', 'id_contrato', 'chave_cliente', 'status', 'chave_produto', 'chave_parceiro',
        'condicoes_renegociadas', 'quantidade_parcelas', 'data_origem', 'processamento_origem', 'valid_from',
        'valid_to',
    ],
) }}

{% set anterior = this if is_incremental() else none %}
{% set data = data_processamento() %}

with observacoes as (
    select
        banco,
        id_contrato,
        {{ chave_inteira(['id_substituto']) }} as chave_cliente,
        data_origem,
        status,
        {{ chave_inteira(['produto']) }} as chave_produto,
        {{ chave_inteira(['id_parceiro']) }} as chave_parceiro,
        condicoes_renegociadas,
        quantidade_parcelas,
        data_particao
    from {{ ref('stg_source1_contratos') }}
    {%- if is_incremental() %}
    where data_particao >= '{{ data }}'::date
    {%- endif %}
),

quarentena as (
    select banco, id_contrato, data_particao from {{ source('quarentena_source1', 'contratos') }}
),

dias as (
    select distinct data_referencia as dia from {{ ref('int_fato_saldo_diario') }}
),

{{ historico_scd2(
    'observacoes', 'quarentena', 'dias',
    chave=['banco', 'id_contrato'],
    fixas=['chave_cliente', 'data_origem'],
    versionadas=['status', 'chave_produto', 'chave_parceiro', 'condicoes_renegociadas', 'quantidade_parcelas'],
    data=data,
    anterior=anterior,
) }}

select
    {{ chave_inteira(['banco', 'id_contrato', "to_char(valid_from, 'YYYY-MM-DD')"]) }}::number(38, 0) as chave_de_versao,
    banco,
    id_contrato,
    chave_cliente::number(38, 0) as chave_cliente,
    status,
    chave_produto::number(38, 0) as chave_produto,
    chave_parceiro::number(38, 0) as chave_parceiro,
    condicoes_renegociadas,
    quantidade_parcelas,
    data_origem,
    processamento_origem,
    valid_from,
    valid_to
from hist_versoes
