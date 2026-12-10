# Épico T2: Infraestrutura mínima de rede, armazenamento e segredos

Etapa: 00. Tarefa: T2. Issue-mãe: nenhuma, etapa fechada antes do formato novo. Data de abertura: 2026-11-16.
Estado: concluído em 2026-12-01.

## Desvios
- Nenhum.

## Issue #98: adicionar infraestrutura mínima de rede, armazenamento e segredos

Data de abertura: 2026-11-16.

### Plano aprovado
- Três PRs: A e B de código, empilhados, e C de documentação (issue filha #125), que leva `Closes #125` e `Closes #98`. PR A (este): `.gitignore`, roteiro `scripts/bootstrap-estado.sh`, módulos `rede`, `segredos` e `observabilidade` e `envs/prod` com o `.terraform.lock.hcl` (linux_amd64 e darwin_arm64). PR B: módulos de bucket, `terraform test` por ambiente, `envs/teste` e o checkbox da T2.
- Decisões: região us-east-2 fixa; segredos vazios (`dbt-chave` e `airflow-banco-senha`), sem valor no código nem no estado; CloudWatch só com os grupos `airflow` e `tarefas` (retenção de 1827 dias em produção, premissa 🧭); estado em `zelo-tfstate-<conta>`, criado pelo roteiro.
- Gate local no sandbox, sem credencial: `terraform fmt -check -recursive`, `init -backend=false` e `validate`; gates de citações e de links; `python3 scripts/impacto.py`.
- O desenvolvedor roda o roteiro do estado, o `init -backend-config`, o `plan` e o `apply`.

### Desvios
- 2026-11-16 (superado pelo desvio seguinte, da mesma data): toda mudança em `docs/` sai deste PR e vai para uma issue de documentação filha da #98: a revisão 1.3 da ADR 0016 (faixa `~> 1.17.0`), a seção 10 do plano global (região us-east-2), a linha 31 do tópico da etapa 0 e uma ADR nova sobre a região. Motivo: correção em `docs/` pede issue de documentação, e com elas o PR passaria de 10 arquivos. Substitui: as edições de `docs/` e do plano global que o plano previa no PR A. Até o merge da filha (#125, que vem depois do PR B), a ADR 0016 na `main` ainda diz `~> 1.10.0`.

- 2026-11-16: o módulo `rede` ganha a variável `nat_ligado`, e `envs/prod` a expõe com padrão `false`. Com ela desligada, o NAT e a rota de saída somem, e o endereço IPv4 fica alocado para o IP não mudar. Motivo: o NAT cobra por hora e o projeto é de portfólio, então a infraestrutura só liga quando em uso, e o resto não se destrói por causa do Object Lock. Substitui: a rota de saída inline, que passa a ser o recurso `aws_route.privada_saida`. O `envs/teste` do PR B ainda procura o NAT da produção por tag, então com o NAT desligado o `plan` do teste falha até ele ganhar a mesma chave. O ajuste do `envs/teste` entrou no PR B (veja a nota "NAT desligável" abaixo).

### Evidência da revisão
Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`, sobre a árvore de trabalho. Gates: `terraform fmt -check`, `init -backend=false` e `validate` (Terraform 1.17.0, provedor AWS 6.73.0), `gate_citacoes.py` e links offline, todos verdes. Quatro achados, três tratados no PR:
- Médio: segredos e grupos de log usavam `prod/...` contra o prefixo `prod-` da ADR 0016. Corrigido para `<ambiente>-<nome>`.
- Médio-baixo: o roteiro do estado mascarava erro do `head-bucket` e não fixava a região. Corrigido (região exportada, só o 404 cria o bucket).
- Baixo: o roteiro estava sem permissão de execução. Corrigido.
- Baixo: `plan/topicos/etapa-00-base-e-esqueleto.md` (hoje `plan/topics.md`) ainda diz "VPC única em São Paulo". Vai para a issue de documentação filha.
Decisão questionável, sem contar como defeito: a região us-east-2 foi registrada na seção 10 do plano global, e a ADR 0004 pede ADR própria para serviço fora do Brasil. A ADR nova vai para a issue de documentação filha.
O roteiro do estado passou por `bash -n` e por `shellcheck`, sem avisos.

### PR B: buckets, `terraform test` e ambiente de teste
- Entregue: módulos `bucket-simples` e `bucket-travado`, os três buckets em `envs/prod` (entrada com expiração de 7 dias 🧭; bruta e mês fechado travados), `envs/teste` (três buckets simples, rede por `data source` com a tag `Name` da produção, logs com 30 dias 🧭, `.terraform.lock.hcl` igual ao da produção) e um `terraform test` por ambiente. Checkbox da T2 marcado no tópico da etapa 0.
- Bucket por nome `zelo-<ambiente>-<papel>-<conta>`, com a conta lida por `aws_caller_identity`. O teste não tem segredos (os nomes têm prefixo `teste-` e a T9 os traz).
- Evidência de que `object_lock_enabled` precisa ser explícito: sem `object_lock_enabled = false` no módulo simples, o `terraform test` com `mock_provider` e `command = plan` falha ("condição não pode ser avaliada agora", valor conhecido só após o `apply`). Com o valor explícito nos dois módulos, passa, sem `override_during`. O `mock_provider` também precisa de `mock_data` para `aws_availability_zones` (a lista viria vazia e o `slice` do módulo `rede` quebraria), `aws_caller_identity` e `aws_region`; no teste, `override_data` para `aws_vpc` e `aws_nat_gateway`.
- Fontes lidas: provedor AWS 6.73.0 (páginas de `aws_s3_bucket` e `aws_s3_bucket_object_lock_configuration`, via MCP do Terraform) e a página de mocking do `terraform test`.
- Gates (Terraform 1.17.0, provedor 6.73.0, sem credencial): `fmt -check -recursive`, `init -backend=false`, `validate` e `terraform test` verdes nos dois ambientes; `gate_citacoes.py` e `impacto.py` sobre o tópico sem achados.
- 2026-11-16, desvio: a issue filha #125 foi fechada e o escopo dela entra neste PR B por decisão do desenvolvedor (o PR passa do limite de 10 arquivos, aceito por ele). Entram: ADR 0016 revisão 1.3, ADR 0018 (região us-east-2), seção 10 do plano global (versão 1.4, com o link da ADR 0018), linha 31 do tópico corrigida, e a regra da issue filha de documentação na skill `cod-implementation-workflow` e no `plan/prompt.md`. Substitui: a entrega separada pela #125. O `grep -rn "São Paulo\|sa-east-1" plan/` não deixa mais afirmação de região para a infraestrutura que contradiga a ADR 0018.
- `terraform plan` real da produção, rodado pelo desenvolvedor em 2026-11-16 (us-east-2, `-out=plano.tfplan`, sem erro): 30 a criar, 0 a mudar, 0 a destruir. Os três buckets saem como esperado: bruta e mês fechado com `object_lock_enabled = true`, versionamento `Enabled` e retenção `GOVERNANCE` de 5 anos, sem `force_destroy`; entrada com `object_lock_enabled = false` e expiração de 7 dias; os três com bloqueio de acesso público. Rede (VPC `10.0.0.0/16`, sub-rede pública `10.0.0.0/24` em us-east-2a, privadas `10.0.10.0/24` e `10.0.11.0/24` em us-east-2a e us-east-2b, NAT com EIP, endpoint de gateway do S3, security group sem entrada), dois segredos (`prod-dbt-chave` e `prod-airflow-banco-senha`, janela de 7 dias) e dois grupos de log (`prod-airflow` e `prod-tarefas`, 1827 dias) também batem. O número da conta fica fora do registro. Depois do `nat_ligado`, o `plan` da produção com `-var nat_ligado=true` deu 31 a criar, 0 a mudar, 0 a destruir (o um a mais é a rota de saída, agora recurso próprio), com a saída `nat_ligado = true`, e o desenvolvedor o aplicou em 2026-11-16.
- `apply` do teste, rodado pelo desenvolvedor em 2026-11-16 depois do da produção, com `nat_ligado=true`. O estado do teste (`teste/terraform.tfstate`) tem 20 recursos gerenciados: três buckets simples com bloqueio de acesso público e a expiração de 7 dias no de entrada, dois grupos de log, e a rede (duas sub-redes privadas, tabela de rotas e duas associações, rota de saída pelo NAT da produção, endpoint do S3, security group e regra de saída). Sem Object Lock, versionamento nem segredos, como o desenho pede. As buscas da VPC e do NAT da produção por tag `Name` funcionaram. O `plan` seguinte do teste deu "No changes". A saída do `plan` inicial, anterior ao `apply`, não foi gravada, então a evidência é o `plan` sem mudanças e a lista do estado.
- Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`. Fmt, `validate`, `terraform test` nos dois ambientes, `gate_citacoes.py`, links offline e `impacto.py` verdes na extração. Dois achados:
  - Médio: checkbox da T2 marcado sem o `plan` real lido. Tratado: o `plan` real da produção está registrado acima, junto com o `apply` do teste e o `plan` sem mudanças dele.
  - Baixo: os 30 dias de retenção do log do teste não têm documento dono (a ADR 0012 e o design de segurança só fixam 1827 dias). Resolvido por decisão do desenvolvedor, registrada aqui: a retenção do log do ambiente de teste é de 30 dias (`infra/envs/teste/main.tf`), e este diário é o registro do valor.
  - Decisão questionável, fora da contagem: o teste tem três buckets simples, e o documento de ambientes fala em "bucket de teste" no singular para bruta e mês fechado.

- Segunda revisão cega (parte de documentação): gates verdes e três achados. Tratados: a ADR 0018 marca como inferência 🧭 que a trilha CMN 4.893 não se aplica ao portfólio, e o diário corrigido. Em aberto: `plan/metodologia.md:71` ainda diz "no mesmo PR" para a correção de decisão trocada, contra a regra nova da skill e do `plan/prompt.md`.

- NAT desligável: o PR B depende dos commits do PR A que trazem a variável `nat_ligado` do módulo `rede` (padrão `true` no módulo, `false` em `envs/prod`) e a rota de saída em `aws_route.privada_saida`. Depois que o PR A entrar, o PR B precisa de rebase com `--onto` sobre eles. O `envs/teste` ganha `nat_ligado` (padrão `false`), a busca do NAT da produção com `count = var.nat_ligado ? 1 : 0` e `nat_gateway_id_existente = one(data.aws_nat_gateway.prod[*].id)`. O `terraform test` do teste cobre os dois casos (`false` sem erro de validação, `true` com o id do NAT por `override_data`). Validado numa cópia com o módulo `rede` novo; os testes de prod passam com o padrão `false`.

### Decisões que viraram ADR ou correção
- Faixa do Terraform `~> 1.17.0` e fechamento do ponto do `use_lockfile`: [ADR 0016, versão](../../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), revista neste PR (revisão 1.3), por decisão registrada em Desvios.
- Região us-east-2 como adaptação de portfólio: [ADR 0018](../../../docs/decisions/0018-fixar-us-east-2-como-regiao-da-etapa-0-no-portfolio.md#decisão), escrita neste PR, e a [seção 10 do plano global](../../plano-global.md#execucao-do-portfolio).

## Issue #150: chore: renomear infra/ para terraform/

Data de abertura: 2026-11-27. Sem tarefa `T#` no plano antigo (chore da pilha da #170).

### Plano aprovado
- Renomear a pasta `infra/` para `terraform/` com `mv` (leva `.terraform/` e `plano.tfplan`, ignorados pelo git), sem mudança de comportamento: as chaves do estado no S3 não dependem da pasta.
- Trocar o caminho em `ops/ambiente.sh`, `ops/push-imagens.sh`, `ops/bootstrap-estado.sh`, `.dockerignore` e `.env.example`.
- `ci.yml` e os comentários dos `main.tf` não citam o caminho, e os `source` dos módulos são relativos: nada a mudar.
- `docs/` fica fora do PR: a linha 62 do ADR 0020 vai para uma issue filha `update_docs`.

### Desvios
- 2026-11-27: a issue lista `ci.yml` e os comentários dos `main.tf` no escopo, mas nenhum cita `infra/`. Motivo: conferido com `grep`; nada a mudar. Substitui: nenhuma tarefa.
- 2026-11-27: `.env.example` (linhas 18 e 20) não pôde ser editado pela IA (fora das permissões da sessão). Motivo: o desenvolvedor troca as duas linhas. Substitui: nenhuma tarefa.

### Evidência da revisão
Revisão por subagente (contexto novo, pedida pelo desenvolvedor, embora não exigida: a mudança não toca dado pessoal, contrato, reprocessamento, gate, dado real nem `docs/`): sem achado alto nem médio. Pedido atendido; o `grep` do repositório inteiro só deixa `.env.example:18` e `:20` (troca manual) e `docs/decisions/0020-…md:62` (filha `update_docs`), então o critério 1 só fecha com as duas. `.dockerignore` correto (nenhum Dockerfile copia a pasta), `source` dos módulos e `modules.json` relativos seguem válidos, os 22 arquivos versionados são idênticos ao HEAD, e os scripts mantêm o comportamento. Achados baixos, todos já conhecidos: os dois resíduos acima e um diretório vazio `terraform/envs/prod/.claude/.cc-writes/`, que o git ignora. Os gates abaixo o revisor não reexecutou.

Gates locais (2026-11-27): `terraform init -backend=false`, `validate` e `test` passam nos três ambientes (prod: 14 testes, teste: 6, snowflake: 17); `terraform fmt -check` sem diferença nos arquivos versionados; `uv run pytest`: 323 passaram; `gate_citacoes.py` ok; `gitleaks dir` sem achado nos caminhos versionados; `bash -n` ok nos três scripts. Não rodados: `terraform plan` e `apply` (AWS e Snowflake reais), que ficam com o desenvolvedor.

### Decisões que viraram ADR ou correção
- Caminho `infra/modules/...` na linha 62 do ADR 0020: issue filha `update_docs` da #150, aberta como sub-issue (#172), em PR empilhado sobre este.

## Issue #171: refactor: renomear o ambiente teste para homologacao

Data de abertura: 2026-11-27. Sem tarefa `T#` no plano antigo (refactor da pilha da #170).

### Plano aprovado
- `mv terraform/envs/teste terraform/envs/homologacao`. A chave do estado vira `homologacao/terraform.tfstate`, `local.nome` e a tag `Ambiente` viram `homologacao`, e os testes `.tftest.hcl` trocam rótulos e mensagens. Nomes de bucket, usuário IAM, segredo e log derivam de `local.nome`.
- Raiz do Snowflake: módulo `teste` vira `homologacao` com `ambiente = "HOMOLOGACAO"`; `for_each` do remote state `["prod", "homologacao"]`; buckets `zelo-homologacao-*`; variáveis `chave_publica_dbt_homologacao` e `chaves_publicas_homologacao`; outputs e `tests/snowflake.tftest.hcl`.
- Módulos e `prod`: só descrições e comentários. `ops/ambiente.sh`: comentários e as chamadas `aplicar homologacao`.
- Destruir o `teste` antes de criar a `homologacao`: os dois usam os CIDRs 10.0.20.0/24 e 10.0.21.0/24 na VPC da produção e não coexistem. Descartado: trocar os CIDRs (muda a rede).
- Fora do escopo: a tarefa de teste da T9 (`tarefa-teste`, `teste_snowflake`, `ECS_TAREFA_TESTE`, `task_teste_snowflake`) e `docs/**` (filha `update_docs`).

### Roteiro da migração (executado pelo desenvolvedor em 2026-11-27)
Um script de execução única, não versionado, rodou os passos com plano e confirmação em cada um. A IA só o escreveu e rodou `bash -n` e `shellcheck`.
1. Antes: trocar à mão, no `terraform/envs/snowflake/terraform.tfvars` (ignorado), `chaves_publicas_teste` por `chaves_publicas_homologacao` e `chave_publica_dbt_teste` por `chave_publica_dbt_homologacao`; conferir o `.env.example`.
2. `destroy` do `teste` na AWS, com o código do commit `d6e170c` (`git archive` de `terraform/envs/teste` e `terraform/modules`, com o `terraform.tfvars` local copiado): 30 recursos destruídos.
3. `apply` da `homologacao` na AWS: 29 recursos criados.
4. `apply` do Snowflake: 88 destruídos (`ZELO_TESTE*`) e 88 criados (`ZELO_HOMOLOGACAO*`), lendo as chaves do estado da `homologacao` (por isso vem depois do passo 3).
5. Depois: regravar o valor do segredo `dbt-chave` da `homologacao`; `terraform plan` de `prod` sem alteração (com `nat_ligado`, `airflow_ligado` e `airflow_servico_ligado` iguais ao estado ligado, conforme `ops/ambiente.sh`).

### Desvios
- 2026-11-27: `terraform fmt -recursive terraform` também reformatou o `terraform/envs/snowflake/terraform.tfvars` local (só alinhamento, ignorado pelo git). Motivo: o `fmt` varre `.tfvars`. Substitui: nenhuma tarefa.

- 2026-11-27: a pedido do desenvolvedor, `ZELO_TESTE` vira `ZELO_HOMOLOGACAO` nas fixtures de `tests/adapters/test_mes_fechado_snowflake.py`, `test_quarentena_snowflake.py`, `test_checks_soda.py` e nos valores de `tests/tasks/test_task_teste_snowflake.py` (só os literais, a tarefa da T9 não muda). O `conftest.py` da raiz vai para `tests/conftest.py` (e o comentário do `pyproject.toml` acompanha). Motivo: pedido do desenvolvedor, fora do plano aceito. Substitui: nenhuma tarefa.

### Evidência da revisão
Revisão por subagente (contexto novo, obrigatória: o script age sobre dado real): sem achado alto nem médio. Pedido atendido, sem sobra de `teste` de ambiente em `terraform`, `ops` e `.github` e sem troca indevida da T9. A ordem destroy do `teste`, apply da `homologacao`, apply do Snowflake confere. Achados baixos tratados: comentário do NAT contraditório (removido), aviso de perda de dado, confirmação sempre exigida no destroy, hash completo do commit fixo, checagem dos nomes `*_teste` no `terraform.tfvars` do Snowflake antes do passo 3, acento da prosa em `ops/ambiente.sh`, comentários que só dizem o quê (cortados). `ZELO_TESTE` nas fixtures Python: tratado depois, a pedido (ver Desvios). O revisor não conseguiu ler o `.env.example` (troca manual do desenvolvedor).

Gates locais (2026-11-27): `terraform init -backend=false`, `validate` e `test` passam nas três raízes (prod: 14 testes, homologacao: 6, snowflake: 17); `terraform fmt -check -recursive` sem diferença; `bash -n` e `shellcheck` sem achado nos scripts de `ops/` e no script de migração; `uv run pytest`: 323 passaram (de novo depois de mover o `conftest.py` e renomear as fixtures); `gate_citacoes.py` ok; `gitleaks dir` sem achado. O `validate` do Snowflake avisa que `chaves_publicas_teste` do `terraform.tfvars` local não é declarada: é o resíduo da troca manual do passo 1. A IA não rodou `terraform plan` nem `apply`: o desenvolvedor aplicou a migração e conferiu `terraform plan` de `prod` ("No changes"). Em um plano de `prod` sem `-var`, o padrão (desligado) mostraria 47 destruições do que o `ops/ambiente.sh ligar` criou: não vem do código.

### Decisões que viraram ADR ou correção
- Nenhuma neste PR. A ADR 0016, o glossário, `docs/design/**` e o tópico da etapa 0 seguem para a filha `update_docs`.

## Issue #163: feat: espelhar o ambiente de teste no de prod

Data de abertura: 2026-11-29. Sem tarefa `T#` no plano antigo (feat da pilha da #170).

### Plano aprovado
Quatro PRs empilhados (máximo de 10 commits cada): A retenção em dias (sem ambiente), B espelho da homologação, C roteiros em `ops/`, D rodar na CI os `terraform test` dos módulos. Este arquivo nasce no PR A; B, C e D o atualizam.

PR A:
- `bucket-travado`: variável `retencao_padrao_dias` (padrão nulo), exclusiva com `retencao_padrao_anos` por `validation`; saídas `retencao_padrao_dias`, `modo_retencao` e `versionamento`. Prod não muda. Descartado: converter prod para 1825 dias (diff no plan).
- `fluxo`: variável `retencao_dias` (padrão nulo) e `RETENCAO_DIAS` na tarefa do mês fechado só se não nula. Descartado: `RETENCAO_ANOS=5` explícito (muda a task definition de prod).
- Domínio e borda: `retencao_ate(agora, anos, dias)` em `mes_fechado.py`; `task_mes_fechado.py` lê `RETENCAO_DIAS` na borda.
- Testes: Python (domínio e tarefa) e `terraform test` dos dois módulos, que rodam à mão dentro de cada módulo (a CI só os roda a partir do PR D).

PR B:
- `envs/homologacao/main.tf`: variáveis `airflow_ligado`, `airflow_servico_ligado`, `snowflake_conta` e `airflow_versao_senha_banco` com as `validation` de prod; os sete segredos de prod; módulos `airflow`, `extracao` e `fluxo` atrás de `airflow_ligado`, com o Snowflake `ZELO_HOMOLOGACAO*`; bruta e mês fechado em `bucket-travado` (bruta com `retencao_padrao_dias = local.retencao_dias`, 7; mês fechado sem retenção padrão); `retencao_dias = local.retencao_dias` no `fluxo`; saídas `airflow`, `fluxo` e `extracao`; cabeçalho atualizado.
- Testes: `object_lock.tftest.hcl` reescrito, `airflow.tftest.hcl` novo e `segredos.tftest.hcl` com os sete segredos.

PR C:
- `ops/ambiente.sh`: `ligar` mexe nos dois ambientes (prod fase 1, push, prod fase 2, homologação fase 1, push, homologação fase 2); `desligar` aplica a homologação e depois prod, ambos com `nat_ligado`, `airflow_ligado` e `airflow_servico_ligado` em falso; `esvaziar_ecr` recebe o ambiente (`<ambiente>-airflow` e `<ambiente>-tarefas`) e o gancho `ANTES_DO_APPLY` recebe o ambiente do apply. Descartado: escopo por argumento (aplicar um ambiente sem os `-var` derrubaria o Airflow dele).
- `ops/push-imagens.sh [prod|homologacao]` e `ops/airflow-ui.sh [prod|homologacao] [porta]`: ambiente padrão `prod`, saída lida de `terraform/envs/<ambiente>`, cluster `<ambiente>-airflow`; ambiente inválido sai com 2. A porta do `airflow-ui.sh` passou a ser o segundo argumento.
- `ops/rodar-fluxo-sintetico.sh <ambiente> AAAA-MM-DD`: senha em `AIRFLOW_SENHA_PROD` ou `AIRFLOW_SENHA_HOMOLOGACAO` no `.env`, sem reserva em `AIRFLOW_SENHA`; uso inválido sai com 2.

PR D:
- `.github/workflows/ci.yml`: job novo `terraform`, com `matrix` sobre `modules/bucket-travado`, `modules/fluxo`, `envs/prod`, `envs/homologacao` e `envs/snowflake`. Cada item roda `terraform init -backend=false -input=false` e `terraform test`, com Terraform 1.17.0, sem credencial. Nos módulos, um passo antes copia o `.terraform.lock.hcl` de `terraform/envs/prod` (os módulos não declaram o provedor nem versionam lock, e sem ele o `init` baixaria o `hashicorp/aws` mais novo a cada execução); os ambientes usam o lock versionado deles. `fail-fast` desligado, para uma raiz vermelha não esconder as outras.
- Fato conferido: o `ci.yml` não tinha nenhum job de Terraform, nem para `terraform/envs/*`. A ADR 0016 diz que a CI roda o `terraform test` e as guidelines (seção 5.2) listam os jobs do `ci` sem o de Terraform. Por pedido do dono, durante o PR D, o job passou a cobrir também os três ambientes (a primeira versão cobria só os módulos).
- Descartado: `fmt -check` e `validate` na CI (fora do pedido); nome `terraform-modulos` (o job cobre ambientes também).

### Desvios
- Nenhum no PR A.
- PR B: `tests/segredos.tftest.hcl` da homologação também mudou (não estava no escopo escrito): ele afirmava "só `dbt-chave`" e quebraria com os sete segredos.
- PR C: nenhum desvio de escopo. Mudou a interface de `airflow-ui.sh` (a porta passou a ser o segundo argumento) e a senha de `rodar-fluxo-sintetico.sh` (sem reserva em `AIRFLOW_SENHA`), ambos previstos na decisão 4.

### Evidência da revisão
PR A: revisão por subagente (contexto novo, obrigatória: a implementação cria testes e toca a trava do mês fechado), sem achado alto. Tratados: docstring de `retencao_ate` com 122 colunas, comentário dentro do `concat` do `fluxo` e asserção com `&&` no teste de Terraform. Descartados: `modo_retencao` constante (é o modo fixo do módulo), `required_version` (os ambientes já usam `~> 1.17`) e `OverflowError` com dias gigantes (fora de cenário). Checklist 4.7: 14 itens sim e o 15 não se aplica; o esperado do teste da tarefa usa `retencao_ate`, coberto por teste de domínio com data literal.

Gates locais (2026-11-29): `uv run pytest` 335 passaram; `ruff check` e `ruff format --check` sem achado; `terraform fmt` sem diferença nos arquivos tocados; `terraform test` em `prod` (14), `homologacao` (6), `bucket-travado` (4) e `fluxo` (2); `gitleaks dir` sem achado. A IA não rodou `terraform plan`: o desenvolvedor confirma que o de `prod` fica sem alteração.

PR B: revisão por subagente (contexto novo; obrigatória: testes novos e isolamento de ambiente), sem achado alto. Tratados: o isolamento não estava provado em `observabilidade` e `extracao` (agora o teste confere os grupos de log e os três buckets da extração), `length` nos `alltrue` sobre mapas, `description` da saída `airflow`, asserções redundantes removidas. Descartados: `modo_retencao` constante (a prova do Object Lock é `object_lock`); isolamento de `segredos`, `leitura_snowflake`, `escrita_snowflake` e `rede` (saídas de ARN vêm do mock e não provam nome; o prefixo vem de `local.nome`, já provado pelo `fluxo`, o `airflow` e os buckets). Fora do PR: `ops/ambiente.sh desligar` e o esvaziamento do ECR da homologação (PR C); `description` "(prod)" nos módulos (herança do PR A).
Gates locais do PR B (2026-11-29): `terraform test` em `homologacao` (17) e `prod` (14) passam; `terraform fmt` sem diferença nos arquivos tocados; `gitleaks dir` sem achado; mutações do revisor (`nome = "prod"`, retenção de 5 anos ou 1825 dias, bucket de prod no `fluxo`) derrubam os testes. A IA não rodou `terraform plan`: o dono confirma que o de `prod` fica sem alteração.

PR C: revisão por subagente (contexto novo; obrigatória: o roteiro apaga imagens do ECR e liga e desliga ambientes), sem achado alto. O revisor só leu os arquivos (o sandbox dele falhou), então não rodou `bash -n` nem `shellcheck`. Confirmou: as fases de prod com os mesmos `-var` de antes; os `-var` da homologação batem com as variáveis dela; a validação do serviço vale nas duas fases; o desligar derruba a homologação antes do NAT de prod; `esvaziar_ecr` monta o nome só do literal do ambiente. Tratados: comentário de `ambiente.sh` que dizia que só prod validava a conta do Snowflake; cabeçalho de `rodar-fluxo-sintetico.sh` com linha longa e que dizia "5 anos" sem citar a homologação; argumento vazio virava `prod` em silêncio (`${1:-prod}` virou `${1-prod}` em `push-imagens.sh` e `airflow-ui.sh`). Descartados: `AIRFLOW_CLUSTER` sobrescreve o cluster (é o override documentado); `source .env` exporta as duas senhas aos processos filhos (já era assim com `AIRFLOW_SENHA`, e não aparece em `ps`); esvaziar o ECR antes do apply deixa o serviço sem imagem se o apply falhar (herdado de prod, e o `ligar` reenvia); seis confirmações no `ligar` (uma por apply, e `--sim` pula). Não verificado pelo revisor e nesta sessão: chamadores da assinatura antiga fora de `ops/` (o sandbox falhou e a busca fora dele foi negada); fica para o dono rodar o `grep` da seção de pendências. Não houve teste novo, então a checklist 4.7 não se aplica.
Gates locais do PR C (2026-11-30): `bash -n` nos quatro roteiros e `shellcheck ops/*.sh` sem achado; uso inválido sai com 2 em `push-imagens.sh`, `airflow-ui.sh` e `rodar-fluxo-sintetico.sh` (ambiente fora da lista, argumento vazio, ordem trocada, data inválida, argumento a menos ou a mais); `gitleaks dir` sem achado. A IA não executou nenhum roteiro contra a AWS nem `terraform plan`. Não há testes de `ops/` no projeto.

PR D: revisão por subagente (contexto novo; obrigatória: o PR mexe num gate), sem achado alto nem médio de código. O revisor só leu os arquivos e não rodou Terraform nem a CI. Confirmou: o pedido é atendido sem escopo a mais; o `init` honra o lock copiado sem `-lockfile`; o lock tem hashes `zh:` e `h1:`, então a plataforma do runner é aceita; o quoting do `-chdir` e do `cp` está certo; `matrix.modulo` é literal do YAML (sem injeção); `permissions: contents: read` basta; os dois módulos são os únicos com teste de módulo (`find terraform -name '*.tftest.hcl'` dá 8 arquivos, 6 de `envs/`, fora do escopo). Tratado: nada no `ci.yml`; a nota da proteção de branch foi para o handoff e para os avisos do PR. Descartados: `terraform test` sem arquivo de teste sai com 0, então um `tests/` apagado passaria (baixa: os testes existem e rodaram 4 e 2; blindar com um `test -n` acrescentaria um passo por um risco que o revisor de cada PR já vê); Terraform exato `1.17.0` em vez de `~> 1.17` (mais determinístico, igual ao uv e ao gitleaks fixados); `cp` local deixaria um lock não versionado (o job roda só no runner). Segunda revisão (contexto novo), depois de o dono pedir os ambientes no mesmo job: sem achado alto nem médio. Confirmou: o `if: startsWith(matrix.diretorio, 'modules/')` funciona; os três ambientes têm lock versionado e a raiz `snowflake` lê `contracts/zelo_sintetico.odcs.yaml`, que o `checkout` traz; nenhum teste de `envs/` depende de credencial, rede ou data source real (`mock_provider`, `override_data` e `variables` fixando `bucket_estado` e `conta_aws`, então um `terraform.tfvars` local não influencia); `matrix` estática, sem injeção. Baixas, sem ação: cinco jobs baixam o provedor sem cache; `if` sem `${{ }}` também vale; `matrix.diretorio` por `env` seria mais robusto se um dia a matriz virar dinâmica; actions em tags móveis, como os outros jobs. Média, do dono: com `matrix`, os checks se chamam `terraform (modules/bucket-travado)`, `terraform (modules/fluxo)`, `terraform (envs/prod)`, `terraform (envs/homologacao)` e `terraform (envs/snowflake)`; se a proteção da `main` exigir o nome `terraform` sem sufixo, o PR fica esperando para sempre. Não há teste novo da implementação (o PR roda os já existentes), então a checklist 4.7 não se aplica.
Gates locais do PR D (2026-11-30): num checkout limpo (`git archive HEAD`, sem `.terraform` nem `.tfvars`), `terraform init -backend=false` e `terraform test` passaram em `envs/prod` (14), `envs/homologacao` (17), `envs/snowflake` (17), `modules/bucket-travado` (4) e `modules/fluxo` (2), as mesmas ações do job (com o lock de prod copiado nos módulos); YAML do `ci.yml` válido (sete jobs); `terraform fmt -check -recursive terraform` sem diferença nos arquivos versionados (acusa só o `terraform.tfvars` local do Snowflake, ignorado pelo git); `gitleaks dir` sem achado; `impacto.py` sobre os alvos de `docs/` rodado e registrado no handoff. A IA não rodou a CI de verdade: o primeiro run do PR é a prova do job.

### Pendências de execução do dono (PR D)
- Conferir o primeiro run do job `terraform` no PR (cinco itens da `matrix`; cada um baixa o provedor do registry).
- Decidir se os cinco checks (`terraform (modules/bucket-travado)`, `terraform (modules/fluxo)`, `terraform (envs/prod)`, `terraform (envs/homologacao)` e `terraform (envs/snowflake)`) viram obrigatórios da `main`.
- Aval para abrir a issue filha `update_docs` (lista no handoff), ligada como sub-issue da #163.

### Pendências de execução do dono (PR C)
- Mudança de interface: `ops/airflow-ui.sh 8081` (só a porta) agora sai com 2, porque o primeiro argumento é o ambiente (`ops/airflow-ui.sh prod 8081`); `ops/rodar-fluxo-sintetico.sh <data>` virou `<ambiente> <data>`; o `.env` precisa de `AIRFLOW_SENHA_PROD` e `AIRFLOW_SENHA_HOMOLOGACAO` (a `AIRFLOW_SENHA` solta deixa de valer). Rode o `grep` de chamadores fora de `docs/` e do diário: `grep -rnI -E "push-imagens|airflow-ui|rodar-fluxo-sintetico|AIRFLOW_SENHA|esvaziar_ecr" . --exclude-dir=.git --exclude-dir=docs`.
- Execução real, na ordem: `ops/ambiente.sh ligar` (seis applies, com `TF_VAR_snowflake_conta` no `.env` e os sete segredos de cada ambiente com valor), `ops/rodar-fluxo-sintetico.sh homologacao <último dia de um mês terminado>` até `success`, conferir os cinco objetos travados por 7 dias, apagar a `v1` com `--bypass-governance-retention`, repetir o mesmo mês, e `ops/ambiente.sh desligar`.

### Pendências de execução do dono (PR B)
- Se a homologação já foi aplicada com `bucket-simples`, trocar bruta e mês fechado para `bucket-travado` troca `object_lock_enabled` de falso para verdadeiro, o que recria o bucket (a conferir no `plan`), e o `prevent_destroy` aborta o plan. Antes do `apply`: esvaziar os dois buckets e removê-los do estado (`terraform state rm`) ou apagá-los à mão, e deixar o Terraform criá-los travados.

### Decisões que viraram ADR ou correção
- Nenhuma neste PR. A correção em `docs/` (ADR 0016; ambientes 4.1 e 6.2; custo; desfazer manual) segue para uma filha `update_docs`, só com o aval do desenvolvedor.
