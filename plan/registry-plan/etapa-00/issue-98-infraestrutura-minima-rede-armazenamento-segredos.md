# Issue 98: adicionar infraestrutura mínima de rede, armazenamento e segredos

Etapa: 00. Tarefa: T2. Data de abertura: 2026-11-16.

## Plano aprovado
- Três PRs: A e B de código, empilhados, e C de documentação (issue filha #125), que leva `Closes #125` e `Closes #98`. PR A (este): `.gitignore`, roteiro `scripts/bootstrap-estado.sh`, módulos `rede`, `segredos` e `observabilidade` e `envs/prod` com o `.terraform.lock.hcl` (linux_amd64 e darwin_arm64). PR B: módulos de bucket, `terraform test` por ambiente, `envs/teste` e o checkbox da T2.
- Decisões: região us-east-2 fixa; segredos vazios (`dbt-chave` e `airflow-banco-senha`), sem valor no código nem no estado; CloudWatch só com os grupos `airflow` e `tarefas` (retenção de 1827 dias em produção, premissa 🧭); estado em `zelo-tfstate-<conta>`, criado pelo roteiro.
- Gate local no sandbox, sem credencial: `terraform fmt -check -recursive`, `init -backend=false` e `validate`; gates de citações e de links; `python3 scripts/impacto.py`.
- O desenvolvedor roda o roteiro do estado, o `init -backend-config`, o `plan` e o `apply`.

## Desvios
- 2026-11-16: toda mudança em `docs/` sai deste PR e vai para uma issue de documentação filha da #98: a revisão 1.3 da ADR 0016 (faixa `~> 1.17.0`), a seção 10 do plano global (região us-east-2), a linha 31 do tópico da etapa 0 e uma ADR nova sobre a região. Motivo: correção em `docs/` pede issue de documentação, e com elas o PR passaria de 10 arquivos. Substitui: as edições de `docs/` e do plano global que o plano previa no PR A. Até o merge da filha (#125, que vem depois do PR B), a ADR 0016 na `main` ainda diz `~> 1.10.0`.

- 2026-11-16: o módulo `rede` ganha a variável `nat_ligado`, e `envs/prod` a expõe com padrão `false`. Com ela desligada, o NAT e a rota de saída somem, e o endereço IPv4 fica alocado para o IP não mudar. Motivo: o NAT cobra por hora e o projeto é de portfólio, então a infraestrutura só liga quando em uso, e o resto não se destrói por causa do Object Lock. Substitui: a rota de saída inline, que passa a ser o recurso `aws_route.privada_saida`. O `envs/teste` do PR B ainda procura o NAT da produção por tag, então com o NAT desligado o `plan` do teste falha até ele ganhar a mesma chave. Ajuste do PR B pendente.

## Evidência da revisão
Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`, sobre a árvore de trabalho. Gates: `terraform fmt -check`, `init -backend=false` e `validate` (Terraform 1.17.0, provedor AWS 6.73.0), `gate_citacoes.py` e links offline, todos verdes. Quatro achados, três tratados no PR:
- Médio: segredos e grupos de log usavam `prod/...` contra o prefixo `prod-` da ADR 0016. Corrigido para `<ambiente>-<nome>`.
- Médio-baixo: o roteiro do estado mascarava erro do `head-bucket` e não fixava a região. Corrigido (região exportada, só o 404 cria o bucket).
- Baixo: o roteiro estava sem permissão de execução. Corrigido.
- Baixo: `plan/topicos/etapa-00-base-e-esqueleto.md` ainda diz "VPC única em São Paulo". Vai para a issue de documentação filha.
Decisão questionável, sem contar como defeito: a região us-east-2 foi registrada na seção 10 do plano global, e a ADR 0004 pede ADR própria para serviço fora do Brasil. A ADR nova vai para a issue de documentação filha.
O roteiro do estado passou por `bash -n` e por `shellcheck`, sem avisos.

## Decisões que viraram ADR ou correção
- Faixa do Terraform `~> 1.17.0` e fechamento do ponto do `use_lockfile`: [ADR 0016, versão](../../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), a ser revista na issue de documentação filha.
- Região us-east-2 como adaptação de portfólio: [plano global, seção 10](../../plano-global.md#execucao-do-portfolio), a ser escrita na issue de documentação filha.
