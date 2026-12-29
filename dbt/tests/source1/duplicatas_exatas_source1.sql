{# Conta as duplicatas exatas do dia, sem contar `updated_at`, que o `int` colapsa numa linha só. #}
{{ config(severity='warn') }}

{% set data = data_processamento() %}

select 'contratos' as tabela, banco, id_contrato as chave, count(*) as linhas
from {{ ref('stg_source1_contratos') }}
where data_particao = '{{ data }}'::date
group by
    banco, id_contrato, status, produto, id_parceiro, condicoes_renegociadas, quantidade_parcelas, data_origem,
    estado, saldo_devedor, valor_atualizado, receita_juros_mes, id_substituto, cpf_motivo
having count(*) > 1

union all

select 'parcelas' as tabela, banco, id_parcela as chave, count(*) as linhas
from {{ ref('stg_source1_parcelas') }}
where data_particao = '{{ data }}'::date
group by banco, id_parcela, id_contrato, situacao, data_vencimento, valor_devido
having count(*) > 1

union all

select 'pagamentos' as tabela, banco, id_pagamento as chave, count(*) as linhas
from {{ ref('stg_source1_pagamentos') }}
where data_particao = '{{ data }}'::date
group by banco, id_pagamento, id_parcela, valor_pago, data_pagamento, situacao
having count(*) > 1
