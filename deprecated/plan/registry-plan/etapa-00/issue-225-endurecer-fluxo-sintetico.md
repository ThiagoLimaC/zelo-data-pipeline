# Issue 225: chore: endurecer o fechamento e o roteiro do fluxo sintético

Etapa: 00. Tarefa: sem tarefa `T#` (achados da T6, issue 102). Data de abertura: 2026-12-08.

## Plano aprovado
A issue vai em dois PRs por tema (limite de 10 arquivos): o PR A é o roteiro e a operação, e o PR B o fechamento e os metadados. Este diário cobre o PR A e o PR B.

- **Gerador:** de 1 a 5 contratos novos por dia de origem (`dias_de_origem=30`, `contratos_por_dia_max=5`), ids sequenciais, só a semente decide. Defeito de CPF e de valor negativo só entra em lote com mais de um registro, porque o dia 1 tinha um contrato e o defeito zerava a bruta. Descartados: zero contratos num dia, sortear só o total.
- **DAG `fluxo_sintetico`:** `Param` `semente` (padrão 7) e `somente_extracao` (padrão falso), `--semente {{ params.semente }}` na extração e um porteiro de curto-circuito entre a extração e a qualidade. Com `somente_extracao`, `medir_qualidade` e `transformar_no_dbt` ficam `skipped`. Descartados: DAG nova e `aws ecs run-task` direto.
- **Roteiro `ops/rodar-fluxo-sintetico.sh`:** `SEMENTE` e `SOMENTE_EXTRACAO` no `conf`; espera padrão por DAG (3600 s no fluxo, 10800 s no fechamento), com `ESPERA_MAXIMA` mandando; estouro sai com código 3 ("a DAG segue rodando"); túnel só reaproveitado com `REUTILIZAR_TUNEL=<ambiente>` igual ao argumento, e porta ocupada sem isso aborta com código 2; aviso de que rodar de novo depois de falha do fechamento passa por construção.
- **`ops/reextrair-dia.sh <ambiente> AAAA-MM-DD --semente N`:** delega ao roteiro com `SOMENTE_EXTRACAO=1`. O `somente_extracao` é necessário: rodar o fluxo inteiro refaria a viva e não divergiria.
- **Testes:** `tests/adapters/test_gerador_sintetico.py` novo, escrito antes do código (TDD: a regra está escrita e o contrato é estável); `tests/tasks/test_task_extracao.py` e `tests/integration/test_fluxo_sintetico.py` só trocam os números do semente 7 por propriedades calculadas do lote lido; `tests/airflow/test_dag_fluxo_sintetico.py` confere a cadeia com o porteiro, os parâmetros e a semente na extração, por leitura estática.
- **Fora do escopo:** o laço de extração que avisa ao parar (foi um Ctrl+C do desenvolvedor, não defeito); o teste que carrega as DAGs (decisão do desenvolvedor: o sandbox do pré-voo com Airflow descartável é dele; sem dependência Airflow nem job novo na CI); `eliminar_hmac` no fluxo diário; a ordem Soda e dbt; `docs/`. `metadados()`, `comparar` e o log da divergência são do PR B (seção abaixo).

## Decisões de design sem código neste PR
- **Descarte depois de divergência:** sem registro novo. Rodar o fechamento de novo depois de uma divergência passa por construção, porque a viva já tem o resultado novo; o roteiro avisa, e o `comparar` passa a logar a assinatura das duas pontas no PR B. Descartados: registro no S3 (exige Terraform) e bloqueio por parâmetro (exige estado).
- **`eliminar_hmac` não volta ao fluxo diário:** o security design elimina o HMAC no fechamento. O teto de 60 dias depende de fechar no prazo; fica só o registro aqui e a issue filha proposta abaixo. Descartados: eliminar todo dia (contraria o design) e aviso de prazo (feature nova).
- **Ordem "Soda de todos os dias, depois dbt de todos" mantida.** Evidência: fevereiro de 2026, 17 dias, diferença zero nas quatro relações. Uma divergência aborta o fechamento e não fecha errado.
- **Fechamento lento:** 1 h 10 min para 17 dias (fevereiro de 2026, homologação). Sem otimizar a DAG, porque a regra 11 pede medição antes e depois e não há ganho pedido; a resposta é a espera padrão de 10800 s e o código 3 no estouro.

