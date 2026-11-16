# Issue 98: adicionar infraestrutura mínima de rede, armazenamento e segredos

Etapa: 00. Tarefa: T2. Data de abertura: 2026-11-16.

## Plano aprovado
- Três PRs: A e B de código, empilhados, e C de documentação (issue filha #125), que leva `Closes #125` e `Closes #98`. PR A (este): `.gitignore`, roteiro `scripts/bootstrap-estado.sh`, módulos `rede`, `segredos` e `observabilidade` e `envs/prod` com o `.terraform.lock.hcl` (linux_amd64 e darwin_arm64). PR B: módulos de bucket, `terraform test` por ambiente, `envs/teste` e o checkbox da T2.
- Decisões: região us-east-2 fixa; segredos vazios (`dbt-chave` e `airflow-banco-senha`), sem valor no código nem no estado; CloudWatch só com os grupos `airflow` e `tarefas` (retenção de 1827 dias em produção, premissa 🧭); estado em `zelo-tfstate-<conta>`, criado pelo roteiro.
- Gate local no sandbox, sem credencial: `terraform fmt -check -recursive`, `init -backend=false` e `validate`; gates de citações e de links; `python3 scripts/impacto.py`.
- O desenvolvedor roda o roteiro do estado, o `init -backend-config`, o `plan` e o `apply`.

## Desvios
- 2026-11-16 (superado pelo desvio seguinte, da mesma data): toda mudança em `docs/` sai deste PR e vai para uma issue de documentação filha da #98: a revisão 1.3 da ADR 0016 (faixa `~> 1.17.0`), a seção 10 do plano global (região us-east-2), a linha 31 do tópico da etapa 0 e uma ADR nova sobre a região. Motivo: correção em `docs/` pede issue de documentação, e com elas o PR passaria de 10 arquivos. Substitui: as edições de `docs/` e do plano global que o plano previa no PR A. Até o merge da filha (#125, que vem depois do PR B), a ADR 0016 na `main` ainda diz `~> 1.10.0`.

- 2026-11-16: o módulo `rede` ganha a variável `nat_ligado`, e `envs/prod` a expõe com padrão `false`. Com ela desligada, o NAT e a rota de saída somem, e o endereço IPv4 fica alocado para o IP não mudar. Motivo: o NAT cobra por hora e o projeto é de portfólio, então a infraestrutura só liga quando em uso, e o resto não se destrói por causa do Object Lock. Substitui: a rota de saída inline, que passa a ser o recurso `aws_route.privada_saida`. O `envs/teste` do PR B ainda procura o NAT da produção por tag, então com o NAT desligado o `plan` do teste falha até ele ganhar a mesma chave. Ajuste do PR B pendente.

## Evidência da revisão
Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`, sobre a árvore de trabalho. Gates: `terraform fmt -check`, `init -backend=false` e `validate` (Terraform 1.17.0, provedor AWS 6.73.0), `gate_citacoes.py` e links offline, todos verdes. Quatro achados, três tratados no PR:
- Médio: segredos e grupos de log usavam `prod/...` contra o prefixo `prod-` da ADR 0016. Corrigido para `<ambiente>-<nome>`.
- Médio-baixo: o roteiro do estado mascarava erro do `head-bucket` e não fixava a região. Corrigido (região exportada, só o 404 cria o bucket).
- Baixo: o roteiro estava sem permissão de execução. Corrigido.
- Baixo: `plan/topicos/etapa-00-base-e-esqueleto.md` ainda diz "VPC única em São Paulo". Vai para a issue de documentação filha.
Decisão questionável, sem contar como defeito: a região us-east-2 foi registrada na seção 10 do plano global, e a ADR 0004 pede ADR própria para serviço fora do Brasil. A ADR nova vai para a issue de documentação filha.
O roteiro do estado passou por `bash -n` e por `shellcheck`, sem avisos.

## PR B: buckets, `terraform test` e ambiente de teste
- Entregue: módulos `bucket-simples` e `bucket-travado`, os três buckets em `envs/prod` (entrada com expiração de 7 dias 🧭; bruta e mês fechado travados), `envs/teste` (três buckets simples, rede por `data source` com a tag `Name` da produção, logs com 30 dias 🧭, `.terraform.lock.hcl` igual ao da produção) e um `terraform test` por ambiente. Checkbox da T2 marcado no tópico da etapa 0.
- Bucket por nome `zelo-<ambiente>-<papel>-<conta>`, com a conta lida por `aws_caller_identity`. O teste não tem segredos (os nomes têm prefixo `teste-` e a T9 os traz).
- Evidência de que `object_lock_enabled` precisa ser explícito: sem `object_lock_enabled = false` no módulo simples, o `terraform test` com `mock_provider` e `command = plan` falha ("condição não pode ser avaliada agora", valor conhecido só após o `apply`). Com o valor explícito nos dois módulos, passa, sem `override_during`. O `mock_provider` também precisa de `mock_data` para `aws_availability_zones` (a lista viria vazia e o `slice` do módulo `rede` quebraria), `aws_caller_identity` e `aws_region`; no teste, `override_data` para `aws_vpc` e `aws_nat_gateway`.
- Fontes lidas: provedor AWS 6.73.0 (páginas de `aws_s3_bucket` e `aws_s3_bucket_object_lock_configuration`, via MCP do Terraform) e a página de mocking do `terraform test`.
- Gates (Terraform 1.17.0, provedor 6.73.0, sem credencial): `fmt -check -recursive`, `init -backend=false`, `validate` e `terraform test` verdes nos dois ambientes; `gate_citacoes.py` e `impacto.py` sobre o tópico sem achados.
- 2026-11-16, desvio: a issue filha #125 foi fechada e o escopo dela entra neste PR B por decisão do desenvolvedor (o PR passa do limite de 10 arquivos, aceito por ele). Entram: ADR 0016 revisão 1.3, ADR 0018 (região us-east-2), seção 10 do plano global (versão 1.4, com o link da ADR 0018), linha 31 do tópico corrigida, e a regra da issue filha de documentação na skill `cod-implementation-workflow` e no `plan/prompt.md`. Substitui: a entrega separada pela #125. O `grep -rn "São Paulo\|sa-east-1" plan/` não deixa mais afirmação de região para a infraestrutura que contradiga a ADR 0018.
- `terraform plan` real da produção, rodado pelo desenvolvedor em 2026-11-16 (us-east-2, `-out=plano.tfplan`, sem erro): 30 a criar, 0 a mudar, 0 a destruir. Os três buckets saem como esperado: bruta e mês fechado com `object_lock_enabled = true`, versionamento `Enabled` e retenção `GOVERNANCE` de 5 anos, sem `force_destroy`; entrada com `object_lock_enabled = false` e expiração de 7 dias; os três com bloqueio de acesso público. Rede (VPC `10.0.0.0/16`, sub-rede pública `10.0.0.0/24` em us-east-2a, privadas `10.0.10.0/24` e `10.0.11.0/24` em us-east-2a e us-east-2b, NAT com EIP, endpoint de gateway do S3, security group sem entrada), dois segredos (`prod-dbt-chave` e `prod-airflow-banco-senha`, janela de 7 dias) e dois grupos de log (`prod-airflow` e `prod-tarefas`, 1827 dias) também batem. O número da conta fica fora do registro. Falta o `plan` do teste, que só roda depois do `apply` da produção.
- Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`. Fmt, `validate`, `terraform test` nos dois ambientes, `gate_citacoes.py`, links offline e `impacto.py` verdes na extração. Dois achados:
  - Médio: checkbox da T2 marcado sem o `plan` real lido. Tratado: o `plan` real da produção está registrado acima. O do teste segue pendente.
  - Baixo: os 30 dias de retenção do log do teste não têm documento dono (a ADR 0012 e o design de segurança só fixam 1827 dias). Resolvido por decisão do desenvolvedor, registrada aqui: a retenção do log do ambiente de teste é de 30 dias (`infra/envs/teste/main.tf`), e este diário é o registro do valor.
  - Decisão questionável, fora da contagem: o teste tem três buckets simples, e o documento de ambientes fala em "bucket de teste" no singular para bruta e mês fechado.

- Segunda revisão cega (parte de documentação): gates verdes e três achados. Tratados: a ADR 0018 marca como inferência 🧭 que a trilha CMN 4.893 não se aplica ao portfólio, e o diário corrigido. Em aberto: `plan/metodologia.md:71` ainda diz "no mesmo PR" para a correção de decisão trocada, contra a regra nova da skill e do `plan/prompt.md`.

## Decisões que viraram ADR ou correção
- Faixa do Terraform `~> 1.17.0` e fechamento do ponto do `use_lockfile`: [ADR 0016, versão](../../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), revista neste PR (revisão 1.3), por decisão registrada em Desvios.
- Região us-east-2 como adaptação de portfólio: [ADR 0018](../../../docs/decisions/0018-fixar-us-east-2-como-regiao-da-etapa-0-no-portfolio.md#decisão), escrita neste PR, e a [seção 10 do plano global](../../plano-global.md#execucao-do-portfolio).
