{# Soma do N1 por mês, safra, produto e parceiro, sem cliente. Refaz os mesmos meses do N1. #}
{{ config(unique_key=['chave_mes', 'versao_publicacao']) }}

{% set data = data_processamento() %}

{#- O N0 só é construído depois dos testes do N1, e os de relação também leem estas dimensões. #}
-- depends_on: {{ ref('dim_produto') }}
-- depends_on: {{ ref('dim_parceiro') }}
-- depends_on: {{ ref('dim_safra') }}
-- depends_on: {{ ref('dim_cliente') }}

select
    n.chave_mes,
    n.chave_safra,
    n.chave_produto,
    n.chave_parceiro,
    n.versao_publicacao,
    sum(n.saldo_devedor)::number(18, 2) as saldo_devedor,
    sum(n.valor_atualizado)::number(18, 2) as valor_atualizado,
    sum(n.exposicao_media)::number(18, 2) as exposicao_media,
    sum(n.receita_juros_mes)::number(18, 2) as receita_juros_mes,
    sum(n.contratos_na_populacao)::number(38, 0) as contratos_na_populacao,
    sum(n.contratos_originados_no_mes)::number(38, 0) as contratos_originados_no_mes,
    max(n.data_corte) as data_corte
from {{ ref('n1_contrato_mes') }} as n
inner join {{ ref('dim_mes_referencia') }} as m on m.chave_mes = n.chave_mes
where n.versao_publicacao = 'previa'
{%- if is_incremental() %}
    and m.mes_referencia >= '{{ data[:7] }}-01'::date
{%- endif %}
group by n.chave_mes, n.chave_safra, n.chave_produto, n.chave_parceiro, n.versao_publicacao
