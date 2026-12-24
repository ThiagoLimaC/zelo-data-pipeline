---
Status: Em vigor
Versão: 1.4
Atualizado em: 2026-12-23
---

# 0020. Acessar o S3 a partir do Snowflake por chave de acesso de usuário IAM

## Contexto e problema

O Snowflake lê a camada bruta e os rejeitados no S3 por tabela externa ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)) e grava o mês fechado no bucket final por `COPY INTO <location>` ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). Nos dois casos ele precisa de uma credencial da AWS, entregue por um stage externo. A forma usual é a integração de storage: um papel IAM que o usuário IAM do próprio Snowflake assume, sem credencial guardada. A implementação começou por ela. A pergunta é: com que credencial o Snowflake acessa o S3, já que a integração não funcionou?

No teste real em produção, o `AssumeRole` do Snowflake foi negado nos três papéis criados (leitura de produção, escrita de produção e leitura de teste). Quatro verificações não mudaram o resultado:

- a trust policy foi conferida contra o `DESC INTEGRATION`;
- o papel foi recriado;
- a condição do ID externo foi retirada num teste;
- a região do STS foi posta em `ENABLED_BY_DEFAULT`.

A mensagem de erro não cita SCP nem RCP (é uma negação implícita), e a conta de membro não lista as políticas da organização. A causa, do lado do Snowflake ou de uma política da organização, não foi isolada 🧭.

## Forças da decisão