## Verificação de documentação do Airflow
A imagem é a do Airflow 3.3.2. A página consultada foi a da versão estável (3.4.0 na consulta) e a do provedor standard 1.22.1: `from airflow.sdk import DAG, Param`; `Param(7, type="integer")` e `Param(False, type="boolean")` seguem o exemplo da página; `ShortCircuitOperator` em `airflow.providers.standard.operators.python`, com `ignore_downstream_trigger_rules` verdadeiro por padrão (pula todos os tarefas abaixo); a `conf` do dagRun sobrescreve os `params` (depende de `core.dag_run_conf_overrides_params`, verdadeiro por padrão); `{{ params.semente }}` renderiza como texto, o que serve para a linha de comando. Não foi conferida a página da 3.3.2 em si, e o carregamento da DAG num Airflow real é do desenvolvedor.

## Desvios
- 2026-12-08: o desenvolvedor retirou do escopo o teste que carrega as DAGs (já no handoff de design). Motivo: o sandbox do pré-voo, com Airflow descartável, é dele. Substitui: o critério "um teste carrega as DAGs" da issue.
- 2026-12-08: a revisão por subagente recebeu a issue, as regras e a checklist coladas no pedido, e o diff por `git diff` e pela leitura dos dois arquivos novos, porque ele cabe melhor lido do disco. Motivo: o diff passa de 400 linhas. Substitui: nenhuma tarefa.

## Evidência da revisão
Revisão por subagente (contexto novo, obrigatória: testes criados, reprocessamento e gate): sem achado alto nem médio; pedido atendido, sem escopo extra. Tratados: a semente com zero à esquerda (`007`) passava na regex e quebrava o `jq` sem mensagem (regex agora `^(0|[1-9][0-9]*)$` nos dois scripts); o limiar `> 1` dos contratos não tinha teste de fronteira (caso de exatamente dois contratos) e o das parcelas não era alcançável com 3 parcelas por contrato (teste com `PARCELAS_POR_CONTRATO` trocada para 1); a asserção de `bons.height` recalculava a fórmula do código (agora `lido.height - 2`, com o motivo: um CPF malformado e uma duplicata exata); os códigos de saída entraram no cabeçalho do `reextrair-dia.sh`. Sem tratamento: o achado de função longa apontou `_gerar`, que não existe (`_base` tem cerca de 30 linhas); o teste do porteiro que confere o texto-fonte é a limitação aceita do teste estático, sem Airflow; o nome do teste do import mistura duas asserções (baixa); o laço de busca de semente nos testes de borda falha de forma explícita se nenhuma serve.

Checklist da seção 4.7 aplicada pelo revisor: itens 4 a 6, 9 a 15 em sim ou não se aplica; itens 1 e 8 com "parcial" nas asserções que derivam do lote lido (aceito: o tamanho do lote deixou de ser constante de propósito, e o `-1`, o `1` e o `-2` fixam a regra); item 3 tratado com os dois testes de fronteira; item 7 com a limitação do teste estático.

Gates locais (2026-12-08): `uv run pytest` com 552 passando e 26 pulados; `uv run ruff check --no-cache .` e `uv run ruff format --check --no-cache .` limpos; `uv run lint-imports` com 2 contratos mantidos; `shellcheck ops/*.sh` sem achado; `gitleaks dir` sem vazamento; `python3 .github/checks/gate_citacoes.py` ok. O desenvolvedor roda o que exige ambiente real: `ops/reextrair-dia.sh homologacao <data> --semente N` deve deixar `medir_qualidade` e `transformar_no_dbt` em `skipped`; o roteiro com a porta ocupada e sem `REUTILIZAR_TUNEL` deve abortar com 2; um fechamento longo deve sair com 0 ou 3, nunca com 1 por tempo. A IA só exercitou as recusas de argumento, que saem antes de abrir `.env` ou túnel.

