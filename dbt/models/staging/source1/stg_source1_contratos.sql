{# Visão 1:1 sobre a bruta da source 1: só tipos e nomes. O valor entra como FLOAT na tabela externa e
   vira NUMBER(18,2) aqui. A `stg` lê todas as partições; quem filtra a data é o `int`. #}
select
    banco::varchar as banco,
    id_contrato::varchar as id_contrato,
    status::varchar as status,
    produto::varchar as produto,
    id_parceiro::varchar as id_parceiro,
    condicoes_renegociadas::varchar as condicoes_renegociadas,
    quantidade_parcelas::number(38, 0) as quantidade_parcelas,
    data_origem::date as data_origem,
    estado::varchar as estado,
    saldo_devedor::number(18, 2) as saldo_devedor,
    valor_atualizado::number(18, 2) as valor_atualizado,
    receita_juros_mes::number(18, 2) as receita_juros_mes,
    updated_at::timestamp_ntz as updated_at,
    id_substituto::varchar as id_substituto,
    cpf_motivo::varchar as cpf_motivo,
    data_particao::date as data_particao
from {{ source('bruta_source1', 'contratos') }}
