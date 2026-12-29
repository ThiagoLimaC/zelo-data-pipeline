{# Par contrato e parcelas: parcela aberta sem contrato aberto aborta antes dos marts. Fica de fora o contrato
   que está em quarentena no último dia processado: o que nunca foi publicado não tem versão, e as parcelas dele
   seguem boas. #}
{{ config(severity='error') }}

{% set data = data_processamento() %}

select p.banco, p.id_parcela, p.id_contrato
from {{ ref('int_hist_parcela') }} as p
where p.valid_to = '9999-12-31'::date
    and not exists (
        select 1
        from {{ ref('int_hist_contrato') }} as c
        where c.valid_to = '9999-12-31'::date and c.banco = p.banco and c.id_contrato = p.id_contrato
    )
    and not exists (
        select 1
        from {{ source('quarentena_source1', 'contratos') }} as q
        where q.data_particao = {{ corte_efetivo(ref('int_fato_saldo_diario'), data) }}
            and q.banco = p.banco and q.id_contrato = p.id_contrato
    )
