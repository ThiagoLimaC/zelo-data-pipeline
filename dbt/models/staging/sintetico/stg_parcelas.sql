{# Visão 1:1 sobre a bruta: só tipos e nomes. Ver `stg_contratos`. #}
select
    id_parcela::varchar as id_parcela,
    id_contrato::varchar as id_contrato,
    situacao::varchar as situacao,
    data_vencimento::date as data_vencimento,
    valor_devido::number(18, 2) as valor_devido,
    data_particao::date as data_particao
from {{ source('bruta', 'parcelas') }}
