---
Status: Em vigor
Versão: 1.5
Atualizado em: 2026-11-02
---

# Low-level design (LLD) de dados do pipeline v1

> **Escopo:** define como o dado é organizado entre a camada bruta e o consumo: as camadas e quem escreve em cada uma, o modelo temporal (eixos de tempo, histórico e junção temporal) e o grão dos marts. Detalha o que o [HLD](../system-design-hld.md) deixou no nível de contêineres e não repete as decisões das ADRs: cita-as por link. Explica e especifica, e não escolhe ferramenta. A terminologia segue o [glossário](../../glossario.md).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- as camadas, o que cada uma guarda, se muda, a chave, o grão e quem escreve ([seção 3](#camadas));
- o modelo temporal: eixos de tempo, derivação do histórico, junção temporal e o roteiro do teste de `check_cols` ([seção 4](#modelo-temporal));
- o grão, as chaves e as medidas dos marts N0 e N1, para atender K3 e K6 ([seção 5](#marts-e-grao)).

**Não-metas:**

- Não escolhe ferramenta nem reabre ADR: motor, formato, orquestração e qualidade já estão decididos nas [ADRs 0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0009](../../decisions/0009-transformar-com-dbt-core-no-redshift.md), [0010](../../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) e [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md).
- Não copia valor de ADR, do security design nem da matriz de custo: aponta para o dono do fato.
- Não define a ficha de cada source, a carga nem o dado tardio: esses temas estão em [cargas e defeitos por source](./sources/cargas.md).
- Não define o contrato de dados nem as colunas que ele exige: esses temas estão no [contrato por source](./sources/contrato-por-source.md).
- Não define a unidade de consistência (a atomicidade entre contrato e parcelas) nem o fechamento mensal: esses temas estão em [consistência e mês fechado](./consistencia-mes-fechado.md).

<a name="gatilho-de-divisao"></a>
## 2. Gatilho de divisão

O LLD já é uma pasta de documentos por tema, e o critério para dividir um documento está no [índice do LLD](./README.md#gatilho-de-divisao).

<a name="camadas"></a>
## 3. Camadas

O dado passa por seis camadas, da entrada ao consumo, mais o mês fechado. A **camada tratada** do [glossário](../../glossario.md) se divide em duas: `stg` e `int`. O `stg` e o `int` não existem nas ADRs nem no HLD, e este documento os define.

![Camadas do pipeline: as sources alimentam a camada bruta no S3 pela função de extração e pelo dlt. Do Redshift Serverless, a camada tratada (stg e int, escritos pelo dbt) lê a bruta por tabela externa, o mart N1 sai do int e o N0 sai do N1. O Soda Core envia os registros reprovados da bruta para a quarentena, em um esquema próprio do Redshift. Da camada tratada, o UNLOAD grava o mês fechado em Parquet imutável no S3, e o consumo no Power BI e no Excel lê por nível.](../../assets/svg/lld-camadas.svg)

*Camadas e as ferramentas que escrevem em cada uma: extração e dlt na bruta, Soda Core na quarentena, dbt em `stg`, `int` e marts, `UNLOAD` no mês fechado. Dentro do Redshift, as setas entre `stg`, `int` e marts são transformações do dbt. A linha tracejada é a cópia imutável. Fonte editável: [`lld-camadas.drawio`](../../assets/drawio/lld-camadas.drawio).*

| Camada | Guarda | Muda? | Chave | Grão | Quem escreve | Decisão |
| --- | --- | --- | --- | --- | --- | --- |
| Bruta | dado de cada source como chegou, já mascarado, em Parquet | não: a partição nunca é reescrita | source, banco (na source 1), tabela e data de processamento da partição | um snapshot diário da tabela da source, por partição: completo, ou da janela, nos pagamentos ([cargas](./sources/cargas.md#ficha-source-1-pagamentos)) | função de extração e dlt | [ADR 0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [ADR 0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) |
| Quarentena | registro rejeitado por violação de qualidade, já mascarado, com a regra violada e a versão da regra | só recebe inserção | registro rejeitado, regra violada e data de processamento | um registro rejeitado por regra violada | Soda Core, em esquema próprio do Redshift, com permissão só de inserção; um papel separado elimina o HMAC no fechamento | [ADR 0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |
| `stg` | view 1:1 sobre a tabela externa da bruta, só com tipagem e nomes | não guarda estado: reflete a bruta | a da bruta | o da bruta | dbt | este documento |
| `int` | quatro históricos versionados (contrato, parcela, acordo e proposta) e cinco fatos atômicos (saldo diário, pagamento, parcela, consulta e registro de cobrança) | o histórico é descartável e se reconstrói da bruta ([seção 4.2](#scd2-derivado)); o fato atômico segue a bruta | chave de versão no histórico; chave natural do evento no fato atômico | uma linha por versão no histórico; uma linha por evento no fato atômico | dbt | este documento, as tabelas em [modelo dimensional](./modelo-dimensional/modelo-dimensional-intermediate.md#int), [ADR 0009](../../decisions/0009-transformar-com-dbt-core-no-redshift.md) |
| N1 | medidas por contrato e mês, com identificador substituto do cliente | recalculado a cada carga no mês corrente (provisório); o mês fechado não muda | contrato, mês de referência e versão da publicação | um contrato em um mês de referência ([seção 5](#marts-e-grao)) | dbt | [ADR 0010](../../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) |
| N0 | medidas agregadas, sem dado pessoal, derivadas do N1 e do rateio dos fatos próprios | igual ao N1 | mês de referência, safra, produto, parceiro e versão da publicação | uma combinação de mês, safra, produto e parceiro ([seção 5](#marts-e-grao)) | dbt | [ADR 0010](../../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) |
| Mês fechado | cópia em Parquet, por versão, a partir da camada tratada: N1, N0, o par contrato e parcelas do `int` e a quarentena do mês ([consistência e mês fechado](./consistencia-mes-fechado.md#copia-do-mes-fechado)) | não: uma versão nova nasce de correção, nunca de sobrescrita | mês de referência e número da versão | o das tabelas publicadas do mês | `UNLOAD` | [ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) |

**O `int` guarda o fato atômico.** O saldo diário, o pagamento, a parcela, a consulta e o registro de cobrança ficam no `int` no grão em que acontecem. O N1 é um resumo por mês e se reconstrói a partir deles, de modo que uma pergunta nova ou uma revisão de regra nunca depende de dado que o N1 já descartou.

**Quem não escreve.** O dbt não escreve na bruta, na quarentena nem no mês fechado. O Soda Core não escreve em `stg`, `int` nem nos marts. A fronteira de cada escritor segue a regra de que a regra de negócio é lógica pura, com leitura e escrita nas bordas ([engineering guidelines, regra 2](../engineering-guidelines.md#regra-transformacao-separada-de-es)).

**Reexecução.** O `stg` e o `int` leem a bruta por partição, e a data de processamento é parâmetro ([regra 1](../engineering-guidelines.md#regra-determinismo-idempotencia)). Reexecutar uma data com o mesmo código reescreve as mesmas linhas.

<a name="modelo-temporal"></a>
## 4. Modelo temporal

<a name="eixos-de-tempo"></a>
### 4.1 Eixos de tempo

Toda versão de contrato, de parcela, de acordo ou de proposta tem dois eixos de tempo:

- **Tempo válido:** o intervalo semiaberto `[valid_from, valid_to)` em que a versão vale no negócio. A linha corrente usa a sentinela `9999-12-31` em `valid_to`, e não `NULL`, para que a junção temporal não precise tratar nulo.
- **Processamento de origem:** a coluna `processamento_origem`, a data de processamento da partição bruta em que a versão apareceu pela primeira vez. É o rastro que a user story de reconstrução do mês fechado (US3, em [user stories](../../intention/user-stories.md)) pede para as sources 1 e 8, que reescrevem o passado ([contexto de negócio, comportamento das sources](../../intention/business-context.md#72-comportamento-das-sources-do-v1-)).

Não há bitemporal completo. O gatilho para migrar é a Controladoria passar a pedir "o que sabíamos em tal data". Enquanto isso, a pergunta "o que sabíamos" se responde pelo corte de conhecimento ([seção 4.4](#join-temporal)).

<a name="scd2-derivado"></a>
### 4.2 Histórico derivado dos snapshots diários

O histórico (SCD Type 2) de contratos, parcelas, acordos e propostas é um modelo do `int`, derivado dos snapshots diários da camada bruta, que é imutável e tem prazo de guarda definido no [security design](../security-design.md#retencao-camada-bruta). O modelo compara cada dia com o anterior, por chave natural, e fecha os intervalos pela diferença entre os dois, como na figura abaixo, que mostra quais casos gravam no histórico do `int`. A tabela do histórico é descartável: se for apagada, o mesmo modelo a reconstrói da bruta e dá o mesmo resultado.

O motivo da escolha: o snapshot do dbt guarda o histórico só na própria tabela, e a documentação do dbt não prevê reconstruí-lo a partir da fonte. Isso conflita com a reconstrução de um mês fechado (US3). A [ADR 0009](../../decisions/0009-transformar-com-dbt-core-no-redshift.md) registra a decisão.

![Árvore de decisão da derivação do histórico: a chave natural, comparada entre o dia anterior e o dia do processamento, leva a quatro casos. Só no dia anterior fecha a versão, só no dia do processamento abre a primeira versão, e nos dois dias depende de alguma coluna que abre versão ter mudado: se não mudou, mantém a versão corrente sem gravar, e se mudou, fecha a anterior e abre a nova. Os três casos que gravam alimentam o histórico no int.](../../assets/svg/lld-historico-derivado.svg)

*Derivação do histórico a cada dia. Os casos em laranja gravam no histórico do `int`, e o verde-claro não grava. Fonte editável: [`lld-historico-derivado.drawio`](../../assets/drawio/lld-historico-derivado.drawio).*

**Colunas que abrem versão.** Só a mudança de uma coluna descritiva abre uma versão nova (as candidatas a Tipo 2, o mesmo papel do `check_cols`). Uma medida que varia todo dia, como o saldo e o valor atualizado, fica fora: ela vai para o fato, e não para a dimensão. Sem essa separação, o modelo gera uma versão por contrato por dia.

As colunas de cada entidade que abrem versão estão no [modelo dimensional](./modelo-dimensional/modelo-dimensional-intermediate.md#colunas-que-abrem-versao), que é o dono da lista. O `check_cols` do [roteiro do teste](#roteiro-check-cols) usa essa mesma lista.

**Chave de versão.** Cada versão tem uma **chave de versão**, a chave por linha do histórico. Ela não é o **identificador substituto** do cliente, que é o valor aleatório ligado ao CPF por razão de proteção de dado pessoal ([glossário](../../glossario.md)). O histórico é sempre ligado à chave natural da source pelo identificador do contrato ou da parcela.

**Origem de `valid_from`.** Quando a source informa a data de início de vigência da versão, `valid_from` usa essa data. Quando não informa, usa a data de processamento em que a versão apareceu, e as duas colunas coincidem. A escolha por source fica na [ficha de cada source](./sources/cargas.md#fichas).

<a name="historico-da-parcela"></a>
### 4.3 Histórico da parcela

O histórico da parcela é uma **tabela de estado versionada**: cada mudança de situação, vencimento ou valor devido abre uma versão, no mesmo modelo de 4.2, e a tabela diz qual era a situação em cada intervalo.

Não é uma dimensão Tipo 2: a parcela não é um atributo descritivo que classifica um fato, é uma entidade com ciclo de vida própria, e o pagamento é o fato que a referencia. Também não é um accumulating snapshot: esse tipo guarda uma linha por processo e a sobrescreve a cada marco (vencimento, pagamento, baixa), e a sobrescrita apaga o histórico que a US3 exige reconstruir ([Kimball Group, accumulating snapshot](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/accumulating-snapshot-fact-table/)).

<a name="join-temporal"></a>
### 4.4 Junção temporal

Uma regra só vale para a prévia gerencial, a carga diária e o mês fechado: a versão que vale na data do evento, conhecida até o **corte**.

```sql
-- versão válida na data do evento, conhecida até o corte
-- id_natural é (banco, ID) na source 1 e a chave natural da ficha nas demais
select e.*, v.chave_de_versao
from evento e
join historico v
  on  v.id_natural = e.id_natural
  and v.valid_from <= e.data_evento
  and e.data_evento <  v.valid_to
  and v.processamento_origem <= :corte
```

- **O corte é parâmetro** ([regra 1](../engineering-guidelines.md#regra-determinismo-idempotencia)): a data de processamento na carga diária e a data de fechamento no mês fechado. Reexecutar com o mesmo corte dá o mesmo número.
- **Uma revisão é uma execução com corte posterior**, gravada como versão nova do mês, sem sobrescrever a anterior ([ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md), [guidelines, seção 2.3, item 7](../engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)).
- **O corte de conhecimento é decisão deste projeto.** Ele se apoia no desenho bitemporal descrito por Fowler ([Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html)). O Kimball Group cobre a data efetiva da versão, e não o corte, e por isso não é a base dessa parte.
- **Data que escolhe a versão.** Os fatos atômicos do `int` que se ligam a um histórico (o pagamento, que guarda a versão do contrato, e a parcela, que guarda a versão da parcela) usam a versão da data do próprio evento. Os demais (saldo diário, consulta e registro de cobrança) não guardam chave de versão, como mostra o [modelo dimensional](./modelo-dimensional/modelo-dimensional-intermediate.md#int-fatos). No N1, a versão dos atributos da linha é a vigente no último dia do mês de referência e, no mês corrente, na data de processamento. Cada linha do N1 carrega, então, uma só versão por atributo.

![Árvore de decisão da junção temporal: a versão do histórico é avaliada contra a data do evento e o corte. Se processamento_origem é maior que o corte, a versão é descartada por ainda não ser conhecida. Se é menor ou igual, a versão só é escolhida quando valid_from é menor ou igual ao evento e o evento é menor que valid_to; caso contrário, é descartada.](../../assets/svg/lld-juncao-temporal.svg)

*Escolha da versão na junção temporal. A folha verde é a versão escolhida, e as cinzas são descartadas. No N1, a data do evento é o último dia do mês de referência. Fonte editável: [`lld-juncao-temporal.drawio`](../../assets/drawio/lld-juncao-temporal.drawio).*

**Mudança retroativa e corte anterior.** Quando uma source muda o passado, a versão anterior é fechada com `valid_to` igual ao início da nova. Uma consulta com corte anterior ao dia em que a mudança apareceu enxerga a versão anterior já fechada, e o evento do intervalo retroativo não acha versão. Esse caso é coberto pelo teste da [seção 4.5](#roteiro-check-cols), e a decisão fica em aberto ([seção 6](#pontos-em-aberto)).

<a name="roteiro-check-cols"></a>
### 4.5 Roteiro do teste de `check_cols` em tabela nativa

**Objetivo.** Comparar o histórico derivado de 4.2 com o snapshot do dbt (`strategy: check`, `check_cols`) em tabela nativa do Redshift Serverless. O resultado confirma a escolha de 4.2 ou fixa o plano de volta ao snapshot do dbt, que é a opção descartada na [ADR 0009](../../decisions/0009-transformar-com-dbt-core-no-redshift.md).

**Quem faz.** A IA escreve este roteiro e a fixture. O desenvolvedor roda o teste no ambiente real, e a IA nunca executa em source nem em destino real.

**Dado.** Sintético, com semente fixa (fixture), nunca dado real. A fixture cobre, por contrato, N dias de snapshots com estes casos:

1. contrato sem mudança;
2. mudança de uma coluna que abre versão;
3. mudança só de uma medida diária (saldo), que não pode abrir versão;
4. renegociação que reescreve o contrato mantendo o ID;
5. mudança retroativa de status, descoberta depois;
6. contrato que some da source e volta.

![Árvore de decisão do roteiro do teste de check_cols: a fixture sintética leva a quatro ramos. Nos casos 1 a 4 e 6, se o snapshot do dbt e o histórico derivado têm as mesmas versões e intervalos, o teste passa; senão, falha e vira ponto em aberto. Na reconstrução, se apagar a tabela e refazer da fixture dá o mesmo resultado, passa; senão, falha e o histórico volta ao snapshot do dbt. No caso 5, anota-se se a consulta com corte anterior à mudança deixa o evento sem versão. A medição registra linhas lidas, tempo e custo em RPU-hora.](../../assets/svg/lld-roteiro-check-cols.svg)

*Critério de resultado do teste. Verde passa, vermelho falha e amarelo só registra. Fonte editável: [`lld-roteiro-check-cols.drawio`](../../assets/drawio/lld-roteiro-check-cols.drawio).*

**Passos.**

1. Gerar a fixture com a semente fixa e carregá-la como partições da bruta de teste.
2. Rodar o snapshot do dbt com `check_cols` igual à lista de colunas que abrem versão ([seção 4.2](#scd2-derivado)), em tabela nativa, com `invalidate_hard_deletes` ligado para o caso 6. Como o snapshot do dbt marca `dbt_valid_from` com o instante da execução, rodar uma vez por dia da fixture, com a data de processamento como parâmetro, e comparar `valid_from` só depois disso.
3. Rodar o modelo derivado sobre as mesmas partições.
4. Comparar as duas tabelas por chave natural, `valid_from` e `valid_to`.
5. Apagar a tabela do histórico derivado, reconstruir da fixture e comparar com o resultado do passo 3.
6. No caso 5, consultar com corte anterior ao dia da mudança e anotar se a versão anterior, já fechada, deixa o evento sem versão.
7. Registrar tempo, linhas lidas e custo em RPU-hora.

**Passa.** Diferença vazia nos casos 1 a 4 e 6 (a lista de colunas que abrem versão vale para os dois). A reconstrução do passo 5 dá o mesmo resultado, e o caso 3 não abre versão.

**Falha e plano de volta.** O que falhar vira ponto em aberto com o resultado anexado. Se o modelo derivado não reconstruir a bruta com o mesmo resultado, o histórico passa a ser o snapshot do dbt com a bruta como cópia de segurança, e a [ADR 0009](../../decisions/0009-transformar-com-dbt-core-no-redshift.md) é revista. Se o `check_cols` não funcionar em tabela nativa do `dbt-redshift`, o resultado é registrado como ponto em aberto e o histórico segue pelo modelo derivado, que não depende dele.

<a name="marts-e-grao"></a>
## 5. Marts e grão

O **grão** de uma tabela de fato é o que uma linha representa, definido antes das dimensões e das medidas ([Kimball Group, grão](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/grain/)). Os dois marts seguem a convenção de um esquema por nível da [ADR 0010](../../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), e o N0 é derivado do N1.

- **N1:** uma linha por **contrato e mês de referência**. É um periodic snapshot: o grão é o período, e a tabela é densa, com uma linha por contrato da população do mês, tenha ou não movimento. Não é um grão atômico: o fato atômico fica no `int` ([seção 3](#camadas)).
- **N0:** uma linha por **mês de referência, safra, produto e parceiro**, com a **versão da publicação**: a prévia gerencial e as versões numeradas do mês fechado (v1, v2 e seguintes, como na [ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). Derivado do N1 por soma, mais o funding e o contábil rateados dos fatos próprios ([modelo dimensional](./modelo-dimensional/modelo-dimensional-marts.md#n0)).

O mês corrente é provisório e recalculado a cada carga. O mês fechado é uma versão de publicação, e o N1 e o N0 compartilham a mesma versão, para o teste de soma valer. A versão entra na chave dos dois marts, então a prévia e o mês fechado do mesmo mês convivem no Redshift, e todo consumo filtra a versão.

![Grão dos marts no Redshift Serverless: na camada tratada, o fato próprio (funding da source 7 e contábil da source 8), os fatos atômicos do int (saldo, pagamento, parcela, consulta e cobrança) e os históricos (contrato, parcela, acordo e proposta). Nos marts, o N1 (um contrato em um mês de referência) resume os fatos atômicos e o histórico por contrato e mês, e o N0 (um mês, safra, produto e parceiro, por versão) soma o N1 e recebe o fato próprio por rateio. Produto e parceiro são dimensões conformadas entre o N1 e o N0.](../../assets/svg/lld-grao-dos-marts.svg)

*Grão dos marts. Seta é a transformação do dbt, e a linha pontilhada é a dimensão conformada. Fonte editável: [`lld-grao-dos-marts.drawio`](../../assets/drawio/lld-grao-dos-marts.drawio).*

### 5.1 População do N1 em cada mês

O denominador do K6 é a população do N1. Um contrato tem linha em um mês de referência se alguma versão sua tem intervalo que toca o mês. Isso inclui:

- os contratos **ativos** em algum dia do mês;
- os contratos **encerrados** no mês: têm linha no mês do encerramento e deixam de ter nos seguintes;
- os contratos **cedidos** (a source 7 traz o contrato cedido que continua sendo cobrado): têm linha enquanto a source 1 os trouxer, com a marca de cessão (`cedido` no [N1](./modelo-dimensional/modelo-dimensional-marts.md#n1-contrato-mes)).

<a name="dimensoes"></a>
### 5.2 Dimensões

| Dimensão | Onde vive | Observação |
| --- | --- | --- |
| Contrato | `int` (histórico, Tipo 2) | uma linha por versão; as colunas que abrem versão estão no [modelo dimensional](./modelo-dimensional/modelo-dimensional-intermediate.md#colunas-que-abrem-versao) |
| Cliente | só no N1 | identificador substituto; o N0 não tem cliente |
| Produto | N1 e N0 | conformada: mesmos nomes e domínios nos dois marts ([Kimball Group, dimensão conformada](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/conformed-dimension/)) |
| Parceiro | N1 e N0 | conformada, como o produto |
| Safra | N1 e N0 | atributo derivado do mês de origem do contrato, em tabela própria ([modelo dimensional](./modelo-dimensional/modelo-dimensional-marts.md#dim-safra)) |
| Mês de referência | N1 e N0 | dimensão de data |

<a name="medidas-e-aditividade"></a>
### 5.3 Medidas e aditividade

A lista final das medidas, com a coluna de que cada uma nasce e a aditividade de cada uma, está no [modelo dimensional](./modelo-dimensional/modelo-dimensional-marts.md#medidas). A aditividade decide como cada medida se soma ([Kimball Group, aditividade](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/)): a aditiva soma entre contratos e entre meses, a semiaditiva soma entre contratos e não entre meses, e o percentual não é aditivo e fica só no consumo, com o numerador e o denominador guardados.

O teste "a soma do N0 é igual à soma do N1" ([ADR 0010](../../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)) vale só para medida aditiva que existe nos dois marts. Para a semiaditiva, vale dentro de um mesmo mês.

<a name="custo-de-outro-grao"></a>
### 5.4 Custo de outro grão

O N1 só recebe medida atribuível ao contrato por mês. Um custo de grão mais agregado, como o funding da source 7 por fundo e o contábil da source 8 por conta, não se mistura na mesma tabela: entra no N0 por fato próprio, com as dimensões conformadas ([seção 5.2](#dimensoes)). O [modelo dimensional](./modelo-dimensional/modelo-dimensional-marts.md#rateio) fecha o rateio desses custos até as combinações de safra, produto e parceiro do N0, e o custo sem contrato vai para a linha "não informado".

<a name="pontos-em-aberto"></a>
## 6. Pontos em aberto

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| Custo e viabilidade de reler a bruta por tabela externa a cada derivação do `int` (registro de partições, suporte do dbt a source externa no Redshift, preço por volume em São Paulo). Como os snapshots diários são quase todo o volume da bruta (premissa de volume do contexto de negócio), a releitura precisa ser incremental por partição. | desenvolvedor | teste no ambiente real, antes da implementação do `int` |
| Medição de custo e desempenho da camada tratada e dos marts (RPU-hora, latência, capacidade), que o LLD não faz | desenvolvedor | implementação, contra os gatilhos da [ADR 0010](../../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) |
| Migração para o bitemporal completo | Controladoria | a Controladoria pedir "o que sabíamos em tal data" |
| Mudança retroativa e corte anterior: se o teste da [seção 4.5](#roteiro-check-cols) mostrar evento sem versão, o `valid_to` passa a ser calculado na consulta, entre as versões conhecidas no corte | desenvolvedor | resultado do teste da seção 4.5 |
| Se o contrato cedido entra no denominador do K6 (hoje entra, com a marca de cessão) | Risco | revisão do N1 na implementação |

O acesso à cópia do mês fechado por nível e o destino das versões antigas estão nos [pontos em aberto de consistência e mês fechado](./consistencia-mes-fechado.md#pontos-em-aberto). A origem de `valid_from` por source é ponto em aberto de [cargas](./sources/cargas.md#pontos-em-aberto), e os pontos em aberto do rateio e das medidas estão no [modelo dimensional dos marts](./modelo-dimensional/modelo-dimensional-marts.md#pontos-em-aberto).

<a name="fontes"></a>
## 7. Fontes

1. Kimball Group, técnicas de modelagem dimensional: [grão](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/grain/), [periodic snapshot](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/periodic-snapshot-fact-table/), [accumulating snapshot](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/accumulating-snapshot-fact-table/), [aditividade](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/), [Type 2](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-2/), [late arriving fact](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/late-arriving-fact/) e [dimensão conformada](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/conformed-dimension/). Páginas lidas em 2026-10-23; os livros não foram lidos.
2. Martin Fowler, [Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html): base do corte de conhecimento.
3. dbt Labs, [documentação sobre snapshots](https://docs.getdbt.com/docs/build/snapshots): o histórico do snapshot vive na própria tabela.
