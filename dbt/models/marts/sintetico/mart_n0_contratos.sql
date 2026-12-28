{# Mart sintético de teste do pipeline: contagens e somas por mês de origem e status. Não é o N0
   do LLD (ver o contrato). `unique_key` é a data pelo mesmo motivo do `int`. Os tipos são
   explícitos porque o `contract` compara o tipo da consulta com o do contrato. #}
{{ config(unique_key='data_particao') }}

with parcelas as (
    select *
    from {{ ref('int_contrato_parcelas') }}
    where data_particao = '{{ data_processamento() }}'::date
),

contratos as (
    select distinct
        data_particao,
        id_contrato,
        date_trunc('month', data_origem)::date as mes_origem,
        status,
        valor_principal,
        saldo_devedor
    from parcelas
),

por_contrato as (
    select
        data_particao,
        mes_origem,
        status,
        count(*) as contratos,
        sum(valor_principal) as valor_principal,
        sum(saldo_devedor) as saldo_devedor
    from contratos
    group by data_particao, mes_origem, status
),

por_parcela as (
    select
        c.data_particao,
        c.mes_origem,
        c.status,
        count(*) as parcelas,
        sum(p.valor_devido) as valor_devido
    from parcelas as p
    inner join contratos as c
        on p.data_particao = c.data_particao and p.id_contrato = c.id_contrato
    group by c.data_particao, c.mes_origem, c.status
)

select
    k.data_particao::date as data_particao,
    k.mes_origem::date as mes_origem,
    k.status::varchar as status,
    k.contratos::number(38, 0) as contratos,
    k.valor_principal::number(18, 2) as valor_principal,
    k.saldo_devedor::number(18, 2) as saldo_devedor,
    q.parcelas::number(38, 0) as parcelas,
    q.valor_devido::number(18, 2) as valor_devido,
    true::boolean as provisorio
from por_contrato as k
inner join por_parcela as q
    on k.data_particao = q.data_particao and k.mes_origem = q.mes_origem and k.status = q.status
