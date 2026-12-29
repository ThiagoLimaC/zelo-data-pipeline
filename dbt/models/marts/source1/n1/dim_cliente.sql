{# Um cliente por linha, Tipo 1: vale o estado mais recente. A incremental lê da data informada em diante, e o
   cliente que não aparece ali mantém a linha. #}
{{ config(unique_key='chave_cliente') }}

{% set data = data_processamento() %}

with publicados as (
    select c.id_substituto, c.estado
    from {{ ref('stg_source1_contratos') }} as c
    inner join {{ ref('int_fato_saldo_diario') }} as s
        on s.banco = c.banco and s.id_contrato = c.id_contrato and s.data_referencia = c.data_particao
    where c.id_substituto is not null
    {%- if is_incremental() %}
        and c.data_particao >= '{{ data }}'::date
    {%- endif %}
    qualify row_number() over (
        partition by c.id_substituto
        order by c.data_particao desc, c.updated_at desc, c.banco, c.id_contrato
    ) = 1
)

select
    {{ chave_inteira(['id_substituto']) }}::number(38, 0) as chave_cliente,
    id_substituto::varchar as id_cliente,
    estado::varchar as estado
from publicados

union all

select 0::number(38, 0), null::varchar, null::varchar
