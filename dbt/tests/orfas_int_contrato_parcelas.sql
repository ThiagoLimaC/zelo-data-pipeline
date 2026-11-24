{# Mede o que a junção interna do int deixa de fora sem registro: contrato sem parcela publicada e
   parcela cujo contrato não foi publicado, ambos fora da quarentena. Só avisa (`warn`): o int
   publica os bons, e o órfão é número para o time acompanhar, não motivo de abortar a carga. #}
{{ config(severity='warn') }}

{% set data = data_processamento() %}

select
    'contratos' as tabela,
    c.id_contrato as chave,
    'contrato_sem_parcela_publicada' as motivo
from {{ ref('stg_contratos') }} as c
where c.data_particao = '{{ data }}'::date
    and not exists (
        select 1
        from {{ source('quarentena', 'contratos') }} as q
        where q.data_particao = c.data_particao and q.id_contrato = c.id_contrato
    )
    and not exists (
        select 1
        from {{ ref('int_contrato_parcelas') }} as i
        where i.data_particao = c.data_particao and i.id_contrato = c.id_contrato
    )

union all

select
    'parcelas' as tabela,
    p.id_parcela as chave,
    'parcela_sem_contrato_publicado' as motivo
from {{ ref('stg_parcelas') }} as p
where p.data_particao = '{{ data }}'::date
    and not exists (
        select 1
        from {{ source('quarentena', 'parcelas') }} as q
        where q.data_particao = p.data_particao and q.id_parcela = p.id_parcela
    )
    and not exists (
        select 1
        from {{ ref('int_contrato_parcelas') }} as i
        where i.data_particao = p.data_particao and i.id_parcela = p.id_parcela
    )
