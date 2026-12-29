{# Visão 1:1 sobre a bruta: só tipos e nomes. O valor entra como FLOAT na tabela externa e vira
   NUMBER(18,2) aqui. A `stg` lê todas as partições; quem filtra a data é o `int`. #}
select
    id_contrato::varchar as id_contrato,
    status::varchar as status,
    data_origem::date as data_origem,
    valor_principal::number(18, 2) as valor_principal,
    saldo_devedor::number(18, 2) as saldo_devedor,
    id_substituto::varchar as id_substituto,
    cpf_motivo::varchar as cpf_motivo,
    data_particao::date as data_particao
from {{ source('bruta', 'contratos') }}
