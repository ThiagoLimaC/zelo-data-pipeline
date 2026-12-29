{# Um mês por linha, os que têm dia processado. Sem o membro 0: todo fato cai num mês. #}
{{ config(materialized='table') }}

with meses as (
    select distinct date_trunc('month', data_referencia)::date as mes_referencia
    from {{ ref('int_fato_saldo_diario') }}
)

select
    {{ chave_do_mes('mes_referencia') }}::number(38, 0) as chave_mes,
    mes_referencia,
    year(mes_referencia)::number(38, 0) as ano,
    month(mes_referencia)::number(38, 0) as mes
from meses
