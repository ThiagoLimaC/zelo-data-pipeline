{# Par contratos + parcelas lido numa só consulta (ti-25 e ti-26: dois SELECT separados podem cair
   um de cada lado de um COMMIT). Reexecutar a data apaga a partição inteira e a insere de novo:
   `unique_key` é a data, e não a chave da parcela, porque só assim a linha que sumiu também sai.
   Fica de fora o registro que o Soda mandou para a quarentena (carga incremental publica os
   bons, guidelines 2.3), e a duplicata exata entra uma vez só. Sem dado pessoal: o substituto
   e o motivo do CPF ficam na `stg`. #}
{{ config(unique_key='data_particao') }}

{% set data = data_processamento() %}

with contratos as (
    select distinct
        c.data_particao,
        c.id_contrato,
        c.status,
        c.data_origem,
        c.valor_principal,
        c.saldo_devedor
    from {{ ref('stg_contratos') }} as c
    where c.data_particao = '{{ data }}'::date
        and not exists (
            select 1
            from {{ source('quarentena', 'contratos') }} as q
            where q.data_particao = c.data_particao and q.id_contrato = c.id_contrato
        )
),

parcelas as (
    select distinct
        p.data_particao,
        p.id_parcela,
        p.id_contrato,
        p.situacao,
        p.data_vencimento,
        p.valor_devido
    from {{ ref('stg_parcelas') }} as p
    where p.data_particao = '{{ data }}'::date
        and not exists (
            select 1
            from {{ source('quarentena', 'parcelas') }} as q
            where q.data_particao = p.data_particao and q.id_parcela = p.id_parcela
        )
)

select
    p.data_particao,
    p.id_parcela,
    p.id_contrato,
    p.situacao,
    p.data_vencimento,
    p.valor_devido,
    c.status,
    c.data_origem,
    c.valor_principal,
    c.saldo_devedor
from parcelas as p
inner join contratos as c
    on p.data_particao = c.data_particao and p.id_contrato = c.id_contrato
