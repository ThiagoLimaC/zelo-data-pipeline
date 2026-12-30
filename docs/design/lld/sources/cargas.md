---
Status: Em vigor
Versão: 1.14
Atualizado em: 2026-12-29
---

# Low-level design (LLD) de cargas e defeitos por source

> **Escopo:** define, para cada source do v1, como o dado é extraído, qual é a chave natural, o grão e o critério de duplicata, e como o atraso e o dado tardio são tratados. Mapeia cada defeito do [comportamento das sources](../../../intention/business-context.md#72-comportamento-das-sources-do-v1-) a um mecanismo. Detalha o que a [ADR 0006](../../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) decidiu em nível de ingestão e não reabre a decisão. A terminologia segue o [glossário](../../../glossario.md).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a forma da ficha de cada source e as regras comuns de carga: critério de "igual", mudança de esquema, dado tardio e tipo de carga ([seção 2](#regras-comuns));
- a ficha das seis sources do v1 ([seção 3](#fichas));
- a matriz que liga cada defeito a um mecanismo ([seção 4](#matriz-de-defeitos)).

**Não-metas:**

- Não define o contrato de dados nem as colunas que ele exige: o dono é o [contrato por source](./contrato-por-source.md). Também não define o nome, o tipo nem a nulabilidade da coluna: o dono é o [dicionário de dados das sources](./dicionario-das-sources.md). Onde a ficha precisa de uma coluna, ela a nomeia pelo papel (chave, coluna que abre versão, medida) e não pelo nome na source.
- Não define a unidade de consistência nem o fechamento mensal: esses temas estão em [consistência e mês fechado](../consistencia-mes-fechado.md).
- Não escolhe ferramenta nem reabre ADR. As camadas e o modelo temporal estão em [camadas e modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md).
- Não copia valor de outro documento: aponta para o dono do fato.

<a name="regras-comuns"></a>
## 2. Regras comuns de carga

<a name="forma-da-ficha"></a>
### 2.1 Forma da ficha

Cada source tem uma ficha: uma tabela de carga (extração e janela, chave natural, grão, deduplicação, atraso e dado tardio) e dois blocos:

- **Perfil conferível.** Lista o que se espera medir no dado: nulo, único, formato, domínio e volume. Cada item traz a classe da [regra 12](../../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena): contrato (aborta o lote) ou qualidade (vai para a quarentena).
- **Comportamento no tempo.** Diz se a source reescreve o passado, se a data de atualização é confiável, de onde vem `valid_from` e qual é o volume por dia.

O perfil lista só as colunas que o pipeline exige (chaves, colunas de deduplicação, colunas que abrem versão, medidas do N1 e do N0, classificação de dado pessoal). O nome, o tipo e a nulabilidade de cada coluna estão no [dicionário](./dicionario-das-sources.md#forma-do-dicionario).

O campo **conferido por** diz como o perfil é conferido:

- `ddf` para a source 1, que é um Postgres. O [ddf](https://github.com/ThiagoLimaC/ddf) é uma ferramenta de linha de comando que lê um Postgres ou um MariaDB e mede, por coluna, o tipo, o percentual de nulo e de único, o mínimo, o máximo, o formato e os valores frequentes ([documentação](https://thiagolimac.github.io/ddf/)). Ele é ferramenta do desenvolvedor e não roda no pipeline. Rodá-lo lá exigiria um fato do contexto que o peça ([ADR 0003](../../../decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md)).
- `outro meio` para as sources 3, 4, 5, 7 e 8, que são API e arquivo. O bloco de comportamento no tempo não tem conferência automática em nenhuma source.

Um perfil medido em amostra não é contrato: o contrato é decisão, e a amostra só o confere.

O gerador de dados da homologação ([infrastructure design, origem do dado da homologação](../../infrastructure-design/ambientes-operacao-e-recuperacao.md#origem-do-dado-da-homologacao)) é conferido por um teste automatizado, em todas as sources, que compara o dado gerado com o bloco de perfil conferível da ficha.

<a name="igual-e-deduplicacao"></a>
### 2.2 Critério de "igual" e deduplicação

O dono do critério é a [regra 12 das engineering guidelines](../../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena). Esta seção só o aplica às cargas:

- **Igual** é a mesma chave natural e todas as colunas do contrato idênticas, exceto as listadas como fora do critério de igual no [dicionário](./dicionario-das-sources.md#forma-do-dicionario). Uma coluna de negócio que varia sem mudar o fato entra nessa linha do dicionário da tabela, com a exceção registrada na ficha.
- **Vale só dentro de um lote.** Entre dias, a mesma chave com conteúdo diferente é uma versão nova do histórico ([camadas e modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)) ou, na source 3, uma atualização da proposta.
- **Duplicata exata** (igual) é deduplicada no `int` e registrada em log, com a chave e a contagem, sem dado pessoal ([regra 17](../../engineering-guidelines.md#regra-log-sem-dado-pessoal)).
- **Duplicata conflitante** (mesma chave, conteúdo diferente no mesmo lote) vai para a quarentena pelo Soda Core, a partir da camada bruta, sob o limite de rejeitados ([guidelines, limite de rejeitados](../../engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)).

A camada bruta guarda o lote como chegou, com a duplicata, porque a partição nunca é reescrita ([camadas e modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md#camadas)).

<a name="mudanca-de-esquema"></a>
### 2.3 Mudança de esquema na borda

A função de extração valida o lote contra o contrato antes de o dlt recebê-lo ([ADR 0006](../../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)). A regra para cada mudança:

| Mudança | Tratamento | Efeito |
| --- | --- | --- |
| Coluna nova, não declarada no contrato | descartada na borda, em memória; log com o nome da coluna (nunca o valor) e alerta | o lote segue, e a bruta nunca recebe campo não classificado |
| Coluna declarada que some | aborta o lote, exceto se for `required: false` | violação de contrato ([regra 12](../../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)) |
| Coluna declarada que muda de tipo | aborta o lote | violação de contrato |
| Campo `required: false` que some | o lote segue, com o valor nulo | não é violação |

Motivos:

- **A bruta não recebe campo não classificado.** A minimização do dado de bureau e a identificação do dado pessoal pedem que toda coluna da bruta tenha sido declarada ([security design, campos pessoais por source](../../security-design/classificacao-e-mascaramento.md#32-campos-pessoais-por-source)).
- **O descarte é nosso, e a configuração do dlt é a segunda barreira.** O padrão do dlt é `evolve`: coluna nova é sempre aceita. O modo `discard_value` do dlt descarta a coluna nova na etapa de extração para dados em Arrow, Pandas e Polars ([dlt, schema contracts](https://dlthub.com/docs/general-usage/schema-contracts)). A função de extração entrega ao dlt um DataFrame do Polars ([ADR 0013](../../../decisions/0013-manipular-o-lote-da-extracao-em-polars.md)), mas o descarte não depende do dlt, e o contrato configura `discard_value` como segunda barreira.
- **Duas versões do contrato não convivem.** O ODCS tem o campo `version`, mas não define compatibilidade entre versões. Uma mudança de formato, como a da source 7 entre meses, se resolve por aborto e por uma versão nova do contrato.

<a name="dado-tardio"></a>
### 2.4 Dado tardio

**Dado tardio** é o dado cuja data do evento é anterior à data de processamento da partição em que ele chegou ([glossário](../../../glossario.md)). Não há estrutura nova para ele:

- o dado entra na partição do dia em que chegou, e a junção temporal escolhe a versão pela data do evento ([camadas e modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md#join-temporal));
- no mês corrente, o N1 e o N0 se recalculam e o dado é provisório;
- no mês fechado, o dado tardio vira revisão, com versão nova do mês ([ADR 0011](../../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). O desenho da revisão está em [consistência e mês fechado](../consistencia-mes-fechado.md#revisao).

O atraso de cada source segue a regra da sua ficha: as sources 1, 3 e 4 pela janela de extração; a source 5 pelo último arquivo recebido, até D+1; as sources 7 e 8 estimadas na [prévia gerencial](../../../intention/business-context.md#previa-gerencial-e-mes-fechado) e reais no fechamento. As datas esperadas de entrega estão no [calendário de entrega](../../../intention/business-context.md#calendario-entrega-esperado-sources). Nas sources 5, 7 e 8, o arquivo cai no bucket de entrada ([onde caem e quem os grava](../../infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada)), e a data de chegada, usada na verificação de atraso, vem da [detecção da chegada](../../infrastructure-design/rede-e-chegada-dos-arquivos.md#deteccao-da-chegada). Ela não define a partição, que segue a data de processamento.

A marca `tardio` por registro não é calculada no v1 🧭 ([seção 5](#pontos-em-aberto)).

<a name="tipo-de-carga"></a>
### 2.5 Tipo de carga

Cada contrato declara em `tipo_de_carga` como a source entrega o mês, e o [limite de rejeitados do fechamento](../consistencia-mes-fechado.md#disparo-e-limite-de-rejeitados) usa o valor para escolher os lotes que contam. Um lote é a partição de uma data de processamento. A pergunta que decide o tipo é: o mesmo registro pode aparecer em mais de um lote?

| `tipo_de_carga` | O mesmo registro reaparece? | O que conta no fechamento do mês |
| --- | --- | --- |
| `foto` | sim | só o lote do último dia do mês; sem ele, o mês não fecha |
| `delta` | não | todos os lotes do mês, com as contagens somadas por regra; sem nenhum lote, o mês não fecha |

O contrato sem a declaração vale `delta`, como o do fluxo sintético. A source 1 é `foto` nas três tabelas, porque cada noite repete os contratos, as parcelas em aberto e os pagamentos da janela, e o lote do último dia do mês traz os pagamentos do mês inteiro. As demais sources ainda não têm contrato em `contracts/`.

<a name="fichas"></a>
## 3. Fichas das sources

Todas as extrações das sources 1, 3, 4, 5, 7 e 8 passam pela função de extração: a borda valida o contrato, descarta em memória a coluna não declarada ([seção 2.3](#mudanca-de-esquema)), mascara o CPF quando ele vem e, na source 1, converte o `estado` que a source entrega em UF ([contrato por source](./contrato-por-source.md#pontos-em-aberto)). O dlt só grava a partição, atrás da porta. A origem de `valid_from` de cada source segue a regra do [modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado): a data de início de vigência da versão, quando a source a informa, e a data de processamento em que a versão apareceu, quando não informa.

<a name="ficha-source-1"></a>
### 3.1 Source 1: core de empréstimos

A source 1 tem **dois bancos PostgreSQL**: crédito (contratos e parcelas) e pagamentos ([premissa dos bancos](../../../intention/business-context.md#premissa-bancos-source-1)). A extração lê só da réplica de cada banco, nunca do primário ([restrição de não degradar o core](../../../intention/business-context.md#restricao-extracao-nao-degrada-core)). A chave natural leva o banco: **(banco, ID)**. Cada banco tem uma seção, e o contrato e a parcela vêm no mesmo snapshot.

**Conferido por:** `ddf`, em cada banco.

**Contrato:** [banco de crédito](./contrato-por-source.md#contrato-source-1-credito) e [banco de pagamentos](./contrato-por-source.md#contrato-source-1-pagamentos). **Dicionário:** [contratos](./dicionario-das-sources.md#dicionario-source-1-contratos), [parcelas](./dicionario-das-sources.md#dicionario-source-1-parcelas) e [pagamentos](./dicionario-das-sources.md#dicionario-source-1-pagamentos).

<a name="ficha-source-1-credito"></a>
#### Banco de crédito (contratos e parcelas)

| Item | Ficha |
| --- | --- |
| Extração e janela | snapshot noturno completo de contratos e de parcelas em aberto, da réplica ([ADR 0006](../../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)): `contratos` inteiro, e `parcelas` menos as de situação `paga` (a linha sem situação entra, para o contrato abortar o lote em vez de ela sumir). Leitura, janela e gravação em [leitura da réplica e layout da bruta](#leitura-da-replica-source-1) |
| Chave natural | (banco, ID do contrato) e (banco, ID da parcela), como no [dicionário](./dicionario-das-sources.md#dicionario-source-1-contratos) |
| Grão | um contrato ou uma parcela por snapshot |
| Deduplicação | critério da [seção 2.2](#igual-e-deduplicacao), dentro do lote |
| Atraso e dado tardio | pela janela de extração: o snapshot do dia traz o estado do banco naquele dia, e uma mudança do passado aparece no snapshot em que o banco a refletiu |
| Ligação com o pagamento | no `int`, pelo (banco, ID) da parcela, e não na carga |

| Perfil conferível | Classe |
| --- | --- |
| a chave (banco, ID) nunca é nula | contrato |
| a chave é única no lote, depois da deduplicação | qualidade (duplicata conflitante) |
| o domínio do status é o do contrato | qualidade |
| o CPF está presente | qualidade (o registro sem CPF vai para a quarentena) |
| o formato do CPF, se a coluna vem, é válido | qualidade (mascaramento, [regra 12](../../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)) |
| a contagem de contratos e de parcelas do dia está na faixa esperada | qualidade |

**Comportamento no tempo.** A source reescreve o passado: a renegociação reescreve o contrato mantendo o ID, e o status muda retroativamente. A confiabilidade de `updated_at` é desconhecida, e por isso a carga não depende dela: o snapshot completo e o diff entre dias pegam a mudança. O volume é de ~1,5 mi de contratos ativos e ~9 mi de parcelas em aberto por snapshot ([premissas de volume](../../../intention/business-context.md#premissas-numeradas)).

<a name="leitura-da-replica-source-1"></a>
#### Leitura da réplica e layout da bruta

A extração da source 1 é uma tarefa só, que lê as três tabelas, passa cada lote pela borda e só então grava. O adaptador de leitura abre uma conexão por banco, em `REPEATABLE READ` (as tabelas do mesmo banco saem da mesma foto), seleciona só as colunas que o contrato declara e ordena cada tabela pela chave em ordem de byte (`COLLATE "C"`), para a mesma entrada dar o mesmo lote. A data de processamento é parâmetro da consulta. Não há retry na leitura: repeti-la depois de uma queda tiraria outra foto do banco. O leitor fecha, e a transação com ele, antes de a borda e a gravação começarem.

- **Layout.** A bruta e os rejeitados guardam `source1/<tabela>/data=AAAA-MM-DD/lote.parquet`, uma partição por tabela e por data. A da bruta é escrita em toda extração, mesmo sem registro (o arquivo leva as colunas do contrato e zero linhas), e a tarefa registra um aviso quando a source não entrega linha. A dos rejeitados só é escrita quando há registro.
- **Tudo-ou-nada na validação.** A tarefa valida e mascara as três tabelas antes de gravar qualquer uma, e a violação de contrato em uma delas aborta o lote inteiro. Uma falha no meio da gravação no S3 pode deixar só parte das tabelas, e rodar de novo com a mesma data converge.
- **Reexecução.** A mesma data regrava as mesmas partições, com o mesmo conteúdo se a réplica não mudou. A releitura sem registro grava a bruta vazia, que substitui a anterior. Antes de gravar, a tarefa apaga a partição de rejeitados das tabelas com dado pessoal (na source 1, `contratos`), para o CPF corrigido na source não seguir contando no limite. Depois de reextrair, a [qualidade roda de novo](../consistencia-mes-fechado.md#disparo-e-limite-de-rejeitados) na data.
- **Limite conhecido: não há transação comum entre `credito` e `pagamentos`.** São dois bancos, e cada um tem a própria foto, fixada no primeiro comando da transação que o leitor abre na primeira leitura dele. Contratos e parcelas coincidem no instante, mas um pagamento pode refletir um instante um pouco diferente do das parcelas que ele quita. A ligação entre eles é feita no `int`, e não na carga.

O roteiro que dispara a extração está em [infraestrutura, extração da source 1](../../infrastructure-design/ambientes-operacao-e-recuperacao.md#extracao-da-source-1).

<a name="ficha-source-1-pagamentos"></a>
#### Banco de pagamentos

| Item | Ficha |
| --- | --- |
| Extração e janela | snapshot completo dos pagamentos do primeiro dia do mês anterior até a data de processamento (inclusive), lido toda noite da réplica. O mês anterior é lido inteiro durante todo o mês corrente. A linha sem `data_pagamento` entra, para o contrato abortar o lote |
| Chave natural | (banco, ID do pagamento), como no [dicionário](./dicionario-das-sources.md#dicionario-source-1-pagamentos) |
| Grão | um pagamento por snapshot |
| Deduplicação | critério da [seção 2.2](#igual-e-deduplicacao), dentro do lote |
| Atraso e dado tardio | pela janela: o estorno e a baixa duplicada aparecem como diferença entre dois snapshots dentro da janela. A janela é o ciclo do fechamento (D+5). Um estorno depois do fechamento vira revisão |
| Ligação com a parcela | no `int` |

A janela completa do mês anterior e do corrente evita um campo de atualização, que a renegociação pode não mexer, e evita um número fixo de dias, que seria um chute. O custo é de até ~3 mi de linhas por noite (dois meses de ~1,5 mi de pagamentos por mês, [premissas de volume](../../../intention/business-context.md#premissas-numeradas)).

| Perfil conferível | Classe |
| --- | --- |
| a chave (banco, ID) nunca é nula | contrato |
| a chave é única no lote, depois da deduplicação | qualidade (duplicata conflitante) |
| o valor do pagamento está na faixa esperada | qualidade |
| a data do pagamento está dentro da janela | qualidade |
| a contagem diária está na faixa esperada | qualidade |

**Comportamento no tempo.** O pagamento é um fato que, em tese, só cresce, mas a source tem estorno e baixa duplicada, e por isso o diff entre dias importa. A origem de `valid_from` do pagamento é a data do evento, e a do contrato e da parcela é a regra do [modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado).

<a name="ficha-source-3"></a>
### 3.2 Source 3: parceiros de originação

**Conferido por:** `outro meio` (API).

**Contrato:** [source 3](./contrato-por-source.md#contrato-source-3). **Dicionário:** [propostas](./dicionario-das-sources.md#dicionario-source-3-propostas).

| Item | Ficha |
| --- | --- |
| Extração e janela | janela deslizante de N dias, com N pequeno 🧭, porque a API não filtra por data ([seção 5](#pontos-em-aberto)). O volume é de ~14 mil propostas por dia (~420 mil por mês ÷ 30, [premissas de volume](../../../intention/business-context.md#premissas-numeradas)) |
| Chave natural | (parceiro, ID da proposta), como no [dicionário](./dicionario-das-sources.md#dicionario-source-3-propostas) |
| Grão | uma proposta |
| Deduplicação | o reenvio da mesma proposta é duplicata: igual dentro do lote é deduplicada ([seção 2.2](#igual-e-deduplicacao)). Entre dias, conteúdo diferente é uma atualização da proposta |
| Atraso e dado tardio | pela janela de extração: a janela deslizante recolhe o que chegou depois da última leitura |

A API tem limite de chamadas e indisponibilidades. A extração respeita o limite da source ([regra 15](../../engineering-guidelines.md#regra-limite-e-cache-respeitam-source)) e repete a chamada só quando ela é idempotente, com espera exponencial, jitter e teto ([regra 13](../../engineering-guidelines.md#regra-retry-so-com-idempotencia)).

**Premissa 🧭:** a API de Parcerias não filtra por data, e por isso a source 3 usa a janela deslizante de N dias, em vez de uma carga incremental. O volume bruto das propostas cresce com N, sem N fixado ([volume do v1](../../../intention/business-context.md#trajetoria-crescimento)). A premissa reabre com o contrato real da API ([seção 5](#pontos-em-aberto)).

| Perfil conferível | Classe |
| --- | --- |
| a chave nunca é nula | contrato |
| os campos opcionais podem faltar | não é violação ([seção 2.3](#mudanca-de-esquema)) |
| o CPF do proponente está presente | qualidade (a proposta sem CPF vai para a quarentena) |
| o domínio do estado da proposta é o do contrato | qualidade |
| a contagem diária de propostas distintas no lote está na faixa esperada | qualidade |

**Comportamento no tempo.** A source não reescreve o passado de forma conhecida, mas a proposta muda de estado com o tempo, e a data de atualização é o que mostra a mudança. A origem de `valid_from` da proposta é a data de atualização, que a source informa. O prazo até o estado final da proposta não está no repositório.

<a name="ficha-source-4"></a>
### 3.3 Source 4: bureaus e bases externas

**Conferido por:** `outro meio` (API com custo por consulta).

**Contrato:** [source 4](./contrato-por-source.md#contrato-source-4). **Dicionário:** [consultas](./dicionario-das-sources.md#dicionario-source-4-consultas).

| Item | Ficha |
| --- | --- |
| Extração e janela | consulta diária, com defasagem máxima de 1 dia ([contexto de negócio](../../../intention/business-context.md#premissas-numeradas)). A folga da janela de extração é de 1 dia 🧭 |
| Chave natural | `id_consulta`, campo obrigatório do contrato e chave do [dicionário](./dicionario-das-sources.md#dicionario-source-4-consultas) |
| Grão | uma consulta paga |
| Deduplicação | critério da [seção 2.2](#igual-e-deduplicacao), dentro do lote |
| Marca derivada | `consulta_repetida`, no `int`: mesmo cliente, mesmo bureau e mesmo produto dentro de uma janela. Não é calculada no v1 🧭 ([seção 5](#pontos-em-aberto)) |
| Atraso e dado tardio | pela janela de extração |

A bruta fica fiel ao que foi cobrado: duas consultas iguais na prática são duas linhas, cada uma com o seu `id_consulta`. A marca `consulta_repetida`, quando for calculada, deixa o custo redundante visível ao K4 e à US6, sem colapsar nada. A ausência do `id_consulta` é violação de contrato e aborta o lote ([regra 12](../../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)).

A bruta guarda só o necessário: o payload existe em memória até o mascaramento ([regra 6](../../engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda)).

No custo estimado, a tentativa que falhou no bureau conta como cobrada 🧭. A premissa reabre com o contrato comercial do bureau ([seção 5](#pontos-em-aberto)).

| Perfil conferível | Classe |
| --- | --- |
| `id_consulta` nunca é nulo | contrato |
| `id_consulta` é único no lote, depois da deduplicação | qualidade (duplicata conflitante) |
| a versão do score é um valor conhecido | qualidade |
| o CPF está presente | qualidade (a consulta sem CPF vai para a quarentena) |
| o formato do CPF, se vem, é válido | qualidade |
| a contagem diária está na faixa que corresponde a 400 a 600 mil consultas por mês | qualidade |

**Comportamento no tempo.** A consulta feita não muda, e o que varia é o score devolvido em consultas diferentes. A janela da repetição é parâmetro, sem valor no v1, e a marca não é calculada 🧭 ([seção 5](#pontos-em-aberto)).

<a name="ficha-source-5"></a>
### 3.4 Source 5: cobrança

**Conferido por:** `outro meio` (arquivo).

**Contrato:** [source 5](./contrato-por-source.md#contrato-source-5). **Dicionário:** [registros de cobrança](./dicionario-das-sources.md#dicionario-source-5-registros).

| Item | Ficha |
| --- | --- |
| Extração e janela | arquivo semanal da assessoria. Vale o último arquivo recebido, com a data de referência dele. A defasagem máxima é de 10 dias corridos |
| Chave natural | `Id do registro`, como no [dicionário](./dicionario-das-sources.md#dicionario-source-5-registros) |
| Grão | um acordo ou um acionamento por arquivo |
| Deduplicação | critério da [seção 2.2](#igual-e-deduplicacao), dentro do lote |
| Atraso e dado tardio | o último arquivo vale até D+1. O arquivo que chega depois entra na partição do dia do processamento, e a junção temporal escolhe a versão pela data de referência |
| Chegada | onde o arquivo cai e quem o grava: [seção 8.1 do infrastructure design](../../infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada) |

A Cobrança sobe o arquivo da assessoria, que entrega sem horário controlado. A chegada atrasada além da defasagem máxima gera alerta.

| Perfil conferível | Classe |
| --- | --- |
| a chave do registro nunca é nula | contrato |
| o identificador do contrato segue o formato esperado | qualidade |
| a data de referência está presente | contrato |
| o domínio do tipo de acordo é o do contrato | qualidade |

**Comportamento no tempo.** O acordo pode substituir o contrato original. A data de referência do arquivo é a origem de `valid_from` quando o arquivo a traz.

<a name="ficha-source-7"></a>
### 3.5 Source 7: funding e cessão

**Conferido por:** `outro meio` (planilha mensal do administrador do fundo).

**Contrato:** [source 7](./contrato-por-source.md#contrato-source-7). **Dicionário:** [funding](./dicionario-das-sources.md#dicionario-source-7-funding) e [cessão](./dicionario-das-sources.md#dicionario-source-7-cessao).

| Item | Ficha |
| --- | --- |
| Extração e janela | planilha mensal, passando pela função de extração como as demais. Entrega manual e irregular |
| Chave natural | (`Fundo`, `Mês de referência`) para o funding, e `Id do contrato cedido` para a cessão, como no [dicionário](./dicionario-das-sources.md#dicionario-source-7-funding). A cessão parte da premissa de que um contrato cedido não está em mais de um fundo no mesmo mês |
| Grão | funding por fundo e mês, de grão mais agregado que o contrato; e um contrato cedido |
| Deduplicação | critério da [seção 2.2](#igual-e-deduplicacao), dentro do lote |
| Atraso e dado tardio | estimada na prévia pelo último dado conhecido, marcado como estimado, e real no fechamento. A entrega esperada é até D+3 |
| Chegada | onde o arquivo cai e quem o grava: [seção 8.1 do infrastructure design](../../infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada) |
| Rateio | o funding entra no N0 por fato próprio e é rateado só entre os contratos cedidos ao fundo, por exposição média ([modelo dimensional, rateio](../modelo-dimensional/modelo-dimensional-marts.md#rateio)) |

A função de extração valida o contrato. A regra de CPF desta source está no [contrato por source](./contrato-por-source.md#dado-pessoal-e-dono-do-fato). Uma mudança de formato entre meses é violação de contrato, e se resolve por aborto e por uma versão nova do contrato ([seção 2.3](#mudanca-de-esquema)).

| Perfil conferível | Classe |
| --- | --- |
| o identificador do contrato cedido nunca é nulo | contrato |
| o valor do funding está na faixa esperada | qualidade |
| o mês de referência é o esperado | qualidade |

**Comportamento no tempo.** O contrato cedido continua sendo cobrado, e por isso aparece na source 1 e na source 7. A marca de cessão do N1 é a coluna `cedido`, e a data de início da cessão está em [`fp_cessao`](../modelo-dimensional/modelo-dimensional-intermediate.md#fp-cessao).

<a name="ficha-source-8"></a>
### 3.6 Source 8: financeiro e contábil

**Conferido por:** `outro meio` (ERP e planilha).

**Contrato:** [source 8](./contrato-por-source.md#contrato-source-8). **Dicionário:** [lançamentos](./dicionario-das-sources.md#dicionario-source-8-lancamentos).

| Item | Ficha |
| --- | --- |
| Extração e janela | fechamento mensal, passando pela função de extração. O dado só é estável depois da conciliação |
| Chave natural | (`Conta contábil`, `Id do lançamento`, `Mês de referência`), como no [dicionário](./dicionario-das-sources.md#dicionario-source-8-lancamentos) |
| Grão | um lançamento por conta e mês, de grão mais agregado que o contrato |
| Deduplicação | critério da [seção 2.2](#igual-e-deduplicacao), dentro do lote |
| Atraso e dado tardio | estimada na prévia pelo último dado conhecido e real no fechamento. A entrega esperada é até D+4 |
| Chegada | onde o arquivo cai e quem o grava: [seção 8.1 do infrastructure design](../../infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada) |
| Rateio | o lançamento com contrato no N1 do mês vai direto à combinação do contrato, e os demais são rateados por exposição ([modelo dimensional, rateio](../modelo-dimensional/modelo-dimensional-marts.md#rateio)) |

A função de extração vale também aqui. A regra de CPF desta source está no [contrato por source](./contrato-por-source.md#dado-pessoal-e-dono-do-fato).

| Perfil conferível | Classe |
| --- | --- |
| a chave do lançamento nunca é nula | contrato |
| a conta contábil pertence ao plano de contas do contrato | qualidade |
| o valor do lançamento está na faixa esperada | qualidade |

**Comportamento no tempo.** Os lançamentos são ajustados depois do fechamento, e o plano de contas pode mudar. Um ajuste depois do fechamento vira revisão do mês ([seção 2.4](#dado-tardio)).

<a name="matriz-de-defeitos"></a>
## 4. Matriz de defeitos

Cada defeito do [comportamento das sources](../../../intention/business-context.md#72-comportamento-das-sources-do-v1-) tem um mecanismo, a camada onde ele age, o rastro que deixa e o caso da fixture que o exercita. A fixture é sintética, com semente fixa ([regra 1](../../engineering-guidelines.md#regra-determinismo-idempotencia)), e os nomes dos casos são proposta.

| Source | Defeito | Camada | Mecanismo | Rastro | Caso da fixture |
| --- | --- | --- | --- | --- | --- |
| 1 | renegociação que reescreve o contrato mantendo o ID | `int` | o diff entre snapshots, por (banco, ID), abre uma versão quando uma coluna que abre versão muda ([modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)) | versão nova com `processamento_origem` | renegociação mantendo o ID (caso 4 do [roteiro](../modelo-dimensional/camadas-e-modelo-temporal.md#roteiro-check-cols)) |
| 1 | estorno | `int` | o diff entre os snapshots dos pagamentos da janela mostra o pagamento que muda ou some. Depois do fechamento, vira revisão | versão fechada no histórico e, depois do fechamento, versão nova do mês | pagamento que muda dentro da janela |
| 1 | baixa duplicada | `int` e quarentena | o diff entre dias da janela mostra a baixa corrigida. Dentro do lote, a duplicata exata é deduplicada e a conflitante vai para a quarentena ([seção 2.2](#igual-e-deduplicacao)) | log da duplicata ou registro na quarentena, com a regra e a versão | pagamento repetido no lote e pagamento que some no dia seguinte |
| 1 | status alterado retroativamente | `int` | o snapshot completo e o diff abrem uma versão com `valid_from` do passado. No mês fechado, vira revisão | versão nova com `processamento_origem` | mudança retroativa de status (caso 5 do [roteiro](../modelo-dimensional/camadas-e-modelo-temporal.md#roteiro-check-cols)) |
| 3 | schema alterado sem aviso | borda | coluna nova não declarada é descartada e alertada. Coluna declarada que some ou muda de tipo aborta ([seção 2.3](#mudanca-de-esquema)) | log com o nome da coluna e alerta, ou aborto com todas as violações | coluna nova, coluna removida e tipo trocado |
| 3 | reenvio da mesma proposta | `int` e quarentena | duplicata exata deduplicada e registrada em log. Conflitante vai para a quarentena. Entre dias, conteúdo diferente é atualização ([seção 2.2](#igual-e-deduplicacao)) | log ou quarentena | proposta repetida igual e proposta repetida divergente |
| 3 | campos opcionais que somem | borda | campo `required: false` que some entra com valor nulo, e a carga segue ([seção 2.3](#mudanca-de-esquema)) | nenhum aborto | campo opcional ausente |
| 4 | consulta repetida | `int` | o grão é uma consulta paga, e a marca `consulta_repetida` identificaria a repetição na janela, mas não é calculada no v1 🧭 ([seção 5](#pontos-em-aberto)) | nenhum no v1 | duas consultas do mesmo cliente, bureau e produto |
| 4 | score de versões diferentes | bruta e `int` | cada consulta é uma linha com a sua versão de score, sem colapso. O valor do score está fora do contrato no v1 🧭 ([seção 5](#pontos-em-aberto)) | a versão do score em cada linha | mesma consulta com duas versões de score |
| 4 | indisponibilidade | extração | a folga de 1 dia da janela recolhe a consulta no dia seguinte. A repetição da chamada só ocorre se for idempotente ([regra 13](../../engineering-guidelines.md#regra-retry-so-com-idempotencia)). Passado o limite de 1 dia, alerta | alerta e partição do dia seguinte | dia sem resposta da API |
| 5 | retorno com dias de atraso | bruta e `int` | vale o último arquivo recebido até D+1. O que chega depois entra na partição do dia do processamento e a junção temporal escolhe pela data de referência ([seção 2.4](#dado-tardio)) | `processamento_origem` e alerta além da defasagem | arquivo que chega depois de D+1 |
| 5 | formato do contrato inconsistente | borda e quarentena | tipo de coluna trocado aborta o lote. Identificador do contrato fora do formato vai para a quarentena ([regra 9](../../engineering-guidelines.md#regra-formato-codificacao-verificados)) | aborto ou registro na quarentena | identificador com formato diferente |
| 5 | acordo que substitui o contrato original | `int` | o acordo é um registro próprio, ligado ao contrato pelo identificador, e a mudança de situação do contrato abre versão no histórico | versão nova no histórico | acordo sobre contrato existente |
| 7 | formato que muda entre meses | borda | a mudança é violação de contrato: aborta o lote e exige uma versão nova do contrato ([seção 2.3](#mudanca-de-esquema)) | aborto com todas as violações | planilha de um mês com colunas trocadas |
| 7 | atraso | `int` e N0 | a prévia usa o último dado conhecido, marcado como estimado, e o fechamento só aceita o dado real ([seção 2.4](#dado-tardio)) | marca de estimado e alerta de entrega | planilha ausente na prévia |
| 7 | contrato cedido que continua sendo cobrado | `int` e N1 | o identificador do contrato liga a source 7 à source 1, e a marca de cessão mantém o contrato no N1 ([modelo dimensional, N1](../modelo-dimensional/modelo-dimensional-marts.md#n1-contrato-mes)) | marca de cessão | contrato cedido ainda presente na source 1 |
| 8 | lançamentos ajustados depois do fechamento | mês fechado | o ajuste vira revisão, com versão nova do mês, sem sobrescrever a anterior ([ADR 0011](../../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)) | versão nova do mês | lançamento alterado depois do fechamento |
| 8 | plano de contas alterado | borda e quarentena | conta fora do plano do contrato vai para a quarentena. Coluna trocada aborta e exige versão nova do contrato | registro na quarentena ou aborto | lançamento com conta fora do plano |

<a name="pontos-em-aberto"></a>
## 5. Premissas e pontos em aberto

Cada linha é uma premissa 🧭 do projeto, não validada, com o gatilho que a reabre. Nenhum ponto desta seção segue sem premissa.

| Premissa | Dono | Gatilho |
| --- | --- | --- |
| A API de Parcerias não filtra por data, e a source 3 usa janela deslizante de N dias ([ficha da source 3](#ficha-source-3)) | Parcerias | contrato real da API |
| No custo estimado, a tentativa que falhou no bureau conta como cobrada ([ficha da source 4](#ficha-source-4)) | Risco | contrato comercial do bureau |
| O valor do score da source 4 fica fora do contrato no v1, que guarda só a versão do score e o custo. Ele volta por versão nova do contrato | Risco | indicador que use o score |
| A janela da marca `consulta_repetida` é parâmetro, sem valor no v1, e a marca não é calculada no v1, como a `tardio` | Risco | indicador ou limite de custo que a peça |
| A marca `tardio` por registro não é calculada no v1 ([dado tardio](#dado-tardio)) | Risco | indicador que peça a medida |

A aplicação do resultado do teste de `check_cols` e o custo de reler a bruta continuam nos [pontos em aberto de camadas e modelo temporal](../modelo-dimensional/camadas-e-modelo-temporal.md#pontos-em-aberto).

<a name="fontes"></a>
## 6. Fontes

1. dlt, [schema contracts](https://dlthub.com/docs/general-usage/schema-contracts): modos `evolve`, `freeze`, `discard_row` e `discard_value`, e o padrão `evolve`. Lida em 2026-10-27.
2. ddf, [repositório](https://github.com/ThiagoLimaC/ddf) e [documentação](https://thiagolimac.github.io/ddf/): lê PostgreSQL e MariaDB e mede, por coluna, nulo, único, mínimo, máximo, formato detectado e valores frequentes. Documentação lida em 2026-10-27.
