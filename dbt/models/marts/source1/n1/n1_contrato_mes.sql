{# Um contrato por mês de referência, na versão `previa`. Refaz do mês da data informada ao último dia processado.
   O contrato entra se alguma versão não encerrada toca o mês (`quitado` e `baixado` encerram), e os atributos são
   os da última versão iniciada até o dia de referência: o fim do mês, ou o corte no mês corrente. #}
{{ config(unique_key=['chave_mes', 'versao_publicacao']) }}

{% set data = data_processamento() %}

{#- O N1 só é construído depois do teste do par contrato e parcelas, que também lê a parcela. #}
-- depends_on: {{ ref('int_hist_parcela') }}

with saldos as (
    select
        banco, id_contrato, data_referencia, saldo_devedor, valor_atualizado, receita_juros_mes,
        date_trunc('month', data_referencia)::date as mes_referencia
    from {{ ref('int_fato_saldo_diario') }}
    {%- if is_incremental() %}
    where data_referencia >= '{{ data[:7] }}-01'::date
    {%- endif %}
),

corte as (
    select {{ corte_efetivo(ref('int_fato_saldo_diario'), data) }} as data_corte
),

meses as (
    select m.mes_referencia, c.data_corte, least(last_day(m.mes_referencia), c.data_corte) as dia_de_referencia
    from (select distinct mes_referencia from saldos) as m
    cross join corte as c
),

versoes as (
    select * from {{ ref('int_hist_contrato') }}
),

populacao as (
    select distinct m.mes_referencia, m.dia_de_referencia, m.data_corte, v.banco, v.id_contrato
    from meses as m
    inner join versoes as v on v.valid_from <= m.dia_de_referencia and v.valid_to > m.mes_referencia
    where v.status not in ('quitado', 'baixado')
),

atributos as (
    select
        p.banco, p.id_contrato, p.mes_referencia, p.dia_de_referencia, p.data_corte, v.chave_de_versao,
        v.chave_cliente, v.chave_produto, v.chave_parceiro, v.data_origem, v.status
    from populacao as p
    inner join versoes as v
        on v.banco = p.banco and v.id_contrato = p.id_contrato and v.valid_from <= p.dia_de_referencia
    qualify row_number() over (
        partition by p.banco, p.id_contrato, p.mes_referencia order by v.valid_from desc
    ) = 1
),

{# Os valores são os do último dia do mês com linha; a soma dos saldos é a base da exposição média. #}
do_mes as (
    select
        banco, id_contrato, mes_referencia, saldo_devedor, valor_atualizado, receita_juros_mes,
        sum(saldo_devedor) over (partition by banco, id_contrato, mes_referencia) as soma_dos_saldos
    from saldos
    qualify row_number() over (
        partition by banco, id_contrato, mes_referencia order by data_referencia desc
    ) = 1
)

select
    a.banco,
    a.id_contrato,
    {{ chave_do_mes('a.mes_referencia') }}::number(38, 0) as chave_mes,
    'previa'::varchar as versao_publicacao,
    a.chave_cliente,
    a.chave_produto,
    a.chave_parceiro,
    {{ chave_do_mes('a.data_origem') }}::number(38, 0) as chave_safra,
    a.chave_de_versao as chave_de_versao_contrato,
    a.status,
    m.saldo_devedor,
    m.valor_atualizado,
    {#- Dia sem linha conta zero: divide pelos dias corridos até o dia de referência. #}
    round(coalesce(m.soma_dos_saldos, 0) / day(a.dia_de_referencia), 2)::number(18, 2) as exposicao_media,
    m.receita_juros_mes,
    1::number(38, 0) as contratos_na_populacao,
    iff(date_trunc('month', a.data_origem) = a.mes_referencia, 1, 0)::number(38, 0) as contratos_originados_no_mes,
    a.data_corte
from atributos as a
left join do_mes as m
    on m.banco = a.banco and m.id_contrato = a.id_contrato and m.mes_referencia = a.mes_referencia
