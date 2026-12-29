{# Visão 1:1 sobre a bruta da source 1: só tipos e nomes. Ver `stg_source1_contratos`. #}
select
    banco::varchar as banco,
    id_parcela::varchar as id_parcela,
    id_contrato::varchar as id_contrato,
    situacao::varchar as situacao,
    data_vencimento::date as data_vencimento,
    valor_devido::number(18, 2) as valor_devido,
    updated_at::timestamp_ntz as updated_at,
    data_particao::date as data_particao
from {{ source('bruta_source1', 'parcelas') }}
