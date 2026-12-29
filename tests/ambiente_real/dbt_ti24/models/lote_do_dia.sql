{# O que a source entrega no dia: é o que o snapshot compara, uma execução por dia da fixture. A `data_vigencia`
   fica fora, porque a source 1 não informa vigência. #}
select
    data_particao,
    banco,
    id_contrato,
    status,
    produto,
    id_parceiro,
    condicoes_renegociadas,
    quantidade_parcelas,
    data_origem,
    saldo_devedor
from {{ ref('bruta_ti24') }}
where data_particao = '{{ data_processamento() }}'::date