- O fluxo de ponta a ponta precisa rodar no ambiente real, e o `AssumeRole` negado parou a primeira rodada na tarefa de medição da qualidade.
- Uma pessoa opera o pipeline ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), então a decisão não pode depender de um diagnóstico de política da organização que a conta de membro não enxerga.
- As credenciais têm acesso mínimo e, quando possível, vida curta ([segurança, seção 8.1](../design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)). A chave de acesso fere o "vida curta", então o escopo precisa ser o menor possível.
- O mês fechado é imutável por Object Lock, e a credencial de escrita do Snowflake não pode contornar nem estender essa trava ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).
- Na nuvem do projeto a IA age nos termos da [matriz de ação por ambiente](../design/engineering-guidelines.md#limites-da-ia), e a aplicação da infraestrutura é do desenvolvedor, que lê o `plan` e aprova cada ação.

## Opções consideradas

- **Opção 1: chave de acesso de um usuário IAM por função, no stage externo.** O Snowflake usa a chave pelo bloco `credentials` do stage. Ganha: funciona no ambiente real, e o escopo se limita por política do usuário. Custa: a chave é de longa duração, fica no estado do Terraform e fora do Secrets Manager.
- **Opção 2: integração de storage com papel IAM.** É a forma preferida: sem credencial guardada, com vida curta. Está descartada por ora porque o `AssumeRole` foi negado nos três papéis e a causa não foi isolada 🧭.
- **Opção 3: mudar o plano da AWS.** Se a negação vier de uma política da organização, sair dela pode liberar a integração. A mudança de plano é decisão do desenvolvedor, que não a tomou. Fica descartada porque o desenvolvedor não vai mudar o plano, e porque a causa nem foi provada.
- **Opção 4: conta nova do Snowflake na região dos buckets.** Se a negação vier do lado do Snowflake, uma conta nova poderia evitá-la. Não foi testada, e refazer o ambiente (stages, tabelas externas, usuários e papéis) é custo certo para um ganho que a causa não isolada não garante 🧭.

## Decisão

Opção escolhida: "Opção 1", porque é a única das que funcionam hoje no ambiente real, com o escopo da credencial fechado por política de usuário. O desenvolvedor aceitou o risco da chave de longa duração.

- **Um usuário por função e por ambiente.** `zelo-<ambiente>-snowflake-leitura` e `zelo-<ambiente>-snowflake-escrita`, criados pelos módulos `leitura-snowflake` e `escrita-snowflake` do Terraform, cada um com política própria e uma chave de acesso.
- <a name="pastas-de-leitura"></a>**Leitura só das pastas dos datasets.** O usuário de leitura lê os buckets da bruta e dos rejeitados, só nos prefixos `dlt/` (o sintético) e `source1/`, que são os mesmos dos stages e das tabelas externas. A lista é fixa no módulo `leitura-snowflake`, e uma source nova acrescenta a pasta nele. Declarar o dataset no contrato ODCS, para a lista derivar dos contratos, fica em aberto 🧭. O usuário recebe `s3:GetObject` e `s3:GetObjectVersion`, porque os buckets são versionados e a documentação do Snowflake lista as duas ações para esse caso, `s3:ListBucket` com condição de prefixo e `s3:GetBucketLocation` sem a condição, que a negaria.
- **Escrita só no bucket do mês fechado.** O usuário de escrita recebe `s3:PutObject` e `s3:DeleteObject` no bucket do mês fechado, mais `s3:ListBucket` e `s3:GetBucketLocation`. Uma negação explícita barra a gravação e a exclusão em `metadados/*`: os metadados são do pipeline, e uma versão nova sem trava esconderia o arquivo travado. Sem `s3:DeleteObjectVersion` e sem as permissões de retenção, ele não apaga versão alguma, e num bucket versionado o `DeleteObject` só põe uma marca de exclusão.
- **Onde a chave vive.** A chave fica no estado do Terraform, num bucket privado e criptografado, fora do repositório. As raízes `prod` e `homologacao` da AWS a expõem no output sensível `chaves_snowflake`, e a raiz do Snowflake a lê do estado por `terraform_remote_state` e a entrega ao stage. O provedor do Snowflake não lê a chave de volta: trocar a chave exige mudar a variável. A ordem do `apply` é as raízes da AWS, que criam usuários e chaves, e depois a do Snowflake.

## Consequências

### Positivas

- O stage externo funciona nos dois ambientes, e o teste real em produção passou nas cinco tarefas depois da troca.
- O escopo de cada chave é o mínimo da função: a leitura não vê além de `dlt/` e `source1/`, e a escrita não alcança `metadados/` nem apaga versão.
- Voltar à integração de storage, quando ela funcionar, troca o stage e os dois módulos de infraestrutura, sem tocar na regra de negócio ([ADR 0019](./0019-organizar-o-codigo-em-dominio-portas-e-adaptadores.md)).

### Negativas

- A chave de acesso não expira e não tem rotação automática. Quem lê o estado do Terraform lê as duas chaves de cada ambiente, então o acesso ao bucket de estado passa a ser acesso a elas ([ADR 0016](./0016-adotar-terraform-como-iac-minima-da-v1.md)).
- As chaves ficam fora do Secrets Manager, uma exceção aos itens 2 e 3 da [seção 8.1 do security design](../design/security-design/acesso-segredos-e-logs.md#chave-de-acesso-snowflake-s3).
- O que torna a integração negada continua sem diagnóstico 🧭: a decisão resolve o sintoma, e não a causa.

## Mais informações

- Fontes: o desvio de 2026-11-25 do [registro do plano do fluxo sintético](../../plan/registry-plan/etapa-00/T5-fluxo-sintetico.md), que traz as quatro verificações e o resultado do teste real, e os módulos `terraform/modules/leitura-snowflake` e `terraform/modules/escrita-snowflake`. A forma usual do stage por integração de storage vem da documentação do Snowflake, que não foi relida ao escrever esta ADR 🧭.
- Gatilhos de revisão: a causa do `AssumeRole` negado ser isolada e removida (por mudança do plano da AWS, por conta nova ou por correção do lado do Snowflake), caso em que a integração volta e uma ADR nova deprecia esta; a Controladoria ou Compliance exigirem credencial de vida curta; e o vazamento de uma das chaves, que obriga a trocá-la e reabre o escopo.
- Revisão de 2026-12-23 (versão 1.4): o usuário de leitura passa a ler também `source1/`, e o caminho dos módulos é corrigido. A decisão sobre a credencial não mudou.
