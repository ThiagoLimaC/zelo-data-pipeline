---
Status: Em vigor
Versão: 1.28
Atualizado em: 2026-12-29
---

# Glossário do projeto

> **Escopo:** referência de terminologia para os documentos de `docs/`. Quando o texto usa uma forma diferente da adotada aqui, é divergência. Termo novo entra neste arquivo no mesmo PR em que aparece no texto.

## Como ler este glossário

Cada tabela traz a forma adotada (com a capitalização a usar), uma definição curta e, quando existe, o que fica de fora. Em cada documento, a sigla aparece por extenso na primeira ocorrência.

## Termos

| Forma adotada | Definição | Ficam de fora |
| --- | --- | --- |
| Reprodutibilidade de mês fechado | reexecutar um período fechado dá o mesmo resultado, e mudanças posteriores ficam rastreáveis | reprodutibilidade histórica, reprodutível |
| Dado pessoal | dado de pessoa natural sujeito à LGPD | PII |
| User story (US) | fatia de entrega tática, com critério de aceite verificável, indicador e frescor | história, User Stories (com S maiúsculo, fora de nome próprio) |
| Até o dia anterior | frescor em que o dado cobre até o dia anterior à decisão | D-1, dia D |
| Prévia gerencial | versão da rentabilidade publicada em D+1, com as sources 1, 3, 4 e 5 e com as sources 7 e 8 estimadas pelo último dado conhecido, marcado como estimado; sai sempre, indicando o que falta | gerencial provisório, fechamento preliminar |
| Mês fechado | versão definitiva da rentabilidade, publicada em até D+5, só com sources reais | fechamento definitivo, mês encerrado |
| D+n | n-ésimo dia útil depois do fim do mês de referência; D+1 é o 1º dia útil | D+1 calendário, dia útil +n |
| Res. CMN 4.966 | Resolução 4.966 do Conselho Monetário Nacional, na forma curta depois da primeira ocorrência por extenso em cada documento | 4.966 solto, Res. 4.966 |
| PLD-FT | grafia adotada de prevenção à lavagem de dinheiro e ao financiamento do terrorismo | PLD/FT |
| Unidade de consistência | conjunto de tabelas ou partições que precisa fechar junto e é testado em conjunto; há dois tipos: por entidade (por exemplo, um contrato de crédito e suas parcelas) e por partição (por exemplo, o mês fechado) | agregado |
| Quarentena | destino rastreável dos registros rejeitados por violação de qualidade; entra no conjunto que se reproduz no mês fechado | fila de rejeitados, lixeira |
| Gate | verificação automática que bloqueia ou avisa; os de código rodam local (pela IA) e na CI, e os de dados rodam na execução | portão, checagem |
| PR empilhado | PR cuja branch base é a branch de outra issue ainda não mergeada | stacked PR |
| Porta | abstração do que uma etapa do pipeline exige ou oferece (por exemplo, ler um lote de uma source ou gravar uma partição), independente de ferramenta; descreve a etapa, e o contrato de dados descreve o dado que passa por ela | Port |
| Adaptador | implementação de uma porta com uma ferramenta concreta, escolhida por ADR | Adapter |
| Domínio (do código) | camada do código que guarda a regra de negócio e declara as portas de que precisa, sem conhecer ferramenta; só depende das portas ([ADR 0019](./decisions/0019-organizar-o-codigo-em-dominio-portas-e-adaptadores.md)). Não é o domínio de dados do mesh nem o domínio de valores de uma coluna | domain, camada de negócio |
| Raiz de composição | ponto do código que escolhe os adaptadores e os entrega ao domínio; no projeto, as tarefas em contêiner ([ADR 0019](./decisions/0019-organizar-o-codigo-em-dominio-portas-e-adaptadores.md)) | composition root, injeção solta |
| Dado provisório | dado publicado por carga incremental de um mês que ainda não fechou; pode mudar até o fechamento | dado preliminar, dado parcial |
| Fechamento mensal | etapa do pipeline que fecha o mês e aborta se o limite de rejeitados no nível de erro for excedido; não é o fechamento gerencial do negócio | encerramento do mês |
| Contrato de dados | acordo entre produtor e consumidor sobre estrutura, semântica e responsável pelo dado; não é o contrato de crédito firmado com o cliente nem a Porta. O contrato de dados de cada source do v1 lista as colunas que o pipeline exige, com obrigatoriedade, papel e origem, pelo nome real da coluna; é o dono do fato "quais colunas têm dado pessoal" ([LLD](./design/lld/sources/contrato-por-source.md#forma-do-contrato)). Não descreve a source inteira, e isso é do dicionário. Apoia o ODCS e o catálogo de dados futuro | interface de dados, catálogo (para o contrato por source) |
| Dicionário de dados da source | descrição autoral das tabelas e colunas que cada source do v1 entrega, com tipo, chave, nulabilidade, `papel_de_negocio` e `regras_de_negocio`; é o dono do fato "coluna da source" ([LLD](./design/lld/sources/dicionario-das-sources.md)). Os artefatos que o ddf gera de um banco são "artefatos do ddf" | esquema real, dicionário (sozinho, para os artefatos do ddf) |
| Catálogo de dados | termo futuro, ainda sem documento: descreve o que já foi modelado e testado, e só surge depois que o modelo dimensional for testável. Nasce do contrato de dados de cada source, que é atualizado quando chega coluna nova ou muda uma existente | catálogo (sozinho), dicionário (para o catálogo de dados) |
| Fora do critério de igual | coluna da source que o critério de "igual" ignora, porque varia sem mudar o fato (por exemplo, a data de atualização). Está listada no dicionário, em uma linha fixa de cada tabela ([engineering guidelines](./design/engineering-guidelines.md#criterio-de-igual)) | coluna de auditoria |
| Auditoria | coluna que o pipeline acrescenta à linha (por exemplo, `processamento_origem`), no sentido da modelagem dimensional. Não é coluna da source | auditoria (para coluna da source) |
| Teste de dados | asserção sobre o dado produzido, executada a cada carga sobre dado real | teste de qualidade |
| Teste de código | verificação da lógica com entrada controlada, executada na CI | teste de software |
| Nível de aviso, nível de erro | severidade de uma regra de qualidade: o aviso alerta o time, o erro bloqueia o fechamento mensal | warning, error |
| Carga incremental | carga recorrente dentro do mês, cujo dado publicado é provisório até o fechamento mensal | carga delta |
| Tipo de carga | como uma source entrega o mês, declarado no `tipo_de_carga` do contrato: `foto`, em que o mesmo registro reaparece em mais de um lote, ou `delta`, em que cada registro vem uma vez ([LLD](./design/lld/sources/cargas.md#tipo-de-carga)). O valor `delta` não é a carga incremental, e o valor `foto` não é a "foto do banco", a visão que uma transação de leitura tem dele | modo de carga, carga delta e carga foto (em prosa) |
| Dado tardio | dado cuja data do evento é anterior à data de processamento da partição em que ele chegou; entra na partição do dia, e a junção temporal escolhe a versão pela data do evento ([LLD](./design/lld/sources/cargas.md#dado-tardio)) | dado atrasado, late arriving |
| Canário | valor falso que um teste põe num campo pessoal para ver se ele aparece em log; a lista `CANARIOS` do plugin de log sem dado pessoal o define ([engineering guidelines](./design/engineering-guidelines.md#politica-cobertura-canario)) | token de teste, dado de teste |
| Fixture | dado sintético fixo, gerado com semente fixa, que alimenta um teste | massa de teste |
| Subagente | agente de IA com contexto novo, usado para revisar sem ter visto a produção do trabalho | revisor automático |
| Referência cruzada | citação de um documento a outro, por link ou em texto solto; a política está em [referências cruzadas](./referencias-cruzadas.md) | referência entre documentos |
| ID estável | nome semântico fixado numa âncora `<a name>`, que não depende do número nem do texto do título; é o que se cita | âncora do título, número de seção (como identificador) |
| Dono do fato | documento que decide um fato (valor, prazo, limite ou definição) e é o único que o escreve por inteiro; os outros apontam para ele | proprietário do fato, documento-fonte |
| Identificador substituto | valor aleatório que representa o titular no conjunto reproduzido, sem relação matemática com o dado original; não é a chave substituta do Kimball, que aqui se chama chave de versão | token, pseudônimo, hash do CPF |
| Tabela de mapeamento | tabela de acesso restrito que liga o identificador substituto aos identificadores diretos do titular; apagar a linha impede o caminho de volta | cofre, vault |
| Bloqueio | suspensão temporária de qualquer operação de tratamento, mediante guarda do dado pessoal ou do banco de dados (LGPD, art. 5, XIII); no projeto, vale para o dado retido por obrigação legal | congelamento |
| Eliminação | exclusão do dado, qualquer que seja o procedimento (LGPD, art. 5, XIV) | apagamento, deleção |
| Anonimização | utilização de meios técnicos razoáveis e disponíveis no momento do tratamento, por meio dos quais um dado perde a possibilidade de associação, direta ou indireta, a um indivíduo (LGPD, art. 5, XI) | mascaramento (é técnica, não resultado) |
| Pseudonimização | tratamento por meio do qual um dado perde a possibilidade de associação, direta ou indireta, a um indivíduo, senão pelo uso de informação adicional mantida separadamente pelo controlador, em ambiente controlado e seguro (LGPD, art. 13, §4º); o dado continua pessoal | anonimização reversível |
| Nível de acesso (N0 a N3) | classe de acesso a dado pessoal, convenção interna do projeto | perfil, grau de permissão |
| Acesso excepcional | acesso em claro com justificativa, segundo aprovador, janela curta e trilha | break-glass |
| Source | sistema, API ou arquivo que entrega dado ao pipeline, numerado de 1 a 9 no [contexto de negócio](./intention/business-context.md#71-universo-de-sources); "Fontes" fica só para a bibliografia | fonte de dados, fonte (quando for dado) |
| Payload | conteúdo bruto que uma source devolve em uma consulta, antes da validação de contrato e do mascaramento; no pipeline existe só em memória | carga útil, resposta bruta |
| Bypass | permissão para uma conta, como a de administrador, concluir uma ação sem cumprir as regras de proteção da branch (PR, checks e branch atualizada); fica desligada em `main` | exceção para o administrador |
| Campo omitido | campo cujo valor foi retirado do registro, que guarda no lugar o motivo da rejeição e, o HMAC do valor como evidência; a extração grava o HMAC só nos rejeitados em S3 (`rejeitados/`, expira em 60 dias), e dali ele segue para a quarentena do Snowflake, onde é eliminado no fechamento do mês ou no reprocessamento | campo redigido, campo tarjado |
| Contêiner (C4) | parte do sistema que roda código ou guarda dado e precisa estar de pé para ele funcionar, como uma tarefa, um banco ou um bucket; é a unidade do diagrama de nível 2 do HLD. Não é o contêiner Docker, que o texto chama de "tarefa em contêiner" (a que roda o pipeline) | container sem qualificar, componente |
| Nuvem do projeto | a AWS e o Snowflake de homologação e de produção, em oposição à máquina local; na homologação a IA escreve e apaga dado com credencial de escrita só dela, e na produção só lê ([matriz de ação por ambiente](./design/engineering-guidelines.md#limites-da-ia)) | ambiente compartilhado, ambiente de nuvem, ambiente do projeto |
| Ambiente real | o mesmo lugar que a nuvem do projeto, visto da execução dos testes: o ambiente em que se roda o que a IA escreveu e que o teste de CI não alcança: o desenvolvedor roda em qualquer um dos dois, e a IA roda só na homologação, nos termos da matriz; "nuvem do projeto" é o termo da política de uso da IA, que separa a homologação, onde a IA age, da produção, onde ela só lê | ambiente de produção (sozinho, que é só um dos dois ambientes) |
| Sandbox da sessão | isolamento do sistema operacional que o Claude Code aplica aos comandos da sessão (o "fora do sandbox" do `gh` nas skills); não é um ambiente de trabalho da IA | sandbox (para um ambiente de trabalho da IA) |
| Camada bruta | dado de cada source como chegou, já mascarado na borda de entrada, em Parquet imutável e nunca reescrito; é a entrada do teste de reprodutibilidade de mês fechado | raw, landing, bronze |
| Camada tratada | tabelas nativas do Snowflake com histórico (SCD Type 2) e a regra de negócio aplicada, de onde saem os marts e o mês fechado; divide-se em `stg` (views 1:1 sobre a camada bruta, só com tipagem e nomes) e `int` (histórico derivado e fatos atômicos), definidos no [LLD](./design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#camadas) | silver, curated |
| Grão | o que uma linha de uma tabela de fato representa, como "um contrato em um mês de referência"; é definido antes das dimensões e das medidas ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#grao-do-n1)) | granularidade (como sinônimo solto), nível de detalhe |
| Tempo válido | intervalo semiaberto `[valid_from, valid_to)` em que uma versão de contrato ou de parcela vale no negócio ([LLD](./design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#eixos-de-tempo)) | período de vigência, data efetiva (sem qualificar) |
| Processamento de origem | coluna `processamento_origem`: a data de processamento da partição bruta em que uma versão apareceu pela primeira vez ([LLD](./design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#eixos-de-tempo)) | data de carga |
| Corte de conhecimento | data de processamento até a qual uma consulta considera a versão conhecida (`processamento_origem ≤ corte`); é parâmetro, o corte efetivo na carga diária e a data de fechamento no mês fechado ([LLD](./design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#join-temporal)) | as-of, data de corte (sem qualificar) |
| Corte efetivo | o corte de conhecimento da carga diária: o maior entre a data de processamento informada e o último dia já processado, para que reexecutar um dia antigo não faça o resultado andar para trás; os marts o guardam em `data_corte` ([LLD](./design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#join-temporal)) | data de corte (sem qualificar) |
| Versão da publicação | rótulo de uma publicação de um mês de referência nos marts: a prévia gerencial e as versões numeradas do mês fechado (v1, v2 e seguintes, [ADR 0011](./decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)); entra na chave do N1 e do N0 ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#versao-da-publicacao)) | release, versão do mês (sem qualificar) |
| Registro de versões | tabela que diz, para cada mês de referência, qual versão da publicação está publicada; é o ponto único de leitura do par contrato e parcelas, e uma versão pendente não aparece nele ([LLD](./design/lld/consistencia-mes-fechado.md#ponto-unico-de-leitura)) | catálogo de versões, tabela de releases |
| Revisão de mês fechado | versão nova de um mês já fechado, disparada pelo time de dados com um motivo de lista fechada e publicada só depois do mesmo fechamento da versão 1; a versão anterior continua guardada ([LLD](./design/lld/consistencia-mes-fechado.md#revisao)) | reabertura, reprocesso do mês fechado |
| Tabela de controle de sources | tabela com o estado (recebida, atrasada ou estimada) e a data esperada de cada source em cada mês de referência; alimenta a sinalização de fonte faltante na prévia e o fechamento ([LLD](./design/lld/consistencia-mes-fechado.md#fonte-faltante)) | tabela de status, painel de sources |
| Chave de versão | chave por linha do histórico de uma entidade (uma por versão do contrato, da parcela, do acordo ou da proposta); não é o identificador substituto do cliente ([LLD](./design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)) | chave substituta, surrogate key |
| Chave da dimensão | chave inteira e sem significado de negócio de uma linha de dimensão (por exemplo, `chave_produto`); o fato guarda só essa chave ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#dimensoes)) | surrogate key de dimensão |
| Membro "não informado" | linha de chave 0 de uma dimensão, que recebe o fato sem valor para ela, em vez de uma chave nula ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#dimensoes)) | membro desconhecido, chave nula |
| Exposição média | saldo médio do contrato no mês: a soma dos saldos devedores diários sobre os dias corridos do mês; é o peso do rateio ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#rateio)) | saldo médio, exposição do mês |
| Fato próprio | tabela que a source 7 ou a 8 entrega em grão mais agregado que o contrato (funding por fundo e mês, contrato cedido, lançamento por conta e mês); fica ao lado do `int`, sem histórico versionado, não chega ao N1 como medida e o N0 o recebe por rateio. Difere do fato atômico, que tem o grão do evento e alimenta o N1 ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-intermediate.md#fatos-proprios)) | fato agregado |
| Rateio | partilha de um custo de grão mais agregado entre as combinações de safra, produto e parceiro do N0, por exposição média, com total fechado em centavos ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#rateio)) | alocação, apropriação |
| Fato atômico | tabela do `int` com uma linha por evento, no grão em que ele acontece (saldo diário, pagamento, parcela, consulta, registro de cobrança); não tem chave de versão; o pagamento e a parcela guardam a chave da versão do histórico que valia na data do evento ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-intermediate.md#int-fatos)) | fato transacional, fato de evento |
| Dimensão conformada | dimensão com os mesmos nomes e domínios em mais de um mart, desenhada uma vez e ligada ao N1 e ao N0 (produto, parceiro, safra e mês de referência) ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#dimensoes); [Kimball Group](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/conformed-dimension/)) | dimensão compartilhada |
| Dimensão degenerada | identificador ou atributo que fica no fato e não tem tabela de dimensão própria (por exemplo, `fundo` no N1); as cinco dimensões do modelo não são degeneradas, cada uma é uma tabela ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#dimensoes)) | dimensão sem tabela |
| Custo não atribuído | custo que não chegou a um contrato do N1 do mês e fica na linha "não informado" do N0 ([LLD](./design/lld/modelo-dimensional/modelo-dimensional-marts.md#n0-tabela)) | custo órfão, custo sem dono |
| Snowflake | warehouse gerenciado de terceiro, fora da AWS, cobrado por crédito enquanto o warehouse roda e por armazenamento, que é o motor da camada tratada e dos marts ([ADR 0017](./decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)) | warehouse (sozinho, para o produto) |
| Crédito | unidade de computação do Snowflake: o warehouse XS consome 1 crédito por hora enquanto roda, e o gatilho de custo é medido em créditos ([ADR 0017](./decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#gatilho-custo-120-creditos)). O crédito financeiro (concessão de crédito ao cliente) se distingue pelo contexto | hora de warehouse (como unidade de custo) |
| Tabela nativa | tabela guardada pelo próprio Snowflake, em oposição à tabela Iceberg no S3; é onde vivem a camada tratada e os marts | tabela local, tabela interna |
| Mart | tabela de consumo derivada da camada tratada, com um esquema por nível de acesso (N0 ou N1) | data mart sem nível, cubo |
| Página da carteira | página HTML estática, gerada por uma tarefa do DAG a partir do mart N0 e gravada no S3; é o consumo do v1 e só mostra o N0 ([ADR 0021](./decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md)) | dashboard, painel de BI, relatório do Power BI |
| Snapshot diário | cópia de uma tabela da source num dia, completa ou, nos pagamentos da source 1, só da janela ([LLD](./design/lld/sources/cargas.md#ficha-source-1-pagamentos)); o diff entre dois snapshots revela exclusão e mudança retroativa. Não é o snapshot do dbt nem uma cópia de backup | dump, foto |
| Réplica de leitura | cópia somente leitura de um banco da source 1 (uma por banco), de onde a extração lê para não competir com o core | espelho, standby |
| Gatilho | condição com número escrito antes da medição que reabre a decisão de uma ADR | threshold, limiar (quando for o de uma ADR) |
| Teto base e teto conservador | tetos mensais de gasto da plataforma da [seção 9 do contexto de negócio](./intention/business-context.md#orcamento-teto-plataforma): o base dimensiona o design e o conservador testa a sensibilidade do mesmo design | orçamento, budget |
| Cenário pessimista | custo de produção do v1 somado às linhas ainda não calculadas, aos 5 anos da camada tratada e ao ambiente de homologação ligado o mês inteiro, com cada uso no máximo plausível ([documento de infraestrutura](./design/infrastructure-design/componentes-e-custo.md#custo-pessimista)) | pior caso, worst case |
| RPO e RTO | RPO (recovery point objective) é a quantidade de dado que se aceita perder, medida em tempo; RTO (recovery time objective) é o tempo máximo para voltar a operar. No projeto, são metas por camada, com a [janela tolerada de indisponibilidade](./intention/business-context.md#janela-indisponibilidade-regua) como origem e os valores no [documento de infraestrutura](./design/infrastructure-design/ambientes-operacao-e-recuperacao.md#metas-rpo-rto) | meta de recuperação (sem qualificar), SLA |
| Digest | identificador imutável de uma imagem de contêiner, fixado no deploy; a promoção da homologação para a produção usa o mesmo digest, e a tag, que pode mudar de alvo, não vale como referência ([documento de infraestrutura](./design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)) | tag da imagem (como referência de deploy) |
| Circuit breaker | recurso do ECS que reverte um deploy de serviço para a última versão estável quando ele não estabiliza; vale só para serviço, não para tarefa avulsa ([documento de infraestrutura](./design/infrastructure-design/ambientes-operacao-e-recuperacao.md#rollback)) | rollback automático (sem qualificar) |
| Custo por contrato ativo | custo mensal total da plataforma dividido pelos contratos ativos do mês; o valor derivado do v1 está no [documento de infraestrutura](./design/infrastructure-design/componentes-e-custo.md#custo-por-contrato-ativo) | custo unitário, unit cost |
| Bucket de entrada | bucket do S3, sem Object Lock, onde caem os arquivos das sources 5, 7 e 8 antes da validação do contrato; cada source tem um prefixo, e um papel do IAM restringe a escrita a ele ([documento de infraestrutura](./design/infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada)); não é a camada bruta | landing, área de pouso |
| NAT | serviço da AWS (tradução de endereço de rede) que dá às tarefas em sub-rede privada a saída para a internet, com um endereço IPv4 público fixo; no v1 cada ambiente tem o seu, e o de produção serve às APIs das sources 3 e 4 ([documento de infraestrutura](./design/infrastructure-design/rede-e-chegada-dos-arquivos.md#saida-de-rede)) | NAT Gateway, gateway de saída |
| Network policy | regra do Snowflake que aceita conexão só de faixas de IP indicadas; no v1 libera só o IP do NAT, origem do dbt e da tarefa que gera a página da carteira, ao endpoint público do Snowflake ([documento de infraestrutura](./design/infrastructure-design/rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake)) | lista de permissão (sozinho), whitelist, allowlist |
| ECS Exec | recurso do ECS que abre um shell ou roda um comando em contêiner Fargate; é como o engenheiro de dados roda o backfill sem expor a interface do Airflow ([documento de infraestrutura](./design/infrastructure-design/rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow)) | acesso por SSH, shell remoto |
| VPC | rede virtual privada da AWS; o v1 usa uma por ambiente, na conta única, cada uma com NAT e sub-redes próprios | rede privada, rede virtual |
| Etapa | fatia vertical do plano de implementação, de uma source (ou da base ou da consolidação), que termina com algo consumível; cada etapa tem um plano de tópico e uma milestone | fase, camada, sprint |
| Plano de tópico | também chamado ficha da etapa: plano de uma etapa, com objetivo, componentes, contratos e dados, pontos de medição, pronto da etapa, fora de escopo e tempo gasto, com a tabela resumida das tarefas; é uma seção por etapa, que nasce quando a etapa anterior fecha | plano da etapa |
| Tarefa (épico no GitHub) | unidade de trabalho de uma etapa, chamada `T<n>` no plano, com escopo, pronto técnico verificável e linha "Rastro:"; no GitHub é um épico, que se divide em issues filhas pequenas de implementação. Editável, com cada mudança datada nos desvios do diário | ticket, story técnica |
| Diário do épico | registro durável que a IA mantém por tarefa: o estado, os desvios datados e uma seção por issue filha; nunca é dono de decisão | diário da issue, log da tarefa |
| Milestone | marco de entrega no GitHub, uma por etapa do plano de implementação, com prazo justificado e plano; o tempo real é medido para calibrar as seguintes | sprint, marco |
| Esqueleto | a menor fatia vertical que percorre o pipeline de ponta a ponta na AWS e no Snowflake, com dado sintético, para provar a base antes das sources reais (etapa 0) | protótipo, prova de conceito |
| Disjuntor | regra que para o trabalho e abre uma sessão curta de design quando a mudança altera o pronto da tarefa ou o pronto da etapa; os demais desvios só se registram | trava, pausa |
| Ponto de medição (`ti-`) | ponto de passagem que pede um teste ou uma medição antes de uma decisão; mora numa âncora com o prefixo `ti-` no documento dono e não é critério de pronto | ponto de teste, item de teste |

## Siglas de mercado e regulação

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| SCD | sociedade de crédito direto | tipo de instituição da empresa fictícia (Zelo Crédito) |
| CMN | Conselho Monetário Nacional | emite as resoluções citadas, como a Res. CMN 4.966 |
| BC ou BCB | Banco Central do Brasil | regulador; BCB aparece em nomes de normas, como a Circular BCB nº 3.978/2020 |
| LGPD | Lei Geral de Proteção de Dados | base da minimização e do mascaramento de dado pessoal |
| CFO | Chief Financial Officer, diretor financeiro | patrocinador do projeto |
| DPO | Data Protection Officer, encarregado de proteção de dados | stakeholder de Compliance |
| PD | probabilidade de inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| LGD | perda em caso de inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| EAD | exposição no momento da inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| KYC | conheça seu cliente | informações de conhecimento do cliente, guardadas por 10 anos (Circular BCB nº 3.978/2020, art. 67; ver [normas](./normas.md)) |
| PLD-FT | prevenção à lavagem de dinheiro e ao financiamento do terrorismo | Circular BCB nº 3.978/2020 |
| CTN | Código Tributário Nacional | guarda de documentos contábeis e fiscais até a prescrição dos créditos tributários; cada prazo do CTN é de 5 anos (ver [normas](./normas.md)) |
| SCR | Sistema de Informações de Crédito do Banco Central | consulta gratuita para a instituição financeira que o alimenta |
| CLT | Consolidação das Leis do Trabalho | encargos no custo carregado de pessoal |
| CRM | gestão de relacionamento com o cliente | source 6, no backlog |
| ANPD | Autoridade Nacional de Proteção de Dados | guia de agentes de pequeno porte, não lido |
| S4 e S5 | Segmentos 4 e 5 da regulação prudencial | enquadramento da SCD no contexto de negócio |
| ENISA | Agência da União Europeia para a Cibersegurança | fonte sobre pseudonimização |
| ICO | Information Commissioner's Office, regulador de proteção de dados do Reino Unido | fonte sobre eliminação em backup |
| NIST | Instituto Nacional de Padrões e Tecnologia dos Estados Unidos | fonte sobre desidentificação e controle de acesso |

## Siglas de engenharia

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| ETL | extração, transformação e carga | princípios de pipeline nas engineering guidelines |
| TDD | test-driven development, desenvolvimento guiado por testes | condicionado a contrato e regra de negócio estáveis |
| CI | integração contínua | roda os gates no PR e bloqueia o merge |
| CI/CD | integração contínua e entrega contínua | nome do pilar nas engineering guidelines |
| SQL | linguagem de consulta estruturada | exemplo de lógica que só roda no motor de dados |
| IA | inteligência artificial | agente que escreve e revisa código sob as engineering guidelines |
| PR | pull request, pedido de integração de uma branch em outra | unidade de revisão e de squash em `main` |
| POC | prova de conceito | decide-se por escrito descartar ou promover |
| E/S | entrada e saída | leitura e escrita ficam nas bordas da etapa |
| DORA | DevOps Research and Assessment, programa de pesquisa sobre entrega de software | fonte sobre lotes pequenos |
| HMAC | hash com chave | descartado como identificador substituto. Usado só como evidência de campo omitido, nos rejeitados em S3 e na quarentena |
| RBAC | controle de acesso por papel | modelo de acesso adotado no security design doc |
| ABAC | controle de acesso por atributos | modelo descartado no security design doc |
| OWASP | Open Worldwide Application Security Project | fonte sobre segredos e logs |
| ODCS | Open Data Contract Standard, padrão aberto de contrato de dados em YAML | formato do contrato de dados, [ADR 0012](./decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |
| CDC | captura de mudança (change data capture) a partir do log do banco | alternativa ao snapshot diário, com gatilho ([ADR 0006](./decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)) |
| BI | inteligência de negócio (business intelligence), o consumo em painel e planilha | usuários e premissas P29 e P30 |
| DPU | unidade de capacidade cobrada pelo Athena, por hora | Spark do Athena, alternativa descartada na [ADR 0007](./decisions/0007-processar-em-batch-diario-com-sql-serverless.md) |
| DML | linguagem de manipulação de dados (inserir, atualizar, apagar) | cota de consultas DML ativas do Athena, gatilho de concorrência da [ADR 0010](./decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), removido na revisão de 2026-10-13 |

## Siglas de documentação

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| PRD | Product Requirements Document | `docs/intention/prd.md` |
| HLD | High-Level Design | documento de arquitetura que vem depois do PRD, em [`docs/design/system-design-hld.md`](./design/system-design-hld.md) |
| C4 | modelo de diagramas de arquitetura em níveis (contexto, contêineres, componentes e código) | usado no HLD em três vistas: contexto (em Mermaid), contêineres e implantação (em draw.io). Os fluxos do HLD também são em Mermaid. Ver "Contêiner (C4)" |
| LLD | Low-Level Design | documento que detalha dados e cargas abaixo do HLD: camadas, modelo temporal, grão dos marts, cargas por source e defeitos, em [`docs/design/lld/`](./design/lld/README.md) |
| TRD | Technical Requirements Document | especificação técnica de implementação, se fizer sentido |
| ADR | Architecture Decision Record | registro de decisão em `docs/decisions/` |

## Notações do projeto

| Notação | Significado | Onde está definida |
| --- | --- | --- |
| K1 a K8 | indicadores (K vem de indicador) | [contexto de negócio, seção 5](./intention/business-context.md#5-indicadores) |
| US1 a US11 | user stories do v1 | [`docs/intention/user-stories.md`, seção 2](./intention/user-stories.md#2-user-stories-v1) |
| B1 a B3 | user stories do backlog | [`docs/intention/user-stories.md`, seção 3](./intention/user-stories.md#3-backlog) |
| CAP1 a CAP6 | capacidades de negócio do PRD, que agrupam user stories | [PRD, seção 3](./intention/prd.md#3-requisitos-funcionais) |
| P1 a P31 | premissas numeradas (🧮) | [contexto de negócio, seção 3](./intention/business-context.md#premissas-numeradas) |
| A1, A2 | decisões registradas 🧭, mantidas em aberto com gatilho | [contexto de negócio, seção 14](./intention/business-context.md#14-pontos-em-aberto) |
| Source 1 a 9 | universo de sources, seis delas no v1 | [contexto de negócio, seção 7.1](./intention/business-context.md#71-universo-de-sources) |
| v1 | primeira versão do pipeline, estágio 0 da trajetória | [contexto de negócio, seção 10](./intention/business-context.md#trajetoria-crescimento) |
| Estágios 0, 1 e 2 | trajetória de crescimento do negócio | [contexto de negócio, seção 10](./intention/business-context.md#trajetoria-crescimento) |
| N0 a N3 | níveis de acesso a dado pessoal | [`docs/design/security-design/acesso-segredos-e-logs.md`, seção 7.1](./design/security-design/acesso-segredos-e-logs.md#71-níveis-de-acesso) |

## Marcas de origem

| Marca | Significado |
| --- | --- |
| 🔗 | pesquisado, com fonte verificável |
| 🧭 | projetado, inferência sem fonte direta |
| 🧮 | premissa, número inventado com derivação explícita |
| ❌ | sem fonte pública, permanece estimativa própria |
