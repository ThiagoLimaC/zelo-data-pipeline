# Issue 105: incluir a T8 (OIDC e deploy da CI) na etapa 0

Etapa: 00. Tarefa: T8 (inclusão). Data de abertura: 2026-11-09.

## Plano aprovado
- Tópico da etapa 0 (v1.2): T8 ao fim da lista, com Pronto e Rastro; critério novo em "Pronto da etapa"; linha nova em "Componentes".
- ADR 0016 (v1.1), reescrita no lugar: o papel OIDC e o workflow de deploy passam a ser a T8, sem definir o conteúdo deles; revisão registrada em "Mais informações".
- Ambientes e operação (5.2): "issue própria" vira a T8.
- Plano global: justificativa do prazo com oito tarefas, folga de um dia e hipótese a medir; "Plano da etapa 0" cita a T8. Período mantido, de 2026-11-09 a 2026-11-20.
- Sem mudança: o security design (8.1) e a metodologia.
- Verificação: `python3 scripts/impacto.py` nos alvos alterados, `grep -rn` em `plan/`, gates de links e de citações e revisão cega com o pedido padrão de `docs/referencias-cruzadas.md`.
- Nada é criado na AWS e a IA não faz commit nem PR.

## Desvios
- 2026-11-09: a T8 (papel OIDC e workflow de deploy da CI) entra na lista da etapa 0, que era imutável. Muda o "Pronto da etapa" e aciona o disjuntor da metodologia. Motivo: a etapa 1 fica inviável sem a CI fazer o deploy, e a ADR 0016 deixava o workflow como issue própria. Substitui: nenhuma tarefa (inclusão ao fim da lista; a T8 executa depois da T4). A sessão curta de design exigida é a desta issue.

## Evidência da revisão
Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`. Um achado, corrigido: o tópico repetia o motivo do desvio, que a metodologia manda registrar só no diário; o trecho foi removido do tópico. Limite da leitura: o subagente não teve acesso ao corpo da issue (sem autenticação no sandbox) e tomou os critérios do `01-intencao.md` e do `02-design.md`. Decisão questionável, só para registro: a T8 fica depois da T7, que registra o tempo da etapa, e o texto não diz que a T7 espera a T8.

## Decisões que viraram ADR ou correção
- Papel OIDC e workflow de deploy como T8 da etapa 0: [ADR 0016](../../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), na versão 1.1.
