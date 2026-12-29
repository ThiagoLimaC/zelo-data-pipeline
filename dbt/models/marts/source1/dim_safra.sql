{# Um mês de origem por linha, e o 0, "não informado". Sai inteira do histórico a cada execução. #}
{{ config(materialized='table') }}

with safras as (
    select distinct date_trunc('month', data_origem)::date as mes_origem
    from {{ ref('int_hist_contrato') }}
)

select
    {{ chave_do_mes('mes_origem') }}::number(38, 0) as chave_safra,
    mes_origem,
    year(mes_origem)::number(38, 0) as ano,
    month(mes_origem)::number(38, 0) as mes
from safras

union all

select 0::number(38, 0), null::date, null::number(38, 0), null::number(38, 0)
