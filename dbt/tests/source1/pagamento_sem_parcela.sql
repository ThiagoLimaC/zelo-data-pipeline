{# A source só entrega a parcela em aberto: a paga antes do primeiro dia processado não está no histórico, e o
   pagamento dela fica sem contrato. O número se acompanha, sem abortar. #}
{{ config(severity='warn') }}

select banco, id_pagamento, id_parcela
from {{ ref('int_fato_pagamento') }}
where id_contrato is null
