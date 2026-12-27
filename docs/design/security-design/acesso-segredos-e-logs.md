---
Status: Em vigor
Versão: 1.21
Atualizado em: 2026-12-27
---

# Security design doc: acesso por papel, segredos e logs

> **Escopo:** parte do [Security design doc: dado pessoal e LGPD](./README.md). Seções 7 e 8.

## 7. Acesso por papel

### 7.1 Níveis de acesso

Os níveis são convenção interna do projeto 🧭.

| Nível | Define | O que o titular do acesso vê |
| --- | --- | --- |
| N0 | agregado, sem dado pessoal | rentabilidade por safra, produto ou parceiro, em agregado |
| N1 | pseudonimizado | dado por contrato, ligado ao identificador substituto, com quase-identificadores generalizados |
| N2 | caso do N3 com finalidade fixa: exclusão | a tabela de mapeamento (nome e CPF), só para executar o fluxo de exclusão ([seção 6.2](./retencao-e-exclusao.md#62-fluxo)). Herda os controles do N3 ([seção 7.3](#73-acesso-excepcional)) |
| N3 | acesso excepcional | dado em claro, com justificativa, segundo aprovador, janela curta e trilha |

Na camada de consumo, o N0 e o N1 viram dois marts, um esquema por nível, e o N0 é derivado do N1. A convenção e o teste de soma estão na [ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md), o consumo, que entrega só o N0 em página HTML, na [ADR 0021](../../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md), e a permissão de cada nível é por esquema do motor. O N2 e o N3 não têm mart: o acesso em claro é pela tabela de mapeamento, na forma da [seção 7.3](#73-acesso-excepcional).

### 7.2 Matriz de papéis

A matriz cobre os sete papéis da [seção 6 do contexto de negócio](../../intention/business-context.md#6-stakeholders-fictícios) e a identidade de serviço da ingestão, que não é papel humano. Nenhum papel humano tem N2 permanente.

| Papel | Nível permanente | Acesso excepcional (N3) | Justificativa |
| --- | --- | --- | --- |
| CFO | N0 | não | decide sobre a rentabilidade do mês, em agregado ([US1](../../intention/user-stories.md)) |
| Diretoria de Crédito e Risco | N1 | não | ajusta limite e política por safra e produto (US4, US6) |
| Controladoria | N1 | não prevista para si. Aprova o N3 dos demais papéis | a conciliação e a reconstrução de mês fechado usam valores e identificador substituto (US2, US3) |
| Parcerias | N0 | não | rentabilidade por parceiro e por mês (US5) |
| Compliance e DPO | N0, mais dicionário, política e trilha de acesso | não | audita a trilha e não acessa o dado em claro, para preservar a independência do encarregado 🧭 |
| Cobrança | N1 | não | custo de cobrança por real recuperado (US9). O contato do devedor não entra no pipeline e fica nos sistemas de cobrança |
| Time de dados | N1 | sim, para incidente e depuração, com aprovação da Controladoria por pedido. O N2, para a exclusão, segue a mesma aprovação | opera o pipeline e, em incidente, pode precisar do dado em claro |
| Identidade de serviço da ingestão | fora de N0 a N3 | não | só resolve o CPF para o identificador substituto e cria linha na tabela de mapeamento, na borda de entrada. Não lê em lote nem exporta. Cada uso entra na trilha ([seção 7.4](#74-trilha)) 🧭 |

O N2 é o N3 com finalidade fixa, a exclusão. O engenheiro de dados o executa, com escopo apenas na tabela de mapeamento, e a Controladoria o aprova por pedido, como em qualquer N3 🧭. A Controladoria aprova por ser independente da operação do pipeline 🧭. O DPO audita a trilha e não executa nem aprova acesso, para preservar a independência do encarregado 🧭. A identidade de serviço da ingestão tem escopo próprio, só de resolver e criar, e a trilha registra cada uso 🧭. A validação final dessa divisão é de Compliance ([seção 9](./pontos-em-aberto.md#pontos-em-aberto)).

<a name="papeis-e-usuario-do-snowflake"></a>
**Papéis e usuário do dbt no Snowflake.** Em cada ambiente, `<ambiente>` é `PROD` ou `HOMOLOGACAO`, e o Terraform cria seis papéis ([ADR 0016](../../decisions/0016-adotar-terraform-como-iac-minima-da-v1.md)):

- `ZELO_<ambiente>_DBT` escreve nos esquemas `STAGING`, `INT`, `MART_N0` e `MART_N1`, e nunca na `BRUTA`, na `QUARENTENA` nem no `MES_FECHADO` ([quem não escreve](../lld/modelo-dimensional/camadas-e-modelo-temporal.md#camadas)). Não alcança o `REJEITADOS`, que guarda o HMAC. Lê as tabelas externas da `BRUTA` e, na `QUARENTENA`, só as visões `CHAVES_<TABELA>`, que trazem a chave e a partição e omitem o HMAC, porque o Snowflake não concede `SELECT` por coluna e a tabela guarda o HMAC;
- `ZELO_<ambiente>_LEITOR_N0` lê só o `MART_N0`;
- `ZELO_<ambiente>_LEITOR_N1` lê só o `MART_N1`;
- `ZELO_<ambiente>_QUALIDADE` lê a camada bruta e os rejeitados pelas tabelas externas dos esquemas `BRUTA` e `REJEITADOS`, das quais é dono para atualizar os metadados, e tem `INSERT`, `DELETE` e `SELECT` nas tabelas da `QUARENTENA`, inclusive em `MEDICOES`, porque reexecutar a data refaz a partição. O limite do fechamento mensal roda com o mesmo papel e não grava dado;
- `ZELO_<ambiente>_ELIMINA_HMAC` tem `UPDATE` e `SELECT` nas tabelas de registro da `QUARENTENA`, e nada em `MEDICOES`. O `UPDATE` vale para a tabela inteira, porque o Snowflake não tem `UPDATE` por coluna, e restringir o que ele altera ao HMAC fica com a tarefa que usa o papel;
- `ZELO_<ambiente>_MES_FECHADO` tem `SELECT` em todas as tabelas, atuais e futuras, do `INT` e do `MART_N0`, lê na `QUARENTENA` só as visões que omitem a coluna do HMAC, e grava a cópia no stage `MES_FECHADO.STAGE_COPIA`, do bucket final. Não lê a camada bruta, os rejeitados, o `MART_N1` ([pontos em aberto](../lld/modelo-dimensional/camadas-e-modelo-temporal.md#pontos-em-aberto)) nem o mapa ([consistência do mês fechado](../lld/consistencia-mes-fechado.md)).

Na AWS, o papel da tarefa de extração tem `s3:DeleteObject` só em dois lugares: nos arquivos de controle do `dlt` (`_dlt_*`), dentro dos datasets da bruta e dos rejeitados, e em `source1/` dos rejeitados, para limpar a partição antes de regravá-la ([reexecução da leitura da réplica](../lld/sources/cargas.md#leitura-da-replica-source-1)). O bucket dos rejeitados não tem versionamento, então esse objeto sai de vez. Na bruta de produção, versionada, o `DeleteObject` em `_dlt_*` só põe uma marca de exclusão.

O usuário de serviço do dbt tem o mesmo nome do papel dele, `ZELO_<ambiente>_DBT`, e autentica só por par de chaves (item 9 da [seção 8.1](#81-segredos-e-credenciais)). Os nomes dos esquemas estão nos [nomes dos esquemas](../lld/modelo-dimensional/camadas-e-modelo-temporal.md#nomes-dos-esquemas), e os do banco e do warehouse, nos [nomes do banco e do warehouse](../infrastructure-design/ambientes-operacao-e-recuperacao.md#nomes-do-banco-e-do-warehouse).

<a name="credenciais-da-ia"></a>
**Credenciais do agente de IA.** O agente de IA não é papel humano nem identidade da ingestão: tem credencial própria em cada sistema, e o Terraform a cria ([ADR 0016](../../decisions/0016-adotar-terraform-como-iac-minima-da-v1.md)). `<ambiente>` é `PROD` ou `HOMOLOGACAO` no Snowflake e `prod` ou `homologacao` na AWS. O limite do que a IA faz em cada ambiente é o da [matriz de ação por ambiente](../engineering-guidelines.md#matriz-de-acao-por-ambiente), e a tabela só diz qual credencial a sustenta.

| Sistema | Leitura (produção e homologação) | Escrita (só homologação) |
| --- | --- | --- |
| Snowflake | papel `ZELO_<ambiente>_IA_LEITURA`, no usuário de serviço `ZELO_<ambiente>_IA`, só de `SELECT` e sem `ALTER` no warehouse | papel e usuário de serviço `ZELO_HOMOLOGACAO_IA_ESCRITA`, com `default_secondary_roles_option = "NONE"` e par de chaves próprio |
| AWS | usuário IAM `zelo-<ambiente>-ia-leitura`, com política de leitura e `Deny` de `GetSecretValue` | usuário IAM `zelo-homologacao-ia-escrita`, com lista fechada de ações nos buckets de entrada, bruta e rejeitados |
| Postgres das réplicas | roteiro SQL de leitura, ainda não aplicado, porque as réplicas não existem 🧭 | roteiro SQL de escrita, ainda não aplicado 🧭 |

No Snowflake, a leitura alcança os esquemas `BRUTA`, `REJEITADOS`, `STAGING`, `INT`, `MART_N0` e `QUARENTENA`, e não o `MART_N1` nem o `MES_FECHADO`. A escrita cria tabelas e visões e altera os dados em `STAGING`, `INT`, `MART_N0` e `QUARENTENA`. Na `BRUTA` e no `REJEITADOS`, que espelham o S3, ela só lê as tabelas externas.

A escrita da IA não existe em produção: o módulo da AWS recusa por `validation` qualquer ambiente que não seja a homologação, e a raiz do Snowflake só instancia o papel de escrita na homologação. O usuário de escrita do Snowflake é próprio porque, com papéis secundários ligados, o papel de escrita dado ao usuário de leitura deixava a sessão de leitura executar `INSERT`. Por isso a escrita tem usuário e chave separados e `NONE` nos papéis secundários, e a chave só de leitura não escreve. Os segredos, o mapa e o mês fechado seguem fora do alcance da escrita.

A leitura da IA na AWS vai além do que a política de leitura previa: em 2026-12-10 o desenvolvedor liberou a leitura, por inteiro, dos buckets de entrada, do mapa e do mês fechado. O motivo é que o dado do fluxo é sintético, e a decisão é dele. Com dado real, esvazia-se `buckets_inteiros_arn` no módulo de leitura da IA e reaplica-se. A lista é uma só, então a entrada, o mapa e o mês fechado saem juntos do alcance da IA.

### 7.3 Acesso excepcional

O N3 exige:

1. justificativa registrada antes do acesso;
2. a aprovação da Controladoria por pedido, distinta de quem solicita;
3. janela curta, aberta por execução, de 4 horas 🧭, que reabre quando o fluxo de aprovação com a Controladoria existir e mostrar outro valor ([seção 9, ponto 17](./pontos-em-aberto.md#pontos-em-aberto));
4. trilha de quem acessou, quando, qual identificador substituto e para qual finalidade, sem o valor do dado;
5. revisão periódica da trilha, porque o acesso excepcional vira regra se ninguém o revisa.

O N2 cumpre os mesmos cinco itens. A finalidade (exclusão) e o escopo (tabela de mapeamento) já vêm fixados, e o registro do pedido do titular ([seção 6.2](./retencao-e-exclusao.md#62-fluxo), passo 1) serve de justificativa 🧭.

### 7.4 Trilha

A trilha registra identificador substituto, nunca o valor do dado. Seu piso de retenção é de 5 anos ([seção 5.2](./retencao-e-exclusao.md#prazos-por-classe-de-dado)). O DPO tem acesso de leitura a ela.

### 7.5 Modelo adotado

O modelo é controle de acesso por papel (RBAC), com mascaramento por coluna como padrão e acesso excepcional auditado 🧭. O padrão do NIST para RBAC é o INCITS 359 [16]. O controle por atributos (ABAC, NIST SP 800-162) [17] foi descartado. O NIST o descreve como fácil de configurar e complexo de gerenciar. A equipe de um engenheiro de dados mais o time atual ([restrição 5 do contexto de negócio](../../intention/business-context.md#restricao-operavel-por-um-engenheiro)) tem pouco espaço para testar e auditar políticas por atributo.

A LGPD exige medidas de segurança aptas a proteger de acesso não autorizado (art. 46) e a demonstração de medidas eficazes (art. 6, VII e X) [1] 🔗.

## 8. Segredos, credenciais e logs

### 8.1 Segredos e credenciais

1. Nenhum segredo entra no repositório. A varredura de segredo é gate de merge ([seção 5.2 das guidelines](../engineering-guidelines.md#gates)).
2. As credenciais têm acesso mínimo e, quando possível, vida curta com rotação automática. As exceções são o par de chaves do Snowflake (item 9), que não expira e se rotaciona à mão, e as chaves de acesso do Snowflake ao S3 (item 11), que não expiram. Cada acesso a um segredo é registrado (quem, quando e de onde) [18] 🔗.
3. A credencial chega à execução por injeção do ambiente, a partir de um gerenciador de segredos. A ferramenta é o AWS Secrets Manager ([ADR 0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)). A injeção por variável de ambiente só é aceitável se a origem for esse gerenciador [20].
4. Em caso de vazamento, revoga-se a credencial e remove-se o segredo do histórico do repositório e dos logs [18] 🔗.
5. A CI acessa a AWS por OIDC, assumindo um papel de vida curta, sem chave guardada no repositório nem na CI. O papel de cada ambiente é restrito por recurso e por prefixo: `zelo-ci-homologacao` só é assumido por push em `main`, e `zelo-ci-producao`, só por tag `producao-*`, que é a aprovação do desenvolvedor. Não há environment com revisor porque o plano da conta é Free e o repositório é privado, e a aprovação migra para environment quando o repositório ficar público 🧭 ([documento de infraestrutura, deploy e promoção](../infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)).
6. A credencial da extração da source 1 é um usuário somente leitura, com a senha no gerenciador de segredos, e a rede só a deixa alcançar a réplica de leitura, nunca o banco primário ([documento de infraestrutura, credencial da extração](../infrastructure-design/rede-e-chegada-dos-arquivos.md#credencial-da-extracao)) 🧭.
7. Quem entrega arquivo das sources 5, 7 e 8 grava com um papel restrito ao prefixo da sua source no bucket de entrada, sem acesso a outro prefixo nem à camada bruta ([documento de infraestrutura, chegada dos arquivos](../infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada)).
8. O Snowflake de produção é alcançado pelo endpoint público, e uma network policy admite só o IP fixo do NAT, de onde rodam o dbt e a tarefa que gera a página da carteira. A tarefa usa um usuário do tipo `SERVICE`, que lê só o `MART_N0`, pelo papel `LEITOR_N0`, e não aceita senha ([documento de infraestrutura, endpoint público](../infrastructure-design/rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake)) 🧭.
9. A autenticação do dbt e a da tarefa da página no Snowflake é por par de chaves, cada uma num usuário `SERVICE` próprio. A chave privada fica no Secrets Manager e chega à tarefa por injeção do ambiente (item 3). A chave pública fica no Snowflake ([ADR 0009](../../decisions/0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves), que decide o par do dbt, e [ADR 0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)). O Soda e o Great Expectations reaproveitam o desenho. A rotação é manual, a cada 12 meses e em caso de vazamento, e usa a segunda chave pública do usuário (`RSA_PUBLIC_KEY_2`) para trocar sem parar a tarefa. O prazo de 12 meses é premissa do projeto 🧮, e a decisão reabre se Compliance fixar outro prazo. Os dois pares somam 2 segredos à [tabela de custo](../infrastructure-design/componentes-e-custo.md#custo-mensal) 🧭. O par da tarefa da página ocupa o lugar do que seria o do Power BI e ainda não tem nome na lista do item 10 🧭.
10. <a name="segredos-da-v1-por-nome"></a>Os segredos que o Terraform cria na v1 têm dez nomes, sem o prefixo do ambiente, que o Terraform acrescenta como `prod-` ou `homologacao-` ([prefixo de nome por ambiente](../infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes)):
    - `dbt-chave` guarda a chave privada e a passphrase do usuário do dbt (item 9);
    - `airflow-banco-senha` guarda a senha do banco de metadados do Airflow;
    - `airflow-senha` guarda a senha do usuário admin do Airflow, que fica fixa por segredo em vez de gerada a cada subida;
    - `airflow-jwt` guarda o segredo que assina o token da API do Airflow, e o scheduler e o API server precisam ler o mesmo valor, por exigência do Airflow 3.3.2 (referência de configuração, seção `[api_auth]`).
    - `hmac-chave` guarda a chave do HMAC da quarentena, em texto puro, que só o papel de execução da extração lê;
    - `qualidade-chave`, `elimina-hmac-chave` e `mes-fechado-chave` guardam a chave privada e a passphrase do usuário do Snowflake de cada uma dessas tarefas do fluxo, no mesmo desenho do `dbt-chave` (item 9);
    - `source1-leitor` guarda a senha do usuário somente leitura da source 1 (item 6). O semeio da réplica simulada cria o papel `leitor_<ambiente>` com essa senha ou a renova, e só o leitor do próprio ambiente. Quem lê o segredo na extração é o papel de execução da task definition da source 1, que o injeta por `secrets` como `SOURCE1_LEITOR_SENHA`. A tarefa o monta em URI só em memória, sem log nem exceção que o traga, e o leitor da réplica o usa para ler as colunas do contrato com `REPEATABLE READ`;
    - `source1-mestre` guarda a senha do usuário dono do RDS da réplica simulada, que só o Terraform e a tarefa do semeio do mesmo ambiente leem, sem alcance ao segredo de outro ambiente. Tem só letras e números, com 16 caracteres ou mais, e a infraestrutura confere a regra antes de criar o banco.

    A homologação tem os mesmos segredos da produção, com o prefixo `homologacao-`. O Terraform cria o nome do segredo, e o valor é gravado pelo desenvolvedor fora do código, sem passar pelo estado do Terraform. A senha do banco do Airflow tem só letras e números, com 16 caracteres ou mais: ela entra na URL de conexão sem codificação, e o RDS recusa alguns símbolos. A infraestrutura confere a regra antes de criar o banco. Os dois segredos da source 1 entram na [tabela de custo](../infrastructure-design/componentes-e-custo.md#custo-mensal), e o `airflow-jwt` soma 1 segredo a ela, na premissa de que ele não está entre os 10 anteriores 🧮.
11. <a name="chave-de-acesso-snowflake-s3"></a>O Snowflake acessa o S3 por stage externo, com a chave de acesso de um usuário IAM de leitura e a de um de escrita, e não por integração de storage. É exceção aos itens 2 e 3: a chave tem vida longa e fica no estado do Terraform e no stage do Snowflake, fora do Secrets Manager. O motivo, o escopo de cada usuário e a condição para voltar à integração estão na [ADR 0020](../../decisions/0020-acessar-o-s3-do-snowflake-por-chave-de-acesso.md), que é a dona do fato.
12. <a name="credencial-da-ia-segredos"></a>As credenciais do agente de IA (a [tabela da seção 7.2](#credenciais-da-ia)) são de longa duração e ficam fora do Secrets Manager: a chave de acesso do usuário IAM vive no estado do Terraform, que o desenvolvedor lê por output sensível e exporta só ao processo dos roteiros de `ops/`, e a chave privada do Snowflake fica com o desenvolvedor, que entrega só a pública ao Terraform. É exceção aos itens 2 e 3, e a rotação é do desenvolvedor, a pedido. Cada ambiente do Snowflake tem um resource monitor próprio do agente, mensal, com cota padrão de 20 créditos, aviso a 75%, suspensão a 90% (depois das consultas em curso) e suspensão imediata a 100%, e a cota cobre a leitura e a escrita da homologação. O aviso não tem destinatário nomeado 🧭. Na AWS, a escrita apaga na camada bruta só com marca de exclusão, porque a política nega apagar versão e contornar o Object Lock em governança: as versões ficam pelo prazo de retenção, e esse é o limite conhecido da escrita ali.
13. <a name="variaveis-zelo-dos-mcps"></a>Os servidores MCP da IA recebem o segredo por variáveis `ZELO_*` (conta do Snowflake, chave e senha de cada ambiente, chave AWS do `dlt` e URI dos Postgres). O `.mcp.json` só cita o nome (`${ZELO_...}`), e o valor vem do bloco `env` do `~/.claude/settings.json` do usuário, fora do repositório. No teste real, o painel de variáveis do app e um `export` no shell não chegaram à expansão, e o servidor morria por não achar o arquivo da chave. Sem restrição, o servidor stdio herda o ambiente inteiro do Claude Code (documentação oficial). Com `CLAUDE_CODE_MCP_ALLOWLIST_ENV=1` no `settings.json` do projeto, que um teste trava, o servidor sobe só com o ambiente-base seguro e o `env` do próprio `.mcp.json`, e os sete servidores conectaram assim. O isolamento entre produção e homologação é o dos nomes de variável de cada servidor no `.mcp.json`, que um teste confere.
14. <a name="ambiente-do-shell-bloqueado"></a>O hook de limites ([seção 5.4 das guidelines](../engineering-guidelines.md#imposicao-deterministica)) bloqueia no Bash da IA a exposição do ambiente: `printenv`, `env` sem comando, `set`, `export` e `export -p`, `declare` e `typeset` com `-x` ou `-p`, `$ZELO_*`, `${ZELO_*}`, `/proc/*/environ` e interpretador (`python`, `node`, `perl`, `ruby`, `php`, `deno`, `bun`) com código na linha de comando que lê o ambiente. Fica de resíduo, porque o hook confere texto: script lido de arquivo, código de interpretador montado em tempo de execução ou que chama `os.system('env')`, e leitores fora da lista (`jq -n env`, `awk` com `ENVIRON`, `lua`, `Rscript`). O bloqueio fecha o descuido e não o contorno por interpretador, e o papel no servidor limita o dano.
15. <a name="chave-aws-do-dlt"></a>O servidor `dlt` recebe, por `ZELO_DLT_AWS_CHAVE_ID` e `ZELO_DLT_AWS_CHAVE_SECRETA`, a chave de acesso do usuário IAM `zelo-homologacao-ia-escrita` (item 12). Essa chave age fora da lista fechada do `aws` do hook (perfis `zelo-ia-*`, subcomandos e buckets conferidos), e o único limite dela é a política do usuário IAM, com a lista fechada de ações nos buckets de entrada, bruta e rejeitados. Dentro do servidor, `execute_sql_query` e `get_load_table` pedem aprovação por ação (`ask`), e `search_docs` e `search_code` estão em `deny`.
16. <a name="estado-do-terraform-com-chaves-da-ia"></a>O estado do Terraform guarda as chaves de acesso IAM da IA (item 12), então a IA não o lê nem o altera: `Read`, `Edit` e `Write` em `*.tfstate*` e em `*.tfvars*` estão em `deny`, e o hook bloqueia leitor com arquivo de estado como argumento, `TF_CLI_ARGS*=` e os subcomandos que despejam ou alteram o estado (`terraform` e `tofu`: `show`, `output`, `refresh`, `import`, `taint`, `untaint`, `force-unlock`, `destroy`, `workspace delete` e `state rm|mv|push|pull|show|replace-provider`). O `apply` pede aprovação do desenvolvedor, que é quem lê o output sensível.
17. <a name="pagina-da-carteira-fora-do-grant"></a>A página da carteira é um arquivo estático e não passa pelo `GRANT` do Snowflake, então só leva o N0, agregado e sem dado pessoal ([ADR 0021](../../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md)). O acesso de leitura ao objeto no S3 e a forma de ele respeitar o nível N0 estão em aberto 🧭.

### 8.2 Logs

1. O log registra só metadados: instante, nome da etapa, id da execução, contagem e código de erro ([regra 16 das guidelines](../engineering-guidelines.md#regra-log-estruturado)).
2. O log nunca registra o valor de um campo pessoal, inclusive em mensagem de exceção e em amostra de linha com erro ([regra 17 das guidelines](../engineering-guidelines.md#regra-log-sem-dado-pessoal)) [19] 🔗. Usa-se o identificador substituto, a contagem ou o código de erro. O HMAC da quarentena ([seção 4.4](./classificacao-e-mascaramento.md#quarentena-registro-mascarado)) também não vai para o log.
3. Um filtro de saneamento na camada de log, que mascara padrões como o de CPF, é rede de segurança. Ele falha diante de um formato novo e não substitui o item 2 desta lista 🧭.
4. O teste de log sem dado pessoal bloqueia o merge ([seção 5.2 das guidelines](../engineering-guidelines.md#gates)).

<a name="retencao-de-log"></a>
### 8.3 Retenção de log

- A trilha de acesso e o registro de incidente têm piso de 5 anos ([seção 5.2](./retencao-e-exclusao.md#prazos-por-classe-de-dado)).
- O log operacional tem retenção de 5 anos (1827 dias) para todo o log 🧭. A Resolução CMN nº 4.893/2021, com a redação da Resolução CMN nº 5.274/2025, exige que os mecanismos de rastreabilidade incluam trilhas de auditoria do processamento fim a fim, com geração de logs, a definição do tempo de retenção conforme o tipo de processamento e a retenção segura das trilhas (art. 3, §7, I a III). Ela não fixa número de anos para log [21] 🔗, e o prazo de 5 anos é posição do projeto.
- O art. 23, VIII, da mesma resolução fixa 5 anos para os dados, registros e informações dos mecanismos de acompanhamento e de controle do art. 21. Se o log for a evidência desses mecanismos, o prazo de 5 anos o alcança 🧭.
- A Res. CMN 5.274 altera a 4.893, que segue em vigor, e fixou o prazo de adequação em 1º de março de 2026 [21] 🔗.
- A conta, sem compressão, é de 20 GB de log por mês durante 5 anos, cerca de US$ 49 por mês (R$ 269) de armazenamento no fim do quinto ano 🧮. O CloudWatch Logs aceita a retenção de 1827 dias. Ficam descartados dois níveis (90 dias no CloudWatch e 5 anos arquivado), 90 dias e 1 ano.
- A [regra 17 das guidelines](../engineering-guidelines.md#regra-log-sem-dado-pessoal) já reduz o risco desse log. A decisão reabre se Compliance pedir outro prazo ([seção 9, ponto 13](./pontos-em-aberto.md#pontos-em-aberto)).

### 8.4 Incidente de segurança

Um incidente de segurança com risco ou dano relevante ao titular deve ser comunicado à ANPD e ao titular. O prazo é de 3 dias úteis do conhecimento, e dado financeiro está entre os critérios de risco relevante (Res. CD/ANPD nº 15/2024, arts. 5, 6 e 9) [10]. O art. 6 ressalva a existência de prazo de comunicação previsto em legislação específica. A comunicação ao titular segue no mesmo prazo de 3 dias úteis (art. 9). O texto foi conferido em dois espelhos secundários que coincidem, e o texto do DOU não abriu para leitura [10]. A Res. CMN 4.893 exige comunicação tempestiva ao BCB do incidente relevante que configure situação de crise (art. 20, III) e não fixa prazo numérico. A 5.274, que a altera, também não fixa. Sem prazo numérico nessas duas normas, o prazo de 3 dias úteis da ANPD é o único encontrado 🧭. A leitura do art. 20 foi feita em cópia não oficial do texto original, e a conferência no portal do BCB fica a confirmar ([seção 9](./pontos-em-aberto.md#pontos-em-aberto)) [21]. Identificador substituto e dado ininteligível atenuam a gravidade (LGPD, art. 48, §3) [1] 🔗.
