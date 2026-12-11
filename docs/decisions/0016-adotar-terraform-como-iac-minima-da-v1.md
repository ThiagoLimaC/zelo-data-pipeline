---
Status: Em vigor
Versão: 1.9
Atualizado em: 2026-12-10
---

# 0016. Adotar o Terraform como infraestrutura como código mínima da v1

## Contexto e problema

O design trata a infraestrutura como código (IaC) como evolução da v2 ([pontos em aberto da infraestrutura](../design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto)). A etapa 0 do plano, porém, precisa de rede, buckets, Secrets Manager e CloudWatch reproduzíveis na AWS, e o desenvolvedor aplica o que a IA escreve ([matriz de ação por ambiente](../design/engineering-guidelines.md#limites-da-ia)). A pergunta é qual ferramenta registra essa infraestrutura da v1, em estrutura mínima, e como se prova que o código está certo sem criar nada na AWS.

O enquadramento é este: o código é o registro versionado do que a linha de comando da AWS (AWS CLI) faria à mão, e não uma plataforma de infraestrutura. O Snowflake também entra na IaC: é um fornecedor fora da AWS, com banco, warehouse, usuário e papéis próprios que o provedor AWS não cobre, e por isso tem provedor, raiz e estado próprios (ver "Snowflake" na decisão). Fica de fora o ambiente de homologação efêmero e o resto da IaC da v2, e qualquer recurso fora da lista das tarefas da etapa 0 que usam a IaC. O papel de acesso por OIDC da CI entra nesta decisão como raiz própria de IaC (ver "Papel da CI"), e a mecânica do deploy e da promoção é do [documento de ambientes](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao). Fica de fora aplicar o Terraform pela CI.

## Forças da decisão

- Uma pessoa opera o pipeline ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e o desenvolvedor nunca usou Terraform: o aprendizado entra na issue, em escopo mínimo.
- Os dois ambientes, produção e homologação, vivem na mesma conta, separados por prefixo de nome (`prod-` e `homologacao-`) e por bucket próprio ([ambientes](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes)). A homologação já depende do NAT da produção.
- A camada bruta e o mês fechado têm Object Lock em governança nos dois ambientes: 5 anos em produção e retenção curta em dias na homologação, para o teste real do fluxo não prender o bucket por 5 anos. Os dois ambientes têm versionamento e os mesmos buckets travados. O modo governança pode ser contornado por permissão específica ([proteção do que não se refaz](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#protecao-do-que-nao-se-refaz)).
- Os gates de código rodam local, pela IA, e na CI, e o de testes de código bloqueia o merge ([gates](../design/engineering-guidelines.md#gates) e [onde os gates rodam](../design/engineering-guidelines.md#onde-os-gates-rodam)). As guidelines não citam ferramenta de IaC.
- Na nuvem do projeto a IA age nos termos da [matriz de ação por ambiente](../design/engineering-guidelines.md#limites-da-ia): escreve o código, roda o que não precisa de credencial e, na homologação, roda o que precisa com a credencial de escrita só dela. O `terraform apply` segue do desenvolvedor, que lê o `plan` e aprova cada ação.
- A reexecução do mesmo código dá o mesmo resultado ([determinismo e idempotência](../design/engineering-guidelines.md#regra-determinismo-idempotencia)).

## Opções consideradas

- **Opção 1: Terraform.** Linguagem declarativa (HCL), estado em bucket S3 e um comando de teste próprio (`terraform test`) que, com provedor simulado (`mock_provider`), roda sem credenciais da nuvem ([HashiCorp, mocking](https://developer.hashicorp.com/terraform/language/tests/mocking), lida direto). Ganha: o `plan` mostra a diferença antes de aplicar, e o teste simulado cabe no gate local e na CI. Custa: licença BSL 1.1, que permite uso interno ([HashiCorp, BSL](https://www.hashicorp.com/en/bsl), lida direto), e a linguagem HCL, nova para o desenvolvedor.
- **Opção 2: OpenTofu.** Derivado do Terraform, sob MPL 2.0 ([licença do OpenTofu](https://github.com/opentofu/opentofu/blob/main/LICENSE), lida direto). Ganha: licença aberta. Custa: o ecossistema de documentação e exemplos que o projeto leria é o do Terraform, e a compatibilidade de `terraform test` e de `mock_provider` não foi lida 🧭.
- **Opção 3: AWS CDK em Python.** Infraestrutura em Python que gera modelos do CloudFormation 🧭. Ganha: a mesma linguagem do pipeline. Custa: depende do CloudFormation e de um passo de preparação da conta (bootstrap) 🧭, e o teste de lógica de infraestrutura é código Python a manter, sem o ganho do `plan` legível.
- **Opção 4: Pulumi em Python.** Infraestrutura em Python com estado próprio 🧭. Ganha: a mesma linguagem do pipeline. Custa: estado em serviço do fornecedor ou em bucket, e mais uma ferramenta fora das usadas no projeto.
- **Opção 5: roteiro com AWS CLI ou boto3.** Comandos imperativos versionados. Ganha: sem ferramenta nova. Custa: não há `plan`, a reexecução depende de cada comando ser idempotente, e o registro do estado desejado vira código a escrever à mão.
- **Opção 6: CDKTF.** Terraform escrito em linguagem de programação. Fica fora: o projeto foi arquivado em 2025-12-10 (resultado de busca 🧭, sem página oficial lida).

## Decisão

Opção escolhida: "Opção 1", porque é a que dá o `plan` legível antes de aplicar e o teste sem credencial para o gate local e a CI, com a licença permitindo o uso interno do projeto. A estrutura é mínima:

- **Layout do código.** Pastas `envs/prod`, `envs/homologacao`, `envs/snowflake` e `envs/ci`, com módulos comuns em `modules/`, e um estado por raiz: um por ambiente da AWS, um do Snowflake e um da CI. A VPC e o NAT ficam no estado da produção, e a homologação os encontra por `data source` com filtro de tag, sem ler o estado da produção. Descartados: um terceiro estado só da rede, uma raiz única com `-var-file` e `-backend-config`, e workspaces (esses não foram lidos).
- **Estado.** Em bucket S3, com uma chave por raiz no mesmo bucket (a do Snowflake é `snowflake/terraform.tfstate`). O bucket nasce de um roteiro versionado e reexecutável, que cria o bucket, liga o versionamento (que a HashiCorp recomenda para recuperar o estado, [backend S3](https://developer.hashicorp.com/terraform/language/backend/s3), lida direto) e o bloqueio de acesso público. A criptografia padrão do S3 já vale para bucket novo ([AWS, criptografia padrão](https://docs.aws.amazon.com/AmazonS3/latest/userguide/default-encryption-faq.html), lida direto), então o roteiro não a configura. O bootstrap do bucket em Terraform fica para a v2.
- **Versão.** `required_version` em faixa estreita (`~> 1.17.0`) e `.terraform.lock.hcl` versionado, para que o `plan` que o desenvolvedor lê seja o mesmo da CI. A faixa sobe da 1.10 porque a 1.17 é a série atual e o desenvolvedor a adotou. O trancamento do estado por arquivo no S3 (`use_lockfile`) entrou na 1.10.0 e é estável desde a 1.11.0, e a faixa 1.17 o cobre ([HashiCorp, changelog da 1.11](https://github.com/hashicorp/terraform/blob/v1.11/CHANGELOG.md), lido direto). Descartados: só um piso (`>= 1.17`), e piso no código com versão exata só na CI.
- **Snowflake.** Raiz própria `envs/snowflake`, com o provedor `snowflakedb/snowflake` na série 2.23.0 (`~> 2.23.0`) e o estado em `snowflake/terraform.tfstate`. A raiz cria o banco, o warehouse, o usuário de serviço do dbt e os papéis de produção e de homologação pelo mesmo módulo, e os nomes desses objetos estão nos documentos donos: os [esquemas](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#nomes-dos-esquemas), os [papéis e o usuário do dbt](../design/security-design/acesso-segredos-e-logs.md#papeis-e-usuario-do-snowflake) e o [banco e o warehouse](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#nomes-do-banco-e-do-warehouse). A credencial de bootstrap, que cria esses objetos, é um par de chaves (autenticador `SNOWFLAKE_JWT`) e entra só por variável de ambiente (`SNOWFLAKE_PRIVATE_KEY` e `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE`), nunca por arquivo nem no código. O provedor aceita esse tipo e essas variáveis ([provedor `snowflakedb/snowflake` 2.23.0, página de configuração](https://github.com/snowflakedb/terraform-provider-snowflake/blob/v2.23.0/docs/index.md), lida direto em parte). O `terraform test` com `mock_provider` vale para essa raiz como para as da AWS. A conta, as chaves e o `apply` são do desenvolvedor.
- **Trava dos buckets.** `lifecycle { prevent_destroy = true }` e `force_destroy = false` nos buckets da camada bruta e do mês fechado de produção e de homologação, porque o Object Lock em governança pode ser contornado. O bucket de entrada não ganha a trava. Por isso desfazer a homologação é passo manual do dono da conta: contornar a governança e retirar o `prevent_destroy`. O módulo do bucket travado aceita a retenção padrão em anos ou em dias, nunca nos dois.
- **Prova.** Dois testes com papéis diferentes. O `terraform plan` real, com credenciais, é rodado e lido pelo desenvolvedor. O `terraform test` com `mock_provider` e `command = plan` confere a configuração (Object Lock em governança, versionamento e retenção nos buckets da bruta e do mês fechado de produção e de homologação, e não no de entrada) sem credenciais, no Terraform 1.7 ou mais novo (lido direto, [testes](https://developer.hashicorp.com/terraform/language/tests) e [mocking](https://developer.hashicorp.com/terraform/language/tests/mocking)). A IA o roda no gate local, e a CI o roda no PR. Ele é teste de código e fica coberto pelo gate "testes de código" da [seção de gates](../design/engineering-guidelines.md#gates), sem linha nova na tabela.
- **Papel da CI.** Raiz própria `envs/ci`, com o estado `ci/terraform.tfstate`, que não lê outros estados: os ARNs dos repositórios do ECR entram por nome. A raiz cria o provedor OIDC do GitHub e dois papéis, `zelo-ci-homologacao` e `zelo-ci-producao`. Cada papel só tem ações de ECR nos repositórios do prefixo do seu ambiente (a produção também lê os da homologação, para copiar o mesmo digest), sem ECS, IAM nem Terraform, e o `*` só vale para o token de login do ECR, que a AWS não escopa. A condição de confiança de cada papel exige o `aud` `sts.amazonaws.com` e um `sub` com o prefixo imutável do repositório (`repo:<dono>@<id>/<repositório>@<id>`): o da homologação termina em `ref:refs/heads/main`, e o da produção, em `ref:refs/tags/producao-*`. O formato do `sub` e o prefixo imutável, padrão dos repositórios criados depois de 2026-07-15, vêm da [referência de OIDC do GitHub](https://docs.github.com/en/actions/reference/security/oidc) e da [página de OIDC na AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws), lidas direto. A produção se aprova por tag porque o plano Free só configura environments em repositório público ([GitHub, environments](https://docs.github.com/en/actions/how-tos/managing-workflow-runs-and-deployments/managing-deployments/managing-environments-for-deployment), lida direto) e o repositório é privado. Quando ele ficar público, só mudam a condição de confiança e o gatilho. O deploy é só de ECR: a CI envia imagens, e o Terraform segue dono das task definitions e dos serviços. A mecânica do envio e da promoção está no [documento de ambientes](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao).
- **CI.** Nesta decisão, roda o `terraform test` e não aplica nada. O job `terraform` do workflow `ci` o roda em seis diretórios, sem credencial e sem backend: os módulos `bucket-travado` e `fluxo` e as raízes `envs/prod`, `envs/homologacao`, `envs/snowflake` e `envs/ci`. Aplicar o Terraform pela CI fica como evolução fora desta decisão: pediria um papel de escrita amplo e só entraria com um limite máximo de permissões (permissions boundary). O gatilho de revisão abaixo registra isso.

## Consequências

### Positivas

- O estado desejado da infraestrutura da v1 fica versionado, e o `plan` mostra a diferença antes de qualquer aplicação.
- O mesmo `terraform test` roda local e na CI sem credencial, e a IA o executa dentro da [matriz de ação por ambiente](../design/engineering-guidelines.md#limites-da-ia).
- A separação em quatro estados com módulos comuns respeita um estado por raiz sem duplicar o código dos recursos, e o Snowflake muda sem tocar no estado da AWS.
- A trava de destruição protege no código o que o Object Lock protege no S3.

### Negativas

- A licença BSL 1.1 é restritiva para uso comercial concorrente, e o projeto só a cumpre enquanto usa o Terraform internamente.
- Fixar `~> 1.17.0` prende o projeto a uma série e exige subir a faixa de propósito, com revisão do `plan`.
- O `mock_provider` não prova que o provedor real aceita a configuração: só o `plan` real, lido pelo desenvolvedor, prova isso.
- O desenvolvedor aprende HCL dentro desta issue, e o bucket de estado nasce por roteiro fora do Terraform.
- A homologação herda o NAT da produção por `data source`, então a ordem de criação (produção antes da homologação) é parte do procedimento.

## Mais informações

**Revisão 1.7 (2026-12-03).** O papel de acesso por OIDC e o deploy da CI entram na decisão: raiz `envs/ci` com o estado `ci/terraform.tfstate` (o layout passa a quatro estados), provedor OIDC e dois papéis só de ECR, um por ambiente, e o job `terraform` da CI passa a rodar seis diretórios. Aplicar o Terraform pela CI, com permissions boundary, fica como evolução fora da decisão, com gatilho de revisão próprio. Os fatos vêm do diário da implementação e das páginas do GitHub citadas em "Papel da CI", lidas direto. A decisão sobre a ferramenta não mudou.

**Revisão 1.6 (2026-12-01).** A homologação passa a espelhar a produção: Object Lock em governança com retenção em dias, versionamento e os mesmos buckets travados (com `prevent_destroy` e `force_destroy = false`), e o `terraform test` dos diretórios roda no job `terraform` da CI. A decisão sobre a ferramenta não mudou.

**Revisão 1.5 (2026-11-27).** O estado do Terraform passa a guardar duas chaves de acesso por ambiente, as dos usuários IAM que o Snowflake usa nos stages, e o acesso ao bucket de estado vira acesso a elas ([ADR 0020](./0020-acessar-o-s3-do-snowflake-por-chave-de-acesso.md)). A decisão sobre a ferramenta e a estrutura do código não mudou.

**Revisão 1.4 (2026-11-18).** O Snowflake entra na IaC, em raiz própria `envs/snowflake`, com o provedor `snowflakedb/snowflake` 2.23.0, o estado `snowflake/terraform.tfstate` e a credencial de bootstrap, um par de chaves, só por variável de ambiente. O layout ganha a raiz e o estado do Snowflake, e o ponto em aberto "Snowflake na IaC" se fecha. Os fatos vêm do diário da implementação e da página de configuração do provedor 2.23.0, lida na implementação. A decisão sobre a ferramenta não mudou. A revisão 1.2 deixava o Snowflake de fora porque o provedor não tinha sido lido, e a implementação o leu.

**Revisão 1.3 (2026-11-16).** A faixa de versão do Terraform sobe de `~> 1.10.0` para `~> 1.17.0`, e o ponto em aberto da versão do `use_lockfile` se fecha pelo changelog (entrou na 1.10.0, estável na 1.11.0). A decisão sobre a ferramenta e a estrutura do código não mudou. O changelog da 1.15 à 1.17 não traz mudança que quebre o `terraform test` com `mock_provider`, e a `override_during` vem da 1.11.0.

**Revisão 1.2 (2026-11-13).** O escopo passa a deixar de fora o Snowflake, e o ponto em aberto do provedor passa a ser o do Snowflake. A decisão sobre a ferramenta e a estrutura do código não mudou.

**Revisão 1.1 (2026-11-09).** O papel de acesso por OIDC e o workflow de deploy da CI deixaram de ficar sem tarefa definida e passaram a ser a T8 da etapa 0 do plano, porque a etapa 1 fica inviável sem a CI fazer o deploy. A decisão sobre a ferramenta e a estrutura do código não mudou. A ADR foi reescrita no lugar porque a decisão ainda não foi implementada, e o desenho do papel e do workflow fica para a rodada de design da T8.

Pontos em aberto, sem bloqueio para a etapa 0:

- **Provedor AWS na 1.17.** A página do provedor (versão 6.73.0) não declara versão mínima do Terraform, e a compatibilidade com a 1.17 não foi lida como afirmação 🧭. O `terraform init` e o `terraform test` na implementação da T2 a confirmam.

Gatilhos de revisão: uma mudança de licença do Terraform que torne o uso inviável (reabre a opção 2), a v2 precisar do ambiente de homologação efêmero (revisar o layout em quatro estados), a CI precisar aplicar o Terraform (rever o papel de escrita e a permissions boundary) e o `plan` real divergir do `terraform test` por falha de provedor (reforçar o teste).