## Decisões que viraram ADR ou correção
Nenhuma neste PR. Uma só issue filha `update_docs`, por decisão do desenvolvedor em 2026-12-08, acumula o que o PR A e o PR B pedirem e só é aberta depois do PR B. Do PR A entram a seção 3 do LLD (rodar de novo depois de divergência passa por construção) e a seção 4.4 do security design (o teto do HMAC depende de fechar no prazo).

## PR B: fechamento e metadados
Escopo: `metadados()` com `somas_de_hash` obrigatório e o log da divergência no `comparar`. Quatro arquivos de código e este diário.

- **`metadados()`:** `somas_de_hash` sem padrão e sem o ramo que omitia o campo; o campo entra sempre. O único chamador de produção (`comparar`) já o passava. Teste primeiro (TDD: regra escrita, contrato estável): a chamada sem o argumento levanta `TypeError`.
- **Log da divergência:** em `_medir_de_novo`, ao `conferir_reproducao` levantar `ReproducaoDivergente`, loga um aviso com mês, nível, contagem e soma de hash da cópia e da reexecução, e relança a mesma exceção. Só números e nível, sem dado pessoal. O comportamento do fechamento não muda: a cópia é apagada e nada é travado, como antes. Para no primeiro nível que diverge, e o docstring diz isso.
- **Rodar de novo:** sem registro novo, como decidido no PR A. A viva já tem o resultado novo, então o aviso é o único rastro das duas assinaturas.

## Evidência da revisão (PR B)
Revisão por subagente (contexto novo; obrigatória: testes criados, reprocessamento, dado pessoal em log, gate): sem achado alto; pedido atendido, sem escopo extra. Tratados: o log não trazia o mês (agora `mes=`); só o primeiro nível divergente é logado (aceito, dito no docstring, com teste da divergência só no segundo nível); o teste do canário no cofre não exercia o risco, porque a função só vê inteiros e o nome do nível, e foi removido (a função não recebe nem devolve campo pessoal; o plugin de log sem dado pessoal e `verificar_registros` seguem cobrindo o aviso); o teste do caso "igual" afirmava uma substring fraca (agora nenhum registro de nível aviso ou acima). Sem tratamento (baixa): `match="somas_de_hash"` do `TypeError` depende do texto do Python (estável); o filtro por nível no teste é só seleção; log em `chave=valor` no texto, o padrão do módulo.

Checklist da seção 4.7 aplicada pelo revisor: itens 1, 2, 4 a 6, 9 a 13 em sim; 15 não se aplica; itens 3, 7, 8 e 14 com "parcial" nos pontos acima, tratados ou aceitos.

Gates locais (2026-12-08): `uv run pytest` com 556 passando e 26 pulados; `uv run ruff check --no-cache .` e `uv run ruff format --check --no-cache .` limpos; `uv run lint-imports` com 2 contratos mantidos; `gitleaks dir` sem vazamento; `python3 .github/checks/gate_citacoes.py` ok. Nenhum script alterado, então sem shellcheck. Execução real (fechamento na homologação) é do desenvolvedor.

## Pendências do PR B para a issue filha `update_docs`
A decisão do desenvolvedor de 2026-12-08 mantém uma só issue filha, aberta depois do PR B. Além do que veio do PR A (LLD seção 3 e security design 4.4), o PR B pede: o ponto em aberto da ADR 0011 sobre a reexecução depois de divergência (`ti-35`), que passa a ter resposta (sem registro novo; o `comparar` loga as duas assinaturas); e a linha do LLD que descreve o `metadados.json`, se citar a soma como opcional (conferir). Nada de `docs/` entra neste PR.
