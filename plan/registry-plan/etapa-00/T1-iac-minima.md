# Épico T1: Decidir a IaC mínima da v1

Etapa: 00. Tarefa: T1. Issue-mãe: nenhuma, etapa fechada antes do formato novo. Data de abertura: 2026-11-09.
Estado: concluído em 2026-11-09.

## Desvios
- Nenhum.

## Issue #97: decidir a IaC mínima da v1

Data de abertura: 2026-11-09.

### Plano aprovado
- ADR 0016 em `docs/decisions/` (formato do `TEMPLATE.md`): Terraform como IaC mínima da v1, com as opções descartadas (OpenTofu, AWS CDK em Python, Pulumi em Python, roteiro com AWS CLI/boto3, CDKTF) e a estrutura do código.
- Decisões de design: `envs/prod` e `envs/teste` com `modules/` comuns e um estado por ambiente (VPC e NAT no estado da produção, o teste os acha por data source com tag); `required_version ~> 1.10.0` com `.terraform.lock.hcl` versionado; `prevent_destroy` e `force_destroy = false` só nos buckets bruta e mês fechado de produção; `terraform test` coberto por "testes de código" da seção 5.2 das guidelines, sem editá-la; bucket de estado criado por roteiro versionado e reexecutável; papel OIDC e workflow de deploy fora, em issue própria.
- Prova: `terraform plan` real lido pelo desenvolvedor e `terraform test` com `mock_provider` e `command = plan` rodado pela IA no gate local e na CI.
- Zero drift: `pontos-em-aberto.md` (9.1), `ambientes-operacao-e-recuperacao.md` (4.1 e 5.2), `etapa-00-base-e-esqueleto.md` (hoje `plan/topics.md`; componentes, escopo, T1 e T2) e `plano-global.md` (linhas 83 e 120) passam a apontar para a ADR 0016.
- Verificação: `python3 scripts/impacto.py` nos alvos, `grep -rn` em `plan/`, gates de links e de citações, e revisão cruzada com o pedido padrão de `docs/referencias-cruzadas.md`.
- Nada é criado na AWS e a IA não faz commit nem PR.

### Desvios
- Nenhum até agora.

### Evidência da revisão
Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`: sem achados.

### Decisões que viraram ADR ou correção
- Terraform como IaC mínima da v1: [ADR 0016](../../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão).
