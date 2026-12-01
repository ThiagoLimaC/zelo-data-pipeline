# Issue 199: chore: melhorar o ambiente.sh, o push-imagens.sh e fixar a senha do Airflow

Etapa: 00. Tarefa: sem tarefa `T#` (chore de operação do Airflow). Data de abertura: 2026-12-01.

## Plano aprovado
Dois PRs empilhados (máximo de 10 commits cada): A em Terraform e B em `ops/`. Este arquivo nasce no PR A; o B o atualiza.

PR A:
- `terraform/modules/ecr/main.tf` (novo): repositórios `<nome>-airflow` e `<nome>-tarefas`, tags imutáveis, `scan_on_push`, ciclo de vida de 10 imagens e saída `repositorios`. Sempre ligado, fora do `count` do Airflow, para o `desligar` não levar as imagens. Descartado: reenviar a imagem a cada `ligar` e `put-image` entre repositórios.
- `terraform/modules/airflow/main.tf`: sai o ECR; entram `repositorios_ecr` e uma só `tag_imagem` sem default (substitui as duas tags). Segredo `airflow-senha` no papel de execução e só no `api-server`, cujo `command` grava `{"admin": "<senha>"}` em `/tmp` com `json.dumps` e exporta `AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE`. Descartados: script na imagem e outro gerenciador de autenticação.
- `terraform/envs/{prod,homologacao}/main.tf`: módulo `ecr` fora do `count`; variável `tag_imagem` (nula, com `validation` exigindo valor com `airflow_ligado`); `segredos` passa de 7 a 8 nomes; a saída `airflow.repositorios` vem do módulo `ecr`.
- Testes (`terraform test`, sem credencial): `envs/*/tests/airflow.tftest.hcl` e `envs/homologacao/tests/segredos.tftest.hcl`.

PR B (ops): `ops/ambiente.sh`, `ops/push-imagens.sh` e `.env.example`, como no handoff de design.

## Desvios
- 2026-12-01: o módulo `airflow` ganha também `AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS=admin:admin` explícito, as saídas `comando_do_api_server` e `imagem_por_conteiner` (para os testes) e a saída `repositorios_ecr` sai do módulo (os ambientes leem do `ecr`). Motivo: tornar o usuário fixo explícito e dar aos testes o que provar, dentro das decisões 1 a 4 do handoff. Substitui: nenhuma tarefa.

## Evidência da revisão
Subagente de contexto novo, com a checklist de 15 critérios da seção 4.7 das guidelines. `terraform test`: prod 15 e homologação 18 passam; `terraform fmt -check` e gitleaks limpos.
- Alta: faltavam blocos `moved` do ECR (state com o Airflow ligado destruiria os repositórios). Tratado: `moved` do repositório e da política nos dois ambientes.
- Média: a asserção `valorficticiodeteste` nunca falharia. Tratado: trocada por asserção de que o comando lê `os.environ["AIRFLOW_SENHA_ADMIN"]` e não traz `AIRFLOW_SENHA_ADMIN=`.
- Média: sem teste de que o papel de execução do Airflow lê `airflow-senha`. Tratado: saída `segredos_por_papel_de_execucao` e asserção nos dois ambientes.
- Baixa: comentários falsos sobre o ECR atrás de interruptor (`main.tf` dos dois ambientes) e `description` nas duas saídas novas. Tratados. Não tratado: cabeçalho do módulo `ecr` cita a issue (comentário de código, não `docs/`).
- Checklist: itens 9 (várias asserções num `run`, justificado pelo custo do plano com o Airflow ligado), 7 e 11 parciais; 13 e 15 não se aplicam a teste de Terraform; os demais sim.
- Fora do PR A, para o B: `ops/push-imagens.sh` (`TAG="v1"` e comentário das tags), `ops/ambiente.sh` (`esvaziar_ecr`, falta `-var=tag_imagem`). Entre o merge do A e o do B o `ligar` antigo falha pela `validation`.

## PR B (ops)
- `ops/ambiente.sh`: interruptor puro (sai `esvaziar_ecr`, o build e a fase 1 com serviço em 0), pré-voo nos dois ambientes (imagem da tag e `airflow-senha` com versão corrente, sem ler o valor), `-var=tag_imagem`, painel, cabeçalho `[n/N]`, texto por ação, resumo do plano por `terraform show -json` e `jq`, aviso de estado parcial se um apply falha depois de outro ter aplicado.
- `ops/push-imagens.sh`: tag pelo hash de 12, aborta com árvore suja, build uma vez e envio a um ou aos dois ambientes, pula o que existe, até 3 tentativas só no push, resumo final.
- `.env.example`: pendente do conteúdo atual do arquivo (a IA não o lê).
- Verificação: `bash -n` e `shellcheck` limpos; `gitleaks` limpo; resumo do plano e retry do push testados com fixtures e dublês de `docker`/`aws`, sem chamar a conta.
- Revisão por subagente de contexto novo (sem testes Python novos). Tratados: retry do push sem conferir o ECR (a tag é imutável; agora confere se a imagem chegou antes de repetir), falso alarme de substituição de task definition e serviço no `ligar` com tag nova, teto da espera depois do jitter, aviso de estado parcial, `umask 077`, cabeçalho do reenvio e da reexecução. Não tratados por decisão: `--sim` não aborta com destruição inesperada (o handoff manda pular só a pergunta), resumo parcial em falha de build, valor vazio no segredo (o pré-voo não lê valor). Fora do PR B: comentário do `terraform/envs/homologacao/main.tf` cita a issue por número (PR A).

## Decisões que viraram ADR ou correção
- Nenhuma neste PR. A atualização dos documentos (ECR mantido no `desligar`, oito segredos, linha de ECR na tabela de custo) vai numa issue `update_docs` filha da 199.
