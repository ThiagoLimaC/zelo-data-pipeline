{# Visão 1:1 sobre a bruta da source 1: só tipos e nomes. Ver `stg_source1_contratos`. #}
select
    banco::varchar as banco,
    id_pagamento::varchar as id_pagamento,
    id_parcela::varchar as id_parcela,
    valor_pago::number(18, 2) as valor_pago,
    data_pagamento::date as data_pagamento,
    situacao::varchar as situacao,
    updated_at::timestamp_ntz as updated_at,
    data_particao::date as data_particao
from {{ source('bruta_source1', 'pagamentos') }}
