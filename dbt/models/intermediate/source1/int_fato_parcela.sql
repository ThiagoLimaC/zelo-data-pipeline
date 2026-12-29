{# Uma linha por parcela, refeita inteira do histórico a cada execução, porque `dias_em_atraso` muda todo dia.
   O evento é o vencimento conhecido por último; a chave e o valor são os da versão que ele escolhe. O atraso é
   medido desse vencimento ao corte efetivo, e só na parcela que segue aberta como vencida. #}
{{ config(
    incremental_strategy='insert_overwrite',
    tmp_relation_type='table',
    overwrite_columns=[
        'banco', 'id_parcela', 'id_contrato', 'chave_de_versao_parcela', 'data_vencimento', 'valor_devido',
        'dias_em_atraso', 'processamento_origem',
    ],
) }}

{% set data = data_processamento() %}

with versoes as (
    select * from {{ ref('int_hist_parcela') }}
),

atual as (
    select
        banco,
        id_parcela,
        situacao,
        data_vencimento,
        valid_to,
        min(processamento_origem) over (partition by banco, id_parcela) as primeira_origem
    from versoes
    qualify row_number() over (partition by banco, id_parcela order by valid_from desc) = 1
),

escolhida as (
    select v.*
    from versoes as v
    inner join atual as a on a.banco = v.banco and a.id_parcela = v.id_parcela
    qualify row_number() over (
        partition by v.banco, v.id_parcela
        order by {{ ordem_da_versao('v.valid_from', 'a.data_vencimento') }}
    ) = 1
)

select
    e.banco,
    e.id_parcela,
    e.id_contrato,
    e.chave_de_versao as chave_de_versao_parcela,
    a.data_vencimento,
    e.valor_devido,
    iff(
        a.valid_to = '9999-12-31'::date and a.situacao = 'vencida',
        datediff(day, a.data_vencimento, {{ corte_efetivo(ref('int_fato_saldo_diario'), data) }}),
        0
    )::number(38, 0) as dias_em_atraso,
    a.primeira_origem as processamento_origem
from escolhida as e
inner join atual as a on a.banco = e.banco and a.id_parcela = e.id_parcela
