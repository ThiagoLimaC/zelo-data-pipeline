{# Um produto por linha, e o 0, "não informado". Lê os contratos publicados (os do saldo diário, sem quarentena)
   da data informada em diante; o que já foi gravado fica. #}
{{ config(unique_key='chave_produto') }}

{% set data = data_processamento() %}

with publicados as (
    select distinct c.produto
    from {{ ref('stg_source1_contratos') }} as c
    inner join {{ ref('int_fato_saldo_diario') }} as s
        on s.banco = c.banco and s.id_contrato = c.id_contrato and s.data_referencia = c.data_particao
    {%- if is_incremental() %}
    where c.data_particao >= '{{ data }}'::date
    {%- endif %}
)

select
    {{ chave_inteira(['produto']) }}::number(38, 0) as chave_produto,
    produto::varchar as codigo_produto
from publicados
where produto is not null

union all

select 0::number(38, 0), null::varchar
