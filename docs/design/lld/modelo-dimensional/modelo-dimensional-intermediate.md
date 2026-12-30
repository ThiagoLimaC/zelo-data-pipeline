---
Status: Em vigor
Versão: 1.5
Atualizado em: 2026-12-29
---

# Low-level design (LLD) do modelo dimensional do `int` e dos fatos próprios

> **Escopo:** define, no nível lógico, as tabelas do `int` que o pipeline v1 constrói entre o dicionário das sources e os marts: os quatro históricos versionados, os cinco fatos atômicos e os fatos próprios de funding, cessão e lançamento, com grão, chaves, colunas, tipos, `papel_de_negocio`, `regras_de_negocio`, `origem` e `aditividade` das medidas. É o dono do fato "coluna de tabela do `int`", da forma da ficha e da tabela de colunas que os dois documentos do modelo seguem e da lista das colunas que abrem versão. As dimensões, o N1, o N0, a lista final das medidas e o rateio estão no [modelo dimensional dos marts](./modelo-dimensional-marts.md). A terminologia segue o [glossário](../../../glossario.md).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a forma da ficha de cada tabela e da tabela de colunas ([seção 2](#forma-do-modelo));
- os quatro históricos e os cinco fatos atômicos do `int` ([seção 3](#int));
- os fatos próprios de funding, cessão e lançamento, de grão mais agregado que o contrato ([seção 4](#fatos-proprios));
- a lista das colunas que abrem versão ([seção 5](#colunas-que-abrem-versao)).

O N1, o N0, as medidas finais e o rateio estão no [modelo dimensional dos marts](./modelo-dimensional-marts.md).

**Não-metas:**

- Não é físico. Distribuição, ordenação, materialização e teste do dbt não entram: o LLD não escolhe ferramenta nem mede desempenho ([camadas e modelo temporal](./camadas-e-modelo-temporal.md#camadas)).
- Não repete o nome, o tipo e a nulabilidade das colunas da source: o dono é o [dicionário de dados das sources](../sources/dicionario-das-sources.md#forma-do-dicionario). Cada coluna deste documento aponta a coluna da source de que nasce.
- Não repete a obrigatoriedade nem a marca de dado pessoal: o dono é o [contrato por source](../sources/contrato-por-source.md#forma-do-contrato).
- Não repete as regras do modelo temporal (eixos de tempo, derivação do histórico, junção temporal): o dono é [camadas e modelo temporal](./camadas-e-modelo-temporal.md#modelo-temporal). Este documento escolhe quais colunas abrem versão e as aplica a cada tabela.
- Não define a ficha de carga nem o critério de "igual": o dono é [cargas e defeitos por source](../sources/cargas.md#regras-comuns).

<a name="forma-do-modelo"></a>
## 2. Forma do modelo

Cada tabela dos dois documentos do modelo tem uma subseção com duas partes: a ficha e a tabela de colunas, no mesmo desenho do [dicionário das sources](../sources/dicionario-das-sources.md#forma-do-dicionario).

**Ficha da tabela.**

| Linha | O que diz |
| --- | --- |
| `papel_de_negocio` | o que a tabela representa para o negócio |
| `regras_de_negocio` | as regras que a tabela segue |
| Grão | o que uma linha representa ([glossário](../../../glossario.md)) |
| Chave natural | as colunas que identificam a entidade, na ordem da chave. Não existe nas dimensões que não vêm de uma source |
| Chave de versão ou chave da dimensão | a chave por linha da tabela: a chave de versão nos históricos e a chave da dimensão nas dimensões. Os fatos atômicos não têm chave de versão |
| Dicionário | a tabela da source de que a tabela nasce |

**Tabela de colunas.** Sete campos, mais um nas tabelas de fato:

| Campo | O que diz |
| --- | --- |
| Coluna | o nome no modelo, em fonte de código |
| Tipo | o tipo lógico do dicionário: texto, inteiro, número, data, data e hora ou booleano |
| Chave | `natural (n)` para a chave natural, com a posição, `versão` ou `dimensão` para a chave da tabela, ou `não` |
| `papel_de_negocio` | o que a coluna representa para o negócio |
| `regras_de_negocio` | as regras do valor, incluindo as derivações |
| `source` | a source de que a coluna vem, pelo número e pelo nome curto do [dicionário](../sources/dicionario-das-sources.md#forma-do-dicionario). `—` na coluna gerada pelo modelo |
| `origem` | a coluna da source de que nasce, ou a regra que a deriva |
| Aditividade | só nas medidas: `aditiva`, `semiaditiva` ou `não aditiva` ([Kimball Group, aditividade](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/)) |

**Nomes.** Os históricos levam o prefixo `int_hist_` e os fatos atômicos `int_fato_`. As dimensões levam `dim_`, os marts `n1_` e `n0_`, definidos no [modelo dimensional dos marts](./modelo-dimensional-marts.md), e os fatos próprios `fp_`. A chave da dimensão leva o prefixo `chave_`, e a chave natural mantém o nome da source quando a coluna existe nela. A coluna `banco` da source 1 é acrescentada pela extração ([dicionário](../sources/dicionario-das-sources.md#forma-do-dicionario)).

**Rastro comum do `int`.** Todas as tabelas do `int` e os fatos próprios levam `processamento_origem` (data): a data de processamento da partição bruta em que a linha apareceu pela primeira vez, o rastro do corte de conhecimento ([camadas, eixos de tempo](./camadas-e-modelo-temporal.md#eixos-de-tempo)). Os históricos levam também `chave_de_versao` (inteiro, a chave por linha), `valid_from` e `valid_to` (data), com `9999-12-31` em `valid_to` na versão corrente. Essas quatro colunas não se repetem nas tabelas de colunas das fichas, e cada ficha diz de onde vem o `valid_from`.

<a name="int"></a>
## 3. O `int`

![Linhagem do int: seis tabelas stg à esquerda e as nove tabelas do int à direita. A stg de contratos alimenta o histórico de contrato e o fato de saldo diário, a de parcelas alimenta o histórico de parcela e o fato de parcela, a de pagamentos alimenta o fato de pagamento, a de propostas alimenta o histórico de proposta, a de consultas alimenta o fato de consulta e a de registros de cobrança alimenta o histórico de acordo e o fato de registro de cobrança.](../../../assets/svg/design/lld/lld-modelo-logico-do-int.svg)

*Linhagem do `int`, como a vista de dependências do dbt. As `stg` estão em cinza, os históricos em azul e os fatos atômicos em verde. A seta liga a `stg` à tabela do `int` que ela alimenta. Os nomes das `stg` são lógicos. Fonte editável: [`lld-modelo-logico-do-int.drawio`](../../../assets/drawio/design/lld/lld-modelo-logico-do-int.drawio).*

O `int` tem duas famílias de tabela, como definem as [camadas](./camadas-e-modelo-temporal.md#camadas):

- **Histórico:** uma linha por versão de uma entidade que muda com o tempo, derivado dos snapshots diários e descartável ([camadas, histórico derivado](./camadas-e-modelo-temporal.md#scd2-derivado)). Cada histórico abre versão pelas colunas da [seção 5](#colunas-que-abrem-versao).
- **Fato atômico:** uma linha por evento, no grão em que ele acontece. O fato não tem chave de versão. Ele se liga à versão do histórico pela data do evento e pelo corte, na [junção temporal](./camadas-e-modelo-temporal.md#join-temporal), e, quando se liga a um histórico (o pagamento e a parcela), guarda a chave da versão que a junção escolheu.

<a name="int-historicos"></a>
### 3.1 Históricos

<a name="int-hist-contrato"></a>
#### 3.1.1 `int_hist_contrato`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o estado do contrato em cada intervalo de tempo: a condição de concessão e o ciclo de vida, com as renegociações |
| `regras_de_negocio` | uma versão nova nasce quando uma coluna da [seção 5](#colunas-que-abrem-versao) muda. A medida diária (saldo, valor atualizado, receita de juros) fica no fato de saldo diário. `valid_from` é a data de processamento em que a versão apareceu, porque a source não informa a vigência |
| Grão | uma versão de contrato |
| Chave natural | (`banco`, `id_contrato`) |
| Chave de versão | `chave_de_versao` |
| Dicionário | [contratos](../sources/dicionario-das-sources.md#dicionario-source-1-contratos) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_de_versao` | inteiro | versão | chave por linha do histórico | | — | gerada |
| `banco` | texto | natural (1) | banco de origem do contrato | | 1 core | acrescentada pela extração |
| `id_contrato` | texto | natural (2) | identificador do contrato | não muda na renegociação. É único entre os bancos 🧭, que a ligação das sources 3, 4, 5, 7 e 8 supõe ([premissa dos marts](./modelo-dimensional-marts.md#pontos-em-aberto)) | 1 core | `id_contrato` |
| `chave_cliente` | inteiro | não | titular do contrato | aponta para `dim_cliente`. Sem CPF, o registro vai para a quarentena | 1 core | `cpf_cliente`, trocado pelo substituto |
| `status` | texto | não | situação do contrato no ciclo de vida | abre versão. Domínio: `ativo`, `em_atraso`, `quitado`, `renegociado`, `baixado` | 1 core | `status` |
| `chave_produto` | inteiro | não | produto contratado | abre versão. Aponta para `dim_produto` | 1 core | `produto` |
| `chave_parceiro` | inteiro | não | parceiro que originou o contrato | abre versão. Aponta para `dim_parceiro`, e o app próprio cai em 0 | 1 core | `id_parceiro` |
| `condicoes_renegociadas` | texto | não | resumo das condições da última renegociação | abre versão. Nulo enquanto não houve renegociação | 1 core | `condicoes_renegociadas` |
| `quantidade_parcelas` | inteiro | não | número de parcelas contratado | abre versão. A renegociação pode alterá-lo | 1 core | `quantidade_parcelas` |
| `data_origem` | data | não | data de concessão | não muda depois da concessão. Define a safra de `dim_safra` | 1 core | `data_origem` |

<a name="int-hist-parcela"></a>
#### 3.1.2 `int_hist_parcela`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o estado de cada parcela em cada intervalo de tempo |
| `regras_de_negocio` | a parcela é uma entidade com ciclo de vida própria, uma tabela de estado versionada ([camadas, histórico da parcela](./camadas-e-modelo-temporal.md#historico-da-parcela)). A source só entrega a parcela em aberto, e a que some do snapshot fecha a versão. O pagamento referencia a parcela e fica no fato |
| Grão | uma versão de parcela |
| Chave natural | (`banco`, `id_parcela`) |
| Chave de versão | `chave_de_versao` |
| Dicionário | [parcelas](../sources/dicionario-das-sources.md#dicionario-source-1-parcelas) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_de_versao` | inteiro | versão | chave por linha do histórico | | — | gerada |
| `banco` | texto | natural (1) | banco de origem da parcela | | 1 core | acrescentada pela extração |
| `id_parcela` | texto | natural (2) | identificador da parcela | | 1 core | `id_parcela` |
| `id_contrato` | texto | não | contrato da parcela | liga ao contrato do mesmo banco | 1 core | `id_contrato` |
| `situacao` | texto | não | situação da parcela | abre versão. Domínio: `aberta`, `vencida`, `paga`, `renegociada` | 1 core | `situacao` |
| `data_vencimento` | data | não | vencimento da parcela | abre versão. Pode mudar na renegociação | 1 core | `data_vencimento` |
| `valor_devido` | número | não | valor da parcela no vencimento | abre versão. Em reais | 1 core | `valor_devido` |

<a name="int-hist-acordo"></a>
#### 3.1.3 `int_hist_acordo`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | a situação de cada acordo de cobrança em cada intervalo de tempo |
| `regras_de_negocio` | só os registros do tipo `acordo` entram. O acordo muda de situação (vigente, quitado, quebrado, cancelado) e pode substituir o contrato original ([cargas, matriz de defeitos](../sources/cargas.md#matriz-de-defeitos)). `valid_from` é a data de referência do arquivo, que a source informa |
| Grão | uma versão de acordo |
| Chave natural | `id_registro` |
| Chave de versão | `chave_de_versao` |
| Dicionário | [registros de cobrança](../sources/dicionario-das-sources.md#dicionario-source-5-registros) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` |
| --- | --- | --- | --- | --- | --- | --- |
| `chave_de_versao` | inteiro | versão | chave por linha do histórico | | — | gerada |
| `id_registro` | texto | natural (1) | identificador do acordo | | 5 cobrança | `Id do registro` |
| `id_contrato` | texto | não | contrato em atraso a que o acordo se refere | aponta para `id_contrato` da source 1 | 5 cobrança | `Id do contrato` |
| `situacao_acordo` | texto | não | situação do acordo | abre versão. Domínio: `vigente`, `quitado`, `quebrado`, `cancelado` | 5 cobrança | `Situação do acordo` |

<a name="int-hist-proposta"></a>
#### 3.1.4 `int_hist_proposta`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o estado e o custo de aquisição de cada proposta em cada intervalo de tempo |
| `regras_de_negocio` | a proposta muda de estado com o tempo e pode virar contrato. Tem histórico para a junção temporal valer no custo de aquisição: a reconstrução de um mês fechado (US3) pede o custo que a proposta tinha na data do evento. `valid_from` é a data de atualização, que a source informa. O reenvio igual é duplicata ([cargas, critério de igual](../sources/cargas.md#igual-e-deduplicacao)) |
| Grão | uma versão de proposta |
| Chave natural | (`id_parceiro`, `id_proposta`) |
| Chave de versão | `chave_de_versao` |
| Dicionário | [propostas](../sources/dicionario-das-sources.md#dicionario-source-3-propostas) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `chave_de_versao` | inteiro | versão | chave por linha do histórico | | — | gerada | |
| `id_parceiro` | texto | natural (1) | parceiro que enviou a proposta | aponta para `dim_parceiro` | 3 parceiros | `partnerId` | |
| `id_proposta` | texto | natural (2) | identificador da proposta no parceiro | | 3 parceiros | `proposalId` | |
| `chave_cliente` | inteiro | não | proponente | aponta para `dim_cliente`. Sem CPF, o registro vai para a quarentena | 3 parceiros | `applicantCpf`, trocado pelo substituto | |
| `chave_produto` | inteiro | não | produto solicitado | aponta para `dim_produto`. Nulo na source vira 0 | 3 parceiros | `productCode` | |
| `estado_proposta` | texto | não | estado da proposta | abre versão. Domínio: `em_analise`, `aprovada`, `recusada`, `contratada`, `cancelada` | 3 parceiros | `proposalStatus` | |
| `custo_aquisicao` | número | não | custo de aquisição que o parceiro atribui à proposta | abre versão. Em reais, maior ou igual a zero | 3 parceiros | `acquisitionCost` | aditiva entre propostas |
| `id_contrato` | texto | não | contrato originado pela proposta | nulo enquanto a proposta não vira contrato | 3 parceiros | `contractId` | |

<a name="int-fatos"></a>
### 3.2 Fatos atômicos

<a name="int-fato-saldo-diario"></a>
#### 3.2.1 `int_fato_saldo_diario`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o saldo do contrato em cada dia, a base da exposição média e da receita de juros do mês |
| `regras_de_negocio` | um [periodic snapshot](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/periodic-snapshot-fact-table/): o grão é o período, aqui o dia, e a linha existe para todo contrato da carteira naquele dia. A medida que varia todo dia vai para o fato e não abre versão ([camadas, colunas que abrem versão](./camadas-e-modelo-temporal.md#scd2-derivado)). `receita_juros_mes` é lida como o acumulado do mês até o dia, premissa 🧭 a confirmar com o dono do core, com um teste de dado que falha se o valor cair dentro do mesmo mês ([premissa dos marts](./modelo-dimensional-marts.md#pontos-em-aberto)) |
| Grão | um contrato em um dia |
| Chave natural | (`banco`, `id_contrato`, `data_referencia`) |
| Chave de versão | nenhuma |
| Dicionário | [contratos](../sources/dicionario-das-sources.md#dicionario-source-1-contratos) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `banco` | texto | natural (1) | banco de origem do contrato | | 1 core | acrescentada pela extração | |
| `id_contrato` | texto | natural (2) | identificador do contrato | | 1 core | `id_contrato` | |
| `data_referencia` | data | natural (3) | dia a que o saldo se refere | data de processamento da partição do snapshot | 1 core | derivada: data de processamento da partição bruta | |
| `saldo_devedor` | número | não | saldo que o cliente ainda deve | maior ou igual a zero, em reais | 1 core | `saldo_devedor` | semiaditiva: soma entre contratos, não entre dias |
| `valor_atualizado` | número | não | saldo com os encargos até o dia | nulo quando o contrato não está em atraso | 1 core | `valor_atualizado` | semiaditiva: soma entre contratos, não entre dias |
| `receita_juros_mes` | número | não | juros reconhecidos pela Zelo no mês até o dia | acumulado do mês. O último dia do mês dá o valor do mês | 1 core | `receita_juros_mes` | semiaditiva: soma entre contratos, não entre dias |

<a name="int-fato-pagamento"></a>
#### 3.2.2 `int_fato_pagamento`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | cada pagamento recebido de uma parcela, a base do valor pago e da receita |
| `regras_de_negocio` | o pagamento só cresce em tese, mas a source tem estorno e baixa duplicada, e por isso a situação muda ou a linha some ([dicionário](../sources/dicionario-das-sources.md#dicionario-source-1-pagamentos)). A parcela está em outro banco, o de crédito, e a ligação com a parcela e com o contrato é feita aqui, e não na carga. A versão do contrato é a última iniciada até a data do pagamento e, se não há, a primeira conhecida ([camadas, junção temporal](./camadas-e-modelo-temporal.md#join-temporal)). Cada mês de pagamento vem do último dia processado cuja janela (o mês corrente e o anterior) o alcança, e por isso a baixa que some da source some do fato. O pagamento em quarentena nesse dia mantém a última linha boa. A carga refaz do mês anterior ao da data informada ao último mês processado, e o último dia de um mês que falhou só entra quando reexecutado. O pagamento cuja parcela nunca foi vista em aberto fica sem contrato, com um teste de dado em aviso: é limite declarado, porque a source só entrega a parcela em aberto e nenhum mart usa hoje o pagamento |
| Grão | um pagamento |
| Chave natural | (`banco`, `id_pagamento`) |
| Chave de versão | nenhuma |
| Dicionário | [pagamentos](../sources/dicionario-das-sources.md#dicionario-source-1-pagamentos) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `banco` | texto | natural (1) | banco de pagamentos | | 1 core | acrescentada pela extração | |
| `id_pagamento` | texto | natural (2) | identificador do pagamento | | 1 core | `id_pagamento` | |
| `id_parcela` | texto | não | parcela que o pagamento quita | liga a `int_hist_parcela` pela chave natural da parcela | 1 core | `id_parcela` | |
| `id_contrato` | texto | não | contrato da parcela | derivada da ligação com a parcela. Nulo quando a parcela nunca foi vista em aberto | 1 core | derivada: `id_contrato` de `int_hist_parcela` | |
| `chave_de_versao_contrato` | inteiro | não | versão do contrato na data do pagamento | escolhida pela data do pagamento. 0 quando não há contrato | 1 core | derivada: `int_hist_contrato`, pela data de pagamento | |
| `data_pagamento` | data | não | data do pagamento | data do evento, sem hora | 1 core | `data_pagamento` | |
| `situacao` | texto | não | situação do pagamento | domínio: `confirmado`, `estornado`. Só o confirmado conta como valor pago | 1 core | `situacao` | |
| `valor_pago` | número | não | valor recebido | maior que zero, em reais | 1 core | `valor_pago` | aditiva |
| `mes_pagamento` | data | não | mês do pagamento | primeiro dia do mês de `data_pagamento`. É a chave que a carga substitui | 1 core | derivada: `data_pagamento` | |

<a name="int-fato-parcela"></a>
#### 3.2.3 `int_fato_parcela`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | cada parcela no seu vencimento, o valor devido e o atraso |
| `regras_de_negocio` | o fato guarda o que o histórico não guarda: o valor devido no vencimento como medida e o atraso, que muda todo dia e por isso não abre versão. O evento é o vencimento conhecido por último: a versão da parcela é a última iniciada até essa data e, se não há, a primeira conhecida, e o `valor_devido` é o dela |
| Grão | uma parcela |
| Chave natural | (`banco`, `id_parcela`) |
| Chave de versão | nenhuma |
| Dicionário | [parcelas](../sources/dicionario-das-sources.md#dicionario-source-1-parcelas) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `banco` | texto | natural (1) | banco de crédito | | 1 core | acrescentada pela extração | |
| `id_parcela` | texto | natural (2) | identificador da parcela | | 1 core | `id_parcela` | |
| `id_contrato` | texto | não | contrato da parcela | | 1 core | `id_contrato` | |
| `chave_de_versao_parcela` | inteiro | não | versão da parcela no vencimento | escolhida pela data de vencimento | 1 core | derivada: `int_hist_parcela`, pela data de vencimento | |
| `data_vencimento` | data | não | vencimento da parcela | o conhecido por último. Data do evento | 1 core | `data_vencimento` | |
| `valor_devido` | número | não | valor da parcela no vencimento | maior que zero, em reais | 1 core | `valor_devido` | aditiva |
| `dias_em_atraso` | inteiro | não | dias entre o vencimento e o corte efetivo, quando a parcela está vencida | só na parcela cuja versão corrente segue aberta como `vencida`, e zero nas demais | 1 core | derivada: `data_vencimento` e o [corte efetivo](../../../glossario.md) | não aditiva |

<a name="int-fato-consulta"></a>
#### 3.2.4 `int_fato_consulta`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | cada consulta paga a um bureau, a base do custo de consulta |
| `regras_de_negocio` | não tem histórico porque a consulta feita não muda: duas consultas parecidas são duas linhas, cada uma cobrada. Também não é `stg`, porque o `int` aplica regra nela: marca a repetição, resolve a ligação, conforma o produto e deduplica ([cargas, ficha da source 4](../sources/cargas.md#ficha-source-4)). A ligação `id_contrato_ou_proposta` da source se resolve em `id_contrato` ou em (`id_parceiro`, `id_proposta`), e fica nula quando a consulta não chegou a uma proposta |
| Grão | uma consulta paga |
| Chave natural | `id_consulta` |
| Chave de versão | nenhuma |
| Dicionário | [consultas](../sources/dicionario-das-sources.md#dicionario-source-4-consultas) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id_consulta` | texto | natural (1) | identificador da consulta no bureau | a ausência aborta o lote | 4 bureaus | `id_consulta` | |
| `bureau` | texto | não | bureau consultado | | 4 bureaus | `bureau` | |
| `chave_produto` | inteiro | não | produto para o qual a consulta foi feita | aponta para `dim_produto` | 4 bureaus | `produto_consultado` | |
| `chave_cliente` | inteiro | não | cliente consultado | aponta para `dim_cliente`. Sem CPF, a consulta vai para a quarentena | 4 bureaus | `cpf_consultado`, trocado pelo substituto | |
| `data_consulta` | data | não | data da consulta | data do evento, sem hora | 4 bureaus | `data_consulta` | |
| `versao_score` | texto | não | versão do modelo de score que respondeu | o valor do score não entra hoje ([dicionário, pontos em aberto](../sources/dicionario-das-sources.md#pontos-em-aberto)) | 4 bureaus | `versao_score` | |
| `id_contrato` | texto | não | contrato que motivou a consulta | nulo se a consulta é de proposta ou sem ligação | 4 bureaus | derivada: `id_contrato_ou_proposta` | |
| `id_parceiro` | texto | não | parceiro da proposta que motivou a consulta | nulo se a consulta é de contrato ou sem ligação | 4 bureaus | derivada: `id_contrato_ou_proposta` | |
| `id_proposta` | texto | não | proposta que motivou a consulta | nulo se a consulta é de contrato ou sem ligação | 4 bureaus | derivada: `id_contrato_ou_proposta` | |
| `consulta_repetida` | booleano | não | indica consulta redundante | verdadeiro quando há consulta do mesmo cliente, bureau e produto dentro da janela. A janela é parâmetro, sem valor no v1, e a marca não é calculada no v1 🧭 ([cargas](../sources/cargas.md#pontos-em-aberto)) | 4 bureaus | derivada: `chave_cliente`, `bureau`, `chave_produto`, `data_consulta` | |
| `custo_consulta` | número | não | valor cobrado pelo bureau | maior ou igual a zero, em reais | 4 bureaus | `custo_consulta` | aditiva |

<a name="int-fato-registro-cobranca"></a>
#### 3.2.5 `int_fato_registro_cobranca`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | cada acordo fechado ou acionamento feito pela assessoria, a base do custo de cobrança |
| `regras_de_negocio` | os dois tipos de registro entram, e o tipo está em `tipo_registro`. A situação do acordo no tempo está em `int_hist_acordo`, e o fato guarda só o que acontece uma vez: o custo e o valor negociado. Vale o último arquivo recebido |
| Grão | um acordo ou um acionamento |
| Chave natural | `id_registro` |
| Chave de versão | nenhuma |
| Dicionário | [registros de cobrança](../sources/dicionario-das-sources.md#dicionario-source-5-registros) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id_registro` | texto | natural (1) | identificador do acordo ou do acionamento | | 5 cobrança | `Id do registro` | |
| `tipo_registro` | texto | não | tipo do fato registrado | domínio: `acordo`, `acionamento` | 5 cobrança | `Tipo do registro` | |
| `id_contrato` | texto | não | contrato em atraso a que o registro se refere | aponta para `id_contrato` da source 1 | 5 cobrança | `Id do contrato` | |
| `data_registro` | data | não | data em que o acordo foi fechado ou o acionamento foi feito | data do evento, sem hora. Define o mês do custo de cobrança | 5 cobrança | `Data do registro` | |
| `custo_cobranca` | número | não | custo cobrado pela assessoria | maior ou igual a zero, em reais | 5 cobrança | `Custo de cobrança` | aditiva |
| `valor_acordo` | número | não | valor total negociado | nulo no acionamento. Maior que zero, em reais | 5 cobrança | `Valor do acordo` | aditiva |

<a name="fatos-proprios"></a>
## 4. Fatos próprios

![Linhagem dos fatos próprios: três tabelas stg à esquerda e três fatos próprios à direita. A stg de funding alimenta o fato de funding, a de cessão alimenta o fato de cessão e a de lançamentos alimenta o fato de lançamento.](../../../assets/svg/design/lld/lld-linhagem-dos-fatos-proprios.svg)

*Linhagem dos fatos próprios, como a vista de dependências do dbt. As `stg` estão em cinza e os fatos próprios em laranja. A seta liga a `stg` ao fato próprio que ela alimenta. Os nomes das `stg` são lógicos. Fonte editável: [`lld-linhagem-dos-fatos-proprios.drawio`](../../../assets/drawio/design/lld/lld-linhagem-dos-fatos-proprios.drawio).*

Os fatos próprios são os dados de grão mais agregado que o contrato: o funding e a cessão da source 7 e os lançamentos da source 8. Moram na camada tratada, ao lado do `int` e fora das nove tabelas dele, com o prefixo `fp_` e o rastro `processamento_origem` do `int` ([seção 2](#forma-do-modelo)). Cada um traz só as colunas do [contrato por source](../sources/contrato-por-source.md#contrato-source-7): a taxa e o saldo captado do funding, o valor da cessão e a descrição do lançamento ficam fora.

<a name="fp-funding"></a>
### 4.1 `fp_funding`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o custo de captar recursos de um fundo em um mês, a base do `funding_rateado` |
| `regras_de_negocio` | estimado na prévia pelo último dado conhecido, e real no fechamento ([cargas, ficha da source 7](../sources/cargas.md#ficha-source-7)) |
| Grão | um fundo em um mês |
| Chave natural | (`fundo`, `mes_referencia`) |
| Chave de versão | nenhuma |
| Dicionário | [funding](../sources/dicionario-das-sources.md#dicionario-source-7-funding) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fundo` | texto | natural (1) | fundo que financia a carteira | mesmo código de `fp_cessao.fundo` | 7 funding e cessão | `Fundo` | |
| `mes_referencia` | data | natural (2) | mês a que o custo se refere | primeiro dia do mês | 7 funding e cessão | `Mês de referência` | |
| `custo_funding` | número | não | custo de funding do fundo no mês | maior ou igual a zero, em reais | 7 funding e cessão | `Custo de funding` | aditiva |
| `estimado` | booleano | não | indica custo estimado | verdadeiro quando o valor é o último dado conhecido | 7 funding e cessão | derivada: marca de estimado da carga | |

<a name="fp-cessao"></a>
### 4.2 `fp_cessao`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o contrato cedido a um fundo, a prova de que o fundo o financia |
| `regras_de_negocio` | um contrato é cedido em um mês quando `data_cessao` (ou `processamento_origem`, se a data for nula) cai até o último dia do mês. A source não informa a saída de uma cessão, e por isso a lista é lida como cumulativa 🧭 ([premissas](#pontos-em-aberto)). Um contrato não está em mais de um fundo no mesmo mês, e a cessão parcial fica fora ([dicionário](../sources/dicionario-das-sources.md#dicionario-source-7-cessao)) |
| Grão | um contrato cedido |
| Chave natural | `id_contrato` |
| Chave de versão | nenhuma |
| Dicionário | [cessão](../sources/dicionario-das-sources.md#dicionario-source-7-cessao) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id_contrato` | texto | natural (1) | contrato cedido ao fundo | liga ao `id_contrato` da source 1 | 7 funding e cessão | `Id do contrato cedido` | |
| `fundo` | texto | não | fundo que recebeu o crédito | mesmo código de `fp_funding.fundo` | 7 funding e cessão | `Fundo` | |
| `data_cessao` | data | não | data em que o crédito foi cedido | nula quando o administrador não a informa | 7 funding e cessão | `Data da cessão` | |

<a name="fp-lancamento"></a>
### 4.3 `fp_lancamento`

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o lançamento contábil de uma conta em um mês, a base do `contabil_rateado` e da comparação do K2 |
| `regras_de_negocio` | o dado só é estável depois da conciliação. O lançamento ajustado depois do fechamento vira revisão, com versão nova do mês ([cargas, matriz de defeitos](../sources/cargas.md#matriz-de-defeitos)). Estimado na prévia pelo último dado conhecido ([cargas, ficha da source 8](../sources/cargas.md#ficha-source-8)) |
| Grão | um lançamento de uma conta em um mês |
| Chave natural | (`conta_contabil`, `id_lancamento`, `mes_referencia`) |
| Chave de versão | nenhuma |
| Dicionário | [lançamentos](../sources/dicionario-das-sources.md#dicionario-source-8-lancamentos) |

| Coluna | Tipo | Chave | `papel_de_negocio` | `regras_de_negocio` | `source` | `origem` | Aditividade |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `conta_contabil` | texto | natural (1) | conta do plano de contas | conta fora do plano vai para a quarentena | 8 financeiro e contábil | `Conta contábil` | |
| `id_lancamento` | texto | natural (2) | identificador do lançamento no ERP | | 8 financeiro e contábil | `Id do lançamento` | |
| `mes_referencia` | data | natural (3) | mês contábil do lançamento | primeiro dia do mês | 8 financeiro e contábil | `Mês de referência` | |
| `id_contrato` | texto | não | contrato a que o lançamento se refere | nulo quando o lançamento é de grão mais agregado | 8 financeiro e contábil | `Id do contrato` | |
| `valor_lancamento` | número | não | valor lançado | em reais, com sinal: o estorno e o ajuste têm sinal contrário | 8 financeiro e contábil | `Valor do lançamento` | aditiva |
| `estimado` | booleano | não | indica lançamento estimado | verdadeiro quando o valor é o último dado conhecido | 8 financeiro e contábil | derivada: marca de estimado da carga | |

<a name="colunas-que-abrem-versao"></a>
## 5. Colunas que abrem versão

Só a mudança de uma coluna descritiva abre versão, e a medida que varia todo dia fica no fato ([camadas, histórico derivado](./camadas-e-modelo-temporal.md#scd2-derivado)). Este documento é o dono da lista abaixo, que é também a lista do `check_cols` do [roteiro do teste](./camadas-e-modelo-temporal.md#roteiro-check-cols).

| Histórico | Abrem versão | Não abrem versão | Motivo |
| --- | --- | --- | --- |
| `int_hist_contrato` | `status`, `chave_produto`, `chave_parceiro`, `condicoes_renegociadas`, `quantidade_parcelas` | `data_origem`; `saldo_devedor`, `valor_atualizado` e `receita_juros_mes`, que estão no fato de saldo diário | `quantidade_parcelas` é a única coluna além das candidatas que o dicionário diz que a renegociação altera. `data_origem` não muda depois da concessão |
| `int_hist_parcela` | `situacao`, `data_vencimento`, `valor_devido` | `dias_em_atraso`, que está no fato de parcela | a situação, o vencimento e o valor devido mudam com o pagamento, o atraso e a renegociação |
| `int_hist_acordo` | `situacao_acordo` | | é a única coluna descritiva do acordo que muda |
| `int_hist_proposta` | `estado_proposta`, `custo_aquisicao` | | o estado muda com o tempo, e o custo de aquisição precisa valer na data do evento |

O `estado` do cliente não está no `int` nem abre versão: vai da `stg` para `dim_cliente`, que guarda o valor mais recente ([marts](./modelo-dimensional-marts.md#dim-cliente)).

`valor_principal` e `taxa_juros_mensal` do contrato ficam fora do modelo e não abrem versão: o dicionário não diz que a renegociação os altere, e nenhum indicador os usa. Só entram, por versão nova do contrato, se um indicador os pedir, e abrem versão apenas se a source os reescrever ([contrato por source, versão do contrato](../sources/contrato-por-source.md#versao-do-contrato)).

<a name="pontos-em-aberto"></a>
## 6. Premissas e pontos em aberto

Cada linha é uma premissa 🧭 do projeto, não validada, com o gatilho que a reabre. Nenhum ponto desta seção segue sem premissa.

| Premissa | Dono | Gatilho |
| --- | --- | --- |
| A lista da source 7 é cumulativa: o contrato cedido continua cedido, e a source não informa a saída de uma cessão ([`fp_cessao`](#fp-cessao)) | administrador do fundo | contrato cedido que volte à Zelo |

A janela da marca `consulta_repetida` é premissa de [cargas](../sources/cargas.md#pontos-em-aberto). As premissas das dimensões, do N1, do N0 e do rateio estão no [modelo dimensional dos marts](./modelo-dimensional-marts.md#pontos-em-aberto).

<a name="fontes"></a>
## 7. Fontes

1. Kimball Group, técnicas de modelagem dimensional: [periodic snapshot](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/periodic-snapshot-fact-table/) (o grão é o período) e [aditividade](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/). A primeira foi lida em 2026-10-30, e a de aditividade em 2026-10-23; os livros não foram lidos.
