---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-10-30
---

# Low-level design (LLD) do dicionário de dados das sources

> **Escopo:** descreve, para cada source do v1, as tabelas e as colunas que a source entrega, com tipo, chave, nulabilidade, `papel_de_negocio` e `regras_de_negocio`. É o dono do fato "coluna da source": nome, tipo, nulabilidade e significado de negócio. O [catálogo de contratos](./contratos.md#catalogo-por-source) aponta para este documento e guarda só o que o pipeline exige de cada coluna. Esta versão cobre as sources 1, 3 e 4. As sources 5, 7 e 8 ficam para uma versão seguinte e, até lá, seguem como proposta (🧭) no catálogo. A terminologia segue o [glossário](../../glossario.md).
>
> **Convenção:** as sources são fictícias, e este dicionário é autoral: o realismo vem da descrição de cada coluna e da modelagem do LLD, e não de uma medição. Nenhuma linha foi confrontada com uma source externa.

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a forma do dicionário e as duas linhas fixas de cada tabela ([seção 2](#forma-do-dicionario));
- as tabelas da source 1 ([seção 3](#dicionario-source-1)), da source 3 ([seção 4](#dicionario-source-3)) e da source 4 ([seção 5](#dicionario-source-4));
- todas as colunas que a source entrega, inclusive as que o pipeline não usa e as que são descartadas na borda.

**Não-metas:**

- Não lista coluna derivada pelo pipeline, como a marca `consulta_repetida` ou a marca `tardio`. Essas marcas são do catálogo e dos pontos em aberto.
- Não declara família de dado pessoal nem o papel analítico da coluna (chave, ligação, medida, abre versão). Esses fatos são do [catálogo de contratos](./contratos.md#forma-do-contrato).
- Não diz quais colunas abrem versão nem quais são medidas: isso é decisão do modelo ([camadas, modelo e marts](./camadas-modelo-marts.md#scd2-derivado)).
- Não repete a regra comum de deduplicação, que está em [cargas, critério de igual](./cargas.md#igual-e-deduplicacao).

<a name="forma-do-dicionario"></a>
## 2. Forma do dicionário

Cada source tem uma seção, e cada tabela da source tem uma subseção com duas partes: a ficha da tabela e a tabela de colunas.

**Ficha da tabela.** Quatro linhas:

| Linha | O que diz |
| --- | --- |
| `papel_de_negocio` | o que a tabela representa para o negócio |
| `regras_de_negocio` | as regras que a tabela segue, como o grão e o ciclo de vida |
| Chave natural | as colunas que identificam uma linha, na ordem da chave. É linha fixa de toda tabela |
| Fora do critério de igual | as colunas que o critério de "igual" ignora, ou "nenhuma". É linha fixa de toda tabela |

A deduplicação não tem linha própria. A regra é comum e mora em [cargas, critério de igual](./cargas.md#igual-e-deduplicacao), que lê as duas linhas fixas deste dicionário. As exceções das sources 3 e 4 ficam nas fichas de carga.

**Tabela de colunas.** Seis campos por coluna:

| Campo | O que diz |
| --- | --- |
| Coluna | o nome na source, em fonte de código |
| Tipo | o tipo lógico: texto, inteiro, número, data, data e hora ou booleano |
| Chave | `sim`, com a posição entre parênteses quando a chave é composta, ou `não` |
| Nulável | `sim` se o valor pode ser nulo na source, `não` se não pode |
| `papel_de_negocio` | o que a coluna representa para o negócio |
| `regras_de_negocio` | as regras do valor, incluindo o domínio quando a coluna tem um |

**Nulabilidade e obrigatoriedade são fatos distintos.** A nulabilidade é do dicionário: diz se o valor pode ser nulo. A obrigatoriedade é do [catálogo](./contratos.md#forma-do-contrato): diz se a coluna pode faltar no lote sem abortá-lo.

**Nome da coluna.** O estilo segue a natureza da source: `snake_case` no banco do core e na API do bureau, `camelCase` na API dos parceiros. O nome `updated_at` fica como a source o entrega. O catálogo continua descrevendo a coluna pelo papel, e por isso o casamento entre catálogo e dicionário se confere pela subseção, que o catálogo aponta ([seção 6](#pontos-em-aberto)).

**Dado pessoal descartado.** O contato, o endereço, o CEP e a renda existem na source e por isso entram no dicionário, sem valor, com a regra "descartada na borda". O destino delas está em [contratos, dado pessoal e dono do fato](./contratos.md#dado-pessoal-e-dono-do-fato).

**Auditoria.** A palavra tem aqui só o sentido da modelagem dimensional: coluna que o pipeline acrescenta à linha, como `processamento_origem`. Coluna da source que o critério de "igual" ignora é "fora do critério de igual" e aparece na linha fixa da ficha.

**A coluna `banco`.** Na source 1, a chave natural leva o banco de origem, que não é coluna da source. Por isso `banco` aparece só na linha da chave natural, e não na tabela de colunas. Como ela é acrescentada está em [cargas, ficha da source 1](./cargas.md#ficha-source-1).

<a name="dicionario-source-1"></a>
## 3. Source 1: core de empréstimos

O core tem dois bancos PostgreSQL. O banco de crédito tem as tabelas de contratos e de parcelas. O banco de pagamentos tem a tabela de pagamentos. O catálogo correspondente está em [contratos, source 1](./contratos.md#contrato-source-1).

<a name="dicionario-source-1-contratos"></a>
### 3.1 Contratos (banco de crédito)

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o empréstimo pessoal concedido a um cliente: uma linha por contrato, com as condições de concessão e o estado atual |
| `regras_de_negocio` | o contrato nasce na concessão e é reescrito pela renegociação, que mantém o identificador. O estado muda com o tempo, inclusive de forma retroativa |
| Chave natural | (`banco`, `id_contrato`) |
| Fora do critério de igual | `updated_at` |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `id_contrato` | texto | sim | não | identificador do contrato | único dentro do banco. Não muda na renegociação |
| `cpf_cliente` | texto | não | sim | CPF do titular do contrato | 11 dígitos. Nulo quando o cadastro está incompleto. O tratamento do CPF está em [contratos, dado pessoal e dono do fato](./contratos.md#dado-pessoal-e-dono-do-fato) |
| `status` | texto | não | não | situação do contrato no ciclo de vida | domínio: `ativo`, `em_atraso`, `quitado`, `renegociado`, `baixado` |
| `produto` | texto | não | não | produto de crédito contratado | código do produto, do cadastro de produtos da Zelo |
| `id_parceiro` | texto | não | sim | parceiro que originou o contrato | nulo quando a origem é o app próprio |
| `condicoes_renegociadas` | texto | não | sim | resumo das condições da última renegociação | nulo enquanto o contrato não foi renegociado |
| `data_origem` | data | não | não | data de concessão do contrato | não é alterada depois da concessão |
| `valor_principal` | número | não | não | valor emprestado na concessão | maior que zero, em reais |
| `quantidade_parcelas` | inteiro | não | não | número de parcelas contratado | maior que zero. A renegociação pode alterá-lo |
| `taxa_juros_mensal` | número | não | não | taxa de juros mensal do contrato | percentual ao mês, maior ou igual a zero |
| `saldo_devedor` | número | não | não | saldo que o cliente ainda deve | maior ou igual a zero, em reais, na data de referência da linha |
| `valor_atualizado` | número | não | sim | saldo devedor com os encargos até a data de referência da linha | nulo quando o contrato não está em atraso |
| `receita_juros_mes` | número | não | não | juros reconhecidos pela Zelo no mês corrente | maior ou igual a zero, em reais |
| `updated_at` | data e hora | não | sim | momento da última alteração da linha no banco | a confiabilidade é desconhecida: a renegociação pode não atualizá-lo. Por isso não entra no critério de "igual" |
| `telefone` | texto | não | sim | telefone de contato do titular | descartada na borda |
| `email` | texto | não | sim | e-mail de contato do titular | descartada na borda |
| `endereco` | texto | não | sim | endereço residencial do titular | descartada na borda |
| `cep` | texto | não | sim | CEP do endereço do titular | descartada na borda |
| `renda_mensal` | número | não | sim | renda mensal declarada pelo titular | descartada na borda |

<a name="dicionario-source-1-parcelas"></a>
### 3.2 Parcelas (banco de crédito)

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | cada parcela devida de um contrato: uma linha por parcela em aberto |
| `regras_de_negocio` | a parcela pertence a um contrato. A situação muda com o pagamento, o atraso e a renegociação, e a tabela guarda só as parcelas em aberto |
| Chave natural | (`banco`, `id_parcela`) |
| Fora do critério de igual | `updated_at` |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `id_parcela` | texto | sim | não | identificador da parcela | único dentro do banco |
| `id_contrato` | texto | não | não | contrato ao qual a parcela pertence | aponta para `id_contrato` de contratos, no mesmo banco |
| `numero_parcela` | inteiro | não | não | posição da parcela na sequência do contrato | de 1 até `quantidade_parcelas` |
| `situacao` | texto | não | não | situação da parcela | domínio: `aberta`, `vencida`, `paga`, `renegociada` |
| `data_vencimento` | data | não | não | data de vencimento da parcela | pode mudar na renegociação |
| `valor_devido` | número | não | não | valor da parcela na data de vencimento | maior que zero, em reais |
| `updated_at` | data e hora | não | sim | momento da última alteração da linha no banco | a confiabilidade é desconhecida. Não entra no critério de "igual" |

<a name="dicionario-source-1-pagamentos"></a>
### 3.3 Pagamentos (banco de pagamentos)

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | cada pagamento recebido de uma parcela: uma linha por pagamento |
| `regras_de_negocio` | o pagamento é um fato que, em tese, só cresce. A source tem estorno e baixa duplicada, e por isso o mesmo pagamento pode mudar de situação ou sumir da tabela |
| Chave natural | (`banco`, `id_pagamento`) |
| Fora do critério de igual | `updated_at` |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `id_pagamento` | texto | sim | não | identificador do pagamento | único dentro do banco |
| `id_parcela` | texto | não | não | parcela que o pagamento quita | aponta para `id_parcela` de parcelas, que está em outro banco. A ligação é feita no `int`, e não na carga |
| `valor_pago` | número | não | não | valor recebido | maior que zero, em reais |
| `data_pagamento` | data | não | não | data em que o pagamento ocorreu | data do evento, sem hora |
| `situacao` | texto | não | não | situação do pagamento | domínio: `confirmado`, `estornado` |
| `meio_pagamento` | texto | não | não | meio pelo qual o pagamento foi feito | domínio: `pix`, `boleto`, `debito_em_conta` |
| `updated_at` | data e hora | não | sim | momento da última alteração da linha no banco | não entra no critério de "igual" |

<a name="dicionario-source-3"></a>
## 4. Source 3: parceiros de originação

A API de cada parceiro devolve as propostas no mesmo formato. O catálogo correspondente está em [contratos, source 3](./contratos.md#contrato-source-3), e a carga em [cargas, ficha da source 3](./cargas.md#ficha-source-3).

<a name="dicionario-source-3-propostas"></a>
### 4.1 Propostas

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | a solicitação de crédito que um parceiro envia à Zelo: uma linha por proposta, com o custo de aquisição atribuído ao parceiro |
| `regras_de_negocio` | a proposta muda de estado com o tempo e pode virar um contrato na source 1 ou não. O reenvio da mesma proposta é comum |
| Chave natural | (`partnerId`, `proposalId`) |
| Fora do critério de igual | `updatedAt` |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `partnerId` | texto | sim (1) | não | parceiro que enviou a proposta | código do parceiro integrado por API |
| `proposalId` | texto | sim (2) | não | identificador da proposta no parceiro | único dentro do parceiro |
| `proposalStatus` | texto | não | não | estado da proposta | domínio: `em_analise`, `aprovada`, `recusada`, `contratada`, `cancelada` |
| `updatedAt` | data e hora | não | não | momento da última alteração da proposta | muda a cada alteração da proposta. Não entra no critério de "igual" |
| `createdAt` | data e hora | não | não | momento em que o parceiro criou a proposta | não muda depois da criação |
| `applicantCpf` | texto | não | sim | CPF do proponente | 11 dígitos. O tratamento do CPF está em [contratos, dado pessoal e dono do fato](./contratos.md#dado-pessoal-e-dono-do-fato) |
| `productCode` | texto | não | sim | produto solicitado | código do produto, do cadastro de produtos da Zelo |
| `requestedAmount` | número | não | não | valor solicitado | maior que zero, em reais |
| `requestedInstallments` | inteiro | não | não | número de parcelas solicitado | maior que zero |
| `acquisitionCost` | número | não | não | custo de aquisição que o parceiro atribui à proposta | maior ou igual a zero, em reais |
| `contractId` | texto | não | sim | contrato originado pela proposta | nulo enquanto a proposta não vira contrato. Aponta para `id_contrato` da source 1 |
| `applicantPhone` | texto | não | sim | telefone de contato do proponente | descartada na borda |
| `applicantEmail` | texto | não | sim | e-mail de contato do proponente | descartada na borda |
| `applicantAddress` | texto | não | sim | endereço do proponente | descartada na borda |
| `applicantZipCode` | texto | não | sim | CEP do proponente | descartada na borda |
| `declaredIncome` | número | não | sim | renda mensal declarada pelo proponente | descartada na borda |

<a name="dicionario-source-4"></a>
## 5. Source 4: bureaus e bases externas

O bureau cobra cada consulta, e cada consulta vira uma linha. O catálogo correspondente está em [contratos, source 4](./contratos.md#contrato-source-4), e a carga em [cargas, ficha da source 4](./cargas.md#ficha-source-4).

<a name="dicionario-source-4-consultas"></a>
### 5.1 Consultas

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | a consulta de crédito de um cliente a um bureau: uma linha por consulta paga, com o custo cobrado e a versão do score devolvido |
| `regras_de_negocio` | a consulta feita não muda. Duas consultas parecidas são duas linhas, cada uma com o seu identificador, porque cada uma é cobrada |
| Chave natural | `id_consulta` |
| Fora do critério de igual | nenhuma |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `id_consulta` | texto | sim | não | identificador da consulta no bureau | único. A ausência aborta o lote |
| `bureau` | texto | não | não | bureau consultado | código do bureau contratado |
| `produto_consultado` | texto | não | não | produto de crédito para o qual a consulta foi feita | código do produto, do cadastro de produtos da Zelo |
| `data_consulta` | data | não | não | data em que a consulta foi feita | data do evento, sem hora |
| `cpf_consultado` | texto | não | sim | CPF do cliente consultado | 11 dígitos. O tratamento do CPF está em [contratos, dado pessoal e dono do fato](./contratos.md#dado-pessoal-e-dono-do-fato) |
| `versao_score` | texto | não | não | versão do modelo de score que respondeu | domínio: as versões publicadas pelo bureau |
| `custo_consulta` | número | não | não | valor cobrado pelo bureau pela consulta | maior ou igual a zero, em reais |
| `id_contrato_ou_proposta` | texto | não | sim | contrato ou proposta que motivou a consulta | nulo quando a consulta não chegou a uma proposta |
| `score` | inteiro | não | sim | valor do score devolvido | fora do catálogo hoje, e por isso descartada na borda. Entra por versão nova do contrato quando um indicador usar o score ([seção 6](#pontos-em-aberto)) |
| `renda_estimada` | número | não | sim | renda mensal estimada pelo bureau | descartada na borda |
| `endereco_consultado` | texto | não | sim | endereço do cliente consultado | descartada na borda |
| `cep_consultado` | texto | não | sim | CEP do cliente consultado | descartada na borda |

<a name="pontos-em-aberto"></a>
## 6. Pontos em aberto

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| Casamento entre o catálogo e o dicionário: o catálogo descreve a coluna pelo papel, e o nome da source mora só aqui. O revisor confere as linhas pela subseção que o catálogo aponta | desenvolvedor | revisão de cada mudança no catálogo ou no dicionário |
| Valor do score da source 4 (`score`): em qual indicador entra e qual score se atribui ao contrato quando há versões diferentes | Risco | indicador que use o score ([cargas](./cargas.md#pontos-em-aberto)) |
| Região derivada do endereço ou do CEP, que seria coluna derivada e por isso não pertence a este dicionário | Risco | análise que exija recorte geográfico ([contratos](./contratos.md#pontos-em-aberto)) |
| Marcas `consulta_repetida` e `tardio`, que são derivadas e ficam fora deste dicionário | Risco | indicador que as peça ([cargas](./cargas.md#pontos-em-aberto)) |
| Cessão parcial, um contrato em mais de um fundo no mesmo mês: fica fora por premissa, e a chave da cessão na source 7 depende disso | desenvolvedor | esquema da source 7, na versão seguinte deste dicionário |

<a name="fontes"></a>
## 7. Fontes

1. ddf, [curadoria](https://thiagolimac.github.io/ddf/guia/curadoria/): o arquivo de curadoria de uma tabela tem `papel_de_negocio` e `regras_de_negocio`, no nível da tabela e no de cada coluna. A página não define campo de tipo, chave nem nulabilidade, que o ddf lê do banco. Lida em 2026-10-30.
