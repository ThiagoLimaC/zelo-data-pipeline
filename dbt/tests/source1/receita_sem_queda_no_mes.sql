{# `receita_juros_mes` é o acumulado do mês até o dia (premissa do LLD): queda dentro do mês aborta. #}
{{ config(severity='error') }}

select banco, id_contrato, data_referencia, receita_juros_mes
from {{ ref('int_fato_saldo_diario') }}
qualify receita_juros_mes < lag(receita_juros_mes) over (
    partition by banco, id_contrato, date_trunc('month', data_referencia)
    order by data_referencia
)
