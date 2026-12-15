---
Status: Em vigor
Versão: 1.20
Atualizado em: 2026-12-15
---

# Engineering guidelines

> **Escopo:** define como a inteligência artificial (IA) agêntica e o desenvolvedor trabalham neste projeto, nos cinco pilares: coding standards, code review, testing, CI/CD (integração contínua, CI, e entrega contínua, CD) e gitflow. Adaptado a engenharia de dados. Não escolhe ferramenta: a escolha fica para as ADRs (Architecture Decision Records) em [`docs/decisions/`](../decisions/) e o detalhe para os documentos de design. A terminologia segue o [glossário](../glossario.md).
>
> **Convenção:** 🧭 marca posição de projeto, uma escolha sem fonte externa direta e sujeita a revisão (mesmo sentido do glossário). `[n]` remete à referência correspondente na seção 8.

## 1. Escopo e uso pela IA

### 1.1 Objetivo

Este documento existe para que a IA trabalhe de forma previsível e verificável, e para que o desenvolvedor tenha um critério explícito de revisão. Ele trata de pipeline de dados, não de aplicação: as regras dão peso à reprodutibilidade de mês fechado, ao dado pessoal e à transformação sobre dado, que são as [restrições do contexto de negócio](../intention/business-context.md#restricoes-negocio-inegociaveis) e do [PRD (Product Requirements Document)](../intention/prd.md).

<a name="limites-da-ia"></a>
### 1.2 O que a IA faz e o que exige o desenvolvedor

A IA lê o repositório, escreve arquivos na branch de trabalho, revisa diffs e roda o gate local (seção 5). O que mais ela pode fazer depende de onde age, e esta seção é a única dona do limite: os outros documentos e as skills apontam para ela e não repetem a regra. 🧭

**Os três ambientes.** A *máquina local* é a do desenvolvedor, com o repositório e o diretório temporário da sessão. A *homologação* é a AWS e o Snowflake de homologação, onde a IA testa e pode sujar, com credencial de escrita só dela e cota de consumo. A *produção* é a AWS e o Snowflake de produção, onde a IA só lê. Homologação e produção formam a *nuvem do projeto*. As definições estão no [glossário](../glossario.md). O sandbox da sessão é o isolamento que o Claude Code aplica aos comandos da máquina local.

<a name="matriz-de-acao-por-ambiente"></a>
**Matriz de ação por ambiente.** Cada célula traz o valor (livre, aprovação por ação, proibido ou não se aplica) e o mecanismo que o impõe. Uma célula que não se aplica não tem mecanismo.

| Ação | Máquina local | Homologação | Produção |
| --- | --- | --- | --- |
| Ler | **livre** no repositório e no diretório temporário da sessão, e **proibido** fora deles. Mecanismo: sandbox da sessão e permissão `deny` | **livre**. Mecanismo: credencial da IA com permissão de leitura | **livre**. Mecanismo: papel só de leitura no servidor e hook de limites, que na produção só deixa passar leitura ([seção 5.4](#imposicao-deterministica)) |
| Escrever ou executar com efeito reversível, para teste | **livre** no repositório e no diretório temporário. Mecanismo: sandbox da sessão, que limita a escrita a esses dois lugares | **livre**. Mecanismo: credencial de escrita só da IA e resource monitor com cota | não se aplica |
| Escrever ou executar na nuvem do projeto | não se aplica | **livre**, exceto o `terraform apply`, que é do desenvolvedor, e o `terraform plan` e o `terraform test`, todos com **aprovação por ação**. Mecanismo: credencial de escrita só da IA e resource monitor com cota, e o hook de limites, que confere o SQL, o `aws` e o MCP ([seção 5.4](#imposicao-deterministica)); para o Terraform, permissão `ask`, e o desenvolvedor aprova cada ação | **proibido**, e o `terraform apply` segue do desenvolvedor com **aprovação por ação**. Mecanismo: credencial da IA só de leitura e hook de limites; para o Terraform, permissão `ask` |
| Apagar dado ou partição | **proibido**. Mecanismo: permissão `deny` | **livre**, e o `terraform destroy` é **proibido**. Mecanismo: credencial de escrita só da IA e resource monitor com cota; para o `terraform destroy`, permissão `deny` e hook | **proibido**, `terraform destroy` incluído. Mecanismo: credencial da IA só de leitura, permissão `deny` e hook |
| Tocar segredo | **proibido**. Mecanismo: sandbox da sessão, permissão `deny` e hook | **proibido**. Mecanismo: permissão `deny` e hook | **proibido**. Mecanismo: permissão `deny` e hook |

Como ler a matriz:

- **Dado** é conjunto de dados (tabela, partição, objeto no S3), e não arquivo do repositório. Apagar arquivo do repositório é edição de código e segue a [seção 1.5](#regra-pasta-deprecated) quando toca `deprecated/`.
- **Máquina local.** Fora do repositório e do diretório temporário (por exemplo `~/.aws`, `~/.ssh` e outros projetos), a ação é proibida, e não pede aprovação por ação. O que a IA precisa testar fora do repositório ela testa na homologação.
- **Onde cada comando cai.** O `gh` age sobre a rede e o GitHub e está na tabela de git abaixo. O `aws` e o `terraform` agem na nuvem do projeto e seguem as colunas de homologação e de produção. O `.env` é segredo. Um servidor MCP segue a coluna do ambiente dele: `snowflake-prod` é produção, e `snowflake-homologacao`, `dlt` e `dbt` são homologação ([conferência de MCP](#conferencia-de-mcp)).
- **Segredo.** O que conta como segredo e como o hook o barra está no [security design](./security-design/acesso-segredos-e-logs.md#credencial-da-ia-segredos), o dono desse fato.
- **Mecanismo que não cobre tudo.** A matriz diz o alvo. Onde o mecanismo de uma célula não cobre tudo, vale a revisão do desenvolvedor, que lê o diff inteiro antes do merge ([seção 3.1](#revisao-tres-camadas)). Os resíduos estão nos [pontos em aberto](#ponto-aberto-imposicao-deterministica) da seção 7.
- **Aprovação por ação** vale por ação: a aprovação de uma não vale para a seguinte.

<a name="tabela-de-git-e-pr"></a>
**Git e PR.** O git age sobre o repositório e o GitHub, e as colunas da matriz repetiriam o mesmo valor, então a tabela é à parte e não tem coluna de ambiente.

| Operação | Quem faz | Mecanismo |
| --- | --- | --- |
| Criar a branch de trabalho | IA, com a autorização do desenvolvedor | nenhum bloqueio: criar branch não está em `deny` nem no hook |
| Apagar branch local | IA, menos `main`, `master` e `HEAD` | permissão `allow` para `git branch -d` e `-D`; o hook barra a branch principal |
| Commitar, dar push, fazer o merge e alterar o histórico (`merge`, `rebase`, `pull`, `cherry-pick`, `reset --hard`, `stash` que grava, `tag`) | desenvolvedor | permissão `deny` para `git commit` e `git push`; o hook barra todas as operações da lista, inclusive por contorno (`git -C`, `GIT_DIR`, alias, `bash -c`); proteção de `main` no merge (seção 6.4) |
| Abrir o PR (`gh pr create`) | IA, depois de o desenvolvedor dar o push da branch | o push do desenvolvedor é o ponto de revisão; permissão `allow`, e `deny` para `--repo` e `-R`, porque o PR é só deste repositório; o hook barra também `--body-file` e `-F` que apontem arquivo de segredo e `GH_REPO=` |
| Mergear, aprovar, fechar, reabrir, editar ou marcar como pronto o PR (`gh pr merge`, `review`, `close`, `reopen`, `edit` e `ready`) | desenvolvedor | permissão `deny` para a IA e hook |
| Escrever na API do GitHub (`gh api`) | IA, só em milestone, issue e sub-issue e na exclusão de branch remota que não seja `main`, com **aprovação por ação** | permissão `ask`; o hook barra qualquer outra escrita |

Essa fronteira é revisável. Com a imposição por mecanismo determinístico instalada ([seção 5.4](#imposicao-deterministica)), o desenvolvedor pode reavaliá-la. A regra da pasta `deprecated/` está na [seção 1.5](#regra-pasta-deprecated) e não entra na matriz.

<a name="agnosticismo-de-ferramenta"></a>
### 1.3 Agnosticismo de ferramenta

Nenhuma seção exige uma ferramenta de dados. Onde é preciso dizer o que uma etapa garante, o texto descreve o contrato; a ferramenta que o cumpre é decisão de ADR. O GitHub é a plataforma fixada do projeto (issues, PRs, proteção de branch) e aparece como tal.

> **Portas e adaptadores.** A ideia vem da arquitetura hexagonal, descrita por Alistair Cockburn em 2005 [1]. Nela, a aplicação se comunica com o exterior por portas, cada uma com um protocolo próprio, e um adaptador converte esse protocolo para uma tecnologia concreta. Assim a lógica de negócio pode ser testada e mudar de tecnologia sem alteração. Cockburn descreve o padrão para aplicações com interface de usuário e banco de dados. A aplicação a pipelines de dados é uma posição deste projeto 🧭 e não foi comparada com literatura de engenharia de dados.
>
> Aqui o vocabulário serve para uma coisa: dizer o que uma etapa garante sem dizer com qual ferramenta. **Porta** é a abstração do que uma etapa exige ou oferece (ler um lote de uma source, gravar uma partição e medir a qualidade). **Adaptador** é a implementação dessa porta com uma ferramenta concreta. A [regra 2](#regra-transformacao-separada-de-es) da seção 2 é a consequência prática: a regra de negócio depende de portas, nunca de um adaptador.

<a name="donos-dos-fatos-copiados"></a>
### 1.4 Donos dos fatos copiados

O `CLAUDE.md` resume estas guidelines e copia de propósito um fato, porque a IA o lê primeiro, e aponta para o outro sem copiá-lo. A tabela lista as cópias permitidas, no formato da [política de referências cruzadas](../referencias-cruzadas.md#4-dono-do-fato). Mudar o fato é mudar o dono, e as cópias mudam no mesmo PR.

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Os casos em que a revisão por subagente é obrigatória | [seção 3.1](#revisao-tres-camadas) | `CLAUDE.md`, `plan/prompt.md`, a skill `cod-implementation-workflow` e a [política de referências cruzadas](../referencias-cruzadas.md#5-revisão-por-subagente) |
| O que a IA pode fazer em cada ambiente (a matriz de ação por ambiente e a tabela de git e PR) | [seção 1.2](#limites-da-ia) | nenhuma: `CLAUDE.md`, `plan/prompt.md`, `plan/metodologia.md`, as skills de workflow e a [seção 5.4](#imposicao-deterministica) apontam para a seção 1.2 e não repetem o limite |

<a name="regra-pasta-deprecated"></a>
### 1.5 Pasta deprecated

A pasta `deprecated/` guarda o que saiu de uso. Nada nela é importado, carregado pelo Airflow nem executado pela CI. A IA só move para lá e nunca apaga: remover é decisão do desenvolvedor. 🧭

## 2. Coding standards

### 2.1 Regras gerais

1. <a name="regra-determinismo-idempotencia"></a>**Determinismo e idempotência.** A data de processamento é parâmetro, nunca o relógio da máquina. Reexecutar uma etapa com a mesma entrada dá a mesma saída e não duplica dado. É a base da reprodutibilidade de mês fechado.
2. <a name="regra-transformacao-separada-de-es"></a>**Transformação separada de entrada e saída (E/S).** A regra de negócio é lógica pura: recebe dado e devolve dado. Leitura e escrita ficam nas bordas da etapa. Isso permite testar a regra sem source nem destino (seção 4). A organização do código que cumpre a regra está na [ADR 0019](../decisions/0019-organizar-o-codigo-em-dominio-portas-e-adaptadores.md).
3. <a name="regra-esquema-tipos-explicitos"></a>**Esquema e tipos explícitos nas fronteiras.** Toda entrada e saída de uma etapa declara colunas, tipos e chaves. Nada é inferido do dado.
4. <a name="regra-nome-vem-do-glossario"></a>**Nome vem do glossário.** Um termo por conceito. Tabelas e campos em `snake_case`. Termo novo entra no glossário no mesmo PR em que aparece.
5. <a name="regra-campo-publicado-tem-dono"></a>**Campo publicado tem dono e definição.** Nenhuma coluna chega a uma camada publicada sem definição e origem registradas.
6. <a name="regra-dado-pessoal-mascarado-na-borda"></a>**Dado pessoal é mascarado na borda de entrada** e não é propagado além do necessário. É a aplicação da Lei Geral de Proteção de Dados (LGPD) [11] e uma restrição inegociável do contexto de negócio. A ordem é contrato, mascaramento e qualidade. O payload bruto existe só em memória até o mascaramento, e o identificador substituto é aleatório, com tabela de mapeamento ([security design doc, seção 4.1](./security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento)). O HMAC só existe nos rejeitados em S3 e na quarentena, como evidência de campo omitido, e nunca na camada bruta ([seção 4.4](./security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)).
7. <a name="regra-legibilidade"></a>**Legibilidade.** Cada etapa tem uma responsabilidade e cabe em uma leitura. Uma etapa lista as colunas que usa e não repassa colunas por omissão.

### 2.2 Princípios de ETL

Princípios para pipelines de extração, transformação e carga (ETL).

8. <a name="regra-validar-entrada-por-esquema"></a>**Validar na entrada por esquema.** Um registro que viola o esquema não passa em silêncio. O tratamento está na [regra 12](#regra-contrato-aborta-qualidade-quarentena).
9. <a name="regra-formato-codificacao-verificados"></a>**Formato e codificação verificados nas fronteiras**, para arquivo, texto, número e data. A lista de formatos aceitos é decisão de design.
10. <a name="regra-dependencias-versao-fixada"></a>**Dependências isoladas e com versão fixada.** O mesmo código com as mesmas versões dá o mesmo resultado, o que sustenta a [regra 1](#regra-determinismo-idempotencia).
11. <a name="regra-medir-antes-de-otimizar"></a>**Medir antes de otimizar.** Uma otimização entra com a medição antes e depois, escolhida pelo impacto no conjunto e equilibrada com a legibilidade.
12. <a name="regra-contrato-aborta-qualidade-quarentena"></a>**Erro de registro: contrato aborta, qualidade vai para quarentena.** 🧭 Violação de contrato de dados (esquema, tipo, chave ausente ou nula) aborta o lote, e o aborto lista todas as violações do lote, não só a primeira [16]. Violação de qualidade (valor fora de faixa, regra de negócio) envia o registro para a quarentena e o lote segue. A chave duplicada tem tratamento próprio: a duplicata exata é deduplicada e registrada em log, e a duplicata conflitante vai para a quarentena, sob o limite da [seção 2.3](#limite-rejeitados-e-fechamento-mensal). <a name="criterio-de-igual"></a>**Igual** é a mesma chave e todas as colunas do contrato idênticas, exceto as listadas como fora do critério de igual no [dicionário de dados das sources](./lld/sources/dicionario-das-sources.md#forma-do-dicionario). O critério vale só dentro de um lote: entre dias, conteúdo diferente na mesma chave é versão nova do histórico, e não duplicata. A deduplicação e o log acontecem no `int`, e o Soda Core envia a duplicata conflitante da camada bruta para a quarentena. O LLD aplica o critério às cargas em [cargas e defeitos por source](./lld/sources/cargas.md#igual-e-deduplicacao). A faixa de valor fica na verificação de qualidade e não em restrição do armazenamento, porque a restrição rejeitaria o lote inteiro e anularia a quarentena [16]. A quarentena guarda o registro já mascarado, a regra violada e a versão dessa regra, e entra no que se reproduz no mês fechado ([seção 4.5](#reprodutibilidade-mes-fechado)). A ordem é contrato, mascaramento e qualidade: o mascaramento acontece antes da validação de qualidade, então a quarentena não tem dado pessoal em claro ([regra 6](#regra-dado-pessoal-mascarado-na-borda) e [security design doc, seção 4.4](./security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)). Um CPF malformado é detectado no mascaramento e conta como violação de qualidade, não de contrato: o registro vai para a quarentena com o campo omitido e sem substituto. O quanto de rejeição se tolera está na [seção 2.3](#limite-rejeitados-e-fechamento-mensal).
13. <a name="regra-retry-so-com-idempotencia"></a>**Retry só com idempotência comprovada.** Repetir uma operação só é permitido se ela for idempotente [10]. A repetição usa espera exponencial, jitter (variação aleatória do intervalo), teto de tentativas e uma única camada de retry, porque repetições em camadas multiplicam a carga [10]. Erro permanente não é repetido. Na escrita do dlt no S3, as camadas empilhadas por padrão e a configuração que deixa só o botocore estão nas [camadas de retry na escrita no S3](./infrastructure-design/ambientes-operacao-e-recuperacao.md#retry-escrita-s3).
14. <a name="regra-recurso-aberto-liberado"></a>**Recurso aberto é liberado sempre**: conexão, arquivo e cursor, inclusive quando há erro.
15. <a name="regra-limite-e-cache-respeitam-source"></a>**Limite e cache respeitam a source.** Chamadas a uma source externa respeitam o limite dela. Cache só vale para resultado que não muda entre chamadas na mesma execução.
16. <a name="regra-log-estruturado"></a>**Logging estruturado com campos mínimos**: instante, nome da etapa, id da execução e contagem de registros processados, com níveis (depuração, informação, aviso, erro) e a mesma convenção em todos os pipelines. A etapa escreve na saída padrão, e o destino do log é do ambiente [8][9].
17. <a name="regra-log-sem-dado-pessoal"></a>**Sem dado pessoal em log.** Registra-se identificador substituto, contagem ou código de erro, nunca o valor de um campo pessoal. A regra vale também para mensagem de exceção, para amostra de linha com erro e para o HMAC da quarentena. O teste de log da [seção 5.2](#gates) verifica isso [8][11]. Toda função que recebe, devolve ou loga campo pessoal exige teste com canário ([seção 4.6](#politica-cobertura-canario)).

<a name="limite-rejeitados-e-fechamento-mensal"></a>
### 2.3 Limite de rejeitados e fechamento mensal

Esta seção fixa a forma da decisão sobre quanto de rejeição o pipeline tolera. Os valores são decisão de design, por regra. Nenhuma fonte lida recomenda um número: as ferramentas oferecem o mecanismo [17][18][19], e duas delas partem de tolerância zero [18][19]. As regras abaixo são posição do projeto 🧭, com a fonte indicada onde existe.

1. **Limite por regra e por lote.** Cada regra de qualidade declara uma contagem de registros, uma proporção ou as duas. Com as duas, o aborto exige que as duas sejam excedidas, como no ClickHouse [18]. 🧭 A proporção sozinha abortaria um lote pequeno por causa de um único registro ruim.
2. **Dois níveis.** O nível de aviso alerta o time e o lote segue. O nível de erro aborta nos casos do [item 4](#limite-rejeitados-efeito-incremental-e-mensal). O dbt usa o mesmo par de níveis [19].
3. **Padrão zero.** Qualquer tolerância maior que zero vem com justificativa registrada na regra, e a justificativa vem da observação do dado, porque as regras nunca cobrem tudo [16].
4. <a name="limite-rejeitados-efeito-incremental-e-mensal"></a>**Carga incremental e fechamento mensal têm efeitos diferentes.** Na carga incremental, exceder o limite no nível de erro não aborta: os registros bons são publicados, os rejeitados vão para a quarentena e o time é alertado. Publicar os bons depende de a quarentena estar atualizada, então o Soda roda antes do dbt ([LLD](./lld/consistencia-mes-fechado.md#reexecucao-e-backfill)). Violação de contrato continua abortando o lote ([regra 12](#regra-contrato-aborta-qualidade-quarentena)). No fechamento mensal, exceder o limite no nível de erro aborta e o mês não fecha. O padrão Audit-Write-Audit-Publish (auditoria antes e depois da gravação, e só então a publicação) admite publicar com anotação dos problemas em vez de falhar [16].
5. **Dado provisório.** O dado publicado por carga incremental é provisório até o fechamento do mês, e a tabela diz isso, para o consumidor medir a confiança. O livro pede que a publicação sem bloqueio anote os problemas, pelo mesmo motivo [16].
6. **Exceção no fechamento.** Um aborto pode ser alarme falso [16]. 🧭 O desenvolvedor pode registrar uma exceção justificada e fechar o mês. A IA não concede a exceção.
7. <a name="limite-rejeitados-correcao-quarentena-mes-fechado"></a>**Correção de quarentena em mês fechado.** Liberar um registro da quarentena depois do fechamento é replay, e o livro avisa que ele causa reprocessamento em cascata [16]. 🧭 O projeto trata a correção como revisão nova do mês, com rastro, e não como sobrescrita. O registro com defeito de qualidade se reprocessa a partir do próprio registro mascarado na quarentena. O registro com campo omitido não tem mais o valor original, e a correção refaz a extração da source ([security design doc, seção 4.4](./security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)). O limite de quantos meses para trás se aceita é a retenção da camada bruta, e a revisão só segue se a reexecução do período reproduz a versão anterior com diferença zero ([LLD](./lld/consistencia-mes-fechado.md#limite-da-revisao)).
8. **Registro em log.** O número de rejeitados e o limite aplicado entram no log da execução ([regra 16](#regra-log-estruturado)).

## 3. Code review

<a name="revisao-tres-camadas"></a>
### 3.1 As três camadas

1. **Autorrevisão pelo desenvolvedor, antes do PR.** O checklist: a mudança tem uma issue só; testes vão junto do código; sem segredo no diff; sem dado pessoal em log; commits e título do PR em padrão semântico; documentos dependentes atualizados no mesmo PR.
2. **Revisão por subagente em contexto novo**, que não viu a escrita. É obrigatória quando a mudança toca dado pessoal ou mascaramento, muda um contrato de dados, muda reprocessamento ou idempotência, muda um gate, envolve ação na nuvem do projeto, muda um documento com referência cruzada ([política de referências cruzadas](../referencias-cruzadas.md#5-revisão-por-subagente)) ou a implementação cria testes (a checklist da [seção 4.7](#politica-qualidade-dos-testes)). Nesses casos o resultado da revisão (ou "sem achados") vai colado no PR. Nas demais é opcional. O pedido ao subagente se limita a achados que afetam requisito, contrato ou restrição declarada, sem preferência de estilo, porque um revisor mandado procurar lacunas quase sempre encontra alguma, mesmo com o trabalho correto [12]. O subagente confere também que toda função que recebe, devolve ou loga campo pessoal tem teste com canário ([seção 4.6](#politica-cobertura-canario)). O subagente reporta e não edita nem aprova.
3. **Leitura do diff inteiro pelo desenvolvedor antes do merge.** O merge é sempre uma decisão humana.

### 3.2 Padrão de aprovação

Aprova-se uma mudança quando ela melhora a saúde do código, mesmo que não seja perfeita [2]. Comentário opcional leva o prefixo `Nit:` [2].

### 3.3 Tamanho

A referência do Google (Small CLs) trata cerca de 100 linhas como razoável e cerca de 1000 como grande demais [2]. Refatoração fica separada de mudança de regra. Uma mudança que não cabe nessa medida indica issue grande demais, e a issue é quebrada antes (seção 6.2).

## 4. Testing

<a name="camadas-de-teste"></a>
### 4.1 Camadas definidas por restrição

As camadas de teste de código são definidas pelo que o teste pode tocar, porque "unitário" e "integração" significam coisas diferentes para cada equipe [6][14]:

| Camada | Pode tocar | Verifica |
| --- | --- | --- |
| Estática | o código, sem executá-lo | tipos, formato e erro de sintaxe |
| Unitário | nada externo: sem rede, sem armazenamento, sem motor de dados | regra de negócio, mascaramento, cálculo |
| Integração | o motor de processamento local e dados sintéticos pequenos | esquema, tipos, idempotência, ligação entre etapas |
| Ponta a ponta | o pipeline inteiro, em ambiente isolado | o fluxo da ingestão ao consumo e a reprodutibilidade de mês fechado ([seção 4.5](#reprodutibilidade-mes-fechado)) |

![Pirâmide em degraus com as camadas estática, unitário, integração e ponta a ponta, e uma faixa separada para o gate de dados](../assets/svg/design/piramide-de-testes.svg)

*Figura 1. Camadas de teste de código, que rodam na CI, e o gate de dados, que roda na execução. A ordem vertical indica escopo e custo crescentes de baixo para cima. A largura dos degraus não representa a quantidade de testes.*

Cada regra de negócio é testada na camada mais barata que ainda executa a lógica real, e a verificação não se repete em outra camada [6]. 🧭 Se a lógica é escrita numa linguagem que só roda no motor de dados, como SQL (linguagem de consulta estruturada), a camada unitária não a executa, e a verificação sobe para a integração. A idempotência é propriedade de duas execuções sobre o mesmo estado, então é teste de integração: executa-se duas vezes e compara-se o resultado.

Os **testes de dados** ficam fora dessas camadas e da discussão de proporção. Eles rodam na execução, a cada lote, sobre o dado real (seção 4.4): contrato na entrada, qualidade com quarentena, publicação incremental e fechamento mensal ([seção 2.3](#limite-rejeitados-e-fechamento-mensal)). Konieczny [20] defende que, em sistemas de dados, esses testes têm papel central, porque o dado muda e o teste de código só conhece o dado que o autor imaginou. 🧭 O projeto adota a ideia, e não o formato de cone do artigo, porque o cone reúne num só desenho dois momentos distintos, a CI e a execução. Uma regra de dados errada só apareceria em produção, então cada regra de contrato e de qualidade tem fixtures de falha e de sucesso, que rodam na CI como teste de código. A lógica de decisão da publicação incremental e do fechamento mensal (o limite de rejeitados: publicar ou abortar) é lógica pura e tem as mesmas fixtures. Seu efeito sobre o motor de dados é verificado na integração, e o fechamento do mês reproduzido, na ponta a ponta ([seção 4.5](#reprodutibilidade-mes-fechado)).

**Sem proporção prescrita.** A proporção entre as camadas é consequência do desenho, não meta. O Google cita 70/20/10 como ponto de partida e ressalva que a mistura varia por equipe, mas mantém a forma de pirâmide [15]. Os modelos divergem sobre qual camada é a maior: a pirâmide põe a unitária, e modelos mais recentes, como o favo de mel e o troféu, põem a de integração [21][22][23]. Um percentual vira incentivo errado, o de escrever teste barato para fechar a conta. A pergunta de revisão é outra: a verificação está na camada mais baixa que a captura? A decisão e as alternativas estão na [ADR 0002](../decisions/0002-definir-camadas-de-teste-sem-proporcao-prescrita.md).

<a name="unidade-de-consistencia"></a>
### 4.2 Unidade de consistência

Unidade de consistência é o conjunto de tabelas ou partições que precisa fechar junto. Há dois tipos: **por entidade** (por exemplo, um contrato de crédito e suas parcelas) e **por partição** (por exemplo, o mês fechado). 🧭 A ideia vem do conceito de aggregate do domain-driven design, uma unidade tratada como um todo, com uma raiz [6]. A tradução para dados é posição do projeto.

Invariantes entre tabelas da mesma unidade são testadas em conjunto (por exemplo, a soma das parcelas fecha com o valor do contrato). Invariantes entre unidades diferentes são consistência eventual e não entram em teste de conjunto.

O leitor externo de uma unidade por entidade lê pela versão publicada, no ponto único do registro de versões, e lê as tabelas da unidade na mesma query ou transação. O mecanismo de gravação da unidade está em [consistência e mês fechado](./lld/consistencia-mes-fechado.md#unidade-de-consistencia).

<a name="tdd"></a>
### 4.3 TDD

O TDD (test-driven development) exige saber o que se espera antes de escrever o código: o fluxo começa por uma lista de comportamentos [7]. Por isso é condicionado a regra de negócio escrita e a contrato de entrada e saída estável.

**Quando aplicar.**

- **Regra de negócio como lógica pura:** TDD obrigatório quando a regra está escrita e o contrato é estável.
- **Contrato de dados:** escrito antes da transformação, é o teste que falha primeiro. TDD obrigatório nas mesmas condições.
- **Invariantes de unidade de consistência:** recomenda-se TDD depois que regra e contrato estabilizam.

**Quando não aplicar.**

- **Exploração** de dado ou source nova: não há comportamento esperado para listar. Explora-se primeiro e os achados viram teste depois.
- **Prova de conceito (POC) descartável:** decide-se por escrito descartar ou promover. Ao promover, escrevem-se os testes.
- **Requisito volátil:** o teste vira custo de manutenção. Testa-se depois que a regra estabilizar.
- **Código de cola e orquestração**, que tem pouca lógica própria: cobrem-se com teste de integração e smoke.

O essencial é que o código seja auto-testável, e o TDD é um dos caminhos para chegar lá [6].

### 4.4 Contrato, teste de dados e teste de código

| | Contrato de dados | Teste de dados | Teste de código |
| --- | --- | --- | --- |
| O que é | acordo entre produtor e consumidor sobre estrutura, semântica e responsável | asserção sobre o dado produzido | verificação da lógica com entrada controlada |
| Quando roda | na entrada (source) e na saída (camada publicada) | a cada carga, sobre dado real | na CI, sobre dado sintético |
| Falha significa | promessa quebrada | dado ruim | bug |
| Efeito | bloqueia | nível erro bloqueia o fechamento mensal, nível aviso alerta ([seção 2.3](#limite-rejeitados-e-fechamento-mensal)) | bloqueia o merge |

🧭 Um contrato de estrutura não garante unicidade em todo motor, então a unicidade é verificada por teste de dados, e a duplicata segue a [regra 12](#regra-contrato-aborta-qualidade-quarentena). O formato do contrato (padrão e ferramenta) é decisão da [ADR 0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md).

<a name="reprodutibilidade-mes-fechado"></a>
### 4.5 Fixtures e reprodutibilidade de mês fechado

Teste não usa dado real nem amostra de produção. Os dados são sintéticos, gerados com semente fixa, e pequenos e diretos nos testes unitários. Isso elimina o risco de dado pessoal em teste.

O teste de reprodutibilidade de mês fechado 🧭 segue estes passos:

1. Fixar o período, as versões de código e as versões das regras.
2. Executar o mesmo período duas vezes e comparar a contagem e uma soma de verificação por unidade de consistência, com diferença zero.
3. Definir de antemão o que é "igual": todas as colunas do contrato, exceto as listadas como fora do critério de igual no dicionário, com um hash por linha somado, de modo que a ordenação não entre no resultado ([LLD](./lld/consistencia-mes-fechado.md#igual-na-reproducao)).
4. Incluir um caso com registro em quarentena e um caso de reprocesso depois de uma correção. No segundo, o resultado muda só onde deveria, e a diferença é explicável.

<a name="politica-cobertura-canario"></a>
### 4.6 Cobertura e teste com canário

**Cobertura mínima só avisa.** 🧭 Nenhuma fonte lida recomenda um número para este projeto. O Google deixa a meta para quem é dono do produto e dá 60% como aceitável, 75% como recomendável e 90% como exemplar [24]. Fowler alerta que uma meta fixa estimula teste vazio, escrito para fechar a conta [25]. Por isso a cobertura fica na coluna "só avisam" da [seção 5.2](#gates), e o bloqueio real é o teste com canário, descrito adiante.

**Métrica e valor.** 🧭 A métrica é a cobertura de ramo (`--cov-branch` do pytest-cov [26]), porque a lógica de quarentena e de mascaramento é feita de ramos. O aviso dispara abaixo de 75%, o valor recomendável do Google [24]. Se um dia o aviso virar bloqueio, a opção é `--cov-fail-under` [26]. O valor e a métrica são revisáveis quando houver código dos lotes para calibrar (seção 7).

**Teste com canário.** Canário é um valor falso que o teste põe num campo pessoal para ver se ele aparece em log (a lista `CANARIOS` do plugin `tests/log_sem_dado_pessoal.py`). Toda função que recebe, devolve ou loga campo classificado como pessoal exige um teste que passe canário por ela. A classificação dos campos tem [documento dono](./security-design/classificacao-e-mascaramento.md), e a política não mantém uma lista de módulos.

**Onde se confere.** A exigência é conferida só na revisão por subagente ([seção 3.1](#revisao-tres-camadas)), sem gate novo. O motivo é que o plugin só vê o vazamento que acontece durante um teste, e a revisão pega a função sem teste. O plugin também não cobre nome livre nem endereço, que não têm forma verificável, e a revisão cobre esse hiato. O mecanismo que automatizaria a conferência (varredura do código ou marca na função) é ponto em aberto (seção 7).

<a name="politica-qualidade-dos-testes"></a>
### 4.7 Qualidade dos testes

Um teste que só executa o código dá cobertura e não prova a regra. Esta seção fixa o que faz um teste valer como prova, em uma checklist que o subagente aplica. 🧭 A política é posição do projeto, montada a partir das fontes [25][27]-[41]. Onde a fonte descreve só o problema, e não a regra, a regra é inferência do projeto e vem marcada.

**Cobertura não conta como prova.** A cobertura mostra o código que rodou, não o que foi verificado [25][31], e um teste sem asserção chega a 100% sem poder falhar [28]. A revisão não aceita o percentual como evidência de que a regra está testada, e o aviso da [seção 4.6](#politica-cobertura-canario) continua sendo só aviso.

**Quando se aplica.** Toda implementação que cria teste passa pela revisão por subagente em contexto novo ([seção 3.1](#revisao-tres-camadas)), e o resultado vai colado no PR. O subagente responde cada item com sim, não ou não se aplica, e cita o trecho do teste. Um "não" sem justificativa é achado. Ele reporta e não edita nem aprova.

<a name="checklist-qualidade-dos-testes"></a>
**Checklist de 15 critérios.**

| Bloco | Item | Critério | Fonte |
| --- | --- | --- | --- |
| Prova a regra | 1 | O valor esperado de cada teste vem de fonte independente do código (regra escrita, exemplo calculado à mão, caso documentado), e não da execução da própria implementação? 🧭 | [27] |
| Prova a regra | 2 | Todo teste tem ao menos uma asserção que fixa o resultado de negócio, e não só "não lançou erro" ou "não é nulo"? | [28] |
| Prova a regra | 3 | A mudança tem teste que falharia se a condição, o operador ou a constante da regra fosse alterada? | [29][30] |
| Prova a regra | 4 | A revisão evita citar o percentual de cobertura como prova de que a regra está testada? | [25][31] |
| Não depende da implementação | 5 | O teste verifica estado ou saída, e não a sequência de chamadas aos colaboradores? | [33][34] |
| Não depende da implementação | 6 | Cada mock ou stub se justifica (dependência lenta, não determinística ou cara), com implementação real ou fake nos demais casos? | [33] |
| Não depende da implementação | 7 | O teste passaria sem mudança depois de uma refatoração que preserva o comportamento (sem método privado, ordem interna ou coluna intermediária)? | [32][35] |
| Não depende da implementação | 8 | O teste não tem lógica (condicional, laço, esperado recalculado com a fórmula do código)? | [32] |
| Documenta | 9 | O nome descreve a ação e o resultado esperado na linguagem do domínio, e cada teste cobre um comportamento? | [32][36] |
| Documenta | 10 | O leitor entende o teste só pelo corpo, com os valores relevantes declarados nele, sem arquivo ou setup distante que o explique? | [32][37] |
| Documenta | 11 | A falha diz o esperado, o obtido e os parâmetros, com uma asserção conceitual por vez? | [32][37] |
| Pipeline de dados | 12 | O teste é determinístico: data de processamento e semente são parâmetros, sem relógio, rede nem ordem de execução? | [31][35] |
| Pipeline de dados | 13 | A lógica de transformação tem teste de unidade com entrada fixa e saída esperada, na camada que a executa ([seção 4.1](#camadas-de-teste)), separado dos testes de dados como `unique` e `not_null`? | [38][39] |
| Pipeline de dados | 14 | Caso de borda e bug corrigido têm teste próprio (nulo, vazio, fronteira de data, duplicata)? | [31][38] |
| Pipeline de dados | 15 | Regra com muitas combinações (conservação de soma, idempotência, ordenação) tem teste de propriedade com falha reproduzível, ou há justificativa para não ter? | [40][41] |

**Mutation testing.** O mutante sobrevivente é a medida direta do item 3: a alteração de uma regra que nenhum teste percebe [29][30]. 🧭 O projeto o adota como revisão sob demanda e fora do gate, com o mutmut [42], só em `src/zelo_pipeline/domain`, a lógica pura que a [seção 4.1](#camadas-de-teste) manda testar na camada unitária. Não há filtro por diff nem ferramenta viável para SQL e dbt, e a compatibilidade com a configuração de testes do projeto não foi testada. Os limites estão nos [pontos em aberto](#ponto-aberto-mutation-testing) da seção 7. Virar gate exigiria ADR, porque cria política nova.

## 5. CI/CD

### 5.1 Princípios

- `main` verde é prioridade: quando o build quebra, corrige-se ou reverte-se antes de qualquer outra coisa [5][6].
- Lotes pequenos. A pesquisa DORA (DevOps Research and Assessment) associa lotes pequenos a mais benefício no uso de IA, porque ferramentas de IA tendem a gerar código em blocos grandes [5].
- Estágios do rápido ao caro. A referência é de cerca de 10 minutos para os testes de cada commit [5].
- Tudo que define o comportamento fica versionado no repositório, incluindo esquemas e configuração [6].

<a name="gates"></a>
### 5.2 Gates

Um gate bloqueia ou avisa.

| Bloqueiam o merge | Só avisam |
| --- | --- |
| varredura de segredo [8] | estilo e formatação |
| testes de código | dependências (vulnerabilidade e versão) 🧭 |
| testes das regras de contrato e de qualidade e da lógica de decisão da publicação incremental e do fechamento mensal, sobre fixtures | cobertura de ramo abaixo de 75% 🧭 ([seção 4.6](#politica-cobertura-canario)) |
| teste de log sem dado pessoal ([regra 17](#regra-log-sem-dado-pessoal)) | |
| regra de importação entre domínio, portas e adaptadores ([ADR 0019](../decisions/0019-organizar-o-codigo-em-dominio-portas-e-adaptadores.md)) | |
| formato dos commits e do título do PR ([seção 6.3](#nome-de-branch-e-commits)) | |
| links e âncoras internos dos documentos 🧭 | |
| citação por número a outro documento fora de link com âncora ([política](../referencias-cruzadas.md#3-como-citar)) | |

Os gates de dados que rodam na execução (contrato na entrada, qualidade e fechamento mensal) não são gates de merge: o efeito de cada um está na [seção 2.3](#limite-rejeitados-e-fechamento-mensal). Dependências ficam como aviso por posição de projeto, sem fonte lida. O aviso de cobertura entra com o código dos lotes, como os testes de regra: o repositório hoje mede ferramentas, não o pipeline. O teste com canário para função que loga ou toca dado pessoal não é gate novo: a conferência fica na revisão por subagente ([seção 3.1](#revisao-tres-camadas)). No workflow `ci` rodam os gates de links e âncoras (job `links`), de citações (`citacoes`), de testes de código e de log sem dado pessoal e de regra de importação (`testes`), de segredos (`segredos`), de commits (`commits`) e o `terraform test` dos módulos e dos ambientes de infraestrutura (`terraform`), que é teste de código e não ganha linha na tabela. O aviso de estilo é o job `estilo`, que roda `ruff check` e `ruff format --check` com a configuração do `pyproject.toml` e não bloqueia o merge. Os testes das regras de contrato e de qualidade e da lógica de decisão entram com o código dos lotes, que ainda não existe, e os gates de dados descrevem o princípio até lá. O gate de regra de importação roda `uv run lint-imports`, o mesmo comando no gate local e na CI, onde é um passo do job `testes` e não ganha job próprio. A configuração fica em `[tool.importlinter]` do `pyproject.toml`, com dois contratos sobre o pacote `zelo_pipeline`: o de camadas, em que os adaptadores podem importar o domínio e as portas, o domínio pode importar as portas e as portas não importam nenhuma das duas, e o de proibição, em que o domínio e as portas não importam SDK de ferramenta (`boto3`, `botocore`, `snowflake`, `dlt`, `soda_core` e `dbt`). Um teste com fixtures que quebram a regra de propósito confere que o gate reprova. O gate de links e âncoras confere só os links internos de `docs/`, de `plan/` e dos `.md` da raiz, sem acesso à rede, e não valida URL externa. O gate de citações reprova "seção N" a outro documento, "regra N" e "restrição N" sem link com âncora, sem acesso à rede, e não detecta outras formas de citação, como "art." de norma de terceiros ([política](../referencias-cruzadas.md#6-medir-o-impacto-de-uma-mudança)).

<a name="onde-os-gates-rodam"></a>
### 5.3 Onde os gates rodam

Os gates de código e as fixtures dos gates de dados rodam em dois lugares: local, pela IA, antes de o desenvolvedor abrir o PR, e na CI, no PR. O da CI é o que bloqueia o merge. Os gates de dados rodam só na execução, sobre o dado real da carga, e a execução acontece na nuvem do projeto: a IA só age lá nos termos da [seção 1.2](#limites-da-ia).

<a name="imposicao-deterministica"></a>
### 5.4 Imposição determinística

Instrução em texto é contexto, não imposição [12]. Toda regra que limita a IA deve virar imposição por um mecanismo determinístico: permissão, hook, isolamento da sessão ou papel só de leitura no servidor. O que a IA pode fazer em cada ambiente, e o mecanismo de cada célula, está na [matriz de ação por ambiente da seção 1.2](#matriz-de-acao-por-ambiente), que é a dona do limite. Fora dela, uma regra também deve virar imposição: nenhum segredo entra no repositório (varredura de segredo da [seção 5.2](#gates)).

A imposição do cliente tem três peças versionadas no repositório: as permissões `allow`, `ask` e `deny` do `settings.json`, o hook `PreToolUse` `guardar_limites.py`, e o `.mcp.json` com os arquivos `.claude/mcp/snowflake-*.yaml`. O hook confere `Bash`, `Write`, `Edit` e as ferramentas de MCP (`matcher` `Bash|Write|Edit|mcp__.*`) e falha fechado: erro do script bloqueia. Uma regra `ask` do `settings.json` não vence um bloqueio do hook, então o hook devolve ele mesmo a decisão `ask` para o `terraform apply`. O hook trabalha sobre o texto do comando: uma chamada por script (python, boto3) não passa por ele, e o papel no servidor é a fronteira real.

<a name="conferencia-de-mcp"></a>**Conferência de MCP.** O hook não enxerga o `env` do servidor, então o ambiente de uma chamada vem do nome do servidor (`mcp__<servidor>__<ferramenta>`), numa tabela fixa no próprio hook: `snowflake-prod` e `postgres-prod` são produção, e `snowflake-homologacao`, `postgres-homologacao`, `dlt` e `dbt` são homologação. Servidor fora dessa tabela bloqueia, salvo os que só consultam documentação ou servem à interface (`context7`, `aws-docs`, `terraform`, os conectores do app e os navegadores). Ferramenta fora da lista conhecida do servidor também bloqueia. Na produção, e no `execute_sql_query` do `dlt` e no `show` do `dbt` em qualquer ambiente, só passa uma instrução SQL de leitura. Na homologação o Snowflake aceita DDL e DML, menos papel, usuário, permissão, warehouse, conta, objeto `ZELO_PROD` e SQL montado em tempo de execução. O `.mcp.json` fixa a versão exata de cada dependência, e cada servidor Snowflake traz um yaml com os tipos de SQL liberados. A flag `CLAUDE_CODE_MCP_ALLOWLIST_ENV=1`, no `settings.json`, faz o servidor subir só com o ambiente-base seguro e o `env` do próprio `.mcp.json` ([variáveis dos MCPs](./security-design/acesso-segredos-e-logs.md#variaveis-zelo-dos-mcps)). O que a imposição não cobre está nos [pontos em aberto](#ponto-aberto-imposicao-deterministica) da seção 7. A proteção de `main` (seção 6.4) já é configuração do GitHub e não depende disso.

## 6. Gitflow

<a name="modelo-trunk-based"></a>
### 6.1 Modelo

O projeto usa um tronco único (trunk-based, como no GitHub Flow). A decisão e as alternativas estão na [ADR 0001](../decisions/0001-adotar-fluxo-trunk-based-com-squash.md).

1. Não existe branch de integração de longa duração. Ambiente (desenvolvimento, homologação, produção) é configuração de deploy.
2. `main` é a branch estável e protegida. Toda mudança nasce de uma branch curta criada de `main`, exceto numa pilha, em que nasce da branch da issue bloqueadora ([seção 6.5](#pr-empilhado)).
3. Cada branch corresponde a uma issue pequena e focada.
4. O PR vai direto para `main` com squash merge, e `Closes #N` fecha a issue no merge, porque o alvo é a branch padrão. Num PR empilhado, `Closes #N` só vale depois do retarget da base para `main` ([seção 6.5](#pr-empilhado)).
5. Reverter uma issue é um `git revert` do commit de squash correspondente, entregue por PR como qualquer outra mudança. O tipo é `revert`, e o título é `revert: <título original>`. O PR, a CI e o squash continuam obrigatórios, sem push direto em `main`. O revert tem issue própria. Com `main` quebrada, a urgência permite abrir o PR de revert antes da issue: a issue é aberta logo depois e referenciada no PR.
6. Uma tag de versão marca em `main` o fim de um bloco de issues relacionadas.
7. Hotfix segue o mesmo caminho: branch curta de `main`, PR e squash, sem caso especial.

### 6.2 Issue pequena

A issue pequena é pré-condição do modelo: sem ela, o commit único por issue perde o valor de revert e de rastreio. Issue grande é quebrada antes de abrir a branch. O sinal de alerta é uma mudança maior que a referência da seção 3.3 ou que mistura mais de uma unidade de revert.

<a name="nome-de-branch-e-commits"></a>
### 6.3 Nome de branch e commits

- Nome de branch: `<tipo>/<n>-<slug>`, com `tipo` igual ao do padrão semântico, `n` o número da issue e `slug` em minúsculas, sem acento, com hífen e poucas palavras. Acentos e caracteres especiais já causaram falso alarme em hooks de git. A branch vive por dias e é apagada depois do merge.
- Commits e título do PR seguem o padrão semântico (Conventional Commits [3]), com os tipos `docs`, `feat`, `fix`, `refactor`, `test`, `chore`, `ci` e `revert`. 🧭 A especificação só define `feat` e `fix`, e a lista de tipos é convenção do projeto. A CI confere o formato de todos os commits do PR. O `git revert` e o botão Revert do GitHub geram o título `Revert "..."`, que não segue o padrão semântico e não passa nesse gate. O título do PR e a mensagem do commit são reescritos para `revert: <título original>`.
- O padrão de nome de branch é convenção do projeto 🧭.

### 6.4 Merge e proteção de `main`

- Como o único alvo de PR no momento do merge é `main` (o PR empilhado muda a base para `main` antes, [seção 6.5](#pr-empilhado)), o método de merge é um só: squash. O repositório é configurado para habilitar só esse método e para usar o título do PR como mensagem padrão do squash, porque com um único commit o GitHub usaria a mensagem desse commit [4].
- Proteção de `main`: PR obrigatório, checks de CI obrigatórios bloqueando o merge, branch atualizada com `main` antes do merge (a opção "strict" dos checks obrigatórios do GitHub), sem push direto, sem force push e sem bypass para o administrador (a opção que aplica as regras também a administradores fica ligada). Recomenda-se exigir conversas resolvidas.
- É isso que mantém `main` estável: o merge só acontece com a CI verde sobre o código que de fato vai para `main`.
- O título do PR é a mensagem do commit de squash.

<a name="pr-empilhado"></a>
### 6.5 PR empilhado

Uma issue B bloqueada por uma issue A ainda não mergeada gera um PR empilhado. A branch de B nasce da branch de A, e não de `main` ([seção 6.1](#modelo-trunk-based)). Enquanto a base do PR de B for a branch de A, o `Closes #N` de B não fecha a issue, porque o alvo não é a branch padrão. Por isso a descrição do PR de B abre com `Refs #N`, e o desenvolvedor a troca por `Closes #N` no passo 4, ao mudar a base. Depois do squash de A, o PR de B mostra também os commits de A, porque o squash cria em `main` um commit sem parentesco com eles [4]. O desenvolvedor corrige isso com `git rebase --onto` [13]. Exemplo com as issues #1 (`docs/1-a`) e #2 (`docs/2-b`), executado pelo desenvolvedor (a abertura do PR pode ser da IA, depois do push, como na [seção 1.2](#limites-da-ia)):

1. Cria `docs/1-a` a partir de `main`, commita, dá push e abre o PR de A contra `main`.
2. Cria `docs/2-b` a partir de `docs/1-a` (`git switch -c docs/2-b docs/1-a`), commita, dá push e abre o PR de B com base em `docs/1-a`. O PR mostra só os commits de B.
3. O PR de A é revisado e mergeado por squash em `main`.
4. Antes de apagar a branch de A, muda a base do PR de B para `main` no GitHub e troca o `Refs #N` da descrição por `Closes #N`. O PR de B agora mostra também os commits de A.
5. Transplanta os commits de B: `git fetch origin`, depois `git switch docs/2-b` e `git rebase --onto origin/main docs/1-a docs/2-b`. O comando reaplica sobre `origin/main` só os commits que estão em `docs/2-b` e não em `docs/1-a`.
6. Atualiza a branch: `git push --force-with-lease origin docs/2-b`. O PR de B volta a mostrar só os commits de B.
7. A CI roda, o PR de B é revisado e mergeado por squash, e o `Closes #N` fecha a issue de B, porque a base agora é `main`. Só então as branches de A e de B são apagadas.

Regras do exemplo: usa-se `--force-with-lease`, nunca `--force`, e só em branch de issue (`main` não aceita force push). Uma pilha de três ou mais repete os passos 3 a 6 de baixo para cima. O passo 4 é explícito porque a documentação do GitHub é ambígua sobre o retarget automático (seção 7).

O rebase com `--onto` foi conferido em um repositório local descartável: a branch de B passou de 3 commits para 1. A troca de base do PR no GitHub foi observada na primeira pilha real: a base do PR dependente mudou sozinha para `main`, e a CI e a proteção de `main` rodaram sobre ele (seção 7).

## 7. Pontos em aberto e adiados

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ponto-aberto-imposicao-deterministica"></a>**Imposição determinística** dos limites da [seção 5.4](#imposicao-deterministica). O servidor impõe a parte dele (o papel e o usuário só de leitura, a credencial de escrita só na homologação e o resource monitor com cota, descritos no [security design](./security-design/acesso-segredos-e-logs.md#credenciais-da-ia)), e o cliente impõe a matriz da [seção 1.2](#limites-da-ia) pelas permissões, pelo hook e pela configuração dos MCPs. Seguem como resíduos, cobertos pela revisão do desenvolvedor: (a) o `matcher` do `settings.json` não inclui `MultiEdit`, que o hook sabe conferir; (b) o hook confere texto e não pega script lido de arquivo, código de interpretador montado em tempo de execução, leitor fora das listas (`ssh host cmd`, `jq -n env`), nome de comando vindo de variável nem o sufixo do bucket de escrita, que só o papel IAM limita (a lista completa está no docstring do hook); (c) as regras com `*` do `settings.json` casam mais do que a lista fechada do `aws` e do `terraform`, e quem restringe de fato é o hook; (d) os `postgres-*` não sobem, porque o `postgres-mcp` 0.3.0 exige `pglast==7.2.0`, que não existe, e as réplicas ainda não existem, então seguem desligados; (e) o `snowflake-labs-mcp`, arquivado desde 2026-11-17, fica fixado em 1.4.2; (f) o `SHOW TABLES` solto na produção estoura o limite do MCP e pede escopo, `list` e `parse` do `dbt` não recebem `data_processamento`, e a prova de que `dbt run` falha sem `OWNERSHIP` cobriu só o `full-refresh` de modelo `incremental`. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| <a name="ponto-aberto-isolamento-da-sessao"></a>**Isolamento da sessão como fronteira:** o sandbox da sessão (bubblewrap) falhou em sessões deste repositório com o erro `apply-seccomp: nested userns is capability-restricted`, e comandos comuns rodaram com ele desligado, com aprovação. Enquanto isso não for corrigido, ele não conta como mecanismo de nenhuma célula da matriz, e vale a revisão do desenvolvedor. | desenvolvedor | corrigir o isolamento |
| <a name="ti-21-retarget-pr-empilhado"></a>**Gatilho do retarget automático do PR empilhado:** na primeira pilha real, a base do PR dependente mudou sozinha para `main`, e a CI e a proteção de `main` rodaram sobre ele. O gatilho exato não foi isolado: o changelog do GitHub fala em apagar a branch da base, e a documentação de exclusão de branch diz que não se apaga uma branch com PR aberto apontando para ela. Por isso o passo 4 do exemplo da seção 6.5 continua explícito, e o teste do gatilho fica para uma pilha em que ele possa ser isolado. | desenvolvedor | uma pilha real em que o gatilho possa ser isolado |
| <a name="ti-22-botao-revert"></a>**Botão Revert do GitHub:** o nome da branch e o título do PR que ele gera não foram testados, nem o nome da branch de um revert aberto antes da issue, quando ainda não há número. O título `Revert "..."` é reescrito para `revert: <título original>` ([seção 6.3](#nome-de-branch-e-commits)). | desenvolvedor | o primeiro revert real |
| <a name="ti-23-gh-stack"></a>**`gh stack`** (PRs empilhados nativos do GitHub, em preview público desde 30/07/2026): não adotado, com comportamento sob squash não documentado; validar antes de considerar. | desenvolvedor | o GitHub documentar o comportamento sob squash |
| **Gate de dependências:** sem fonte lida, mantido como aviso. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Guia da Autoridade Nacional de Proteção de Dados (ANPD) para agentes de pequeno porte:** não lido, não citado como base normativa de logs. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Revisão do modelo de testes:** revisar quando a primeira milestone de implementação fechar, com o registro de qual camada pegou cada defeito (seção 4.1). | desenvolvedor | a primeira milestone de implementação fechar |
| **Cobertura de ramo a 75%:** métrica e valor da [seção 4.6](#politica-cobertura-canario), revisáveis com código real dos lotes. | desenvolvedor | o primeiro código dos lotes com teste |
| **Mecanismo de conferência do teste com canário:** varredura do código ou marca na função, que tiraria a conferência só da revisão. O desenho fica para a issue de implementação. | desenvolvedor | antes do primeiro código dos lotes que loga ou toca dado pessoal |
| <a name="ponto-aberto-mutation-testing"></a>**Mutation testing com o mutmut** ([seção 4.7](#politica-qualidade-dos-testes)): falta testar a compatibilidade com `--import-mode=importlib` e com o `pythonpath` do projeto, medir o tempo sobre `src/zelo_pipeline/domain`, e confirmar o comando que lista os sobreviventes. Não há filtro por diff, e não há ferramenta viável para SQL e dbt. Virar gate pede ADR. | desenvolvedor | uma issue que rode o mutmut sobre `domain` |
| <a name="ponto-aberto-limites-pesquisa-testes"></a>**Limites da pesquisa da checklist de testes** ([seção 4.7](#politica-qualidade-dos-testes)): várias fontes foram lidas só em síntese de terceiros (DeMillo e outros 1978, Inozemtseva e Holmes 2014, Barr e outros 2015, Meszaros, Claessen e Hughes 2000), e nenhuma define "teste tautológico" ou "teste espelho" de forma literal. O item 1 da checklist é inferência do problema do oráculo. | desenvolvedor | ler as fontes primárias antes de a checklist virar gate |
| **Cobertura de faixas de valor do dado nos testes** (dataset coverage, proposta de Konieczny [20]): não adotada; reavaliar com o primeiro conjunto de dados sintéticos. | desenvolvedor | o primeiro conjunto de dados sintéticos |

## 8. Referências

Cada linha diz o que a fonte cobre e por que é confiável.

1. Alistair Cockburn, [Hexagonal architecture](https://alistair.cockburn.us/hexagonal-architecture/) (2005): artigo original do padrão, escrito pelo autor.
2. [Google Engineering Practices, o padrão do code review](https://google.github.io/eng-practices/review/reviewer/standard.html) e [Small CLs](https://google.github.io/eng-practices/review/developer/small-cls.html): documentos públicos da prática interna do Google. O primeiro cobre o critério de aprovação, e o segundo traz a medida de cerca de 100 e 1000 linhas.
3. [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/): especificação aberta e versionada do padrão semântico.
4. [GitHub Docs, métodos de merge](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/about-merge-methods-on-github): documentação oficial; cobre squash, merge commit e o efeito sobre branches dependentes.
5. [DORA, integração contínua](https://dora.dev/capabilities/continuous-integration/) e [lotes pequenos](https://dora.dev/capabilities/working-in-small-batches/): programa de pesquisa sobre desempenho de entrega de software.
6. Martin Fowler, [Continuous Integration](https://martinfowler.com/articles/continuousIntegration.html), [DDD Aggregate](https://martinfowler.com/bliki/DDD_Aggregate.html) e [SelfTestingCode](https://martinfowler.com/bliki/SelfTestingCode.html), e Ham Vocke, [The Practical Test Pyramid](https://martinfowler.com/articles/practical-test-pyramid.html) (2018, hospedado no site de Fowler): textos de referência dos autores que popularizaram os conceitos.
7. Kent Beck, [Canon TDD](https://tidyfirst.substack.com/p/canon-tdd): definição do fluxo pelo criador do TDD.
8. OWASP, [Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) e [Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html): referência de segurança de aplicações mantida pela OWASP Foundation.
9. [The Twelve-Factor App, logs](https://12factor.net/logs): metodologia amplamente adotada; cobre logs como fluxo de eventos na saída padrão.
10. AWS, [Timeouts, retries and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter), e Google, [SRE Book, cascading failures](https://sre.google/sre-book/addressing-cascading-failures/): material de operação real de duas grandes empresas; cobre idempotência, backoff, jitter e amplificação por camadas.
11. Brasil, [Lei nº 13.709/2018 (LGPD)](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm): texto legal oficial; cobre necessidade e segurança do tratamento (arts. 6 e 46) e registro das operações (art. 37).
12. Anthropic, [Claude Code, memória](https://code.claude.com/docs/en/memory) e [boas práticas](https://code.claude.com/docs/en/best-practices): documentação oficial; cobre o CLAUDE.md como contexto e não como imposição, e a revisão por agente em contexto novo.
13. [git-rebase](https://git-scm.com/docs/git-rebase): documentação oficial do Git; cobre `--onto`.
14. Google Testing Blog, [Test Sizes](https://testing.googleblog.com/2010/12/test-sizes.html): blog da equipe de engenharia de testes do Google; classifica testes por restrição (rede, banco de dados, sistema de arquivos).
15. Google Testing Blog, [Just Say No to More End-to-End Tests](https://testing.googleblog.com/2015/04/just-say-no-to-more-end-to-end-tests.html): mesma origem; cita a proporção 70/20/10 e ressalva que a mistura varia por equipe.
16. Bartosz Konieczny, [Data Engineering Design Patterns](https://www.oreilly.com/library/view/data-engineering-design/9781098165826/) (O'Reilly, 2025): catálogo de padrões escrito por um profissional da área; cobre Dead-Letter (cap. 3), Audit-Write-Audit-Publish (cap. 9) e observabilidade (cap. 10). Os exemplos do livro usam ferramentas específicas e aqui são só ilustração.
17. Spring Batch, [skip e limite de skip](https://docs.spring.io/spring-batch/reference/step/chunk-oriented-processing/configuring-skip.html): documentação oficial; cobre o limite por contagem, com falha do step ao exceder o limite.
18. ClickHouse, [configurações de formatos de entrada](https://clickhouse.com/docs/reference/settings/formats/input-format): documentação oficial; cobre `input_format_allow_errors_num` e `input_format_allow_errors_ratio`, ambos com padrão zero, e o aborto quando os dois são excedidos.
19. dbt, [severity, warn_if e error_if](https://docs.getdbt.com/reference/resource-configs/severity): documentação oficial; cobre os dois níveis por contagem de falhas, com padrão `!=0`.
20. Bartosz Konieczny, [On Tests in Data Systems](https://www.waitingforcode.com/general-data-engineering/tests-data-systems/read) (26/03/2026): artigo de um autor da área, uma opinião e não uma norma; propõe o cone de testes de dados e a cobertura de faixas de valor. O texto foi lido por extração automática, sem a figura do cone.
21. web.dev, [Pyramid or Crab? Find a testing strategy that fits](https://web.dev/articles/ta-strategies): artigo do web.dev, mantido pelo Google; compara pirâmide, diamante, favo de mel e troféu.
22. Spotify Engineering, [Testing of microservices](https://engineering.atspotify.com/2018/01/testing-of-microservices/) (2018): texto da equipe que descreveu o favo de mel; cobre a integração como camada maior em microsserviços.
23. Kent C. Dodds, [The Testing Trophy and Testing Classifications](https://kentcdodds.com/blog/the-testing-trophy-and-testing-classifications): texto do autor do troféu; cobre as camadas e a camada estática.
24. Google Testing Blog, [Code Coverage Best Practices](https://testing.googleblog.com/2020/08/code-coverage-best-practices.html) (2020): blog da equipe de engenharia de testes do Google; dá 60%, 75% e 90% como aceitável, recomendável e exemplar e deixa a meta para o dono do produto.
25. Martin Fowler, [Test Coverage](https://martinfowler.com/bliki/TestCoverage.html): texto de referência do autor; cobre o uso da cobertura para achar código sem teste e o risco de uma meta fixa.
26. [pytest-cov, configuração](https://pytest-cov.readthedocs.io/en/latest/config.html): documentação oficial; cobre `--cov-branch` e `--cov-fail-under`.
27. Barr, Harman, McMinn, Shahbaz e Yoo, [The Oracle Problem in Software Testing: A Survey](https://discovery-pp.ucl.ac.uk/id/eprint/1471263) (IEEE Transactions on Software Engineering, 2015): levantamento revisado por pares; define o problema do oráculo. Só o resumo foi lido, e a regra do item 1 é inferência do projeto.
28. Martin Fowler, [Assertion Free Testing](https://martinfowler.com/bliki/AssertionFreeTesting.html) (2004): texto do autor; cobre o teste sem asserção, que sobe a cobertura e não pode falhar.
29. Petrović, Ivanković, Fraser e Just, [Does mutation testing improve testing practices?](https://arxiv.org/abs/2103.07189) (ICSE 2021): estudo com cerca de 15 milhões de mutantes; mutante sobrevivente aponta lacuna do teste. Preprint no arXiv, só o resumo foi lido.
30. Petrović e Ivanković, [State of Mutation Testing at Google](https://research.google/pubs/state-of-mutation-testing-at-google/) (ICSE-SEIP 2018): página oficial do artigo; cobre a mutação baseada em diff. Só o resumo foi lido.
31. Winters, Manshreck e Wright, [Software Engineering at Google, cap. 11, Testing Overview](https://abseil.io/resources/swe-book/html/ch11.html): livro de referência de uma grande equipe, publicado em acesso aberto; cobre cobertura, teste instável e mock como fonte de fragilidade.
32. Mesma obra, [cap. 12, Unit Testing](https://abseil.io/resources/swe-book/html/ch12.html): cobre testar comportamento pela API pública, nome do teste, ausência de lógica no teste, DAMP e mensagem de falha.
33. Mesma obra, [cap. 13, Test Doubles](https://abseil.io/resources/swe-book/html/ch13.html): cobre a preferência por implementação real e fake, o mock como último recurso e o teste que só detecta mudança.
34. Martin Fowler, [Mocks Aren't Stubs](https://martinfowler.com/articles/mocksArentStubs.html) (2004, revisto em 2007): texto de referência do autor; compara teste de estado e teste de interação.
35. Kent Beck, [Test Desiderata](https://testdesiderata.com/): as 12 propriedades desejáveis de um teste, entre elas determinístico e insensível à estrutura. A página não traz autor nem data, e os textos de Beck no Medium não foram lidos.
36. Dan North, [Introducing BDD](https://dannorth.net/blog/introducing-bdd/) (2006): texto do criador do termo; cobre o nome do teste como sentença de comportamento.
37. Meszaros, xUnit Test Patterns (Addison-Wesley, 2007), conforme a [síntese da Universidade de Berna](https://scg.unibe.ch/wiki/alumni/stefanreichhart/testsmells/testsmellsinanutshell): catálogo de test smells (Assertion Roulette, Mystery Guest). Fonte secundária: o site do livro estava inacessível.
38. dbt, [unit tests](https://docs.getdbt.com/docs/build/unit-tests): documentação oficial; cobre entrada fixa, saída esperada e quando escrever o teste.
39. dbt, [data tests](https://docs.getdbt.com/docs/build/data-tests): documentação oficial; cobre `unique`, `not_null` e a diferença para o teste de unidade.
40. [Hypothesis](https://hypothesis.readthedocs.io/en/latest/) e [reexecução de falhas](https://hypothesis.readthedocs.io/en/latest/tutorial/replaying-failures.html): documentação oficial; cobre teste de propriedade em Python e o banco de exemplos que reproduz a falha. A segunda página foi lida só em síntese.
41. Claessen e Hughes, [QuickCheck](https://research.chalmers.se/en/publication/?id=237427) (ICFP 2000): artigo que originou o teste de propriedade. Só o resumo foi lido, em listagem de terceiros.
42. [mutmut](https://mutmut.readthedocs.io/en/latest/): documentação oficial da ferramenta; cobre a seleção por função, o modo incremental e os limites.
