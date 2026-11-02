---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-11-02
---

# Low-level design (LLD) do modelo dimensional dos marts: dimensões, N1, N0, medidas e rateio

> **Escopo:** define, no nível lógico, as dimensões, os marts N1 e N0, a lista final das medidas com a aditividade de cada uma e o rateio dos custos de grão mais agregado. Cada tabela traz grão, chaves, colunas, tipos, `papel_de_negocio`, `regras_de_negocio`, `origem` e, nas medidas, `aditividade`. É o dono da lista final das medidas e das dimensões. O `int`, os fatos próprios e a lista das colunas que abrem versão estão no [modelo dimensional do `int`](./modelo-dimensional-intermediate.md), que também define a [forma da ficha e da tabela de colunas](./modelo-dimensional-intermediate.md#forma-do-modelo). A matriz de rastreabilidade dos indicadores entra em versão seguinte deste documento. 🧭 marca premissa deste documento, listada nos [pontos em aberto](#pontos-em-aberto). A terminologia segue o [glossário](../../../glossario.md).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- as cinco dimensões ([seção 2](#dimensoes));
- o N1 ([seção 3](#n1)) e o N0 ([seção 4](#n0)), que recebe os [fatos próprios](./modelo-dimensional-intermediate.md#fatos-proprios) de funding, cessão e lançamento;
- a lista final das medidas e a aditividade de cada uma ([seção 5](#medidas));
- o rateio do funding e do contábil e o destino do custo sem contrato ([seção 6](#rateio)).

**Não-metas:**

- Não é físico. Distribuição, ordenação, materialização e teste do dbt não entram ([camadas, modelo e marts](../camadas-modelo-marts.md#camadas)).
- Não repete o grão e a população do N1, nem a regra de aditividade: o dono é [camadas, modelo e marts](../camadas-modelo-marts.md#marts-e-grao).
- Não repete as colunas do `int`: o dono é o [modelo dimensional do `int`](./modelo-dimensional-intermediate.md). Cada coluna daqui aponta a coluna do `int` ou da source de que nasce.
- Não repete o nome, o tipo e a nulabilidade das colunas da source: o dono é o [dicionário de dados das sources](../esquemas-das-sources.md#forma-do-dicionario).

<a name="dimensoes"></a>
## 2. Dimensões

![Dimensões do modelo: produto, parceiro, safra, mês de referência e cliente. Cada dimensão mostra a chave da dimensão, a chave natural ou o atributo e as colunas do int que a alimentam. Produto recebe os códigos de produto do contrato, da proposta e da consulta, parceiro recebe o parceiro do contrato e da proposta, e safra recebe o mês da data de origem do contrato. O cliente só existe no N1.](../../../assets/svg/lld-dimensoes-conformadas.svg)

*Dimensões e as colunas do `int` que as alimentam. A linha, na cor da tabela do `int`, liga-a à dimensão que ela alimenta, no mesmo modelo de ligação do [desenho dimensional dos marts](../contratos.md#catalogo-por-source). Produto, parceiro, safra e mês de referência são conformadas entre o N1 e o N0, e o cliente existe só no N1. Fonte editável: [`lld-dimensoes-conformadas.drawio`](../../../assets/drawio/lld-dimensoes-conformadas.drawio).*

As cinco dimensões seguem o mesmo padrão, com uma exceção no membro "não informado":

- **Tabelas próprias.** Cada dimensão é uma tabela, e o fato guarda só a chave dela. Nenhuma é dimensão degenerada.
- **Chave da dimensão inteira e sem significado de negócio**, como recomenda o [Kimball Group, chave substituta](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/surrogate-key/). O glossário reserva o termo "chave substituta" para a chave de versão do histórico, e por isso esta chave se chama chave da dimensão.
- **Tipo 1.** O atributo novo sobrescreve o antigo, e a dimensão guarda só o valor mais recente ([Kimball Group, Tipo 1](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-1/)). A reprodutibilidade de um mês fechado não depende do histórico da dimensão, porque o mês fechado é uma cópia imutável ([ADR 0011](../../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).
- **Membro "não informado".** A chave 0 é uma linha da dimensão que recebe o fato sem valor para ela, em vez de uma chave nula. O Kimball Group pede uma chave especial para o caso "não sei"; a linha própria na dimensão é decisão deste projeto. A exceção é `dim_mes_referencia`: todo fato tem data e cai em um mês, e por isso ela não tem esse membro ([seção 2.4](#dim-mes-referencia)).
- **Sem dado pessoal.** Nenhuma dimensão guarda valor pessoal. O cliente é o identificador substituto do [glossário](../../../glossario.md).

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
| `codigo_produto` | texto | natural (1) | código do produto de crédito | um valor por produto. Os três códigos de origem se unificam aqui | 1, 3, 4 | `produto` do [contrato](../esquemas-das-sources.md#dicionario-source-1-contratos), `productCode` da [proposta](../esquemas-das-sources.md#dicionario-source-3-propostas), `produto_consultado` da [consulta](../esquemas-das-sources.md#dicionario-source-4-consultas) |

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
| `id_parceiro` | texto | natural (1) | código do parceiro | um valor por parceiro | 1, 3 | `id_parceiro` do [contrato](../esquemas-das-sources.md#dicionario-source-1-contratos), `partnerId` da [proposta](../esquemas-das-sources.md#dicionario-source-3-propostas) |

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
| `mes_origem` | data | natural (1) | primeiro dia do mês de origem | um valor por mês | 1 | derivada: `data_origem` do [contrato](../esquemas-das-sources.md#dicionario-source-1-contratos), truncada ao mês |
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
| `papel_de_negocio` | o titular do contrato, da proposta ou da consulta, sem identificação, para contar e ligar o que é do mesmo cliente |
| `regras_de_negocio` | existe só no N1: o N0 não tem cliente. Guarda apenas o identificador substituto. O CPF é trocado pelo identificador substituto na borda e não entra no modelo ([contratos, dado pessoal](../contratos.md#dado-pessoal-e-dono-do-fato)) |
| Grão | um cliente |
| Chave natural | `id_cliente` |
| Chave da dimensão | `chave_cliente` |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_cliente` | inteiro | dimensão | chave da dimensão | 0 é o membro "não informado" | — | gerada |
| `id_cliente` | texto | natural (1) | identificador substituto do titular | valor aleatório, sem relação matemática com o CPF | 1, 3, 4 | `cpf_cliente` do [contrato](../esquemas-das-sources.md#dicionario-source-1-contratos), `applicantCpf` da [proposta](../esquemas-das-sources.md#dicionario-source-3-propostas), `cpf_consultado` da [consulta](../esquemas-das-sources.md#dicionario-source-4-consultas), trocados pelo substituto na borda |

<a name="n1"></a>
## 3. O N1

![Estrela do N1: a tabela n1_contrato_mes, de grão um contrato em um mês de referência por versão da publicação, com as chaves das cinco dimensões (produto, parceiro, safra, mês de referência e cliente), a marca de cessão e as medidas aditivas, semiaditivas e as contagens. As medidas nascem do saldo diário, do pagamento, da consulta, da proposta e do registro de cobrança do int.](../../../assets/svg/lld-estrela-do-n1.svg)

*Estrela do N1. Cada dimensão liga-se pela chave que o N1 guarda. As medidas à direita nascem das tabelas do `int` indicadas. A visão geral dos marts está em [contratos, catálogo por source](../contratos.md#catalogo-por-source). Fonte editável: [`lld-estrela-do-n1.drawio`](../../../assets/drawio/lld-estrela-do-n1.drawio).*

<a name="n1-contrato-mes"></a>
### 3.1 `n1_contrato_mes`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o contrato em um mês: o que rendeu, o que custou originá-lo, consultá-lo e cobrá-lo, e o saldo que carregou, a base da rentabilidade por contrato (K3) e da população do K6 |
| `regras_de_negocio` | periodic snapshot denso: uma linha por contrato da população do mês, tenha ou não movimento ([camadas, população do N1](../camadas-modelo-marts.md#marts-e-grao)). Os atributos de cada linha vêm da versão do contrato vigente no último dia do mês de referência, e no mês corrente na data de processamento ([camadas, junção temporal](../camadas-modelo-marts.md#join-temporal)). O N1 só recebe medida atribuível a um contrato, e o custo sem contrato fica no N0 ([seção 4](#n0)). O contrato cedido mantém a linha, com a marca de cessão. As sources 3, 4, 5, 7 e 8 referenciam o contrato só por `id_contrato`, e a ligação supõe que ele é único entre os bancos 🧭 |
| Grão | um contrato em um mês de referência, por versão da publicação |
| Chave natural | (`banco`, `id_contrato`, `chave_mes`, `versao_publicacao`) |
| Chave de versão | nenhuma |
| Dicionário | nenhum: o N1 nasce do `int` |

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
| `chave_de_versao_contrato` | inteiro | não | versão do contrato que deu os atributos da linha | escolhida pela junção temporal no último dia do mês | 1 core | derivada: `int_hist_contrato`, pelo último dia do mês | |
| `status` | texto | não | situação do contrato no mês | mesmo domínio de `int_hist_contrato.status` | 1 core | `int_hist_contrato.status` | |
| `cedido` | booleano | não | marca de cessão | verdadeiro quando o contrato está em `fp_cessao` com cessão até o fim do mês. Mantém a linha no N1 | 7 funding e cessão | derivada: `fp_cessao` | |
| `fundo` | texto | não | fundo que financia o contrato | nulo quando `cedido` é falso. É o fundo do rateio do funding | 7 funding e cessão | `fp_cessao.fundo` | |
| `saldo_devedor` | número | não | saldo que o cliente devia no fim do mês | valor do último dia do mês com linha do contrato | 1 core | `int_fato_saldo_diario.saldo_devedor` | semiaditiva: soma entre contratos, não entre meses |
| `valor_atualizado` | número | não | saldo com os encargos no fim do mês | último dia do mês com linha. Nulo se o contrato não está em atraso | 1 core | `int_fato_saldo_diario.valor_atualizado` | semiaditiva: soma entre contratos, não entre meses |
| `exposicao_media` | número | não | saldo médio do contrato no mês, o peso do rateio | soma de `saldo_devedor` diário sobre os dias corridos do mês. Dia sem linha conta zero. No mês corrente, os dias corridos vão até a data de processamento 🧭 | 1 core | derivada: soma de `int_fato_saldo_diario.saldo_devedor` no mês | semiaditiva: soma entre contratos, não entre meses |
| `receita_juros_mes` | número | não | juros reconhecidos no mês | valor do último dia do mês com linha, lido como acumulado do mês 🧭 | 1 core | `int_fato_saldo_diario.receita_juros_mes` | aditiva |
| `custo_aquisicao` | número | não | custo de aquisição atribuído ao contrato | soma de `custo_aquisicao` das propostas com `id_contrato` igual ao do contrato, na versão vigente no último dia do mês de origem. Zero fora do mês de origem | 3 parceiros | `int_hist_proposta.custo_aquisicao` | aditiva |
| `custo_consulta` | número | não | custo de consulta atribuído ao contrato | soma de `custo_consulta` das consultas ligadas ao contrato, direto ou pela proposta que o originou. Todas contam, repetidas ou não. Zero fora do mês de origem | 4 bureaus | `int_fato_consulta.custo_consulta` | aditiva |
| `custo_cobranca` | número | não | custo de cobrança atribuído ao contrato | soma de `custo_cobranca` dos registros do contrato com `data_registro` no mês | 5 cobrança | `int_fato_registro_cobranca.custo_cobranca` | aditiva |
| `valor_pago_em_cobranca` | número | não | valor recuperado em contrato em cobrança, a base do K5 | soma de `valor_pago` confirmado no mês dos contratos com registro de cobrança (acordo ou acionamento) no mês. Inclui pagamento que ocorreria sem a cobrança. Base a confirmar com Cobrança 🧭 | 1 core, 5 cobrança | `int_fato_pagamento.valor_pago` | aditiva |
| `rentabilidade_atribuida` | número | não | rentabilidade líquida atribuída ao contrato (K3) | `receita_juros_mes` menos `custo_aquisicao`, `custo_consulta` e `custo_cobranca`. Nula quando `receita_juros_mes` é nula. Sem funding nem contábil | — | derivada das colunas do N1 | aditiva |
| `contratos_na_populacao` | inteiro | não | contrato que pertence à população do mês | sempre 1 | — | gerada | aditiva: contagem |
| `contratos_com_rentabilidade` | inteiro | não | contrato com rentabilidade atribuída | 1 quando `rentabilidade_atribuida` não é nula, e 0 nos demais | — | derivada de `rentabilidade_atribuida` | aditiva: contagem |
| `contratos_originados_no_mes` | inteiro | não | contrato concedido no mês | 1 quando o mês de `data_origem` é o mês de referência, e 0 nos demais | 1 core | derivada: `int_hist_contrato.data_origem` | aditiva: contagem |

<a name="n0"></a>
## 4. O N0

![Estrela do N0: a tabela n0_mes_safra_produto_parceiro, de grão um mês, safra, produto e parceiro por versão da publicação, com as chaves das quatro dimensões conformadas, a soma das medidas do N1, o funding e o contábil rateados e os custos não atribuídos. O N1 entra por soma, e os fatos próprios de funding, cessão e lançamento entram pelo rateio.](../../../assets/svg/lld-estrela-do-n0.svg)

*Estrela do N0. As quatro dimensões são as mesmas do N1, e o cliente não existe aqui. A seta cheia é a soma do N1, e a tracejada é o rateio dos fatos próprios ([seção 6](#rateio)). Fonte editável: [`lld-estrela-do-n0.drawio`](../../../assets/drawio/lld-estrela-do-n0.drawio).*

<a name="n0-tabela"></a>
### 4.1 `n0_mes_safra_produto_parceiro`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | a rentabilidade agregada por mês, safra, produto e parceiro, sem dado pessoal, a base do K3 por safra e por parceiro e da comparação com a contabilidade (K2) |
| `regras_de_negocio` | derivado do N1 por soma, mais o funding e o contábil rateados e o custo que não chegou a um contrato. Não tem cliente. A linha de chaves 0, 0 e 0 (safra, produto e parceiro "não informado") existe no mês em que houver custo não atribuído ou sobra de funding ou de contábil sem exposição. A semiaditiva soma dentro de um mesmo mês ([camadas, aditividade](../camadas-modelo-marts.md#medidas-e-aditividade)) |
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
| `custo_aquisicao` | número | não | custo de aquisição atribuído aos contratos da combinação | soma do N1 | 3 parceiros | soma de `n1_contrato_mes.custo_aquisicao` | aditiva |
| `custo_consulta` | número | não | custo de consulta atribuído aos contratos da combinação | soma do N1 | 4 bureaus | soma de `n1_contrato_mes.custo_consulta` | aditiva |
| `custo_cobranca` | número | não | custo de cobrança atribuído aos contratos da combinação | soma do N1 | 5 cobrança | soma de `n1_contrato_mes.custo_cobranca` | aditiva |
| `valor_pago_em_cobranca` | número | não | valor recuperado nos contratos em cobrança | soma do N1 | 1 core, 5 cobrança | soma de `n1_contrato_mes.valor_pago_em_cobranca` | aditiva |
| `rentabilidade_atribuida` | número | não | rentabilidade atribuída da combinação | soma do N1. Não desconta funding nem custo não atribuído | — | soma de `n1_contrato_mes.rentabilidade_atribuida` | aditiva |
| `contratos_na_populacao` | inteiro | não | contratos da população | soma do N1 | — | soma de `n1_contrato_mes.contratos_na_populacao` | aditiva: contagem |
| `contratos_com_rentabilidade` | inteiro | não | contratos com rentabilidade atribuída | soma do N1 | — | soma de `n1_contrato_mes.contratos_com_rentabilidade` | aditiva: contagem |
| `contratos_originados_no_mes` | inteiro | não | contratos concedidos no mês | soma do N1 | 1 core | soma de `n1_contrato_mes.contratos_originados_no_mes` | aditiva: contagem |
| `funding_rateado` | número | não | custo de funding atribuído à combinação | rateado entre os contratos cedidos ao fundo, por exposição média ([seção 6](#rateio)). A parte de fundo sem contrato cedido com exposição fica na linha 0, 0, 0 | 7 funding e cessão | rateio de `fp_funding.custo_funding` | aditiva |
| `contabil_rateado` | número | não | custo contábil atribuído à combinação | direto ao contrato do lançamento ou rateado por exposição ([seção 6](#rateio)). Medida à parte: só o K2 a usa, e o K3 não a desconta | 8 financeiro e contábil | rateio de `fp_lancamento.valor_lancamento` | aditiva |
| `custo_aquisicao_nao_atribuido` | número | não | custo de aquisição que não chegou a um contrato | só na linha 0, 0, 0. Proposta sem contrato, no mês de sua primeira versão, com o custo da última versão conhecida até o corte 🧭 | 3 parceiros | `int_hist_proposta.custo_aquisicao`, das propostas sem contrato | aditiva |
| `custo_consulta_nao_atribuido` | número | não | custo de consulta que não chegou a um contrato | só na linha 0, 0, 0. Consulta sem contrato (sem ligação, ou ligada a proposta que não virou contrato), no mês de `data_consulta`. O recorte por produto e por parceiro não recebe essa parte | 4 bureaus | `int_fato_consulta.custo_consulta`, das consultas sem contrato | aditiva |
| `custo_cobranca_nao_atribuido` | número | não | custo de cobrança de contrato fora do N1 do mês | só na linha 0, 0, 0, no mês de `data_registro` | 5 cobrança | `int_fato_registro_cobranca.custo_cobranca`, dos contratos fora do N1 | aditiva |
| `rateio_estimado` | booleano | não | indica custo rateado a partir de dado estimado | verdadeiro quando o funding ou o contábil da combinação vem do último dado conhecido, como na prévia | 7, 8 | derivada: `estimado` dos fatos próprios | |

<a name="medidas"></a>
## 5. Medidas

Esta é a lista final das medidas e de como cada uma soma. A coluna de que cada medida nasce está nas tabelas das seções 3 e 4, e a regra de que o teste "a soma do N0 é igual à soma do N1" vale só para a medida aditiva está em [camadas, medidas e aditividade](../camadas-modelo-marts.md#medidas-e-aditividade). A aditividade segue o [Kimball Group](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/).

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

Os percentuais, como o K6 e a margem, não são aditivos e não ficam em tabela: guardam-se o numerador e o denominador, somam-se e divide-se por último. Os custos não atribuídos são três colunas separadas, e não uma só 🧭, porque o K4 precisa do custo de consulta sem ligação e porque assim as medidas do N0 que existem no N1 continuam batendo com a soma dele.

<a name="rateio"></a>
## 6. Rateio dos custos de grão mais agregado

O rateio leva o custo do grão em que a source o entrega até as combinações de safra, produto e parceiro do N0. Não chega ao contrato, e o N1 não recebe custo de outro grão ([camadas, custo de outro grão](../camadas-modelo-marts.md#custo-de-outro-grao)). A regra de alocação é do negócio: a [alocação de fatos de grão mais agregado](http://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/allocated-fact) é técnica do Kimball Group, mas o critério de partilha vem da Tesouraria e da Controladoria.

**Peso.** O peso de um contrato é a sua `exposicao_media` no N1 do mês: a soma dos saldos diários de `int_fato_saldo_diario` sobre os dias corridos do mês. A fórmula do saldo médio é raciocínio deste projeto, sem fonte lida 🧭. A soma dos pesos da base é o divisor, e por isso o divisor comum do mês não muda o rateio.

**Funding.** O custo de `fp_funding` de um fundo em um mês é rateado só entre os contratos cedidos a esse fundo, os de `cedido` verdadeiro e `fundo` igual ao do custo. A cessão é a única prova de que o fundo financia o contrato. A parte de cada contrato é `custo_funding` vezes o peso dele sobre a soma dos pesos dos cedidos do fundo, e as partes somam por combinação de safra, produto e parceiro. O contrato não cedido não recebe funding, e a marca é `cedido` falso no N1. A parte do saldo que o fundo não financia não tem regra de partilha, e por isso não entra 🧭.

**Contábil.** Cada lançamento de `fp_lancamento` segue uma de duas rotas:

- **Com contrato no N1 do mês.** O lançamento vai direto à safra, ao produto e ao parceiro do contrato, sem rateio.
- **Sem contrato, ou com contrato fora do N1 do mês.** O valor entra no conjunto do mês e é rateado por exposição entre todos os contratos do N1 do mês, cedidos ou não.

O contábil rateado é medida à parte, e não entra no K3. O K2 compara o resultado gerencial com o contábil, e o contábil dentro do K3 tiraria o sentido da comparação. Não há plano de contas por natureza, e por isso o rateio não separa as contas de custo 🧭.

**Custo sem contrato ou sem exposição.** Vai para a linha de chaves 0, 0 e 0 (safra, produto e parceiro "não informado") do mês, e o total fecha:

- o custo de aquisição de proposta sem contrato, o custo de consulta sem contrato (sem ligação, ou de proposta que não virou contrato) e o custo de cobrança de contrato fora do N1 do mês vão para as três colunas `_nao_atribuido`;
- o funding de um fundo sem contrato cedido com exposição, e o contábil de um mês sem exposição, vão para `funding_rateado` e `contabil_rateado` da mesma linha.

**Arredondamento.** Cada rateio é feito em centavos. A parte exata de cada combinação recebe o piso em centavos, e os centavos que sobram para fechar o total vão, um a um, às combinações de maior resto. O empate se desfaz pela ordem da chave do N0 (`chave_safra`, `chave_produto`, `chave_parceiro`, crescente), que é decisão deste projeto 🧭. O piso vale também para valor negativo, e por isso o total do lançamento com sinal fecha. Com a mesma entrada, o resultado é o mesmo, como pede a [regra 1](../../engineering-guidelines.md#regra-determinismo-idempotencia).

**Prévia.** Na prévia, o funding e o contábil são o último dado conhecido, marcado como estimado, e `rateio_estimado` fica verdadeiro nas combinações que os recebem. No fechamento, só o dado real entra.

**Invariantes.** Para cada mês e versão, a soma de `funding_rateado` no N0 é igual à soma de `custo_funding` de `fp_funding`, e a de `contabil_rateado` é igual à soma de `valor_lancamento` de `fp_lancamento`. Para as medidas que existem nos dois marts, o N0 é igual ao N1, e o custo não atribuído se soma à parte.

<a name="pontos-em-aberto"></a>
## 7. Pontos em aberto

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| Se `receita_juros_mes` é o acumulado do mês, como o N1 a lê | dono do core | primeira carga real |
| Base do `valor_pago_em_cobranca` (pagamento confirmado dos contratos com registro de cobrança no mês), que inclui o que seria pago sem a cobrança | Cobrança | revisão do K5 |
| Fórmula do saldo médio (`exposicao_media`) e desempate do maior resto pela ordem da chave: raciocínio do projeto, sem fonte | desenvolvedor | revisão do rateio |
| Regra de partilha do saldo que os fundos não financiam e plano de contas por natureza: não existem, e por isso não entram no rateio | Tesouraria e Controladoria | decisão de negócio que os crie |
| `id_contrato` único entre os bancos, que a ligação das sources 3, 4, 5, 7 e 8 supõe | dono do core | conflito de `id_contrato` entre bancos |
| Região derivada do endereço ou do CEP: se vira dimensão conformada, ao lado das cinco da [seção 2](#dimensoes) | Risco | análise que exija recorte geográfico |
| Custos não atribuídos em três colunas, por tipo, e não em uma só: leitura do projeto, que o K4 e o teste de soma pedem | desenvolvedor | revisão do N0 na implementação |
| Mês e custo da proposta sem contrato: o mês de sua primeira versão e o custo da última versão conhecida | desenvolvedor | indicador de aquisição que o peça |
| Exposição média do mês corrente: dias corridos até a data de processamento | desenvolvedor | revisão do N1 na implementação |

<a name="fontes"></a>
## 8. Fontes

1. Kimball Group, técnicas de modelagem dimensional: [Tipo 1](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-1/) (o atributo novo sobrescreve o antigo e a dimensão guarda o valor mais recente) e [chave substituta](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/surrogate-key/) (inteiro simples e sem significado de negócio, com chave especial para o caso "não sei"), lidas em 2026-10-30. Além delas, [aditividade](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/) e [periodic snapshot](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/periodic-snapshot-fact-table/). A de aditividade foi lida em 2026-10-23, e a de periodic snapshot em 2026-10-30; os livros não foram lidos.
2. Kimball Group, [fatos alocados](http://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/allocated-fact): o fato de grão mais agregado se aloca ao grão da linha por regra de negócio, para ser fatiado por todas as dimensões. Lida em 2026-11-02. A regra de alocação deste documento é do negócio e do projeto, e a página não a define.
3. Kimball Group, [nulos em tabelas fato](http://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/fact-table-null): evita chave estrangeira nula e usa uma linha padrão na dimensão para o caso desconhecido ou não aplicável, base da linha "não informado" que recebe o custo não atribuído. Lida em 2026-11-02.
