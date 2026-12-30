---
Status: Em vigor
Versão: 1.11
Atualizado em: 2026-12-29
---

# Low-level design (LLD) de consistência e mês fechado

> **Escopo:** define como o contrato e as parcelas fecham juntos, como um período se reexecuta (inclusive backfill e revisão de mês fechado), como o mês fechado é disparado e copiado, e como a prévia sinaliza a fonte faltante. Detalha o que as [ADRs 0009](../../decisions/0009-transformar-com-dbt-core.md) e [0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) decidiram e não as reabre. O par contrato e parcelas é protegido pela ordem do dbt e por teste, sem transação sobre os dois modelos ([seção 2.2](#gravacao-atomica)). A terminologia segue o [glossário](../../glossario.md).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a unidade de consistência, o ponto único de leitura e a proteção do par na gravação ([seção 2](#unidade-de-consistencia));
- a reexecução de período e o backfill ([seção 3](#reexecucao-e-backfill));
- o disparo do fechamento, o limite de rejeitados e a cópia do mês fechado ([seção 4](#mes-fechado));
- a revisão de mês fechado, com motivo, versão e limite ([seção 5](#revisao));
- o que é "igual" no teste de reprodutibilidade ([seção 6](#igual-na-reproducao));
- a sinalização de fonte faltante na prévia ([seção 7](#fonte-faltante));
- o roteiro dos testes que exigem ambiente real ([seção 8](#roteiro-ambiente-real)).

**Não-metas:**

- Não define as camadas, o grão dos marts nem o modelo temporal: o dono é [camadas e modelo temporal](./modelo-dimensional/camadas-e-modelo-temporal.md).
- Não define a ficha de carga, o critério de "igual" da deduplicação nem o dado tardio: o dono é [cargas](./sources/cargas.md).
- Não define o contrato nem as colunas que ele exige: o dono é o [contrato por source](./sources/contrato-por-source.md).
- Não define a conversão do hash em inteiro nem o limite da soma de verificação: são detalhes de implementação, e o teste 6 da [seção 8](#roteiro-ambiente-real) fecha os dois.
- Não copia valor de outro documento: aponta para o dono do fato.

<a name="unidade-de-consistencia"></a>
## 2. Unidade de consistência

A [unidade de consistência](../../glossario.md) tem dois tipos ([guidelines, seção 4.2](../engineering-guidelines.md#unidade-de-consistencia)): por entidade e por partição. Neste LLD a unidade por entidade é o **par contrato e parcelas** da [source 1](./sources/cargas.md#ficha-source-1-credito), e a unidade por partição é o mês fechado. Esta seção trata do par.

<a name="ponto-unico-de-leitura"></a>
### 2.1 Ponto único de leitura

O leitor externo (marts, consumo, teste de invariante) lê o par pela **versão publicada no registro de versões**: uma tabela que diz, para cada mês de referência, qual versão da publicação está publicada. Uma versão pendente não aparece nela, e por isso não aparece para o leitor. Esse desenho vale com qualquer mecanismo de escrita por baixo e não depende do resultado do teste de transação. O registro de versões ainda não existe: entra com o fechamento da source 1. Até lá, o par da source 1 é consumido só pelos modelos do dbt, atrás do teste da [seção 2.2](#gravacao-atomica).

**Alerta.** O Snowflake usa o isolamento `READ COMMITTED`: cada instrução enxerga o que estava commitado quando ela começou ([Snowflake, transações](https://docs.snowflake.com/en/sql-reference/transactions)). Dois `SELECT` em instruções separadas, em autocommit ou dentro da mesma transação, podem cair um de cada lado do `COMMIT` de quem escreve. A garantia só vale se o leitor lê as duas tabelas na mesma query. Se a mesma transação também basta, é ponto do teste 4 da [seção 8](#roteiro-ambiente-real) 🧭. Todo consumo do par passa pela visão que junta contrato e parcelas e filtra a versão publicada, em uma só query.

<a name="gravacao-atomica"></a>
### 2.2 Gravação do par no `int`

Cada modelo do dbt grava na própria transação, e o par contrato e parcelas não é gravado numa transação só. Ele é protegido pela ordem do grafo do dbt e por um teste em `error` que roda antes dos marts: parcela aberta sem contrato aberto bloqueia o N1, o N0 e o fato de pagamento, para que nenhum mart leia par incompleto. O teste deixa de fora o contrato que está em quarentena no último dia processado. As dimensões e o fato de parcela não esperam o teste. Quem lê o `int` direto vê o par como foi gravado por último, mesmo depois de o teste falhar.

Os fatos que limitaram o desenho, segundo as fontes citadas:

- O Snowflake tem transação sobre várias tabelas nativas, com o isolamento `READ COMMITTED`, e o leitor só vê o que já foi commitado ([Snowflake, transações](https://docs.snowflake.com/en/sql-reference/transactions)).
- Um procedimento armazenado pode abrir a transação (`BEGIN`), executar os dois DML e fazer `COMMIT`, com `ROLLBACK` na exceção ([Snowflake, procedimentos armazenados](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-usage)). A documentação lida não diz como direitos do dono ou de quem chama se comportam dentro da transação 🧭.
- O dbt-snowflake roda cada modelo em autocommit, sem uma transação do dbt que cubra dois modelos. O adaptador já usa o padrão de um script `begin;` … `commit;` em volta de um DML (código de `connections.py`, lido; relatos em [dbt-adapters#388](https://github.com/dbt-labs/dbt-adapters/issues/388) e [dbt-adapters#887](https://github.com/dbt-labs/dbt-adapters/pull/887)).
- Os hooks de um modelo não ganham transação própria no Snowflake e rodam em autocommit ([dbt, hooks](https://docs.getdbt.com/reference/resource-configs/pre-hook-post-hook)).

Os testes da [seção 8](#roteiro-ambiente-real) mostraram que duas formas de transação única não deixam estado parcial. O pipeline não usa nenhuma delas, porque a ordem do dbt e o teste já impedem que um mart leia par incompleto:

| Candidata | Como gravaria o par | Limite conhecido |
| --- | --- | --- |
| A: procedimento armazenado | um `CALL` abre a transação, grava contrato e parcelas e faz `COMMIT`, com `ROLLBACK` na exceção | `ROLLBACK` vale nos dois modos de direito, mas `CREATE TABLE` dentro do bloco comita o que veio antes, e o modo `CALLER` herda os papéis secundários da sessão (teste 9) |
| B: macro com script único | a macro envia `begin;`, as duas gravações e `commit;` num só script | o encaixe do script com a conexão do dbt precisa de teste |

**Descartada:** a candidata C, troca de esquema com `SWAP`. Nenhuma documentação lida descreve o efeito do `SWAP` sobre um leitor concorrente. O teste 3 da seção 8 não reproduziu leitura com erro nem estado inexistente, e a exclusão fica pela falta de documentação.

**Descartada:** a candidata E, post-hook do modelo do contrato. Sem transação do dbt no Snowflake, o hook roda em autocommit e deixaria as parcelas fora do bloco do contrato. O teste 3 confirmou o problema: o hook em autocommit deixou o par parcial visível.

`TRUNCATE` dentro de uma transação é desfeito pelo `ROLLBACK`, e `CREATE OR REPLACE` comita o que veio antes (teste 7 da seção 8). A substituição das linhas usa as estratégias da [seção 3](#reexecucao-e-backfill), que rodam entre `BEGIN` e `COMMIT` (o `delete+insert` no teste 8, o `insert_overwrite` no log do dbt da homologação).

<a name="reexecucao-e-backfill"></a>
## 3. Reexecução de período e backfill

Reexecutar um período, fazer backfill e fechar o mês usam **o mesmo caminho**. O período é parâmetro (`--vars` do dbt, [dbt, `var`](https://docs.getdbt.com/reference/dbt-jinja-functions/var)), e a execução sobrescreve o que refaz, como manda a [regra 1](../engineering-guidelines.md#regra-determinismo-idempotencia). Um só código, sem segundo caminho que possa divergir.

- **Sobrescrita por partição.** Cada tabela usa a estratégia incremental do dbt conforme o que refaz ([dbt, estratégias incrementais](https://docs.getdbt.com/docs/build/incremental-strategy) e [dbt, configurações do Snowflake](https://docs.getdbt.com/reference/resource-configs/snowflake-configs)). O `delete+insert` por `unique_key` apaga as linhas das chaves do resultado e insere as novas: o saldo diário por dia, o pagamento por mês do pagamento, o N1 e o N0 por mês e versão, e as dimensões de produto, parceiro e cliente pela chave delas. As de safra e de mês de referência não são incrementais, e o dbt as refaz como tabela. A `unique_key` é obrigatória: sem ela a estratégia só insere e duplica as linhas na reexecução. O `insert_overwrite` troca a tabela inteira nas que são refeitas inteiras: os dois históricos e o fato de parcela. Pelo código do dbt-adapters, o macro do `delete+insert` embrulha o DML em `BEGIN` e `COMMIT` quando o banco não é catalog-linked, e o projeto usa tabela nativa (o teste 8 da seção 8 conferiu no log do dbt que as instruções saem soltas). Ficam descartadas `merge` (não apaga a linha que sumiu e falha com chave não única) e `microbatch` (não embrulha em transação, e o [dbt-adapters#1931](https://github.com/dbt-labs/dbt-adapters/pull/1931) segue aberto).
- **Na source 1.** O parâmetro é a data de processamento. A execução grava o saldo diário do dia e refaz o histórico da data informada ao último dia processado, o pagamento do mês anterior ao da data em diante e o N1 e o N0 do mês da data em diante. O dia que grava o saldo diário e falha antes do histórico ou do pagamento é reexecutado pelo operador, mesmo com dias posteriores já processados: sem isso o histórico fica sem aquele dia e nenhum teste acusa ([camadas](./modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)). A opção `--reconstruir` de `ops/transformar-source1.sh` refaz as tabelas lendo tudo até a data informada, então uma data anterior à última processada tira delas os dias posteriores.
- **Onde a reexecução grava.** Na tabela viva, pelo mesmo caminho do dia a dia (Soda e dbt por dia do período), e não numa cópia à parte. O resultado anterior da viva se perde, então reexecutar de novo depois de uma divergência copia o resultado já refeito e passa por construção, e por isso o descarte não exige registro novo. Ao divergir, o `comparar` loga um aviso com mês, nível, contagem e soma de hash da cópia e da reexecução, no primeiro nível que diverge e sem dado pessoal. No sucesso, o descarte da cópia e a tarefa final do fechamento ficam em `skipped`, e o run termina em `success`.
- **Partição que esvazia.** O `delete` da estratégia só alcança as chaves presentes no resultado novo. Reexecutar uma data cujo resultado vem vazio deixa as linhas antigas, e não as apaga. O mesmo vale para o mês do pagamento, do N1 e do N0, e se o único pagamento de um mês muda de mês, o teste de chave única falha até um `--full-refresh`. As tabelas em `insert_overwrite` não têm esse limite, porque são trocadas inteiras.
- **Contrato do mart.** O contrato do mart do fluxo sintético fica em ODCS próprio, fora do da borda, e o `contract: enforced` do dbt sai dele ([ADR 0009](../../decisions/0009-transformar-com-dbt-core.md)). Esse mart agrega por mês de origem e status e não é o N0 do [modelo dimensional](./modelo-dimensional/modelo-dimensional-marts.md#n0).
- **Ordem na reexecução.** O Soda roda antes do dbt: o `int` tira o registro que a quarentena rejeitou por um anti-join sobre as visões de chave dela ([ADR 0009](../../decisions/0009-transformar-com-dbt-core.md)), e a carga incremental publica os bons ([guidelines, seção 2.3](../engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)). Sem a quarentena da data atualizada, o dbt publica o dado ruim sem erro, e reexecutar uma data refaz primeiro a quarentena dela.
- **Período no mês corrente ou na prévia.** A reexecução reescreve as mesmas linhas, porque a bruta é imutável e a data de processamento é parâmetro ([camadas, reexecução](./modelo-dimensional/camadas-e-modelo-temporal.md#camadas)). Nos marts da source 1, a coluna `data_corte` acompanha o último dia processado: no mês anterior ao da data informada, ela difere entre a carga incremental e a reconstrução ([marts](./modelo-dimensional/modelo-dimensional-marts.md#n1)).
- **Período que toca mês fechado.** Nunca sobrescreve a versão fechada. Gera uma versão nova, pela [revisão da seção 5](#revisao).
- **Backfill.** É a mesma reexecução com um intervalo maior. Não existe caminho próprio nem limite de "só até o mês corrente". Quem limita o alcance para trás é a retenção da bruta e a pré-condição da [seção 5.2](#limite-da-revisao).

O fluxo de falha e recuperação do [HLD, seção 5.4](../system-design-hld.md#54-falha-e-recuperação) aponta para este caminho.

<a name="mes-fechado"></a>
## 4. Mês fechado: cópia, disparo e limite de rejeitados

<a name="copia-do-mes-fechado"></a>
### 4.1 Conteúdo da cópia

A cópia do mês fechado leva **N1, N0, o par contrato e parcelas do `int` e a quarentena do mês**, cada um em prefixo próprio por nível no S3. O N1 traz o identificador substituto do cliente e o N0 não, então o acesso à cópia segue o acesso por nível ([camadas e modelo temporal](./modelo-dimensional/camadas-e-modelo-temporal.md#camadas)).

O par entra porque a [ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) pede contagem e soma de verificação por unidade de consistência, e a unidade é o par: sem ele na cópia, o teste não teria com o que comparar. A quarentena entra porque a [regra 12 das guidelines](../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena) a põe no que se reproduz no mês fechado. Ela só é copiada **depois de o papel separado eliminar o HMAC** do campo omitido ([security design, quarentena](../security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)), então a cópia guarda o registro mascarado, a regra violada, a versão da regra e, nos campos omitidos, só o motivo. O acesso ao prefixo da quarentena é o do N1, porque o registro traz o identificador substituto. A ordem do fechamento é: aplicar o limite de rejeitados ([seção 4.2](#disparo-e-limite-de-rejeitados)), eliminar o HMAC, copiar sem trava, reexecutar, eliminar o HMAC de novo, comparar e só então travar, e uma falha antes da trava apaga a cópia. O objeto fica sem proteção até a trava, e a janela cobre a reexecução e a comparação ([ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).

Os pagamentos ficam de fora, porque a bruta guarda a origem pelo prazo de retenção do [security design](../security-design/retencao-e-exclusao.md#retencao-camada-bruta).

A saída para o Parquet é por `COPY INTO <location>` direto no bucket final, um comando por nível (N1, N0, par e quarentena), sem `PARTITION BY`, com `INCLUDE_QUERY_ID = TRUE`, `HEADER = TRUE` e `DETAILED_OUTPUT = TRUE`, que devolve a contagem de linhas por arquivo ([Snowflake, `COPY INTO <location>`](https://docs.snowflake.com/en/sql-reference/sql/copy-into-location)). O bucket não tem retenção padrão: o pipeline aplica a retenção em cada objeto depois que a contagem por arquivo bate e a reexecução reproduz a cópia com diferença zero, e só publica a versão depois de conferir a retenção ([ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). Se o unload falha, o pipeline apaga os arquivos antes de travar. O comportamento do `COPY INTO` com Object Lock não está documentado 🧭 (teste 5 da seção 8).

<a name="disparo-e-limite-de-rejeitados"></a>
### 4.2 Disparo e limite de rejeitados

O time de dados dispara a DAG de fechamento com o mês de referência (o parâmetro `data`), e nenhuma etapa externa a antecede: o mês fecha quando a comparação da [seção 6](#igual-na-reproducao) dá diferença zero. A conciliação com a contabilidade é atividade da Controladoria na janela de D+4 a D+5 ([contexto de negócio, seção 8.1](../../intention/business-context.md#previa-gerencial-e-mes-fechado)) e não é etapa do pipeline.

- **Versão 1.** O disparo manual abre o fechamento do [HLD, seção 5.2](../system-design-hld.md#52-fechamento-mensal): construção do par, limite de rejeitados, eliminação do HMAC da quarentena, cópia sem trava, reexecução, nova eliminação do HMAC, comparação e trava.
- **Versão n+1.** A construção é disparada pela revisão ([seção 5](#revisao)) e passa pelo mesmo caminho.
- **Limite de rejeitados.** Vem depois da construção do par e antes de eliminar o HMAC e de copiar, e aplica o limite de cada regra ([guidelines, seção 2.3, itens 1 e 4](../engineering-guidelines.md#limite-rejeitados-efeito-incremental-e-mensal)) sobre a quarentena do mês. Acima do limite o fechamento aborta e o mês não fecha. A exceção justificada é do desenvolvedor, e a IA não a concede ([guidelines, seção 2.3](../engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)). O número de rejeitados e o limite aplicado entram no log da execução. Quem aplica o limite é a tarefa `limite_fechamento`, para um mês e uma lista de sources, sem gravar dado: ela só atualiza os metadados das tabelas externas e lê. Hoje o desenvolvedor a dispara por [roteiro](../infrastructure-design/ambientes-operacao-e-recuperacao.md#qualidade-e-limite-da-source-1), e a DAG de fechamento ainda não a chama ([seção 9](#pontos-em-aberto)).
  - **Unidade contada.** O lote é a partição de uma data de processamento, e o [tipo de carga](./sources/cargas.md#tipo-de-carga) da source diz quais contam: em `foto`, o do último dia do mês; em `delta`, todos os do mês, somados por regra. O total de um lote é a bruta mais os rejeitados.
  - <a name="medicao-exigida"></a>**Medição exigida.** A qualidade grava em `QUARENTENA.MEDICOES`, na mesma transação da quarentena, as regras que avaliou na partição, o total e o instante. O lote só conta se a medição cobre todas as regras da tabela na versão atual, com o mesmo total, e não é anterior ao arquivo mais novo da partição. Sem isso, não haver rejeitado não prova que o lote está limpo.
  - **Um aborto só.** A tarefa percorre todas as tabelas de todas as sources e aborta no fim, listando os impedimentos (lote ausente, medição que não vale, regra na quarentena que o contrato não tem) junto com as regras acima do limite. O que foi contado de uma tabela impedida também é avaliado, o que em `delta` sai marcado como "contagem parcial".
  - **Rejeitados expirados.** `rejeitados/` expira em 60 dias ([security design, quarentena](../security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)). Depois disso, o lote que tinha rejeitado passa a ter total menor que o da medição, e o mês fica impedido. Rodar a qualidade de novo tira da quarentena o CPF malformado 🧭 ([seção 9](#pontos-em-aberto)).

**Descartada:** tirar o aborto do fechamento e deixar o limite só como alerta, porque o mês fecharia com dado ruim acima do limite, e a carga incremental já tem esse efeito.

<a name="revisao"></a>
## 5. Revisão de mês fechado

A **revisão** é a versão nova de um mês já fechado. O número fechado só muda por uma versão nova, e a versão anterior continua guardada ([guidelines, seção 2.3, item 7](../engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)).

<a name="gatilho-da-revisao"></a>
### 5.1 Gatilho e motivo

O **time de dados dispara** a DAG com o período e um **motivo de lista fechada**, que vai para os metadados da versão:

1. registro da quarentena corrigido;
2. dado tardio ([cargas, dado tardio](./sources/cargas.md#dado-tardio));
3. estorno depois do fechamento ([cargas, source 1](./sources/cargas.md#ficha-source-1-pagamentos));
4. ajuste contábil depois do fechamento ([cargas, source 8](./sources/cargas.md#ficha-source-8));
5. correção de código.

A versão n+1 fica pendente e **só é publicada no registro de versões depois de passar pelo mesmo fechamento da versão 1**, com comparação de diferença zero ([seção 4.2](#disparo-e-limite-de-rejeitados)).

**Descartada:** pedido e aprovação em canal novo, porque o projeto não tem a aprovação como etapa.

<a name="limite-da-revisao"></a>
### 5.2 Limite de tempo e pré-condição

O limite de tempo da revisão é a **retenção da bruta** do [security design](../security-design/retencao-e-exclusao.md#retencao-camada-bruta), sem número novo ([ADR 0003](../../decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md)). Além do tempo, vale uma **pré-condição**: a reexecução do período, com o código e as versões fixados daquela versão, reproduz a versão anterior com diferença zero ([seção 6](#igual-na-reproducao)). Se não reproduz, a revisão para e o desenvolvedor investiga antes de seguir.

**Quarentena depois de 60 dias.** A reexecução refaz a quarentena a partir da bruta e de `rejeitados/`, que expira em 60 dias ([security design, quarentena](../security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)). Passado esse prazo, a parte da quarentena que veio de `rejeitados/` não se regenera. Nesse caso a revisão herda essa parte da cópia fechada da versão anterior, que fica travada por 5 anos e já está sem o HMAC (o HMAC está fora da soma, [seção 6](#igual-na-reproducao)), e a reexecução não a verifica: a diferença zero cobre só o que se regenera (N1, N0, o par e os registros reprovados na qualidade, que vêm da bruta) 🧭. **Descartadas:** comparar a parte herdada, que seria a cópia contra ela mesma, e estender a expiração de `rejeitados/` para 5 anos, que guardaria o HMAC além do teto de 60 dias do security design.

**Descartadas:** um número fixo de meses com exceção, e limite só por tempo. A Controladoria pode fixar um prazo menor que a retenção ([seção 9](#pontos-em-aberto)).

<a name="igual-na-reproducao"></a>
## 6. O que é "igual" no teste de reprodutibilidade

O teste compara a reexecução com a cópia por **contagem de linhas** e por **soma de verificação**, ambas por unidade de consistência ([guidelines, seção 4.5](../engineering-guidelines.md#reprodutibilidade-mes-fechado)). O que entra na soma:

- **Todas as colunas do contrato, exceto as listadas como fora do critério de igual no dicionário** ([dicionário](./sources/dicionario-das-sources.md#forma-do-dicionario)). É a mesma regra de "igual" da duplicata ([cargas, critério de igual](./sources/cargas.md#igual-e-deduplicacao)): um critério só.
- **Quarentena.** O "igual" é o registro mascarado, a regra violada e a versão da regra, sem o HMAC, que já foi eliminado antes da cópia e fica fora da soma ([security design](../security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)).
- **Um hash por linha, somado.** O hash é o SHA2 da linha, e os primeiros 64 bits dele, lidos como inteiro, são somados em `NUMBER`. A soma não depende da ordem das linhas, então a ordenação não entra no resultado. A soma é gravada na versão e comparada anos depois, e o SHA2 é padrão e se reproduz em qualquer motor. A conversão do hash em inteiro e o limite da soma foram fechados no teste 6 da [seção 8](#roteiro-ambiente-real). A serialização da linha descarta a coluna nula, então uma coluna nula e uma coluna ausente dão o mesmo hash.

**Descartadas:** só chaves e medidas, porque um atributo descritivo mudaria sem ser visto; linha completa com as colunas fora do critério de igual, porque exigiria que elas fossem determinísticas e daria falso alarme; `HASH_AGG` do Snowflake, porque tem 64 bits, não é criptográfico, não tem documentação de estabilidade entre versões e só existe nesse motor; e deixar o formato como detalhe de implementação, porque a soma gravada precisa se reproduzir depois.

<a name="fonte-faltante"></a>
## 7. Fonte faltante na prévia

A [US7](../../intention/user-stories.md) pede saber quando um fechamento está incompleto. O estado de cada source é guardado numa **tabela de controle de sources**, com uma linha por source e mês de referência:

| Coluna | Papel |
| --- | --- |
| source | a source do v1 |
| mês de referência | o mês a que o estado se refere |
| estado | `recebida`, `atrasada` ou `estimada` |
| data esperada | a data do [calendário de entrega](../../intention/business-context.md#calendario-entrega-esperado-sources) |

- **Prévia.** Uma visão sobre os marts lê a tabela e marca, em cada publicação, o que falta e o que foi estimado. A tabela fica fora do grão do N1 e do N0, porque o estado do lote não é grão de negócio, e uma linha do N0 mistura várias sources. A estimativa das sources 7 e 8 segue as regras das fichas ([source 7](./sources/cargas.md#ficha-source-7), [source 8](./sources/cargas.md#ficha-source-8)).
- **Fechamento.** O fechamento consulta a mesma tabela e só fecha com todas as sources em `recebida`.
- **Alerta.** A métrica do CloudWatch do [alerta de atraso](../system-design-hld.md#53-alerta-de-atraso) é gerada a partir da tabela, para haver uma só fonte de verdade.

**Descartadas:** coluna de estado no mart, e coluna no mart mais tabela.

<a name="roteiro-ambiente-real"></a>
## 8. Roteiro dos testes em ambiente real

A IA escreve os testes, e o desenvolvedor os roda no ambiente real, com dado sintético de semente fixa ([guidelines, seção 4.5](../engineering-guidelines.md#reprodutibilidade-mes-fechado)). A IA também pode rodá-los na homologação, nos termos da [matriz de ação por ambiente](../engineering-guidelines.md#limites-da-ia), e não os roda na produção. A coluna "Resultado" traz a resposta dos testes 1 a 4 e 6 a 9, rodados na homologação.

| # | Teste | Resultado esperado | Decide | Resultado |
| --- | --- | --- | --- | --- |
| 1 | Confirmar o isolamento `READ COMMITTED` e a visibilidade entre sessões: uma sessão grava sem commit e outra lê, antes e depois do `COMMIT` | a outra sessão só vê o dado depois do `COMMIT`, e cada instrução vê o que estava commitado quando começou | o isolamento e o alerta da [seção 2.1](#ponto-unico-de-leitura) | `READ COMMITTED` confirmado: o leitor vê 0 linhas antes do `COMMIT` e 1 depois, e na mesma transação cada instrução vê o que estava commitado quando começou. |
| 2 | Para cada candidata (A e B), forçar uma falha entre a gravação do contrato e a das parcelas, e ler com outro leitor | nenhum estado parcial visível ao leitor, e o banco desfaz o par sozinho | a candidata da [seção 2.2](#gravacao-atomica) | Nenhum estado parcial nas duas candidatas: com a falha forçada, o leitor viu `(0, 0)` no procedimento e no script `begin/commit`, e o banco desfez o par. |
| 3 | Publicar com `SWAP` de esquema com um leitor concorrente, e gravar o par por post-hook do modelo do contrato | o leitor vê estado inexistente ou parcial com o `SWAP`, e o hook grava em autocommit | a exclusão das candidatas C e E | O `SWAP` não reproduziu o problema esperado (contagens `[1, 2]`, sem leitura com erro), e a exclusão da C segue pela falta de documentação. O post-hook em autocommit deixa o par parcial visível (`(v2, v1)` e depois `(v2, v2)`). |
| 4 | Ler contrato e parcelas na mesma query e na mesma transação, e confirmar que o registro de versões esconde a versão pendente | o leitor nunca vê a versão pendente | o ponto único de leitura ([seção 2.1](#ponto-unico-de-leitura)) | O registro de versões esconde a versão pendente até a publicação. Duas instruções na mesma transação do leitor podem misturar versões, então o ponto único de leitura exige uma só query. |
| 5 | `COPY INTO <location>` de N1, N0, do par e da quarentena (com o HMAC já eliminado) para Parquet, por prefixo, com `DETAILED_OUTPUT = TRUE`, com e sem Object Lock, com a retenção por objeto aplicada depois da conferência, com a limpeza de um unload falho e dentro de bloco de transação | arquivos, contagem por arquivo e retenção por prefixo conferem | a cópia da [seção 4.1](#copia-do-mes-fechado) | Respondido na T5, sem mudança nesta rodada. |
| 6 | Reexecutar um período e comparar contagem e soma de hash (SHA2 por linha, primeiros 64 bits como inteiro, soma em `NUMBER`) com a versão fechada, incluindo a quarentena, um caso de revisão e um caso em que a reprodução falha. Fechar também a conversão do hash em inteiro e o limite da soma | diferença zero na reprodução, e parada quando ela falha | a regra "igual" ([seção 6](#igual-na-reproducao)) e o limite da [seção 5.2](#limite-da-revisao) | A soma em SQL bateu com o cálculo independente em Python. A conversão hexadecimal com `TO_NUMBER`, a serialização de `OBJECT_CONSTRUCT(*)` e a soma em `NUMBER(38)` se confirmaram, e a ordem física das colunas não muda o hash. A coluna nula some da serialização. A cópia idêntica dá diferença zero, e a revisão de uma linha e a perda de uma linha divergem. O fechamento de um mês sintético parcial (17 de 28 dias) deu diferença zero, e o caso em que a reprodução falha aborta a trava e descarta a cópia. |
| 7 | Executar `TRUNCATE` e `CREATE OR REPLACE` dentro de uma transação, forçar `ROLLBACK` e ler de outra sessão | registrar se cada um faz commit implícito ou se o `ROLLBACK` o desfaz | a substituição do período na [seção 2.2](#gravacao-atomica) | `TRUNCATE` dentro da transação é desfeito pelo `ROLLBACK`. `CREATE OR REPLACE` comita o que veio antes e não é desfeito. |
| 8 | Compilar um modelo incremental `delete+insert` com `unique_key` e inspecionar o SQL, e forçar uma falha entre o `delete` e o `insert` | o SQL traz `begin;` e `commit;` em volta do par, e a falha deixa o período como estava | a sobrescrita da [seção 3](#reexecucao-e-backfill) | O dbt envia `BEGIN`, o `delete`, o `insert` e `COMMIT` como instruções soltas. A falha entre o `delete` e o `insert` deixa o período como estava. |
| 9 | Gravar o par num procedimento armazenado, com direitos do dono e com direitos de quem chama, e com DDL dentro do bloco | o `ROLLBACK` desfaz o par nos dois modos, ou o teste registra qual modo falha e qual DDL comita | a candidata A da [seção 2.2](#gravacao-atomica) | O `ROLLBACK` desfaz o par nos modos `OWNER` e `CALLER`. `CREATE TABLE` dentro do bloco comita o que veio antes. No modo `CALLER` o procedimento herda os direitos dos papéis secundários da sessão, e só `USE SECONDARY ROLES NONE` os tira. |

<a name="pontos-em-aberto"></a>
## 9. Premissas e pontos em aberto

A linha com 🧭 é premissa do projeto, não validada, com o gatilho que a reabre. As demais são pontos em aberto.

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-02-gravacao-atomica-par"></a>Substituído pelo [`ti-34`](#ti-34-gravacao-atomica-do-par): mecanismo de gravação atômica do par no `int` | desenvolvedor | testes 2, 3, 7 e 9 da seção 8 |
| <a name="ti-01-isolamento-redshift"></a>Substituído pelo [`ti-25`](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-25-isolamento-e-transacao) da ADR 0017: isolamento padrão e transação entre tabelas no Snowflake. O teste dele está no teste 1 da seção 8 e no [`ti-34`](#ti-34-gravacao-atomica-do-par) | desenvolvedor | teste 1 da seção 8, na conta real |
| <a name="ti-03-run-operation-call-troca-esquema"></a>Substituído pelo [`ti-34`](#ti-34-gravacao-atomica-do-par): `run_operation`, `CALL` em post-hook e troca de esquema, agora `SWAP` | desenvolvedor | testes 2 e 3 da seção 8 |
| <a name="ti-34-gravacao-atomica-do-par"></a>Fechado em 2026-12-29: mecanismo de gravação do par no Snowflake, que fecha os pontos `ti-02` e `ti-03` e o teste de transação do `ti-25`: (a) o procedimento armazenado e o `ROLLBACK` na exceção; (b) direitos do dono ou de quem chama dentro da transação; (c) `TRUNCATE` e `CREATE OR REPLACE` dentro de transação; (d) o `SWAP` de esquema com leitor concorrente; (e) o `begin;` no SQL compilado do `delete+insert`. Os testes 2, 3 e 7 a 9 responderam (a) a (e) na homologação, verificados até 2026-12-06 (seção 8). A escolha foi não usar transação sobre os dois modelos: o par é protegido pela ordem do dbt e por teste ([seção 2.2](#gravacao-atomica)) | desenvolvedor | fechado |
| 🧭 Até a Controladoria fixar o prazo mínimo para aceitar uma revisão, o limite é a retenção da bruta, de 5 anos ([ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)) | Controladoria | a Controladoria fixar o prazo |
| O limite de rejeitados do fechamento ainda não é um passo da DAG de fechamento ([seção 4.2](#disparo-e-limite-de-rejeitados)). A lista de sources é parâmetro livre, então a source omitida não impede o mês, e uma carga em `delta` fecha um mês ainda em curso | desenvolvedor | implementar o passo, antes de usar o fechamento fora do domínio sintético |
| 🧭 A exceção justificada no fechamento ([guidelines, seção 2.3](../engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)) não tem como ser registrada na tarefa do limite ([seção 4.2](#disparo-e-limite-de-rejeitados)) | desenvolvedor | implementar o passo na DAG de fechamento |
| 🧭 O mês cujos rejeitados expiraram fica impedido ([seção 4.2](#disparo-e-limite-de-rejeitados)), inclusive na versão nova da revisão, que passa pelo mesmo fechamento | desenvolvedor | antes de implementar a revisão |
| 🧭 Na revisão depois de 60 dias, a parte da quarentena que veio de `rejeitados/` é lida da cópia fechada da versão anterior ([seção 5.2](#limite-da-revisao)) | desenvolvedor | antes de implementar a revisão |
| 🧭 A leitura do prefixo do N1 é por papel, e as versões antigas do mês fechado ficam só no S3, com o Snowflake guardando a vigente | Controladoria e desenvolvedor | antes de implementar o `COPY INTO` |
| <a name="ti-04-unload-object-lock"></a>Substituído pelo [`ti-33`](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#ti-33-saida-do-mes-fechado) da ADR 0011: `COPY INTO` com Object Lock, retenção por objeto, `DeleteObject`, unload falho e unload dentro de bloco de transação | desenvolvedor | teste 5 da seção 8 |

Os pontos herdados seguem nos documentos donos: a aplicação do resultado do teste de `check_cols` e o custo de reler a bruta em [camadas e modelo temporal](./modelo-dimensional/camadas-e-modelo-temporal.md#pontos-em-aberto), e a premissa da marca `tardio` em [cargas](./sources/cargas.md#pontos-em-aberto).

<a name="fontes"></a>
## 10. Fontes

1. Snowflake: [transações](https://docs.snowflake.com/en/sql-reference/transactions), [procedimentos armazenados](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-usage) e [`COPY INTO <location>`](https://docs.snowflake.com/en/sql-reference/sql/copy-into-location): isolamento `READ COMMITTED`, transação multitabela, `BEGIN`, `COMMIT` e `ROLLBACK` em procedimento, e contagem por arquivo no unload. Lidas no texto. Direitos do dono ou de quem chama dentro da transação não estão documentados.
2. dbt Labs: [hooks](https://docs.getdbt.com/reference/resource-configs/pre-hook-post-hook), [`var`](https://docs.getdbt.com/reference/dbt-jinja-functions/var), [estratégias incrementais](https://docs.getdbt.com/docs/build/incremental-strategy) e [configurações do Snowflake](https://docs.getdbt.com/reference/resource-configs/snowflake-configs): transação do modelo, passagem do período e estratégias suportadas. As duas últimas páginas foram lidas no texto. O embrulho `begin;` … `commit;` do `delete+insert` vem do código do dbt-adapters, devolvido por um modelo menor, sem garantia byte a byte.
3. dbt-adapters, [issue #388](https://github.com/dbt-labs/dbt-adapters/issues/388), PR [#887](https://github.com/dbt-labs/dbt-adapters/pull/887) (transação no dbt-snowflake) e PR [#1931](https://github.com/dbt-labs/dbt-adapters/pull/1931) (`microbatch` sem embrulho): relatos de comportamento, não documentação oficial.
