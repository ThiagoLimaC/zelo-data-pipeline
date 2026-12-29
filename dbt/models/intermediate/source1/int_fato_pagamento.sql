{# Um pagamento por linha. Cada mês vem do último dia processado cuja janela (mês corrente e anterior) o alcança,
   e por isso a baixa que some da source some do fato. O pagamento na quarentena nesse dia mantém a última linha
   boa. A carga incremental refaz do mês anterior ao da data até o último mês processado: o último dia do mês que
   falhou só entra quando reexecutado, e reexecutar um dia muda a chave de versão dos meses seguintes junto. #}
{{ config(unique_key='mes_pagamento') }}

{% set data = data_processamento() %}
{% set inicio_da_janela = "dateadd(month, -1, date_trunc('month', '" ~ data ~ "'::date))" %}

with dias as (
    select distinct data_referencia as dia from {{ ref('int_fato_saldo_diario') }}
),

lote as (
    select distinct
        p.banco, p.id_pagamento, p.id_parcela, p.valor_pago, p.data_pagamento, p.situacao, p.data_particao
    from {{ ref('stg_source1_pagamentos') }} as p
    inner join dias as d on d.dia = p.data_particao
    {%- if is_incremental() %}
    where p.data_particao >= {{ inicio_da_janela }}
    {%- endif %}
),

quarentena as (
    select banco, id_pagamento, data_particao from {{ source('quarentena_source1', 'pagamentos') }}
),

boas as (
    select l.*, date_trunc('month', l.data_pagamento)::date as mes_pagamento
    from lote as l
    where not exists (
        select 1
        from quarentena as q
        where q.data_particao = l.data_particao and q.banco = l.banco and q.id_pagamento = l.id_pagamento
    )
),

cobertura as (
    select m.mes_pagamento, max(d.dia) as dia
    from (select distinct mes_pagamento from boas) as m
    inner join dias as d
        on date_trunc('month', d.dia) between m.mes_pagamento and dateadd(month, 1, m.mes_pagamento)
    {%- if is_incremental() %}
    where m.mes_pagamento >= {{ inicio_da_janela }}
    {%- endif %}
    group by m.mes_pagamento
),

ultima_linha_boa as (
    select b.*, c.dia as dia_da_cobertura
    from boas as b
    inner join cobertura as c on c.mes_pagamento = b.mes_pagamento and b.data_particao <= c.dia
    qualify row_number() over (partition by b.banco, b.id_pagamento order by b.data_particao desc) = 1
),

pagamentos as (
    select u.*
    from ultima_linha_boa as u
    where u.data_particao = u.dia_da_cobertura
        or exists (
            select 1
            from quarentena as q
            where q.data_particao = u.dia_da_cobertura and q.banco = u.banco and q.id_pagamento = u.id_pagamento
        )
),

origem as (
    select banco, id_pagamento, mes_pagamento, min(data_particao) as processamento_origem
    from boas
    group by banco, id_pagamento, mes_pagamento
),

{# A parcela mora no banco de crédito, e não no de pagamentos. #}
parcelas as (
    select banco, id_parcela, id_contrato
    from {{ ref('int_hist_parcela') }}
    where banco = 'credito'
    qualify row_number() over (partition by banco, id_parcela order by valid_from desc) = 1
),

versao_do_contrato as (
    select p.banco, p.id_pagamento, c.chave_de_versao
    from pagamentos as p
    inner join parcelas as pa on pa.id_parcela = p.id_parcela
    inner join {{ ref('int_hist_contrato') }} as c on c.banco = pa.banco and c.id_contrato = pa.id_contrato
    qualify row_number() over (
        partition by p.banco, p.id_pagamento
        order by {{ ordem_da_versao('c.valid_from', 'p.data_pagamento') }}
    ) = 1
)

select
    p.banco,
    p.id_pagamento,
    p.id_parcela,
    pa.id_contrato,
    coalesce(v.chave_de_versao, 0)::number(38, 0) as chave_de_versao_contrato,
    p.data_pagamento,
    p.situacao,
    p.valor_pago,
    o.processamento_origem,
    p.mes_pagamento
from pagamentos as p
inner join origem as o
    on o.banco = p.banco and o.id_pagamento = p.id_pagamento and o.mes_pagamento = p.mes_pagamento
left join parcelas as pa on pa.id_parcela = p.id_parcela
left join versao_do_contrato as v on v.banco = p.banco and v.id_pagamento = p.id_pagamento
