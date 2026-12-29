{# Um contrato por dia processado. A reexecução da data troca o dia inteiro, e por isso a `unique_key` é o dia.
   A primeira execução e o `--full-refresh` leem todas as partições até a data. #}
{{ config(unique_key='data_referencia') }}

{% set data = data_processamento() %}

select distinct
    c.banco,
    c.id_contrato,
    c.data_particao as data_referencia,
    c.saldo_devedor,
    c.valor_atualizado,
    c.receita_juros_mes,
    c.data_particao as processamento_origem
from {{ ref('stg_source1_contratos') }} as c
where c.data_particao {{ '=' if is_incremental() else '<=' }} '{{ data }}'::date
    and not exists (
        select 1
        from {{ source('quarentena_source1', 'contratos') }} as q
        where q.data_particao = c.data_particao and q.banco = c.banco and q.id_contrato = c.id_contrato
    )
