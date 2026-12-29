{# O N0 é a soma do N1: por mês e versão, cada medida dos dois marts tem de bater. #}
{{ config(severity='error') }}

{% set medidas = [
    'saldo_devedor', 'valor_atualizado', 'exposicao_media', 'receita_juros_mes', 'contratos_na_populacao',
    'contratos_originados_no_mes',
] %}

with n1 as (
    select chave_mes, versao_publicacao{% for m in medidas %}, sum({{ m }}) as {{ m }}{% endfor %}

    from {{ ref('n1_contrato_mes') }}
    group by chave_mes, versao_publicacao
),

n0 as (
    select chave_mes, versao_publicacao{% for m in medidas %}, sum({{ m }}) as {{ m }}{% endfor %}

    from {{ ref('n0_mes_safra_produto_parceiro') }}
    group by chave_mes, versao_publicacao
)

(select * from n1 minus select * from n0)
union all
(select * from n0 minus select * from n1)
