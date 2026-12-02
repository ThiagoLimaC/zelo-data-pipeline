# Issue 207: chore: ajustar as skills e as regras de processo achadas na #199

Etapa: 00. Tarefa: sem tarefa `T#` (manutenção de processo). Data de abertura: 2026-12-01.

## Plano aprovado
Um PR, Effort low. Nada em `docs/` muda.
- `.claude/skills/cod-implementation-workflow/SKILL.md`: Etapa 1, nível 2, passa a exigir as engineering guidelines inteiras e os `docs/` da task antes da primeira pergunta; Etapa 4 ganha a política "sem número de issue no código nem em comentário"; Etapa 6, bloco 3, ganha o item verificável equivalente; nova seção de lista de tarefas (`update_plan` com `{"advance": true}` a cada etapa concluída e `wrap_up` ao fim).
- `plan/prompt.md` (1.6): seção 2 inclui guidelines e `docs/` da task; passo 3 aponta para o novo item.
- `CLAUDE.md`: uma linha em "Ao abrir uma sessão de issue" e uma em "Ao escrever código".
- `terraform/envs/{homologacao,prod}/main.tf`: sai `(issue 199)` do comentário do módulo `ecr`.

## Decisões
- **Causa da lista de tarefas parada: a sessão, não a ferramenta.** Nos transcripts da #199, o design só tinha a lista inicial, o PR A teve 1 `advance`, e o PR B teve 1 `advance` e 1 `done`/`start`. A skill passa a exigir `advance` a cada etapa. Sem feedback à Anthropic.
- **Sem gate para número de issue no código.** Um `grep` de `#N` dá falso positivo em URL e em hash, e o gate exigiria uma issue `update_docs` para a tabela da seção 5.2 das engineering guidelines. A regra fica na política da Etapa 4 da skill e no item verificável da revisão.
- **Design lê a documentação antes de perguntar.** Guidelines inteiras e os `docs/` da task, sempre.

## Desvios
Nenhum.

## Evidência da revisão
Subagente de contexto novo. Sem achado de severidade alta. `gate_citacoes`, links (lychee offline), pytest (335), ruff, `terraform test` (prod 15 e homologação 18) e `impacto.py` (âncoras `leitura-obrigatoria` e `fluxo-da-tarefa` intactas) passam. `terraform fmt -check` só aponta `envs/snowflake/terraform.tfvars`, que este PR não toca.
- Média: a linha nova do `CLAUDE.md` citava a skill por link sem âncora. Tratado: passou a apontar `plan/prompt.md#fluxo-da-tarefa`.
- Baixa: o item 7 da seção 2 do `plan/prompt.md` deixava "e só eles" ambíguo. Tratado: dividido em itens 7 (guidelines) e 8 (`docs/` do Rastro).
- Baixa, não tratado: a seção "Lista de tarefas" fica fora da numeração das etapas (vale para a sessão toda, de propósito).

## Decisões que viraram ADR ou correção
Nenhuma.
