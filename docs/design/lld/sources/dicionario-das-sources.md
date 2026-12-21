---
Status: Em vigor
Versão: 1.5
Atualizado em: 2026-12-20
---

# Low-level design (LLD) do dicionário de dados das sources

> **Escopo:** descreve, para cada source do v1, as tabelas e as colunas que a source entrega, com tipo, chave, nulabilidade, `papel_de_negocio` e `regras_de_negocio`. É o dono do fato "coluna da source": nome, tipo, nulabilidade e significado de negócio. O [contrato por source](./contrato-por-source.md#contrato-por-source-colunas) aponta para este documento e guarda só o que o pipeline exige de cada coluna. Cobre as seis sources do v1. A terminologia segue o [glossário](../../../glossario.md).
>
> **Convenção:** as sources são fictícias, e este dicionário é autoral: o realismo vem da descrição de cada coluna e da modelagem do LLD, e não de uma medição. Nenhuma linha foi confrontada com uma source externa.

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a forma do dicionário e as duas linhas fixas de cada tabela ([seção 2](#forma-do-dicionario));
- as tabelas da source 1 ([seção 3](#dicionario-source-1)), da source 3 ([seção 4](#dicionario-source-3)), da source 4 ([seção 5](#dicionario-source-4)), da source 5 ([seção 6](#dicionario-source-5)), da source 7 ([seção 7](#dicionario-source-7)) e da source 8 ([seção 8](#dicionario-source-8));
- todas as colunas que a source entrega, inclusive as que o pipeline não usa e as que são descartadas na borda.

**Não-metas:**

- Não lista coluna derivada pelo pipeline, como a marca `consulta_repetida` ou a marca `tardio`. Essas marcas são do contrato por source e das premissas de [cargas](./cargas.md#pontos-em-aberto).
- Não declara dado pessoal nem o papel analítico da coluna (chave, ligação, medida, abre versão). Esses fatos são do [contrato por source](./contrato-por-source.md#forma-do-contrato).
- Não diz quais colunas abrem versão nem quais são medidas: isso é decisão do modelo ([modelo dimensional](../modelo-dimensional/modelo-dimensional-intermediate.md#colunas-que-abrem-versao)).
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

**Nulabilidade e obrigatoriedade são fatos distintos.** A nulabilidade é do dicionário: diz se o valor pode ser nulo. A obrigatoriedade é do [contrato por source](./contrato-por-source.md#forma-do-contrato): diz se a coluna pode faltar no lote sem abortá-lo.

**Nome da coluna.** O estilo segue a natureza da source: `snake_case` no banco do core e na API do bureau, `camelCase` na API dos parceiros e cabeçalho legível, com espaços e acento, no arquivo da source 5 e nas planilhas das sources 7 e 8. O nome `updated_at` fica como a source o entrega. O contrato por source usa o mesmo nome, e por isso o casamento entre contrato e dicionário se confere coluna a coluna. O revisor de cada mudança no contrato ou no dicionário confere as linhas.

**Dado pessoal descartado.** O contato, o endereço, o CEP e a renda existem na source e por isso entram no dicionário, sem valor, com a regra "descartada na borda". O destino delas está em [contrato por source, dado pessoal e dono do fato](./contrato-por-source.md#dado-pessoal-e-dono-do-fato).

**Auditoria.** A palavra tem aqui só o sentido da modelagem dimensional: coluna que o pipeline acrescenta à linha, como `processamento_origem`. Coluna da source que o critério de "igual" ignora é "fora do critério de igual" e aparece na linha fixa da ficha.

**A coluna `banco`.** Na source 1, a chave natural leva o banco de origem, que não é coluna da source. Por isso `banco` aparece só na linha da chave natural, e não na tabela de colunas. Como ela é acrescentada está em [cargas, ficha da source 1](./cargas.md#ficha-source-1).

<a name="dicionario-source-1"></a>
## 3. Source 1: core de empréstimos

O core tem dois bancos PostgreSQL. O banco de crédito tem as tabelas de contratos e de parcelas. O banco de pagamentos tem a tabela de pagamentos. O contrato correspondente está em [contrato por source, source 1](./contrato-por-source.md#contrato-source-1).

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
| `cpf_cliente` | texto | não | sim | CPF do titular do contrato | 11 dígitos. Nulo quando o cadastro está incompleto. O tratamento do CPF está em [contrato por source, dado pessoal e dono do fato](./contrato-por-source.md#dado-pessoal-e-dono-do-fato) |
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
| `cidade` | texto | não | sim | cidade do endereço do titular | descartada na borda |
| `estado` | texto | não | sim | estado do endereço do titular | a source o entrega por sigla ou por nome. A borda o converte em UF e o mantém, como atributo generalizado do cliente ([contrato por source](./contrato-por-source.md#pontos-em-aberto)). Nulo quando a conversão não fecha |
| `renda_mensal` | número | não | sim | renda mensal declarada pelo titular | descartada na borda |

**Leitura pelas colunas do contrato.** O leitor da réplica seleciona só as colunas que o [contrato da source 1](./contrato-por-source.md#contrato-source-1) declara, e não todas as deste dicionário. O telefone, o e-mail, o endereço, a cidade, o CEP e a renda, que são descartados na borda, não chegam à memória do processo ([regra 6 das guidelines](../../engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda)).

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

A API de cada parceiro devolve as propostas no mesmo formato. O contrato correspondente está em [contrato por source, source 3](./contrato-por-source.md#contrato-source-3), e a carga em [cargas, ficha da source 3](./cargas.md#ficha-source-3).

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
| `applicantCpf` | texto | não | sim | CPF do proponente | 11 dígitos. O tratamento do CPF está em [contrato por source, dado pessoal e dono do fato](./contrato-por-source.md#dado-pessoal-e-dono-do-fato) |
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

O bureau cobra cada consulta, e cada consulta vira uma linha. O contrato correspondente está em [contrato por source, source 4](./contrato-por-source.md#contrato-source-4), e a carga em [cargas, ficha da source 4](./cargas.md#ficha-source-4).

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
| `cpf_consultado` | texto | não | sim | CPF do cliente consultado | 11 dígitos. O tratamento do CPF está em [contrato por source, dado pessoal e dono do fato](./contrato-por-source.md#dado-pessoal-e-dono-do-fato) |
| `versao_score` | texto | não | não | versão do modelo de score que respondeu | domínio: as versões publicadas pelo bureau |
| `custo_consulta` | número | não | não | valor cobrado pelo bureau pela consulta | maior ou igual a zero, em reais |
| `id_contrato_ou_proposta` | texto | não | sim | contrato ou proposta que motivou a consulta | nulo quando a consulta não chegou a uma proposta |
| `score` | inteiro | não | sim | valor do score devolvido | fora do contrato hoje, e por isso descartada na borda. Entra por versão nova do contrato quando um indicador usar o score ([seção 9](#pontos-em-aberto)) |
| `renda_estimada` | número | não | sim | renda mensal estimada pelo bureau | descartada na borda |
| `endereco_consultado` | texto | não | sim | endereço do cliente consultado | descartada na borda |
| `cep_consultado` | texto | não | sim | CEP do cliente consultado | descartada na borda |

<a name="dicionario-source-5"></a>
## 6. Source 5: cobrança

A assessoria de cobrança entrega um arquivo semanal, e o arquivo traz dois tipos de registro, o acordo e o acionamento. O contrato correspondente está em [contrato por source, source 5](./contrato-por-source.md#contrato-source-5), e a carga em [cargas, ficha da source 5](./cargas.md#ficha-source-5).

<a name="dicionario-source-5-registros"></a>
### 6.1 Registros de cobrança

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | um fato da cobrança de um contrato em atraso: um acordo fechado com o cliente ou um acionamento feito pela assessoria. Uma linha por registro, com o custo de cobrança atribuído |
| `regras_de_negocio` | o arquivo traz os dois tipos juntos, e o tipo está na coluna `Tipo do registro`. O acordo pode substituir o contrato original. Vale o último arquivo recebido, com a data de referência dele |
| Chave natural | `Id do registro` |
| Fora do critério de igual | nenhuma |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `Id do registro` | texto | sim | não | identificador do acordo ou do acionamento no arquivo da assessoria | único no arquivo. A ausência aborta o lote |
| `Tipo do registro` | texto | não | não | tipo do fato registrado | domínio: `acordo`, `acionamento` |
| `Id do contrato` | texto | não | não | contrato em atraso ao qual o registro se refere | aponta para `id_contrato` da source 1. O formato é verificado, e o identificador fora do formato vai para a quarentena |
| `Data de referência` | data | não | não | data a que o arquivo se refere | a defasagem máxima é de 10 dias corridos. Repete-se nas linhas do mesmo arquivo |
| `Situação do acordo` | texto | não | sim | situação do acordo fechado com o cliente | domínio: `vigente`, `quitado`, `quebrado`, `cancelado`. Nulo no acionamento |
| `Valor do acordo` | número | não | sim | valor total negociado no acordo | maior que zero, em reais. Nulo no acionamento |
| `Custo de cobrança` | número | não | não | custo que a assessoria cobra pelo registro | maior ou igual a zero, em reais |
| `Data do registro` | data | não | não | data em que o acordo foi fechado ou o acionamento foi feito | data do evento, sem hora |
| `Canal do acionamento` | texto | não | sim | meio pelo qual a assessoria contatou o cliente | domínio: `telefone`, `sms`, `email`, `carta`. Nulo no acordo |
| `Assessoria` | texto | não | não | assessoria que gerou o registro | código da assessoria contratada |
| `Telefone de contato` | texto | não | sim | telefone usado no acionamento | descartada na borda |
| `E-mail de contato` | texto | não | sim | e-mail usado no acionamento | descartada na borda |
| `Endereço de correspondência` | texto | não | sim | endereço para o qual a carta de cobrança foi enviada | descartada na borda |
| `CEP de correspondência` | texto | não | sim | CEP do endereço de correspondência | descartada na borda |

<a name="dicionario-source-7"></a>
## 7. Source 7: funding e cessão

O administrador do fundo entrega uma planilha mensal com dois grãos: o custo de funding de cada fundo no mês e a lista dos contratos cedidos. Cada grão é uma tabela. O contrato correspondente está em [contrato por source, source 7](./contrato-por-source.md#contrato-source-7), e a carga em [cargas, ficha da source 7](./cargas.md#ficha-source-7).

<a name="dicionario-source-7-funding"></a>
### 7.1 Funding

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o custo de captar recursos de um fundo em um mês: uma linha por fundo e mês, de grão mais agregado que o contrato |
| `regras_de_negocio` | o dado é estimado na prévia gerencial e real no fechamento. A entrega é manual e irregular |
| Chave natural | (`Fundo`, `Mês de referência`) |
| Fora do critério de igual | nenhuma |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `Fundo` | texto | sim (1) | não | fundo que financia a carteira | código do fundo, do cadastro do administrador |
| `Mês de referência` | data | sim (2) | não | mês a que o custo se refere | primeiro dia do mês |
| `Custo de funding` | número | não | não | custo de funding do fundo no mês | maior ou igual a zero, em reais |
| `Taxa de funding` | número | não | sim | taxa de remuneração do fundo no mês | percentual ao mês, maior ou igual a zero |
| `Saldo captado` | número | não | sim | saldo do fundo na carteira da Zelo no fim do mês | maior ou igual a zero, em reais |

<a name="dicionario-source-7-cessao"></a>
### 7.2 Cessão

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | o crédito que a Zelo cedeu a um fundo: uma linha por contrato cedido |
| `regras_de_negocio` | o contrato cedido continua sendo cobrado pela Zelo e por isso aparece também na source 1. Premissa: um contrato cedido não está em mais de um fundo no mesmo mês, e a cessão parcial fica fora |
| Chave natural | `Id do contrato cedido` |
| Fora do critério de igual | nenhuma |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `Id do contrato cedido` | texto | sim | não | contrato cedido ao fundo | aponta para `id_contrato` da source 1. A ausência aborta o lote |
| `Fundo` | texto | não | não | fundo que recebeu o crédito | atributo da cessão. Mesmo código do cadastro da tabela de funding |
| `Data da cessão` | data | não | sim | data em que o crédito foi cedido | nula quando o administrador não a informa |
| `Valor da cessão` | número | não | sim | valor pelo qual o crédito foi cedido | maior que zero, em reais |
| `CPF do cliente` | texto | não | sim | CPF do titular do contrato cedido | descartada na borda, porque a source 7 não declara CPF ([contrato por source, dado pessoal e dono do fato](./contrato-por-source.md#dado-pessoal-e-dono-do-fato)) |

<a name="dicionario-source-8"></a>
## 8. Source 8: financeiro e contábil

O ERP e a planilha da Controladoria entregam o fechamento mensal. O contrato correspondente está em [contrato por source, source 8](./contrato-por-source.md#contrato-source-8), e a carga em [cargas, ficha da source 8](./cargas.md#ficha-source-8).

<a name="dicionario-source-8-lancamentos"></a>
### 8.1 Lançamentos

| Linha | Ficha |
| --- | --- |
| `papel_de_negocio` | um lançamento contábil de uma conta em um mês: uma linha por lançamento, de grão mais agregado que o contrato |
| `regras_de_negocio` | o dado só é estável depois da conciliação. Os lançamentos são ajustados depois do fechamento, e o plano de contas pode mudar |
| Chave natural | (`Conta contábil`, `Id do lançamento`, `Mês de referência`) |
| Fora do critério de igual | `Data de conciliação` |

| Coluna | Tipo | Chave | Nulável | `papel_de_negocio` | `regras_de_negocio` |
| --- | --- | --- | --- | --- | --- |
| `Conta contábil` | texto | sim (1) | não | conta do plano de contas em que o lançamento foi feito | pertence ao plano de contas do contrato. Conta fora do plano vai para a quarentena |
| `Id do lançamento` | texto | sim (2) | não | identificador do lançamento no ERP | único dentro da conta e do mês |
| `Mês de referência` | data | sim (3) | não | mês contábil do lançamento | primeiro dia do mês |
| `Valor do lançamento` | número | não | não | valor lançado | em reais, positivo ou negativo, porque o estorno e o ajuste têm sinal contrário |
| `Id do contrato` | texto | não | sim | contrato ao qual o lançamento se refere | aponta para `id_contrato` da source 1. Nulo quando o lançamento é de grão mais agregado |
| `Data de conciliação` | data | não | sim | data em que a Controladoria conciliou o lançamento | nula até a conciliação. Muda sem mudar o fato do lançamento, e por isso não entra no critério de "igual" |
| `Descrição` | texto | não | sim | texto livre do lançamento no ERP | não entra no contrato, e por isso é descartada na borda |

<a name="pontos-em-aberto"></a>
## 9. Pontos em aberto

As premissas e os pontos em aberto que tocam este dicionário têm dono em outro documento e não se repetem aqui:

- o valor do score da source 4 (`score`) e as marcas derivadas `consulta_repetida` e `tardio`: [cargas](./cargas.md#pontos-em-aberto);
- a UF do estado, que a borda converte do `estado` da source e que o contrato declara como coluna convertida: [contrato por source](./contrato-por-source.md#pontos-em-aberto).

<a name="fontes"></a>
## 10. Fontes

1. ddf, [curadoria](https://thiagolimac.github.io/ddf/guia/curadoria/): o arquivo de curadoria de uma tabela tem `papel_de_negocio` e `regras_de_negocio`, no nível da tabela e no de cada coluna. A página não define campo de tipo, chave nem nulabilidade, que o ddf lê do banco. Lida em 2026-10-30.
