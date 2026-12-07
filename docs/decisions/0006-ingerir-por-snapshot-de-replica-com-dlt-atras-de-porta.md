---
Status: Em vigor
Versão: 1.3
Atualizado em: 2026-12-07
---

# 0006. Ingerir por snapshot de réplica, com dlt atrás de uma porta

## Contexto e problema

O v1 tem seis sources com comportamentos diferentes: o core transacional crítico (source 1), uma API de terceiros instável (3), uma API de bureau com custo por consulta e dado pessoal (4), arquivos semanais (5), planilha mensal (7) e financeiro e contábil (8). A ingestão precisa trazer cada uma sem degradar o core, sem deixar dado pessoal em claro e com o mínimo de código para o time sustentar. A lista de sources é a da data desta decisão, e a vigente está na [seção 7.1](../intention/business-context.md#71-universo-de-sources). A pergunta tem três partes: de onde se extrai a source 1, de que forma, e com que ferramenta.

A source 1 tem dois bancos PostgreSQL, um de crédito (contratos e parcelas) e um de pagamentos, um por microsserviço ([premissa dos bancos](../intention/business-context.md#premissa-bancos-source-1)). O CPF só pode sair da source 1 e da source 4 já trocado pelo identificador substituto, e como a source real entrega o dado em claro, a troca acontece dentro do código de ingestão, na borda de entrada ([security design, seção 4.1](../design/security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento)).

## Forças da decisão

- A extração nunca degrada o core ([restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). O core é um sistema crítico, e a extração não pode competir com o atendimento em horário comercial ([seção 7.2](../intention/business-context.md#72-comportamento-das-sources-do-v1-)).
- Dado pessoal de bureau é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). O payload bruto existe só em memória até o mascaramento, e a ordem é contrato, mascaramento e qualidade ([engineering guidelines, regra 6](../design/engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda)).
- Renegociação reescreve o contrato mantendo o ID, e o status muda retroativamente, e há baixa duplicada no core ([seção 7.2](../intention/business-context.md#72-comportamento-das-sources-do-v1-)). Uma extração incremental pura perde o delete e a mudança retroativa.
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)): código próprio a manter é custo recorrente.
- O custo cabe no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)). O contexto não pede frescor menor que um dia para a source 1 ([seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources): entrega diária).
- A ferramenta fica atrás de uma porta e um adaptador ([guidelines, seção 1.3](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)), para a troca ser barata.

## Opções consideradas

**De onde extrair a source 1.**

- **Opção A: o banco primário, em janela noturna.** Sem custo de réplica. A leitura de um snapshot completo compete com o core e viola a [restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core) se a janela estourar.
- **Opção B: uma réplica de leitura por banco.** A leitura pesada sai do primário. Custa uma instância por banco, e a réplica tem defasagem pequena.
- **Opção C: captura de mudança (CDC) a partir do log do banco.** Entrega o delete e a mudança retroativa sem ler tudo. Exige replicação lógica configurada no core, que é um sistema que a [restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core) protege, e um componente contínuo a operar.

**Como extrair.**

- **Opção D: snapshot noturno completo de contratos e de parcelas em aberto, e snapshot dos pagamentos do mês corrente e do anterior, até o fechamento.** O diff entre snapshots detecta delete e mudança retroativa, e nos pagamentos pega estorno e baixa duplicada sem campo de atualização. O custo dos pagamentos é de até ~3 mi de linhas por noite, e a janela é o ciclo do fechamento (D+5). A [ficha da source 1](../design/lld/sources/cargas.md#ficha-source-1-pagamentos) detalha a janela.
- **Opção E: incremental por data de atualização em todas as tabelas.** Menos volume, mas perde o delete e depende de um campo de atualização que a renegociação e o status retroativo podem não mover.

**Com que ferramenta.**

- **Opção F: dlt (biblioteca Python de código aberto, licença Apache-2.0) atrás de uma porta.** Cuida de esquema, gravação em Parquet no S3 e estado, e repete por baixo o job de carga (ver [Mais informações](#mais-informações)). A extração de todas as sources do v1 (1, 3, 4, 5, 7 e 8) é uma função nossa que valida o contrato, descarta em memória a coluna não declarada e troca o CPF pelo identificador substituto, quando ele vem, antes de o dlt receber a linha. O dlt só grava a partição. A fonte pronta do dlt não é usada. A estrutura do lote dentro da função é a da [ADR 0013](./0013-manipular-o-lote-da-extracao-em-polars.md).
- **Opção G: Airbyte Core.** Conectores prontos. Os mapeamentos de campo (hash, criptografia, renomear, filtrar) não estão no Core nem no Standard, só nos planos Plus, Pro e Enterprise Flex, e um hash não gera valor aleatório com tabela de mapeamento. O mascaramento da [restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado) teria de acontecer fora dele, antes de a linha chegar.
- **Opção H: código próprio sem biblioteca.** Controle total, e o maior volume de código para o time manter, contra a [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro).

AWS DMS e Fivetran não foram avaliados.

## Decisão

Opção escolhida: "B, D e F", porque a réplica protege o core ([restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core)), o snapshot completo é o único formato que enxerga o delete e a mudança retroativa dos fatos da [seção 7.2](../intention/business-context.md#72-comportamento-das-sources-do-v1-), e o dlt cobre esquema, Parquet e estado sem exigir o mascaramento fora da nossa função.

- **Réplica por banco:** a extração lê só da réplica, nunca do primário. O custo é medido por banco na calculadora, e os dois bancos da source 1 são premissa de projeto ([premissa dos bancos](../intention/business-context.md#premissa-bancos-source-1)).
- **Frescor:** o batch diário é consequência das restrições e do frescor ([seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources)), e o modelo de processamento é decidido à parte.
- **Mascaramento:** a função de extração cobre todas as sources do v1 (1, 3, 4, 5, 7 e 8), tenham ou não dado pessoal conhecido ([contrato por source, dado pessoal e dono do fato](../design/lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato)). Ela valida o contrato, descarta em memória a coluna não declarada, resolve o CPF para o identificador substituto na tabela de mapeamento e descarta o contato. O dlt só vê linha mascarada e só grava a partição. A documentação do dlt diz que filtros e mapas servem para ofuscar ou remover dado pessoal na etapa de extração, mas não diz se isso acontece antes de o pacote de carga ser gravado em disco, e por isso o desenho não depende dessa ordem. Uma fonte pronta do dlt para as sources 7 e 8 foi descartada pelo mesmo motivo. Como o contrato das sources 7 e 8 pede só o identificador do contrato, a dúvida sobre elas identificarem o cliente deixa de importar para o desenho.
- **Troca barata:** a porta é "ler um lote de uma source e gravar a partição". O dlt é o adaptador, e a regra de negócio não importa o dlt.

## Consequências

### Positivas

- A leitura pesada fica fora do primário, e a [restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core) é cumprida por construção, e não por janela.
- O snapshot enxerga delete, renegociação e status retroativo sem depender de campo de atualização.
- O dado pessoal não chega ao dlt nem ao disco de extração em claro.

### Negativas

- A réplica é a maior linha de custo do pipeline (abaixo), e cresce com o número de bancos da source 1.
- Os snapshots de contratos, de parcelas e de pagamentos são cerca de 98% do volume bruto.
- O snapshot não é tempo real: a defasagem é a de um dia.
- A função de extração das seis sources (1, 3, 4, 5, 7 e 8) é código próprio, com o teste do mascaramento e do log sem dado pessoal a manter ([guidelines, regras 6](../design/engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda) e [17](../design/engineering-guidelines.md#regra-log-sem-dado-pessoal)).
- O dlt é uma biblioteca com versão 1.x ainda ativa. A porta limita o custo de uma troca, e não o zera.

## Custo mensal

A réplica é a única linha própria desta decisão. O dlt não tem licença paga (Apache-2.0), e a computação das tarefas de extração está na decisão de orquestração.

Preço conferido na tabela oficial da AWS para São Paulo (RDS para PostgreSQL, instância única de uso geral, sob demanda): db.t4g.large (2 vCPU e 8 GiB) a US$ 0,275 por hora e disco de uso geral a US$ 0,219 por GB por mês. Premissas 🧮: o core roda em Postgres gerenciado na nuvem do projeto, cada réplica usa a instância de porte médio acima, com disco de 200 GB e 730 horas por mês, e há uma réplica por banco. Ficam fora da conta o backup além do gratuito e a transferência de dados. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura). Conta por réplica: (0,275 × 730 + 0,219 × 200) × 5,50 = R$ 1.345. Com dois bancos, 2 × R$ 1.345 = R$ 2.690.

| | v1 (2 bancos) |
| --- | --- |
| Réplicas de leitura (db.t4g.large, 200 GB, uma por banco) | **R$ 2.690** |

No v1 as réplicas são cerca de 0,9% do teto base (~R$ 301 mil) e ~2,8% do conservador (~R$ 95 mil), a maior linha da plataforma. Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma). Cada banco a mais soma a mesma linha. Um modo de cortar a linha é restaurar um backup do core numa instância temporária por noite, pagando só as horas de uso. Ele não foi avaliado nesta decisão.

## Mais informações

- Gatilho de revisão: o snapshot noturno passar do início do horário comercial do core, ou um fato novo exigir frescor menor que um dia na source 1. Os dois apontam para a captura de mudança (opção C).
- Fontes: [dlt, como funciona](https://dlthub.com/docs/reference/explainers/how-dlt-works), o repositório do dlt (licença Apache-2.0) e a documentação de mapeamentos (mappers) do Airbyte, lidos durante a avaliação desta decisão.
- O dlt repete por baixo o job de carga, e o `s3fs` e o botocore repetem a chamada ao S3. No padrão instalado, o pior caso seria de 125 chamadas por `pipeline.run`, e o dlt repetiria até `AccessDenied`. Por isso o botocore ficou como única camada, conforme a [regra 13](../design/engineering-guidelines.md#regra-retry-so-com-idempotencia), com 3 chamadas por operação no pior caso. A decisão acima não muda, e as camadas, a conta, o que foi medido e os pontos em aberto estão nas [camadas de retry na escrita no S3](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#retry-escrita-s3).
- O dlt não foi comparado em instalação ou em medição de tempo. A medição de duração do snapshot completo é objeto de uma issue de implementação.
