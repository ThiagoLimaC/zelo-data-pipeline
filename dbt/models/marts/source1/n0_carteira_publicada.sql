{# O N0 com o estado da source no mês e a marca da prévia. É visão porque o estado é gravado fora do dbt, e também
   quando a qualidade falha: a marca tem de sair na leitura. #}
{{ config(materialized='view') }}

{# O controle tem uma linha por source e mês, e o N0 só soma a source 1: sem o filtro, outra source integrada
   duplicaria as linhas do mês. #}
select
    n.chave_mes,
    n.chave_safra,
    n.chave_produto,
    n.chave_parceiro,
    n.versao_publicacao,
    n.saldo_devedor,
    n.valor_atualizado,
    n.exposicao_media,
    n.receita_juros_mes,
    n.contratos_na_populacao,
    n.contratos_originados_no_mes,
    n.data_corte,
    c.estado::varchar as estado_da_source,
    c.dias_faltantes::number(38, 0) as dias_faltantes,
    c.atualizado_em::timestamp_ntz as estado_atualizado_em,
    (n.versao_publicacao = 'previa')::boolean as e_previa
from {{ ref('n0_mes_safra_produto_parceiro') }} as n
inner join {{ ref('dim_mes_referencia') }} as m on m.chave_mes = n.chave_mes
left join {{ source('controle', 'sources') }} as c
    on c.mes_referencia = m.mes_referencia and c.source = 'source1'
