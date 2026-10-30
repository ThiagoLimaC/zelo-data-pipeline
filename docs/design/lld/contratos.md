---
Status: Em vigor
Versão: 1.2
Atualizado em: 2026-10-30
---

# Low-level design (LLD) de contratos de dados por source

> **Escopo:** define, para cada source do v1, o contrato de dados: as colunas que o pipeline exige, com obrigatoriedade, papel, família de dado pessoal e origem rastreável. É o dono do fato de quais sources e colunas carregam dado pessoal. O nome, o tipo e a nulabilidade de cada coluna são do [dicionário de dados das sources](./esquemas-das-sources.md), que este catálogo aponta sem copiar. Detalha o que a [ADR 0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) decidiu quanto ao formato e não o reabre. A terminologia segue o [glossário](../../glossario.md).
>
> **Convenção:** 🧭 marca posição do projeto que o dicionário de dados ainda não decidiu. As colunas, as chaves e os tipos das sources 1, 3 e 4 estão decididos no dicionário e não levam a marca. As sources 5, 7 e 8 seguem como proposta com a marca 🧭 até o dicionário cobri-las, e o que depende de decisão de outra área também a leva (a confirmação é o ponto em aberto da [seção 6](#pontos-em-aberto)).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a forma do contrato e do catálogo por coluna ([seção 2](#forma-do-contrato));
- o dono do fato "quais sources têm dado pessoal" ([seção 3](#dado-pessoal-e-dono-do-fato));
- o catálogo de cada uma das seis sources ([seção 4](#catalogo-por-source));
- a versão do contrato ([seção 5](#versao-do-contrato)).

**Não-metas:**

- Não escolhe formato nem ferramenta: o contrato é ODCS em YAML, e a validação de borda, o dbt e o Soda Core derivam dele ([ADR 0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).
- Não repete a ficha de carga nem a regra de cada mudança de esquema: a extração, a chave natural, a deduplicação, o atraso e o tratamento da coluna nova estão em [cargas e defeitos por source](./cargas.md).
- Não define a taxonomia das famílias de dado pessoal nem a técnica de mascaramento: o dono é o [security design](../security-design.md#32-campos-pessoais-por-source).
- Não define a unidade de consistência nem o fechamento mensal: esses temas estão em [consistência e mês fechado](./consistencia-mes-fechado.md).

<a name="forma-do-contrato"></a>
## 2. Forma do contrato

Cada source tem um contrato, e cada contrato traz o catálogo por coluna. O catálogo lista **só as colunas que o pipeline exige**: as chaves, as colunas de deduplicação, as que abrem versão ([camadas, modelo e marts](./camadas-modelo-marts.md#scd2-derivado)), as medidas do N1 e do N0 ([medidas e aditividade](./camadas-modelo-marts.md#marts-e-grao)) e a classificação de dado pessoal. Uma coluna que nenhum desses papéis pede não entra no catálogo, e por isso, se a source a enviar, ela é descartada na borda ([mudança de esquema](./cargas.md#mudanca-de-esquema)). Essa é a minimização aplicada ao contrato.

Cada coluna do catálogo declara:

| Campo | O que diz |
| --- | --- |
| Coluna | o papel da coluna, em nome descritivo. O nome na source e o tipo moram só no [dicionário](./esquemas-das-sources.md#forma-do-dicionario), que é o dono do fato, e cada subseção da [seção 4](#catalogo-por-source) aponta para a tabela dele |
| Obrigatória | `sim` ou `não`. A ausência de coluna obrigatória é violação de contrato e aborta o lote ([regra 12](../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)). Coluna `não` pode faltar e entra com valor nulo. Não é a nulabilidade: ela diz se o valor pode ser nulo e é do dicionário |
| Papel | chave, ligação, abre versão, medida, atributo ou domínio. A coluna que o critério de "igual" ignora ([cargas, critério de igual](./cargas.md#igual-e-deduplicacao)) está listada no dicionário como fora do critério de igual |
| Família | a família de dado pessoal, da tabela do [security design](../security-design.md#32-campos-pessoais-por-source) |
| Origem | por que o pipeline exige a coluna: o indicador (K3, K4, K5 ou K6), a medida ou dimensão do LLD de camadas, ou a regra de carga |

**Formato.** No ODCS, o tipo (que vem do dicionário) é `logicalType`, a obrigatoriedade é `required` (que no padrão é falso se omitido, e por isso o contrato a escreve sempre) e a chave é `primaryKey`, com `primaryKeyPosition` na chave composta ([ODCS, esquema](https://bitol-io.github.io/open-data-contract-standard/latest/schema/)). O ODCS não tem campo próprio para dado pessoal: `classification` é um texto livre, e a família do catálogo vai numa propriedade própria do contrato (`customProperties`). O conversor do ODCS para a validação de borda e para o dbt é código nosso ([ADR 0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).

**Dois blocos.** Como a ficha, o contrato tem o bloco de perfil conferível e o de comportamento no tempo, e cada um mora num só lugar: a ficha de carga da source. Cada subseção da [seção 4](#catalogo-por-source) aponta para os dois blocos da sua ficha e diz como o perfil é conferido. O perfil lista só colunas deste catálogo. Um perfil medido em amostra confere o contrato, e não o substitui.

<a name="dado-pessoal-e-dono-do-fato"></a>
## 3. Dado pessoal e dono do fato

**O dono do fato "quais sources e colunas têm dado pessoal" é este documento.** Cada contrato declara a família de cada coluna, e uma coluna sem família declarada não existe no catálogo. O [security design](../security-design.md#32-campos-pessoais-por-source) continua dono da taxonomia (as famílias, as categorias e a base legal proposta) e da técnica de mascaramento por família. A lista de sources do v1 é do [contexto de negócio](../../intention/business-context.md#71-universo-de-sources).

Duas regras valem para todos os contratos:

- **O contato, o endereço, o CEP e a renda não entram em nenhum catálogo.** A família é descartada na borda de entrada e fica só nos sistemas de origem ([security design, técnica por família](../security-design.md#42-técnica-por-família-de-campo)). A renda em faixa, que o security design prevê para a família de renda e vínculo, só passa a valer se um catálogo vier a declará-la. Se uma coluna dessa família chegar, ela é uma coluna não declarada e cai na regra de descarte. A região derivada do endereço ou do CEP, que o security design prevê quando uma análise a pedir, entra no catálogo da source de origem como coluna derivada, e nenhuma análise a pede hoje ([seção 6](#pontos-em-aberto)).
- **O identificador direto é declarado só onde o pipeline precisa dele.** O CPF é declarado nas sources em que a ligação com o cliente exige o identificador substituto. A função de extração o troca pelo substituto na borda ([ADR 0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)). Se um identificador chegar dentro de uma coluna declarada, a função o mascara como nas demais sources.

**Divergência da source 8, resolvida.** As sources 7 e 8 passam pela função de extração, como as demais. O contrato de cada uma pede só o identificador do contrato, e não declara CPF nem nome. A pergunta "a source identifica o cliente?" deixa de importar, porque uma coluna de identificação que chegasse sem declaração seria descartada.

Resumo das famílias por source, que decorre dos catálogos da [seção 4](#catalogo-por-source):

| Source | Famílias declaradas no catálogo | Identificador direto declarado |
| --- | --- | --- |
| 1. Core de empréstimos | contrato, parcela e pagamento; identificação | CPF, mascarado |
| 3. Parceiros de originação | contrato, parcela e pagamento; identificação | CPF, mascarado |
| 4. Bureaus e bases externas | consulta e score de bureau; identificação | CPF, mascarado |
| 5. Cobrança | cobrança e acordo; contrato, parcela e pagamento | nenhum |
| 7. Funding e cessão | cessão e funding | nenhum |
| 8. Financeiro e contábil | lançamento contábil | nenhum |

<a name="catalogo-por-source"></a>
## 4. Catálogo por source

Cada tabela segue a [forma da seção 2](#forma-do-contrato). A chave de cada source é a da ficha de carga, e a coluna `banco` da source 1 é acrescentada pela função de extração, porque a réplica de cada banco não a traz. As tabelas das sources 5, 7 e 8 ainda trazem a coluna Tipo e a marca 🧭, até o dicionário cobri-las.

![Visão dimensional dos marts: o fato N1 (um contrato em um mês de referência) tem como dimensões próprias o contrato e o cliente. O fato N0 (um mês, safra, produto e parceiro, por versão) soma o N1 e recebe o fato próprio de funding e contábil. Mês de referência, safra, produto e parceiro são dimensões conformadas, desenhadas uma vez e ligadas ao N1 e ao N0.](../../assets/svg/lld-estrela-dos-marts.svg)

*Visão dimensional dos marts. A coluna do catálogo cuja origem é "dimensão conformada" alimenta uma das quatro dimensões em rosa. Fonte editável: [`lld-estrela-dos-marts.drawio`](../../assets/drawio/lld-estrela-dos-marts.drawio).*

<a name="contrato-source-1"></a>
### 4.1 Source 1: core de empréstimos

Conferido por `ddf`, em cada banco ([cargas, ficha da source 1](./cargas.md#ficha-source-1)). O nome, o tipo e a nulabilidade das colunas estão no [dicionário da source 1](./esquemas-das-sources.md#dicionario-source-1): [contratos](./esquemas-das-sources.md#dicionario-source-1-contratos) e [parcelas](./esquemas-das-sources.md#dicionario-source-1-parcelas) no banco de crédito, e [pagamentos](./esquemas-das-sources.md#dicionario-source-1-pagamentos) no banco de pagamentos. O perfil conferível e o comportamento no tempo estão nas fichas do banco de [crédito](./cargas.md#ficha-source-1-credito) e do banco de [pagamentos](./cargas.md#ficha-source-1-pagamentos).

<a name="contrato-source-1-credito"></a>
#### Banco de crédito

| Coluna | Obrigatória | Papel | Família | Origem |
| --- | --- | --- | --- | --- |
| banco | sim | chave (1) | nenhuma, metadado da extração | chave da bruta |
| identificador do contrato | sim | chave (2) | contrato, parcela e pagamento | histórico do contrato |
| identificador da parcela | sim | chave (2), na tabela de parcelas | contrato, parcela e pagamento | histórico da parcela |
| identificador do contrato, na parcela | sim | ligação | contrato, parcela e pagamento | ligação com o pagamento no `int` |
| CPF do cliente | não | ligação com o cliente | identificação | identificador substituto no N1. Sem ele, o registro vai para a quarentena por qualidade |
| status do contrato | sim | abre versão, domínio | contrato, parcela e pagamento | histórico do contrato, K6 |
| produto | sim | abre versão | contrato, parcela e pagamento | dimensão conformada, K3 |
| parceiro de originação | não | abre versão | contrato, parcela e pagamento | dimensão conformada, K3 |
| condições renegociadas | não | abre versão | contrato, parcela e pagamento | histórico do contrato |
| data de origem do contrato | sim | atributo | contrato, parcela e pagamento | safra, K3 |
| saldo devedor | sim | medida, não abre versão | contrato, parcela e pagamento | saldo e exposição, N1 e N0 |
| valor atualizado | não | medida, não abre versão | contrato, parcela e pagamento | saldo e exposição, N1 e N0 |
| receita de juros do mês | sim | medida | contrato, parcela e pagamento | receita de juros, K3 |
| situação da parcela | sim | abre versão, domínio | contrato, parcela e pagamento | histórico da parcela |
| vencimento da parcela | sim | abre versão | contrato, parcela e pagamento | histórico da parcela |
| valor devido da parcela | sim | abre versão | contrato, parcela e pagamento | histórico da parcela |
| data de atualização | não | atributo | contrato, parcela e pagamento | fora do critério de "igual", porque a confiabilidade da coluna é desconhecida ([ficha](./cargas.md#ficha-source-1-credito)) |

<a name="contrato-source-1-pagamentos"></a>
#### Banco de pagamentos

| Coluna | Obrigatória | Papel | Família | Origem |
| --- | --- | --- | --- | --- |
| banco | sim | chave (1) | nenhuma, metadado da extração | chave da bruta |
| identificador do pagamento | sim | chave (2) | contrato, parcela e pagamento | fato atômico do `int` |
| identificador da parcela | sim | ligação | contrato, parcela e pagamento | ligação com a parcela no `int` |
| valor do pagamento | sim | medida | contrato, parcela e pagamento | receita e custo atribuídos, K3 |
| data do pagamento | sim | origem de `valid_from`, janela | contrato, parcela e pagamento | [janela de extração](./cargas.md#ficha-source-1-pagamentos) |
| situação do pagamento | sim | domínio | contrato, parcela e pagamento | estorno e baixa duplicada ([matriz](./cargas.md#matriz-de-defeitos)) |
| data de atualização | não | atributo | contrato, parcela e pagamento | fora do critério de "igual" |

<a name="contrato-source-3"></a>
### 4.2 Source 3: parceiros de originação

Conferido por `outro meio` (API). Perfil e comportamento no tempo: [ficha da source 3](./cargas.md#ficha-source-3). O nome, o tipo e a nulabilidade das colunas estão no [dicionário de propostas](./esquemas-das-sources.md#dicionario-source-3-propostas).

| Coluna | Obrigatória | Papel | Família | Origem |
| --- | --- | --- | --- | --- |
| parceiro | sim | chave (1) | contrato, parcela e pagamento | chave natural |
| identificador da proposta | sim | chave (2) | contrato, parcela e pagamento | chave natural |
| estado da proposta | sim | domínio | contrato, parcela e pagamento | atualização da proposta |
| data de atualização | sim | atributo, filtro da extração | contrato, parcela e pagamento | extração incremental ([ficha](./cargas.md#ficha-source-3)) |
| CPF do proponente | não | ligação com o cliente | identificação | identificador substituto. Sem ele, o registro vai para a quarentena por qualidade |
| produto | não | atributo | contrato, parcela e pagamento | dimensão conformada, K3 |
| custo de aquisição | sim | medida | contrato, parcela e pagamento | custo de aquisição atribuído, K3 |
| identificador do contrato originado | não | ligação | contrato, parcela e pagamento | liga a proposta ao contrato da source 1. Opcional porque a proposta pode não virar contrato |

<a name="contrato-source-4"></a>
### 4.3 Source 4: bureaus e bases externas

Conferido por `outro meio` (API com custo por consulta). Perfil e comportamento no tempo: [ficha da source 4](./cargas.md#ficha-source-4). O nome, o tipo e a nulabilidade das colunas estão no [dicionário de consultas](./esquemas-das-sources.md#dicionario-source-4-consultas). O payload da consulta existe só em memória até o mascaramento, e o catálogo é a lista fechada do que fica ([security design, bureau](../security-design.md#43-bureau)).

| Coluna | Obrigatória | Papel | Família | Origem |
| --- | --- | --- | --- | --- |
| identificador da consulta | sim | chave | consulta e score de bureau | chave natural. A ausência aborta o lote |
| bureau | sim | atributo | consulta e score de bureau | marca `consulta_repetida`, K4 |
| produto consultado | sim | atributo | consulta e score de bureau | marca `consulta_repetida`, K4 |
| data da consulta | sim | origem de `valid_from` | consulta e score de bureau | janela de extração |
| CPF do consultado | não | ligação com o cliente | identificação | identificador substituto e marca `consulta_repetida`. Sem ele, a consulta vai para a quarentena por qualidade |
| versão do score | sim | domínio | consulta e score de bureau | score de versões diferentes ([matriz](./cargas.md#matriz-de-defeitos)) |
| custo da consulta | sim | medida | consulta e score de bureau | K4 |
| identificador do contrato ou da proposta | não | ligação | consulta e score de bureau | custo por contrato aprovado, K4 |

<a name="contrato-source-5"></a>
### 4.4 Source 5: cobrança

Conferido por `outro meio` (arquivo). Perfil e comportamento no tempo: [ficha da source 5](./cargas.md#ficha-source-5). O contrato não declara CPF, e o arquivo liga ao cliente pelo identificador do contrato, que a source 1 resolve.

| Coluna | Tipo | Obrigatória | Papel | Família | Origem |
| --- | --- | --- | --- | --- | --- |
| identificador do registro | texto | sim | chave 🧭 | cobrança e acordo | chave natural |
| tipo do registro | texto | sim | domínio | cobrança e acordo | acordo ou acionamento 🧭 |
| identificador do contrato | texto | sim | ligação, formato verificado | contrato, parcela e pagamento | ligação com o contrato ([matriz](./cargas.md#matriz-de-defeitos)) |
| data de referência | data | sim | origem de `valid_from` | cobrança e acordo | defasagem de até 10 dias |
| situação do acordo | texto | não | abre versão, domínio | cobrança e acordo | acordo que substitui o contrato original |
| valor do acordo | número | não | medida | cobrança e acordo | rentabilidade do contrato renegociado |
| custo de cobrança | número | sim | medida | cobrança e acordo | custo de cobrança atribuído, K5 |

<a name="contrato-source-7"></a>
### 4.5 Source 7: funding e cessão

Conferido por `outro meio` (planilha mensal). Perfil e comportamento no tempo: [ficha da source 7](./cargas.md#ficha-source-7). O contrato pede só o identificador do contrato cedido.

| Coluna | Tipo | Obrigatória | Papel | Família | Origem |
| --- | --- | --- | --- | --- | --- |
| fundo | texto | sim, no funding | chave (1) do funding 🧭 | cessão e funding | chave natural |
| mês de referência | data | sim, no funding | chave (2) do funding 🧭 | cessão e funding | N0, mês de referência |
| custo de funding | número | sim, no funding | medida | cessão e funding | fato próprio do N0 |
| identificador do contrato cedido | texto | sim, na cessão | chave da cessão 🧭, ligação | cessão e funding | liga a source 7 à source 1, marca de cessão |
| data da cessão | data | não | origem de `valid_from` | cessão e funding | marca de cessão do N1 |

A source 7 tem dois grãos ([ficha](./cargas.md#ficha-source-7)), e a obrigatoriedade vale por grão: uma linha de funding não precisa trazer o contrato cedido, e uma linha de cessão não precisa trazer o custo de funding.

<a name="contrato-source-8"></a>
### 4.6 Source 8: financeiro e contábil

Conferido por `outro meio` (ERP e planilha). Perfil e comportamento no tempo: [ficha da source 8](./cargas.md#ficha-source-8). O contrato pede só o identificador do contrato.

| Coluna | Tipo | Obrigatória | Papel | Família | Origem |
| --- | --- | --- | --- | --- | --- |
| conta contábil | texto | sim | chave (1) 🧭, domínio | lançamento contábil | plano de contas ([matriz](./cargas.md#matriz-de-defeitos)) |
| lançamento | texto | sim | chave (2) 🧭 | lançamento contábil | chave natural |
| mês de referência | data | sim | chave (3) 🧭 | lançamento contábil | N0, mês de referência |
| valor do lançamento | número | sim | medida | lançamento contábil | fato próprio do N0 |
| identificador do contrato | texto | não | ligação | lançamento contábil | rateio até o contrato, em aberto. Opcional porque o lançamento é de grão mais agregado que o contrato |

<a name="versao-do-contrato"></a>
## 5. Versão do contrato

O contrato tem o campo `version` do ODCS. O padrão não define compatibilidade entre versões, e por isso a regra é do projeto: duas versões do mesmo contrato não convivem. Quando a source muda de formato (a source 7 entre meses, por exemplo), o lote aborta ([mudança de esquema](./cargas.md#mudanca-de-esquema)), e a mudança se resolve com uma versão nova do contrato, publicada antes de o lote ser reprocessado. Coluna nova só passa a existir na bruta depois de entrar no catálogo e de ganhar uma família.

<a name="pontos-em-aberto"></a>
## 6. Pontos em aberto

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| Colunas, tipos e obrigatoriedade do catálogo das sources 5, 7 e 8, que seguem como proposta até o dicionário as cobrir | áreas donas das sources ([universo de sources](../../intention/business-context.md#71-universo-de-sources)) | dicionário das sources 5, 7 e 8 |
| Lista exata das colunas que abrem versão e das medidas, além das candidatas de [camadas, modelo e marts](./camadas-modelo-marts.md#scd2-derivado) | áreas donas das sources | decisão do modelo dimensional |
| Colunas fora do critério de igual nas sources 5, 7 e 8: confirmar quais colunas de negócio variam sem mudar o fato | áreas donas das sources | dicionário das sources 5, 7 e 8 e primeira carga |
| Entrada do valor do score no catálogo da source 4, que hoje guarda só a versão do score e o custo. O valor volta por versão nova do contrato | Risco | indicador que use o score ([cargas](./cargas.md#pontos-em-aberto)) |
| Região derivada do endereço ou do CEP: em qual source ela nasce, com que granularidade (estado, cidade ou faixa de CEP) e se vira dimensão conformada do N1 e do N0. Entra como quase-identificador, e o CEP continua fora | Risco | análise que exija recorte geográfico |
| Rateio dos custos de grão mais agregado (funding e contábil) até o contrato, que o identificador opcional do contrato na source 8 só viabiliza quando vem | Controladoria | dicionário da source 8 ([cargas](./cargas.md#pontos-em-aberto)) |

<a name="fontes"></a>
## 7. Fontes

1. Open Data Contract Standard, [esquema](https://bitol-io.github.io/open-data-contract-standard/latest/schema/): campos `required`, `primaryKey`, `primaryKeyPosition`, `logicalType`, `physicalType`, `classification`, `tags`, `criticalDataElement`, `customProperties` e `quality` de uma propriedade do esquema. A página não define campo de dado pessoal. Lida em 2026-10-28.
2. ddf, [repositório](https://github.com/ThiagoLimaC/ddf) e [documentação](https://thiagolimac.github.io/ddf/): ferramenta que mede, por coluna, o tipo, o nulo, o único, o formato e os valores frequentes de um Postgres ou de um MariaDB.
