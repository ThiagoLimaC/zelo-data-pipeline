---
Status: Em vigor
Versão: 1.6
Atualizado em: 2026-12-29
---

# Low-level design (LLD) do modelo dimensional dos marts: dimensões, N1, N0, medidas e rateio

> **Escopo:** define, no nível lógico, as dimensões, os marts N1 e N0, a lista final das medidas com a aditividade de cada uma e o rateio dos custos de grão mais agregado. Cada tabela traz grão, chaves, colunas, tipos, `papel_de_negocio`, `regras_de_negocio`, `origem` e, nas medidas, `aditividade`. É o dono da lista final das medidas e das dimensões. O `int`, os fatos próprios e a lista das colunas que abrem versão estão no [modelo dimensional do `int`](./modelo-dimensional-intermediate.md), que também define a [forma da ficha e da tabela de colunas](./modelo-dimensional-intermediate.md#forma-do-modelo). A matriz de rastreabilidade de K2 a K6 liga cada indicador à coluna do N0 e do `int` de que nasce. 🧭 marca premissa deste documento, listada nas [premissas e pontos em aberto](#pontos-em-aberto). A terminologia segue o [glossário](../../../glossario.md).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- as cinco dimensões ([seção 2](#dimensoes));
- o N1 ([seção 3](#n1)), com o grão, a população e a versão da publicação, e o N0 ([seção 4](#n0)), que recebe os [fatos próprios](./modelo-dimensional-intermediate.md#fatos-proprios) de funding, cessão e lançamento;
- a lista final das medidas e a aditividade de cada uma ([seção 5](#medidas));
- o rateio do funding e do contábil e o destino do custo sem contrato ([seção 6](#rateio));
- a matriz de rastreabilidade de K2 a K6, com as fórmulas em colunas que existem ([seção 7](#matriz)).

**Não-metas:**

- Não é físico. Distribuição, ordenação, materialização e teste do dbt não entram ([camadas e modelo temporal](./camadas-e-modelo-temporal.md#camadas)).
- Não repete o modelo temporal (eixos de tempo, histórico derivado e junção temporal): o dono é [camadas e modelo temporal](./camadas-e-modelo-temporal.md#modelo-temporal).
- Não repete as colunas do `int`: o dono é o [modelo dimensional do `int`](./modelo-dimensional-intermediate.md). Cada coluna daqui aponta a coluna do `int` ou da source de que nasce.
- Não repete o nome, o tipo e a nulabilidade das colunas da source: o dono é o [dicionário de dados das sources](../sources/dicionario-das-sources.md#forma-do-dicionario).

<a name="dimensoes"></a>
## 2. Dimensões

![Dimensões do modelo: produto, parceiro, safra, mês de referência e cliente. Cada dimensão mostra a chave da dimensão, a chave natural ou o atributo e as colunas do int que a alimentam. Produto recebe os códigos de produto do contrato, da proposta e da consulta, parceiro recebe o parceiro do contrato e da proposta, e safra recebe o mês da data de origem do contrato. O cliente só existe no N1.](../../../assets/svg/design/lld/lld-dimensoes-conformadas.svg)

*Dimensões e as colunas do `int` que se ligam a elas. A linha, na cor da tabela do `int`, liga-a à dimensão que ela alimenta, como na [estrela do N1](#n1). Produto, parceiro, safra e mês de referência são conformadas entre o N1 e o N0, e o cliente existe só no N1. Fonte editável: [`lld-dimensoes-conformadas.drawio`](../../../assets/drawio/design/lld/lld-dimensoes-conformadas.drawio).*

As cinco dimensões seguem o mesmo padrão, com uma exceção no membro "não informado":

- **Tabelas próprias.** Cada dimensão é uma tabela, e o fato guarda só a chave dela. Nenhuma é dimensão degenerada.
- **Chave da dimensão inteira e sem significado de negócio**, como recomenda o [Kimball Group, chave substituta](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/surrogate-key/). O glossário reserva o termo "chave substituta" para a chave de versão do histórico, e por isso esta chave se chama chave da dimensão. É um inteiro de 60 bits do SHA2 da chave natural, e por isso a reconstrução dá a mesma chave.
- **Onde ficam.** As quatro dimensões conformadas ficam no `MART_N0`, com uma visão de cada no `MART_N1`, e `dim_cliente` só no `MART_N1`. Na etapa 1, com só a source 1, produto, parceiro e cliente saem dos contratos publicados (os do fato de saldo diário, sem os de quarentena), a safra sai do histórico de contrato, e o mês de referência, do saldo diário. As origens das outras sources nas fichas entram com elas.
- **Tipo 1.** O atributo novo sobrescreve o antigo, e a dimensão guarda só o valor mais recente ([Kimball Group, Tipo 1](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-1/)). A reprodutibilidade de um mês fechado não depende do histórico da dimensão, porque o mês fechado é uma cópia imutável ([ADR 0011](../../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).
- **Membro "não informado".** A chave 0 é uma linha da dimensão que recebe o fato sem valor para ela, em vez de uma chave nula. O Kimball Group pede uma chave especial para o caso "não sei"; a linha própria na dimensão é decisão deste projeto. A exceção é `dim_mes_referencia`: todo fato tem data e cai em um mês, e por isso ela não tem esse membro ([seção 2.4](#dim-mes-referencia)).
- **Sem identificador direto.** Nenhuma dimensão guarda identificador direto. O cliente é o identificador substituto do [glossário](../../../glossario.md), e o único quase-identificador de uma dimensão é o estado do cliente, generalizado ([seção 2.5](#dim-cliente)).

<a name="dim-produto"></a>
### 2.1 `dim_produto`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o produto de crédito, para segmentar a rentabilidade e o custo |
| `regras_de_negocio` | conformada: o N1 e o N0 usam os mesmos nomes e domínios. O contrato, a proposta e a consulta trazem o mesmo código, do cadastro de produtos da Zelo |
| Grão | um produto |
| Chave natural | `codigo_produto` |
| Chave da dimensão | `chave_produto` |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_produto` | inteiro | dimensão | chave da dimensão | 0 é o membro "não informado" | — | gerada |
| `codigo_produto` | texto | natural (1) | código do produto de crédito | um valor por produto. Os três códigos de origem se unificam aqui | 1, 3, 4 | `produto` do [contrato](../sources/dicionario-das-sources.md#dicionario-source-1-contratos), `productCode` da [proposta](../sources/dicionario-das-sources.md#dicionario-source-3-propostas), `produto_consultado` da [consulta](../sources/dicionario-das-sources.md#dicionario-source-4-consultas) |

<a name="dim-parceiro"></a>
### 2.2 `dim_parceiro`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o parceiro que originou o contrato ou enviou a proposta, para atribuir rentabilidade e custo de aquisição |
| `regras_de_negocio` | conformada. O contrato do app próprio não tem parceiro e cai no membro "não informado" |
| Grão | um parceiro |
| Chave natural | `id_parceiro` |
| Chave da dimensão | `chave_parceiro` |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_parceiro` | inteiro | dimensão | chave da dimensão | 0 é o membro "não informado" | — | gerada |
| `id_parceiro` | texto | natural (1) | código do parceiro | um valor por parceiro | 1, 3 | `id_parceiro` do [contrato](../sources/dicionario-das-sources.md#dicionario-source-1-contratos), `partnerId` da [proposta](../sources/dicionario-das-sources.md#dicionario-source-3-propostas) |

<a name="dim-safra"></a>
### 2.3 `dim_safra`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o mês em que o contrato foi concedido, para comparar coortes de originação |
| `regras_de_negocio` | conformada. A safra de um contrato é o mês de `data_origem`, que não muda depois da concessão. O custo sem contrato cai no membro "não informado" |
| Grão | um mês de origem |
| Chave natural | `mes_origem` |
| Chave da dimensão | `chave_safra` |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_safra` | inteiro | dimensão | chave da dimensão | 0 é o membro "não informado" | — | gerada |
| `mes_origem` | data | natural (1) | primeiro dia do mês de origem | um valor por mês | 1 | derivada: `data_origem` do [contrato](../sources/dicionario-das-sources.md#dicionario-source-1-contratos), truncada ao mês |
| `ano` | inteiro | não | ano da safra | | 1 | derivada de `mes_origem` |
| `mes` | inteiro | não | mês da safra, de 1 a 12 | | 1 | derivada de `mes_origem` |

<a name="dim-mes-referencia"></a>
### 2.4 `dim_mes_referencia`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o mês de referência dos marts, a dimensão de data |
| `regras_de_negocio` | conformada. Todo fato tem data e por isso cai em um mês: a dimensão não tem membro "não informado" |
| Grão | um mês |
| Chave natural | `mes_referencia` |
| Chave da dimensão | `chave_mes` |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_mes` | inteiro | dimensão | chave da dimensão | | — | gerada |
| `mes_referencia` | data | natural (1) | primeiro dia do mês de referência | um valor por mês | 1, 3, 4, 5 | derivada da data do evento de cada fato, truncada ao mês |
| `ano` | inteiro | não | ano do mês | | 1, 3, 4, 5 | derivada de `mes_referencia` |
| `mes` | inteiro | não | mês do ano, de 1 a 12 | | 1, 3, 4, 5 | derivada de `mes_referencia` |

<a name="dim-cliente"></a>
### 2.5 `dim_cliente`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o titular do contrato, da proposta ou da consulta, sem identificação, para contar e ligar o que é do mesmo cliente e, pelo estado, recortar por região |
| `regras_de_negocio` | existe só no N1: o N0 não tem cliente. Guarda o identificador substituto e o estado, um atributo generalizado. O CPF é trocado pelo identificador substituto na borda e não entra no modelo ([contrato por source, dado pessoal](../sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato)). O estado é premissa 🧭 do [contrato por source](../sources/contrato-por-source.md#pontos-em-aberto), não é dimensão própria e conta no teste de k-anonimato do [security design](../../security-design/classificacao-e-mascaramento.md#anonimizacao-como-resultado) |
| Grão | um cliente |
| Chave natural | `id_cliente` |
| Chave da dimensão | `chave_cliente` |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_cliente` | inteiro | dimensão | chave da dimensão | 0 é o membro "não informado" | — | gerada |
| `id_cliente` | texto | natural (1) | identificador substituto do titular | valor aleatório, sem relação matemática com o CPF | 1, 3, 4 | `cpf_cliente` do [contrato](../sources/dicionario-das-sources.md#dicionario-source-1-contratos), `applicantCpf` da [proposta](../sources/dicionario-das-sources.md#dicionario-source-3-propostas), `cpf_consultado` da [consulta](../sources/dicionario-das-sources.md#dicionario-source-4-consultas), trocados pelo substituto na borda |
| `estado` | texto | não | unidade da federação do titular, atributo generalizado do cliente | quase-identificador: conta no teste de k-anonimato, com k = 4 🧭. Nasce só na source 1, e o cliente que aparece apenas nas sources 3 e 4 fica sem estado. Nulo quando a source não entrega o estado ou ele não fecha em uma unidade da federação. Guarda o valor mais recente (Tipo 1), e a granularidade não passa do estado | 1 core | convertida: `estado` do [contrato](../sources/dicionario-das-sources.md#dicionario-source-1-contratos), que a source entrega por sigla ou por nome e a extração converte em UF. Segue da bruta e da `stg` direto para `dim_cliente`, sem coluna no `int` |

<a name="n1"></a>
## 3. O N1

![Estrela do N1: a tabela n1_contrato_mes, de grão um contrato em um mês de referência por versão da publicação, com as chaves das cinco dimensões (produto, parceiro, safra, mês de referência e cliente), a marca de cessão e as medidas aditivas, semiaditivas e as contagens. As medidas nascem do saldo diário, do pagamento, da consulta, da proposta e do registro de cobrança do int.](../../../assets/svg/design/lld/lld-estrela-do-n1.svg)

*Estrela do N1. Cada dimensão liga-se pela chave que o N1 guarda. As medidas à direita nascem das tabelas do `int` indicadas. A visão geral dos marts está na [figura do grão](./camadas-e-modelo-temporal.md#marts-e-grao). Fonte editável: [`lld-estrela-do-n1.drawio`](../../../assets/drawio/design/lld/lld-estrela-do-n1.drawio).*

<a name="n1-contrato-mes"></a>
### 3.1 `n1_contrato_mes`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o contrato em um mês: o que rendeu, o que custou originá-lo, consultá-lo e cobrá-lo, e o saldo que carregou, a base da rentabilidade por contrato (K3) e da população do K6 |
| `regras_de_negocio` | periodic snapshot denso: uma linha por contrato da população do mês, tenha ou não movimento ([população do N1](#populacao-do-n1)). Os atributos de cada linha vêm da última versão do contrato iniciada até o dia de referência: o último dia do mês de referência ou, no mês corrente, o [corte efetivo](../../../glossario.md) ([camadas e modelo temporal, junção temporal](./camadas-e-modelo-temporal.md#join-temporal)). O N1 só recebe medida atribuível a um contrato, e o custo sem contrato fica no N0 ([seção 4](#n0)). O contrato cedido mantém a linha, com a marca de cessão. As sources 3, 4, 5, 7 e 8 referenciam o contrato só por `id_contrato`, e a ligação supõe que ele é único entre os bancos 🧭, com um teste de dado que falha se o mesmo `id_contrato` aparecer em mais de um banco |
| Grão | um contrato em um mês de referência, por versão da publicação |
| Chave natural | (`banco`, `id_contrato`, `chave_mes`, `versao_publicacao`) |
| Chave de versão | nenhuma |
| Dicionário | nenhum: o N1 nasce do `int` |

**Etapa 1.** O N1 e o N0 saem só com as colunas da source 1. As marcadas *fora da etapa 1* na coluna `source` entram com a source de que dependem, porque preenchê-las com zero ou nulo daria um K6 perto de 100% sem medir nada.

**Mês de cada custo.** O custo de aquisição e o de consulta ligados a um contrato entram no mês de `data_origem`, para que o K3 do contrato e da safra carregue o custo de originá-lo, sem regra de diluição. O custo de cobrança entra no mês de `data_registro`. A consequência é que o K4 mensal mistura mês de origem e mês do evento.

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `banco` | texto | natural (1) | banco de origem do contrato | | 1 core | `int_hist_contrato.banco` | |
| `id_contrato` | texto | natural (2) | identificador do contrato | | 1 core | `int_hist_contrato.id_contrato` | |
| `chave_mes` | inteiro | natural (3) | mês de referência | aponta para `dim_mes_referencia` | — | derivada: o mês de referência da carga | |
| `versao_publicacao` | texto | natural (4) | prévia gerencial ou versão numerada do mês fechado | domínio: `previa`, `v1`, `v2` e seguintes ([ADR 0011](../../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). N1 e N0 compartilham a versão | — | gerada: parâmetro da publicação | |
| `chave_cliente` | inteiro | não | titular do contrato | aponta para `dim_cliente` | 1 core | `int_hist_contrato.chave_cliente` | |
| `chave_produto` | inteiro | não | produto do contrato no mês | aponta para `dim_produto` | 1 core | `int_hist_contrato.chave_produto` | |
| `chave_parceiro` | inteiro | não | parceiro que originou o contrato | aponta para `dim_parceiro`. O app próprio cai em 0 | 1 core | `int_hist_contrato.chave_parceiro` | |
| `chave_safra` | inteiro | não | safra do contrato | aponta para `dim_safra` | 1 core | derivada: `int_hist_contrato.data_origem`, truncada ao mês | |
| `chave_de_versao_contrato` | inteiro | não | versão do contrato que deu os atributos da linha | a última iniciada até o dia de referência | 1 core | derivada: `int_hist_contrato`, pelo dia de referência | |
| `status` | texto | não | situação do contrato no mês | mesmo domínio de `int_hist_contrato.status` | 1 core | `int_hist_contrato.status` | |
| `cedido` | booleano | não | marca de cessão | verdadeiro quando o contrato está em `fp_cessao` com cessão até o fim do mês. Mantém a linha no N1 | 7 funding e cessão (fora da etapa 1) | derivada: `fp_cessao` | |
| `fundo` | texto | não | fundo que financia o contrato | nulo quando `cedido` é falso. É o fundo do rateio do funding | 7 funding e cessão (fora da etapa 1) | `fp_cessao.fundo` | |
| `saldo_devedor` | número | não | saldo que o cliente devia no fim do mês | valor do último dia do mês com linha do contrato | 1 core | `int_fato_saldo_diario.saldo_devedor` | semiaditiva: soma entre contratos, não entre meses |
| `valor_atualizado` | número | não | saldo com os encargos no fim do mês | último dia do mês com linha. Nulo se o contrato não está em atraso | 1 core | `int_fato_saldo_diario.valor_atualizado` | semiaditiva: soma entre contratos, não entre meses |
| `exposicao_media` | número | não | saldo médio do contrato no mês, o peso do rateio | soma de `saldo_devedor` diário sobre os dias corridos do mês. Dia sem linha conta zero. No mês corrente, os dias corridos vão até o corte efetivo, igual para todos os contratos | 1 core | derivada: soma de `int_fato_saldo_diario.saldo_devedor` no mês | semiaditiva: soma entre contratos, não entre meses |
| `receita_juros_mes` | número | não | juros reconhecidos no mês | valor do último dia do mês com linha, lido como acumulado do mês 🧭. O teste de dado falha se o valor cair dentro do mesmo mês | 1 core | `int_fato_saldo_diario.receita_juros_mes` | aditiva |
| `custo_aquisicao` | número | não | custo de aquisição atribuído ao contrato | soma de `custo_aquisicao` das propostas com `id_contrato` igual ao do contrato, na versão vigente no último dia do mês de origem. Zero fora do mês de origem | 3 parceiros (fora da etapa 1) | `int_hist_proposta.custo_aquisicao` | aditiva |
| `custo_consulta` | número | não | custo de consulta atribuído ao contrato | soma de `custo_consulta` das consultas ligadas ao contrato, direto ou pela proposta que o originou. Todas contam, repetidas ou não. Zero fora do mês de origem | 4 bureaus (fora da etapa 1) | `int_fato_consulta.custo_consulta` | aditiva |
| `custo_cobranca` | número | não | custo de cobrança atribuído ao contrato | soma de `custo_cobranca` dos registros do contrato com `data_registro` no mês | 5 cobrança (fora da etapa 1) | `int_fato_registro_cobranca.custo_cobranca` | aditiva |
| `valor_pago_em_cobranca` | número | não | valor recuperado em contrato em cobrança, a base do K5 | soma de `valor_pago` confirmado no mês, com `data_pagamento` depois da `data_registro` do registro de cobrança (acordo ou acionamento) do contrato no mês, a mais antiga se houver mais de um. Reduz o viés do K5 sem eliminá-lo: ainda inclui pagamento que ocorreria sem a cobrança. Base a confirmar com Cobrança 🧭 | 1 core, 5 cobrança (fora da etapa 1) | `int_fato_pagamento.valor_pago` | aditiva |
| `rentabilidade_atribuida` | número | não | rentabilidade líquida atribuída ao contrato (K3) | `receita_juros_mes` menos `custo_aquisicao`, `custo_consulta` e `custo_cobranca`. Nula quando `receita_juros_mes` é nula. Sem funding nem contábil | — (fora da etapa 1) | derivada das colunas do N1 | aditiva |
| `contratos_na_populacao` | inteiro | não | contrato que pertence à população do mês | sempre 1 | — | gerada | aditiva: contagem |
| `contratos_com_rentabilidade` | inteiro | não | contrato com rentabilidade atribuída | 1 quando `rentabilidade_atribuida` não é nula, e 0 nos demais | — (fora da etapa 1) | derivada de `rentabilidade_atribuida` | aditiva: contagem |
| `contratos_originados_no_mes` | inteiro | não | contrato concedido no mês | 1 quando o mês de `data_origem` é o mês de referência, e 0 nos demais | 1 core | derivada: `int_hist_contrato.data_origem` | aditiva: contagem |
| `data_corte` | data | não | último dia de dado que a linha considerou | o corte efetivo da execução que gravou a linha. Em mês anterior ao da data informada, difere entre a carga incremental e a reconstrução | — | gerada: corte efetivo | |

<a name="grao-do-n1"></a>
### 3.2 Grão e população do N1

O **grão** de uma tabela de fato é o que uma linha representa, definido antes das dimensões e das medidas ([Kimball Group, grão](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/grain/)). O N1 tem uma linha por contrato e mês de referência. É um periodic snapshot: o grão é o período, e a tabela é densa. Não é um grão atômico: o fato atômico fica no `int` ([camadas e modelo temporal](./camadas-e-modelo-temporal.md#camadas)).

<a name="populacao-do-n1"></a>
O denominador do K6 é a população do N1. Um contrato tem linha em um mês de referência se alguma versão sua **não encerrada** toca o mês, até o dia de referência. Os status `quitado` e `baixado` encerram o contrato 🧭 ([premissas](#pontos-em-aberto)). Isso inclui:

- os contratos **ativos**, isto é, não encerrados em algum dia do mês;
- os contratos **encerrados** no mês: têm linha no mês do encerramento, com o status final, e deixam de ter nos seguintes. Quando o encerramento aparece no dia 1, o contrato não tem linha nesse mês, porque nenhuma versão não encerrada o toca;
- os contratos **cedidos** (a source 7 traz o contrato cedido que continua sendo cobrado): têm linha enquanto a source 1 os trouxer, com a marca de cessão (`cedido`, em [`n1_contrato_mes`](#n1-contrato-mes), fora da etapa 1).

O contrato cuja primeira versão conhecida já é encerrada, concedido e quitado antes do primeiro snapshot, fica fora do N1 e dos contratos originados.

**Limites da carga.** Dia sem linha de saldo conta zero na `exposicao_media`, e por isso o mês com dias não processados, ou com o contrato em quarentena, fica com a exposição abaixo da real. O contrato na população sem nenhuma linha de saldo no mês fica com saldo, valor atualizado e receita nulos e exposição zero.

<a name="versao-da-publicacao"></a>
### 3.3 Versão da publicação

A **versão da publicação** é a prévia gerencial ou uma versão numerada do mês fechado (v1, v2 e seguintes, como na [ADR 0011](../../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). O mês corrente é provisório e recalculado a cada carga. Na etapa 1 só a versão `previa` é gravada, e a carga refaz do mês da data informada ao último mês processado. O N1 e o N0 compartilham a mesma versão, para o teste de soma valer. A versão entra na chave dos dois marts, então a prévia e o mês fechado do mesmo mês convivem no Snowflake, e todo consumo filtra a versão.

<a name="n0"></a>
## 4. O N0

![Estrela do N0: a tabela n0_mes_safra_produto_parceiro, de grão um mês, safra, produto e parceiro por versão da publicação, com as chaves das quatro dimensões conformadas, a soma das medidas do N1, o funding e o contábil rateados e os custos não atribuídos. O N1 entra por soma, e os fatos próprios de funding, cessão e lançamento entram pelo rateio.](../../../assets/svg/design/lld/lld-estrela-do-n0.svg)

*Estrela do N0. As quatro dimensões são as mesmas do N1, e o cliente não existe aqui. A seta cheia é a soma do N1, e a tracejada é o rateio dos fatos próprios ([seção 6](#rateio)). Fonte editável: [`lld-estrela-do-n0.drawio`](../../../assets/drawio/design/lld/lld-estrela-do-n0.drawio).*

<a name="n0-tabela"></a>
### 4.1 `n0_mes_safra_produto_parceiro`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | a rentabilidade agregada por mês, safra, produto e parceiro, sem dado pessoal, a base do K3 por safra e por parceiro e da comparação com a contabilidade (K2) |
| `regras_de_negocio` | derivado do N1 por soma, mais o funding e o contábil rateados e o custo que não chegou a um contrato. Não tem cliente. A linha de chaves 0, 0 e 0 (safra, produto e parceiro "não informado") existe no mês em que houver custo não atribuído ou sobra de funding ou de contábil sem exposição. A semiaditiva soma dentro de um mesmo mês ([seção 5](#medidas)) |
| Grão | um mês de referência, uma safra, um produto e um parceiro, por versão da publicação |
| Chave natural | (`chave_mes`, `chave_safra`, `chave_produto`, `chave_parceiro`, `versao_publicacao`) |
| Chave de versão | nenhuma |
| Dicionário | nenhum: o N0 nasce do N1 e dos fatos próprios |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `chave_mes` | inteiro | natural (1) | mês de referência | aponta para `dim_mes_referencia` | — | `n1_contrato_mes.chave_mes` | |
| `chave_safra` | inteiro | natural (2) | safra | aponta para `dim_safra`. 0 é "não informado" | — | `n1_contrato_mes.chave_safra` | |
| `chave_produto` | inteiro | natural (3) | produto | aponta para `dim_produto`. 0 é "não informado" | — | `n1_contrato_mes.chave_produto` | |
| `chave_parceiro` | inteiro | natural (4) | parceiro | aponta para `dim_parceiro`. 0 é "não informado" | — | `n1_contrato_mes.chave_parceiro` | |
| `versao_publicacao` | texto | natural (5) | prévia gerencial ou versão do mês fechado | a mesma do N1 | — | `n1_contrato_mes.versao_publicacao` | |
| `saldo_devedor` | número | não | saldo devedor da combinação | soma do N1 | 1 core | soma de `n1_contrato_mes.saldo_devedor` | semiaditiva: soma entre contratos, não entre meses |
| `valor_atualizado` | número | não | valor atualizado da combinação | soma do N1 | 1 core | soma de `n1_contrato_mes.valor_atualizado` | semiaditiva: soma entre contratos, não entre meses |
| `exposicao_media` | número | não | exposição média da combinação | soma do N1 | 1 core | soma de `n1_contrato_mes.exposicao_media` | semiaditiva: soma entre contratos, não entre meses |
| `receita_juros_mes` | número | não | receita de juros da combinação | soma do N1 | 1 core | soma de `n1_contrato_mes.receita_juros_mes` | aditiva |
| `custo_aquisicao` | número | não | custo de aquisição atribuído aos contratos da combinação | soma do N1 | 3 parceiros (fora da etapa 1) | soma de `n1_contrato_mes.custo_aquisicao` | aditiva |
| `custo_consulta` | número | não | custo de consulta atribuído aos contratos da combinação | soma do N1 | 4 bureaus (fora da etapa 1) | soma de `n1_contrato_mes.custo_consulta` | aditiva |
| `custo_cobranca` | número | não | custo de cobrança atribuído aos contratos da combinação | soma do N1 | 5 cobrança (fora da etapa 1) | soma de `n1_contrato_mes.custo_cobranca` | aditiva |
| `valor_pago_em_cobranca` | número | não | valor recuperado nos contratos em cobrança | soma do N1 | 1 core, 5 cobrança (fora da etapa 1) | soma de `n1_contrato_mes.valor_pago_em_cobranca` | aditiva |
| `rentabilidade_atribuida` | número | não | rentabilidade atribuída da combinação | soma do N1. Não desconta funding nem custo não atribuído | — (fora da etapa 1) | soma de `n1_contrato_mes.rentabilidade_atribuida` | aditiva |
| `contratos_na_populacao` | inteiro | não | contratos da população | soma do N1 | — | soma de `n1_contrato_mes.contratos_na_populacao` | aditiva: contagem |
| `contratos_com_rentabilidade` | inteiro | não | contratos com rentabilidade atribuída | soma do N1 | — (fora da etapa 1) | soma de `n1_contrato_mes.contratos_com_rentabilidade` | aditiva: contagem |
| `contratos_originados_no_mes` | inteiro | não | contratos concedidos no mês | soma do N1 | 1 core | soma de `n1_contrato_mes.contratos_originados_no_mes` | aditiva: contagem |
| `data_corte` | data | não | último dia de dado que a combinação considerou | o maior `data_corte` das linhas do N1 somadas | — | `n1_contrato_mes.data_corte` | |
| `funding_rateado` | número | não | custo de funding atribuído à combinação | rateado entre os contratos cedidos ao fundo, por exposição média ([seção 6](#rateio)). A parte de fundo sem contrato cedido com exposição fica na linha 0, 0, 0 | 7 funding e cessão (fora da etapa 1) | rateio de `fp_funding.custo_funding` | aditiva |
| `contabil_rateado` | número | não | custo contábil atribuído à combinação | direto ao contrato do lançamento ou rateado por exposição ([seção 6](#rateio)). Medida à parte: só o K2 a usa, e o K3 não a desconta | 8 financeiro e contábil (fora da etapa 1) | rateio de `fp_lancamento.valor_lancamento` | aditiva |
| `custo_aquisicao_nao_atribuido` | número | não | custo de aquisição que não chegou a um contrato | só na linha 0, 0, 0. Proposta sem contrato, no mês de sua primeira versão, com o custo da última versão conhecida até o corte. Custo que mude depois do fechamento gera revisão do mês ([consistência e mês fechado](../consistencia-mes-fechado.md#gatilho-da-revisao)) | 3 parceiros (fora da etapa 1) | `int_hist_proposta.custo_aquisicao`, das propostas sem contrato | aditiva |
| `custo_consulta_nao_atribuido` | número | não | custo de consulta que não chegou a um contrato | só na linha 0, 0, 0. Consulta sem contrato (sem ligação, ou ligada a proposta que não virou contrato), no mês de `data_consulta`. O recorte por produto e por parceiro não recebe essa parte | 4 bureaus (fora da etapa 1) | `int_fato_consulta.custo_consulta`, das consultas sem contrato | aditiva |
| `custo_cobranca_nao_atribuido` | número | não | custo de cobrança de contrato fora do N1 do mês | só na linha 0, 0, 0, no mês de `data_registro` | 5 cobrança (fora da etapa 1) | `int_fato_registro_cobranca.custo_cobranca`, dos contratos fora do N1 | aditiva |
| `rateio_estimado` | booleano | não | indica custo rateado a partir de dado estimado | verdadeiro quando o funding ou o contábil da combinação vem do último dado conhecido, como na prévia | 7, 8 (fora da etapa 1) | derivada: `estimado` dos fatos próprios | |

<a name="medidas"></a>
## 5. Medidas

Esta é a lista final das medidas e de como cada uma soma. A coluna de que cada medida nasce está nas tabelas das seções 3 e 4, e o teste "a soma do N0 é igual à soma do N1" ([ADR 0017](../../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)) vale só para a medida aditiva que existe nos dois marts. Na etapa 1 existem só as medidas das colunas sem a marca *fora da etapa 1* nas seções [3](#n1) e [4](#n0). Para a semiaditiva, vale dentro de um mesmo mês. A aditividade segue o [Kimball Group](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/).

| Medida | Coluna | Onde | Aditividade | Como soma |
| --- | --- | --- | --- | --- |
| Receita de juros do mês | `receita_juros_mes` | N1 e N0 | aditiva | entre contratos e entre meses |
| Custo de aquisição | `custo_aquisicao` | N1 e N0 | aditiva | entre contratos e entre meses |
| Custo de consulta | `custo_consulta` | N1 e N0 | aditiva | entre contratos e entre meses |
| Custo de cobrança | `custo_cobranca` | N1 e N0 | aditiva | entre contratos e entre meses |
| Valor pago em cobrança | `valor_pago_em_cobranca` | N1 e N0 | aditiva | entre contratos e entre meses |
| Rentabilidade atribuída (K3) | `rentabilidade_atribuida` | N1 e N0 | aditiva | entre contratos e entre meses |
| Saldo devedor | `saldo_devedor` | N1 e N0 | semiaditiva | entre contratos, não entre meses |
| Valor atualizado | `valor_atualizado` | N1 e N0 | semiaditiva | entre contratos, não entre meses |
| Exposição média | `exposicao_media` | N1 e N0 | semiaditiva | entre contratos, não entre meses |
| Contratos na população | `contratos_na_populacao` | N1 e N0 | aditiva | contagem: numerador e denominador do K6 |
| Contratos com rentabilidade atribuída | `contratos_com_rentabilidade` | N1 e N0 | aditiva | contagem: numerador do K6 |
| Contratos originados no mês | `contratos_originados_no_mes` | N1 e N0 | aditiva | contagem: denominador do K4 |
| Funding rateado | `funding_rateado` | só N0 | aditiva | entre combinações e entre meses |
| Contábil rateado | `contabil_rateado` | só N0 | aditiva | entre combinações e entre meses. Só o K2 |
| Custo não atribuído | `custo_aquisicao_nao_atribuido`, `custo_consulta_nao_atribuido`, `custo_cobranca_nao_atribuido` | só N0 | aditiva | entre meses. Só a linha 0, 0, 0 |

Os percentuais, como o K6 e a margem, não são aditivos e não ficam em tabela: guardam-se o numerador e o denominador, somam-se e divide-se por último. Os custos não atribuídos são três colunas separadas, e não uma só, por decisão do projeto, porque o K4 precisa do custo de consulta sem ligação e porque assim as medidas do N0 que existem no N1 continuam batendo com a soma dele.

<a name="rateio"></a>
## 6. Rateio dos custos de grão mais agregado

O rateio leva o custo do grão em que a source o entrega até as combinações de safra, produto e parceiro do N0. Não chega ao contrato, e o N1 só recebe medida atribuível ao contrato por mês. Um custo de grão mais agregado, como o funding da source 7 por fundo e o contábil da source 8 por conta, não se mistura na mesma tabela: entra no N0 por fato próprio, com as dimensões conformadas ([seção 2](#dimensoes)), e o custo sem contrato vai para a linha "não informado". A regra de alocação é do negócio: a [alocação de fatos de grão mais agregado](http://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/allocated-fact) é técnica do Kimball Group, mas o critério de partilha vem da Tesouraria e da Controladoria.

**Peso.** O peso de um contrato é a sua `exposicao_media` no N1 do mês: a soma dos saldos diários de `int_fato_saldo_diario` sobre os dias corridos do mês. A fórmula do saldo médio é decisão deste projeto, sem fonte lida, e só precisa ser determinística. A soma dos pesos da base é o divisor, e por isso o divisor comum do mês não muda o rateio.

**Funding.** O custo de `fp_funding` de um fundo em um mês é rateado só entre os contratos cedidos a esse fundo, os de `cedido` verdadeiro e `fundo` igual ao do custo. A cessão é a única prova de que o fundo financia o contrato. A parte de cada contrato é `custo_funding` vezes o peso dele sobre a soma dos pesos dos cedidos do fundo, e as partes somam por combinação de safra, produto e parceiro. O contrato não cedido não recebe funding, e a marca é `cedido` falso no N1. A parte do saldo que o fundo não financia não tem regra de partilha no v1, e por isso fica fora do rateio 🧭.

**Contábil.** Cada lançamento de `fp_lancamento` segue uma de duas rotas:

- **Com contrato no N1 do mês.** O lançamento vai direto à safra, ao produto e ao parceiro do contrato, sem rateio.
- **Sem contrato, ou com contrato fora do N1 do mês.** O valor entra no conjunto do mês e é rateado por exposição entre todos os contratos do N1 do mês, cedidos ou não.

O contábil rateado é medida à parte, e não entra no K3. O K2 compara o resultado gerencial com o contábil, e o contábil dentro do K3 tiraria o sentido da comparação. Não há plano de contas por natureza no v1, e por isso o rateio não separa as contas de custo 🧭.

**Custo sem contrato ou sem exposição.** Vai para a linha de chaves 0, 0 e 0 (safra, produto e parceiro "não informado") do mês, e o total fecha:

- o custo de aquisição de proposta sem contrato, o custo de consulta sem contrato (sem ligação, ou de proposta que não virou contrato) e o custo de cobrança de contrato fora do N1 do mês vão para as três colunas `_nao_atribuido`;
- o funding de um fundo sem contrato cedido com exposição, e o contábil de um mês sem exposição, vão para `funding_rateado` e `contabil_rateado` da mesma linha.

**Arredondamento.** Cada rateio é feito em centavos. A parte exata de cada combinação recebe o piso em centavos, e os centavos que sobram para fechar o total vão, um a um, às combinações de maior resto. O empate se desfaz pela ordem da chave do N0 (`chave_safra`, `chave_produto`, `chave_parceiro`, crescente), que é decisão deste projeto. O piso vale também para valor negativo, e por isso o total do lançamento com sinal fecha. Com a mesma entrada, o resultado é o mesmo, como pede a [regra 1](../../engineering-guidelines.md#regra-determinismo-idempotencia).

**Prévia.** Na prévia, o funding e o contábil são o último dado conhecido, marcado como estimado, e `rateio_estimado` fica verdadeiro nas combinações que os recebem. No fechamento, só o dado real entra.

**Invariantes.** Para cada mês e versão, a soma de `funding_rateado` no N0 é igual à soma de `custo_funding` de `fp_funding`, e a de `contabil_rateado` é igual à soma de `valor_lancamento` de `fp_lancamento`. Para as medidas que existem nos dois marts, o N0 é igual ao N1, e o custo não atribuído se soma à parte.

<a name="matriz"></a>
## 7. Matriz de rastreabilidade de K2 a K6

![Rastreabilidade de K2 a K6: à esquerda os cinco indicadores, no meio as colunas do N0 de que cada um nasce e à direita a coluna do int ou do fato próprio de que cada coluna do N0 nasce. K2 usa a receita, os custos, o funding, o contábil e os custos não atribuídos. K3 usa a rentabilidade atribuída, o funding e os custos não atribuídos. K4 usa o custo de consulta, o custo de consulta não atribuído e os contratos originados no mês. K5 usa o custo de cobrança, o custo de cobrança não atribuído e o valor pago em cobrança. K6 usa os contratos com rentabilidade e os contratos na população.](../../../assets/svg/design/lld/lld-rastreabilidade-k2-k6.svg)

*Do indicador à coluna do `int`. A linha colorida liga o indicador às colunas do N0 que ele usa, e a seta cinza liga cada coluna do N0 à coluna do `int` ou do fato próprio de que nasce. O N1 tem as mesmas colunas, menos as de rateio e as não atribuídas. Fonte editável: [`lld-rastreabilidade-k2-k6.drawio`](../../../assets/drawio/design/lld/lld-rastreabilidade-k2-k6.drawio).*

Os indicadores vêm do [contexto de negócio](../../../intention/business-context.md#5-indicadores) e as histórias, das [user stories](../../../intention/user-stories.md#2-user-stories-v1). Cada fórmula usa só colunas das seções 3 e 4, e o percentual não é aditivo: o N0 guarda o numerador e o denominador, a soma é feita sobre o recorte pedido e a divisão vem por último ([seção 5](#medidas)). Σ é a soma da coluna do N0 sobre o recorte, e as colunas citadas sem tabela são do N0.

<a name="matriz-resumo"></a>
### 7.1 Tabela-resumo

| Indicador | Histórias | Fórmula | Grão | Aditividade | Origem no `int` |
| --- | --- | --- | --- | --- | --- |
| K2: divergência entre gerencial e contábil | US2, US3 | \|gerencial − contábil\| ÷ \|contábil\|, com gerencial igual a Σ `receita_juros_mes` − Σ (`custo_aquisicao` + `custo_consulta` + `custo_cobranca` + `funding_rateado`) − as três `custo_*_nao_atribuido`, e contábil igual a Σ `receita_juros_mes` − Σ `contabil_rateado` 🧭 | mês, na versão do mês fechado | razão: não aditiva. Os termos são aditivos | `int_fato_saldo_diario.receita_juros_mes`, `int_hist_proposta.custo_aquisicao`, `int_fato_consulta.custo_consulta`, `int_fato_registro_cobranca.custo_cobranca`, `fp_funding.custo_funding`, `fp_lancamento.valor_lancamento` |
| K3: rentabilidade líquida por safra e por parceiro | US5 | Σ `rentabilidade_atribuida` − Σ `funding_rateado` − as três `custo_*_nao_atribuido` | mês, safra e parceiro (produto opcional) | aditiva: soma entre combinações e entre meses | os mesmos de `receita_juros_mes` e dos três custos, mais `fp_funding.custo_funding` |
| K4: custo de consulta por contrato aprovado | US6 | (Σ `custo_consulta` + `custo_consulta_nao_atribuido`) ÷ Σ `contratos_originados_no_mes` | mês | razão: não aditiva. Numerador aditivo e denominador contagem | `int_fato_consulta.custo_consulta`, `int_hist_contrato.data_origem` |
| K5: custo de cobrança por real recuperado | US9 | (Σ `custo_cobranca` + `custo_cobranca_nao_atribuido`) ÷ Σ `valor_pago_em_cobranca` | mês | razão: não aditiva. Os dois termos são aditivos | `int_fato_registro_cobranca.custo_cobranca`, `int_fato_pagamento.valor_pago` |
| K6: carteira com rentabilidade atribuída | US4 | Σ `contratos_com_rentabilidade` ÷ Σ `contratos_na_populacao` | mês, com recorte por safra, produto e parceiro | razão: não aditiva. Os dois termos são contagens aditivas | `int_hist_contrato`, pelos contratos da população, e `int_fato_saldo_diario.receita_juros_mes`, de que nasce a rentabilidade atribuída |

O K3 não tem subseção porque a fórmula é uma soma e uma subtração de medidas aditivas, sem ressalva própria. O funding e os custos não atribuídos entram nele no N0, e o contábil não entra ([seção 6](#rateio)).

<a name="matriz-k2"></a>
### 7.2 K2

- **Numerador.** A diferença absoluta entre o resultado gerencial e o contábil do mês. O gerencial é a receita de juros menos os custos atribuídos, o funding rateado e os três custos não atribuídos. O contábil é a mesma receita menos `contabil_rateado`, a única medida que usa o lançamento da source 8.
- **Denominador.** O resultado contábil, em valor absoluto.
- **Ressalvas.**
  - `contabil_rateado` é medida à parte: entra só no K2 e fica fora do K3, porque o contábil dentro da rentabilidade tiraria o sentido da comparação.
  - O contábil soma o que a source 8 informa: não há plano de contas por natureza, e por isso o rateio não separa as contas de custo.
  - A medida vale no mês fechado, em que o funding e o contábil são dado real. Na prévia, `rateio_estimado` marca o que vem do último dado conhecido.
  - A fórmula (denominador igual ao resultado contábil e a mesma receita de juros nos dois lados) é premissa deste documento 🧭, a confirmar com a Controladoria ([premissas](#pontos-em-aberto)).

<a name="matriz-k4"></a>
### 7.3 K4

- **Numerador.** Todo o custo de consulta do mês, ligado ou não a um contrato: a soma de `custo_consulta` do N1 e `custo_consulta_nao_atribuido`, que está na linha 0, 0, 0 do N0.
- **Denominador.** Os contratos originados no mês, `contratos_originados_no_mes`. A origem é `int_hist_contrato.data_origem`, e o contrato aprovado é o que virou contrato.
- **Ressalvas.**
  - O recorte por produto e por parceiro não recebe o custo de consulta sem ligação, que fica na linha "não informado". O K4 por produto ou parceiro é, por isso, só a parte ligada.
  - A consulta ligada entra no mês de `data_origem` do contrato, e a sem ligação entra no mês de `data_consulta`. O K4 mensal mistura, então, mês de origem e mês do evento.
  - A consulta repetida conta no custo, porque a marca `consulta_repetida`, quando for calculada (ela não é no v1), só a torna visível para a US6 e não a tira da soma.

<a name="matriz-k5"></a>
### 7.4 K5

- **Numerador.** Todo o custo de cobrança do mês: a soma de `custo_cobranca` do N1, no mês de `data_registro`, e `custo_cobranca_nao_atribuido`, dos contratos fora do N1 do mês.
- **Denominador.** `valor_pago_em_cobranca`: o `valor_pago` confirmado no mês, depois da data do registro de cobrança (acordo ou acionamento) do contrato no mês.
- **Ressalvas.**
  - O "real recuperado" conta só o pago depois do registro de cobrança, o que reduz o viés do K5 sem eliminá-lo: o pago depois do registro ainda inclui o pagamento que ocorreria sem a cobrança, e por isso o denominador fica maior do que o efeito da cobrança e o K5 pode parecer melhor do que é. A base é premissa a confirmar com Cobrança 🧭.
  - Só o pagamento com situação `confirmado` conta, e o estornado fica fora.
  - O valor dos acordos fechados e dos acordos quitados não é a base, e por isso `valor_acordo` não entra na fórmula.
  - O pagamento de parcela paga antes do primeiro dia processado fica sem contrato ([`int_fato_pagamento`](./modelo-dimensional-intermediate.md#int-fato-pagamento)). Por isso o K5 só vale a partir do segundo mês completo de carga.

<a name="matriz-k6"></a>
### 7.5 K6

- **Numerador.** `contratos_com_rentabilidade`: o contrato com `rentabilidade_atribuida` não nula, ou seja, com `receita_juros_mes` conhecida.
- **Denominador.** `contratos_na_populacao`: todo contrato da população do mês, tenha ou não movimento.
- **Ressalvas.**
  - O contrato cedido mantém a linha no N1 e, por isso, permanece no denominador, com a marca `cedido`. É premissa 🧭 de Risco ([premissas](#pontos-em-aberto)).
  - A rentabilidade atribuída é a do N1, sem funding nem contábil, e por isso o K6 mede a cobertura da atribuição e não a rentabilidade líquida.

<a name="pontos-em-aberto"></a>
## 8. Premissas e pontos em aberto

Cada linha é uma premissa 🧭 do projeto, não validada, com o gatilho que a reabre. Nenhum ponto desta seção segue sem premissa.

| Premissa | Dono | Gatilho |
| --- | --- | --- |
| `receita_juros_mes` é o acumulado do mês até o dia, e o último dia do mês com linha dá o valor do mês. O teste de dado falha se o valor cair dentro do mesmo mês | dono do core | primeira carga real |
| A base do `valor_pago_em_cobranca` é o `valor_pago` confirmado depois da data do registro de cobrança do contrato. Reduz o viés do K5, sem eliminá-lo | Cobrança | revisão do K5 |
| `id_contrato` é único entre os bancos, que a ligação das sources 3, 4, 5, 7 e 8 supõe. O teste de dado falha se o mesmo `id_contrato` aparecer em mais de um banco | dono do core | conflito de `id_contrato` entre bancos |
| Fórmula do K2: denominador igual ao resultado contábil e a mesma receita de juros nos dois lados ([matriz](#matriz-k2)) | Controladoria | primeiro fechamento com o K2 medido |
| O contrato cedido permanece no denominador do K6, com a marca `cedido` ([matriz](#matriz-k6)) | Risco | revisão do N1 na implementação |
| `quitado` e `baixado` encerram o contrato, e ele só fica na população do mês que alguma versão não encerrada toca ([população do N1](#populacao-do-n1)) | Risco | primeiro K6 medido |
| A partilha do saldo que os fundos não financiam e o plano de contas por natureza não existem e ficam fora do rateio no v1 ([seção 6](#rateio)) | Tesouraria e Controladoria | decisão de negócio que crie as regras |

O estado do cliente, que a source 1 entrega e a extração converte em UF, é premissa do [contrato por source](../sources/contrato-por-source.md#pontos-em-aberto) e conta no teste de k-anonimato do [security design](../../security-design/classificacao-e-mascaramento.md#anonimizacao-como-resultado).

<a name="fontes"></a>
## 9. Fontes

1. Kimball Group, técnicas de modelagem dimensional: [Tipo 1](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-1/) (o atributo novo sobrescreve o antigo e a dimensão guarda o valor mais recente) e [chave substituta](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/surrogate-key/) (inteiro simples e sem significado de negócio, com chave especial para o caso "não sei"), lidas em 2026-10-30. Além delas, [grão](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/grain/), [dimensão conformada](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/conformed-dimension/), [aditividade](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/) e [periodic snapshot](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/periodic-snapshot-fact-table/). A de aditividade foi lida em 2026-10-23, e a de periodic snapshot em 2026-10-30; os livros não foram lidos.
2. Kimball Group, [fatos alocados](http://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/allocated-fact): o fato de grão mais agregado se aloca ao grão da linha por regra de negócio, para ser fatiado por todas as dimensões. Lida em 2026-11-02. A regra de alocação deste documento é do negócio e do projeto, e a página não a define.
3. Kimball Group, [nulos em tabelas fato](http://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/fact-table-null): evita chave estrangeira nula e usa uma linha padrão na dimensão para o caso desconhecido ou não aplicável, base da linha "não informado" que recebe o custo não atribuído. Lida em 2026-11-02.
