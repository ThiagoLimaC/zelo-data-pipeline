---
Status: Em vigor
Versão: 1.9
Atualizado em: 2026-12-20
---

# Low-level design (LLD) do contrato de dados por source

> **Escopo:** define, para cada source do v1, o contrato de dados: as colunas que o pipeline exige, com obrigatoriedade, papel e origem rastreável, cada uma pelo nome real que a source usa. É o dono do fato de quais colunas carregam dado pessoal. O tipo e a nulabilidade de cada coluna são do [dicionário de dados das sources](./dicionario-das-sources.md), que este contrato aponta sem copiar. Detalha o que a [ADR 0012](../../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) decidiu quanto ao formato e não o reabre. A terminologia segue o [glossário](../../../glossario.md).
>
> **Convenção:** 🧭 marca posição do projeto que o dicionário de dados ainda não decidiu. As colunas, as chaves e os tipos das seis sources estão decididos no dicionário e não levam a marca. O que o dicionário não decide, como a conversão do estado em UF, fica nas premissas e pontos em aberto da [seção 6](#pontos-em-aberto).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a forma do contrato e das colunas ([seção 2](#forma-do-contrato));
- o dono do fato "quais colunas têm dado pessoal" ([seção 3](#dado-pessoal-e-dono-do-fato));
- o contrato de cada uma das seis sources ([seção 4](#contrato-por-source-colunas));
- a versão do contrato ([seção 5](#versao-do-contrato)).

**Não-metas:**

- Não escolhe formato nem ferramenta: o contrato é ODCS em YAML, e a validação de borda, o dbt e o Soda Core derivam dele ([ADR 0012](../../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).
- Não repete a ficha de carga nem a regra de cada mudança de esquema: a extração, a chave natural, a deduplicação, o atraso e o tratamento da coluna nova estão em [cargas e defeitos por source](./cargas.md).
- Não define a taxonomia das famílias de dado pessoal nem a técnica de mascaramento: o dono é o [security design](../../security-design/classificacao-e-mascaramento.md#32-campos-pessoais-por-source).
- Não define a unidade de consistência nem o fechamento mensal: esses temas estão em [consistência e mês fechado](../consistencia-mes-fechado.md).

<a name="forma-do-contrato"></a>
## 2. Forma do contrato

Cada source tem um contrato, e cada contrato lista as colunas pelo nome real que a source usa, o mesmo do dicionário. O contrato lista **só as colunas que o pipeline exige**: as chaves, as colunas de deduplicação, as que abrem versão ([modelo dimensional](../modelo-dimensional/modelo-dimensional-intermediate.md#colunas-que-abrem-versao)), as medidas do N1 e do N0 ([modelo dimensional, medidas](../modelo-dimensional/modelo-dimensional-marts.md#medidas)) e o CPF. Uma coluna que nenhum desses papéis pede não entra no contrato, e por isso, se a source a enviar, ela é descartada na borda ([mudança de esquema](./cargas.md#mudanca-de-esquema)). Essa é a minimização aplicada ao contrato.

Cada coluna do contrato declara:

| Campo | O que diz |
| --- | --- |
| Coluna | o nome na source, em fonte de código, igual ao do [dicionário](./dicionario-das-sources.md#forma-do-dicionario). O tipo e a nulabilidade moram só no dicionário, que é o dono do fato, e cada subseção da [seção 4](#contrato-por-source-colunas) aponta para a tabela dele |
| Obrigatória | `sim` ou `não`. A ausência de coluna obrigatória é violação de contrato e aborta o lote ([regra 12](../../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)). Coluna `não` pode faltar e entra com valor nulo. Não é a nulabilidade: ela diz se o valor pode ser nulo e é do dicionário |
| Papel | chave, ligação, abre versão, medida, atributo ou domínio. A coluna que o critério de "igual" ignora ([cargas, critério de igual](./cargas.md#igual-e-deduplicacao)) está listada no dicionário como fora do critério de igual |
| Origem | por que o pipeline exige a coluna: o indicador (K3, K4, K5 ou K6), a medida ou dimensão do LLD de camadas, ou a regra de carga |

**Formato.** No ODCS, o tipo (que vem do dicionário) é `logicalType`, a obrigatoriedade é `required` (que no padrão é falso se omitido, e por isso o contrato a escreve sempre) e a chave é `primaryKey`, com `primaryKeyPosition` na chave composta ([ODCS, esquema](https://bitol-io.github.io/open-data-contract-standard/latest/schema/)). O ODCS não tem campo próprio para dado pessoal: `classification` é um texto livre, e a marca de CPF vai numa propriedade própria do contrato (`customProperties`). O conversor do ODCS para a validação de borda e para o dbt é código nosso ([ADR 0012](../../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).

**Dois blocos.** Como a ficha, o contrato tem o bloco de perfil conferível e o de comportamento no tempo, e cada um mora num só lugar: a ficha de carga da source. Cada subseção da [seção 4](#contrato-por-source-colunas) aponta para os dois blocos da sua ficha e diz como o perfil é conferido. O perfil lista só colunas deste contrato. Um perfil medido em amostra confere o contrato, e não o substitui.

<a name="dado-pessoal-e-dono-do-fato"></a>
## 3. Dado pessoal e dono do fato

**O dono do fato "quais colunas têm dado pessoal" é este documento.** O contrato declara como dado pessoal só o CPF, nas sources 1, 3 e 4, e uma coluna que ele não declara não existe na bruta. O [security design](../../security-design/classificacao-e-mascaramento.md#32-campos-pessoais-por-source) continua dono da taxonomia (as famílias, as categorias e a base legal proposta) e da técnica de mascaramento por família. A lista de sources do v1 é do [contexto de negócio](../../../intention/business-context.md#71-universo-de-sources).

| Source | Coluna com dado pessoal declarada | Tratamento |
| --- | --- | --- |
| 1. Core de empréstimos | `cpf_cliente`, na tabela de contratos | mascarado na borda |
| 3. Parceiros de originação | `applicantCpf` | mascarado na borda |
| 4. Bureaus e bases externas | `cpf_consultado` | mascarado na borda |
| 5. Cobrança | nenhuma | |
| 7. Funding e cessão | nenhuma | |
| 8. Financeiro e contábil | nenhuma | |

Três regras valem para todos os contratos:

- **O contato, o endereço, o CEP e a renda não entram em nenhum contrato.** A família é descartada na borda de entrada e fica só nos sistemas de origem ([security design, técnica por família](../../security-design/classificacao-e-mascaramento.md#42-técnica-por-família-de-campo)). A renda em faixa, que o security design prevê para a família de renda e vínculo, só passa a valer se um contrato vier a declará-la. Se uma coluna dessa família chegar, ela é uma coluna não declarada e cai na regra de descarte. O estado, que a source 1 entrega por sigla ou por nome e a borda converte em UF, entra no contrato da source 1 como coluna convertida na borda e fica no cliente como quase-identificador generalizado ([seção 6](#pontos-em-aberto)).
- **O identificador direto é declarado só onde o pipeline precisa dele.** O CPF é declarado nas sources em que a ligação com o cliente exige o identificador substituto. A função de extração o troca pelo substituto na borda ([ADR 0006](../../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)). Se um identificador chegar dentro de uma coluna declarada, a função o mascara como nas demais sources.
- **As sources 7 e 8 não declaram CPF.** Elas passam pela função de extração como as demais, e o contrato de cada uma pede só o identificador do contrato. Uma coluna de identificação que chegasse seria descartada na borda como coluna não declarada.

<a name="contrato-por-source-colunas"></a>
## 4. Contrato por source

Cada tabela segue a [forma da seção 2](#forma-do-contrato). A chave de cada source é a da ficha de carga, e a coluna `banco` da source 1 é acrescentada pela função de extração, porque a réplica de cada banco não a traz.

<a name="contrato-source-1"></a>
### 4.1 Source 1: core de empréstimos

Conferido por `ddf`, em cada banco ([cargas, ficha da source 1](./cargas.md#ficha-source-1)). O tipo e a nulabilidade das colunas estão no [dicionário da source 1](./dicionario-das-sources.md#dicionario-source-1): [contratos](./dicionario-das-sources.md#dicionario-source-1-contratos) e [parcelas](./dicionario-das-sources.md#dicionario-source-1-parcelas) no banco de crédito, e [pagamentos](./dicionario-das-sources.md#dicionario-source-1-pagamentos) no banco de pagamentos. O perfil conferível e o comportamento no tempo estão nas fichas do banco de [crédito](./cargas.md#ficha-source-1-credito) e do banco de [pagamentos](./cargas.md#ficha-source-1-pagamentos).

<a name="contrato-source-1-credito"></a>
#### Banco de crédito

Tabela de contratos:

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `banco` | sim | chave (1) | chave da bruta |
| `id_contrato` | sim | chave (2) | histórico do contrato |
| `cpf_cliente` | não | ligação com o cliente | identificador substituto no N1. Sem ele, o registro vai para a quarentena por qualidade |
| `status` | sim | abre versão, domínio | histórico do contrato, K6 |
| `produto` | sim | abre versão | dimensão conformada, K3 |
| `id_parceiro` | não | abre versão | dimensão conformada, K3 |
| `condicoes_renegociadas` | não | abre versão | histórico do contrato |
| `quantidade_parcelas` | sim | abre versão | histórico do contrato: a renegociação pode alterá-lo |
| `data_origem` | sim | atributo | safra, K3 |
| `estado` | não | atributo, convertida em UF na borda | atributo generalizado do cliente em `dim_cliente`, quase-identificador no teste de k-anonimato ([seção 6](#pontos-em-aberto)). A source o entrega por sigla ou por nome, e o valor que não fecha em UF fica nulo. O `cep` não é declarado e é descartado |
| `saldo_devedor` | sim | medida, não abre versão | saldo e exposição, N1 e N0 |
| `valor_atualizado` | não | medida, não abre versão | saldo e exposição, N1 e N0 |
| `receita_juros_mes` | sim | medida | receita de juros, K3 |
| `updated_at` | não | atributo | fora do critério de "igual", porque a confiabilidade da coluna é desconhecida ([ficha](./cargas.md#ficha-source-1-credito)) |

Tabela de parcelas:

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `banco` | sim | chave (1) | chave da bruta |
| `id_parcela` | sim | chave (2) | histórico da parcela |
| `id_contrato` | sim | ligação | ligação com o pagamento no `int` |
| `situacao` | sim | abre versão, domínio | histórico da parcela |
| `data_vencimento` | sim | abre versão | histórico da parcela |
| `valor_devido` | sim | abre versão | histórico da parcela |
| `updated_at` | não | atributo | fora do critério de "igual", pelo mesmo motivo da tabela de contratos |

<a name="contrato-source-1-pagamentos"></a>
#### Banco de pagamentos

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `banco` | sim | chave (1) | chave da bruta |
| `id_pagamento` | sim | chave (2) | fato atômico do `int` |
| `id_parcela` | sim | ligação | ligação com a parcela no `int` |
| `valor_pago` | sim | medida | receita e custo atribuídos, K3 |
| `data_pagamento` | sim | origem de `valid_from`, janela | [janela de extração](./cargas.md#ficha-source-1-pagamentos) |
| `situacao` | sim | domínio | estorno e baixa duplicada ([matriz](./cargas.md#matriz-de-defeitos)) |
| `updated_at` | não | atributo | fora do critério de "igual" |

<a name="contrato-source-3"></a>
### 4.2 Source 3: parceiros de originação

Conferido por `outro meio` (API). Perfil e comportamento no tempo: [ficha da source 3](./cargas.md#ficha-source-3). O tipo e a nulabilidade das colunas estão no [dicionário de propostas](./dicionario-das-sources.md#dicionario-source-3-propostas).

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `partnerId` | sim | chave (1) | chave natural |
| `proposalId` | sim | chave (2) | chave natural |
| `proposalStatus` | sim | abre versão, domínio | histórico da proposta |
| `updatedAt` | sim | origem de `valid_from`, atributo | janela deslizante de N dias ([ficha](./cargas.md#ficha-source-3)), porque a API não filtra por data, e histórico da proposta |
| `applicantCpf` | não | ligação com o cliente | identificador substituto. Sem ele, o registro vai para a quarentena por qualidade |
| `productCode` | não | atributo | dimensão conformada, K3 |
| `acquisitionCost` | sim | abre versão, medida | custo de aquisição atribuído, K3, e histórico da proposta |
| `contractId` | não | ligação | liga a proposta ao contrato da source 1. Opcional porque a proposta pode não virar contrato |

<a name="contrato-source-4"></a>
### 4.3 Source 4: bureaus e bases externas

Conferido por `outro meio` (API com custo por consulta). Perfil e comportamento no tempo: [ficha da source 4](./cargas.md#ficha-source-4). O tipo e a nulabilidade das colunas estão no [dicionário de consultas](./dicionario-das-sources.md#dicionario-source-4-consultas). O payload da consulta existe só em memória até o mascaramento, e o contrato é a lista fechada do que fica ([security design, bureau](../../security-design/classificacao-e-mascaramento.md#43-bureau)).

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `id_consulta` | sim | chave | chave natural. A ausência aborta o lote |
| `bureau` | sim | atributo | marca `consulta_repetida`, K4 |
| `produto_consultado` | sim | atributo | marca `consulta_repetida`, K4 |
| `data_consulta` | sim | origem de `valid_from` | janela de extração |
| `cpf_consultado` | não | ligação com o cliente | identificador substituto e marca `consulta_repetida`. Sem ele, a consulta vai para a quarentena por qualidade |
| `versao_score` | sim | domínio | score de versões diferentes ([matriz](./cargas.md#matriz-de-defeitos)) |
| `custo_consulta` | sim | medida | K4 |
| `id_contrato_ou_proposta` | não | ligação | custo por contrato aprovado, K4 |

<a name="contrato-source-5"></a>
### 4.4 Source 5: cobrança

Conferido por `outro meio` (arquivo). Perfil e comportamento no tempo: [ficha da source 5](./cargas.md#ficha-source-5). O tipo e a nulabilidade das colunas estão no [dicionário de registros de cobrança](./dicionario-das-sources.md#dicionario-source-5-registros). O contrato não declara CPF, e o arquivo liga ao cliente pelo identificador do contrato, que a source 1 resolve.

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `Id do registro` | sim | chave | chave natural |
| `Tipo do registro` | sim | domínio | acordo ou acionamento |
| `Id do contrato` | sim | ligação, formato verificado | ligação com o contrato ([matriz](./cargas.md#matriz-de-defeitos)) |
| `Data de referência` | sim | origem de `valid_from` | defasagem de até 10 dias |
| `Situação do acordo` | não | abre versão, domínio | acordo que substitui o contrato original |
| `Valor do acordo` | não | medida | rentabilidade do contrato renegociado |
| `Data do registro` | sim | atributo | mês do custo de cobrança |
| `Custo de cobrança` | sim | medida | custo de cobrança atribuído, K5 |

<a name="contrato-source-7"></a>
### 4.5 Source 7: funding e cessão

Conferido por `outro meio` (planilha mensal). Perfil e comportamento no tempo: [ficha da source 7](./cargas.md#ficha-source-7). O tipo e a nulabilidade das colunas estão no dicionário, em [funding](./dicionario-das-sources.md#dicionario-source-7-funding) e em [cessão](./dicionario-das-sources.md#dicionario-source-7-cessao). A regra de CPF desta source está na [seção 3](#dado-pessoal-e-dono-do-fato).

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `Fundo` | sim | chave (1) do funding, atributo da cessão | chave natural do funding |
| `Mês de referência` | sim, no funding | chave (2) do funding | N0, mês de referência |
| `Custo de funding` | sim, no funding | medida | fato próprio do N0 |
| `Id do contrato cedido` | sim, na cessão | chave da cessão, ligação | liga a source 7 à source 1, marca de cessão |
| `Data da cessão` | não | data de início da cessão | marca de cessão do N1 |

A source 7 tem dois grãos ([ficha](./cargas.md#ficha-source-7)), e a obrigatoriedade vale por grão: uma linha de funding não precisa trazer o contrato cedido, e uma linha de cessão não precisa trazer o custo de funding.

<a name="contrato-source-8"></a>
### 4.6 Source 8: financeiro e contábil

Conferido por `outro meio` (ERP e planilha). Perfil e comportamento no tempo: [ficha da source 8](./cargas.md#ficha-source-8). O tipo e a nulabilidade das colunas estão no [dicionário de lançamentos](./dicionario-das-sources.md#dicionario-source-8-lancamentos). A regra de CPF desta source está na [seção 3](#dado-pessoal-e-dono-do-fato).

| Coluna | Obrigatória | Papel | Origem |
| --- | --- | --- | --- |
| `Conta contábil` | sim | chave (1), domínio | plano de contas ([matriz](./cargas.md#matriz-de-defeitos)) |
| `Id do lançamento` | sim | chave (2) | chave natural |
| `Mês de referência` | sim | chave (3) | N0, mês de referência |
| `Valor do lançamento` | sim | medida | fato próprio do N0 |
| `Id do contrato` | não | ligação | direto à combinação do contrato, se ele está no N1 do mês, ou rateio por exposição ([modelo dimensional](../modelo-dimensional/modelo-dimensional-marts.md#rateio)). Opcional porque o lançamento é de grão mais agregado que o contrato |

<a name="versao-do-contrato"></a>
## 5. Versão do contrato

O contrato tem o campo `version` do ODCS. O padrão não define compatibilidade entre versões, e por isso a regra é do projeto: duas versões do mesmo contrato não convivem. Quando a source muda de formato (a source 7 entre meses, por exemplo), o lote aborta ([mudança de esquema](./cargas.md#mudanca-de-esquema)), e a mudança se resolve com uma versão nova do contrato, publicada antes de o lote ser reprocessado. O contrato é atualizado quando chega coluna nova ou muda uma existente. Coluna nova só passa a existir na bruta depois de entrar no contrato, e uma coluna com dado pessoal entra declarada na [seção 3](#dado-pessoal-e-dono-do-fato).

<a name="pontos-em-aberto"></a>
## 6. Premissas e pontos em aberto

Cada linha é uma premissa 🧭 do projeto, não validada, com o gatilho que a reabre. Nenhum ponto desta seção segue sem premissa.

| Premissa | Dono | Gatilho |
| --- | --- | --- |
| O estado entra como atributo generalizado do cliente (quase-identificador), que a source 1 entrega e a extração converte em UF, sem dimensão nova, e conta no teste de k-anonimato com k = 4. A granularidade não passa do estado: cidade e faixa de CEP ficam fora, e o CEP continua fora do contrato ([modelo dimensional dos marts](../modelo-dimensional/modelo-dimensional-marts.md#dim-cliente)) | Risco | o teste de k-anonimato falhar com o estado, ou análise que exija recorte além do estado |

O score da source 4 (entrada do valor no contrato, que hoje guarda só a versão do score e o custo) é premissa de [cargas](./cargas.md#pontos-em-aberto).

<a name="fontes"></a>
## 7. Fontes

1. Open Data Contract Standard, [esquema](https://bitol-io.github.io/open-data-contract-standard/latest/schema/): campos `required`, `primaryKey`, `primaryKeyPosition`, `logicalType`, `physicalType`, `classification`, `tags`, `criticalDataElement`, `customProperties` e `quality` de uma propriedade do esquema. A página não define campo de dado pessoal. Lida em 2026-10-28.
2. ddf, [repositório](https://github.com/ThiagoLimaC/ddf) e [documentação](https://thiagolimac.github.io/ddf/): ferramenta que mede, por coluna, o tipo, o nulo, o único, o formato e os valores frequentes de um Postgres ou de um MariaDB.
