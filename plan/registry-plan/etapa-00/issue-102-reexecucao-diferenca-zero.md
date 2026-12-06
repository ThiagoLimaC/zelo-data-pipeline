# Issue 102: adicionar reexecução com diferença zero

Etapa: 00. Tarefa: T6. Data de abertura: 2026-12-03.

## Plano aprovado
Três PRs (limite de 10 arquivos por branch), na ordem da pilha.

- **PR A, soma de hash e comparação.** `domain/mes_fechado.py` ganha `ReproducaoDivergente`, `conferir_reproducao` (contagem e soma por nível) e `somas_de_hash` no `metadados`. A porta `OrigemDoMesFechado` ganha `soma_de_hash` e `dias_com_particao`. O adaptador do Snowflake calcula a soma por SQL sobre a mesma relação que o `COPY INTO` lê (`SHA2` de `TO_JSON(OBJECT_CONSTRUCT(*))`, 64 bits somados em `NUMBER`). Testes de domínio (TDD), do SQL gerado e do canário.
- **PR B, fases da tarefa e DAG de fechamento.** `task_mes_fechado` com `--fase copiar | comparar | descartar`. DAG nova `fechar_mes_sintetico`: eliminar HMAC, copiar, `medir_qualidade` e `transformar_no_dbt` por dia do mês (mapeamento dinâmico), eliminar HMAC de novo, comparar e travar, e `descartar_copia` em falha. A DAG `fluxo_sintetico` perde o `fechar_o_mes`. `ops/rodar-fluxo-sintetico.sh` aceita `DAG` por variável de ambiente.
- **PR C, roteiro em ambiente real.** `tests/ambiente_real/` com os testes 1 a 4 e 6 a 9 do LLD de consistência e o caso de falha (reextrair um dia com outra semente depois da cópia). O desenvolvedor roda e cola o resultado aqui. Marca `[x]` da T6 no tópico.

Ordem do fechamento: eliminar HMAC, copiar sem trava (e calcular a soma), reexecutar na viva pelo mesmo caminho do dia a dia, eliminar HMAC de novo, comparar, e só então travar e gravar o `metadados.json`. Falha antes da trava apaga a cópia.

## Desvios
- 2026-12-03: o `metadados.json` da T6 leva só a soma de hash. A aprovação da Controladoria e o sensor da marca saem do projeto (domínio sintético, sem esse ator). Motivo: decisão do desenvolvedor, de escopo. Substitui: nenhuma tarefa da etapa 0.
- 2026-12-03: a divisão em PRs passou de dois para três, só pelo limite de 10 arquivos por branch.

## Evidência da revisão
### PR A (soma de hash e comparação)
Gate local (refeito depois de Q8 e Q9): 368 testes, `ruff check` e `ruff format --check`, gitleaks e gate de citações passam. Nada em `docs/` mudou, então `impacto.py` não se aplica. O projeto não tem verificador de tipos configurado.

Revisão por subagente de contexto novo (pedido, código, política e checklist da seção 4.7). Achados e tratamento:
- Alta: o papel `_MES_FECHADO` tem só USAGE no esquema TRATADA, sem SELECT na `stg`; `dias_com_particao` falharia com privilégio insuficiente. Tratado por decisão do design (Q8): ver Desvios do PR A.
- Alta: `OBJECT_DELETE` distingue a caixa e o Snowflake guarda o identificador em maiúsculas. Corrigido: os nomes saem em maiúsculas no SQL, com teste.
- Média: a soma vai como inteiro de até 38 dígitos no JSON; acima de 2^53 perde precisão em leitor que usa double. Tratado por decisão do design (Q9): texto decimal.
- Média: hipóteses do SQL (conversão hex `TO_NUMBER ... 'XXXXXXXXXXXXXXXX'`, ordem das chaves de `TO_JSON`) seguem para o teste 6. `OBJECT_CONSTRUCT(*)` descarta coluna NULL, então NULL e coluna ausente dão o mesmo hash.
- Média: o teste do SQL repete o texto da implementação (item 1 da checklist). Aceito: só o Snowflake executa o SQL, e o teste 6 dá o oráculo.
- Baixas, tratadas: `fullmatch` na validação da coluna; docstring de `ReproducaoDivergente`; teste de contagem menor; docstring do SQL aponta o teste 6.
- Checklist 4.7: itens 2, 4, 6, 11, 12 sim; 1, 7, 13, 15 não (1 e 13 pela razão acima; 15 sem propriedade, as duas comparações são cobertas por casos); 3, 5, 9, 10, 14 parciais, com o caso de contagem menor e de coluna com quebra de linha adicionados.

Checklist 4.7 só para os testes que mudaram depois de Q8 e Q9 (autoavaliação, sem subagente): `DiasComParticaoTest` confere a união das quatro relações e a ausência da `stg` e do HMAC (itens 2, 11 sim; 1 e 7 não, pelo mesmo motivo do SQL espelhado); `SomaEmTextoTest` usa 18446744073709551615 (maior valor de 64 bits, calculado à mão) e casos de borda (itens 1, 2, 14 sim) e checa que o valor recusado não vai à mensagem (canário de regra 17, item 14).

## Desvios do PR A
- 2026-12-04 (Q8): `dias_com_particao` devolve a união das `data_particao` do mês no mart, no par e nas visões da quarentena sem HMAC, sem grant novo. Motivo: cobre o dia em que tudo foi rejeitado; a `stg` traz `id_substituto` e `cpf_motivo` e o papel não a lê. Descartadas: grant de SELECT na `stg` e ler só o mart.
- 2026-12-04 (Q9): `somas_de_hash` vai no `metadados.json` como texto decimal por nível (`dict[str, str]`), para leitor com double não perder precisão. O domínio tem `soma_em_texto` e `soma_do_texto` como ponto único de conversão; o PR B grava e compara como inteiro.
- `metadados` recebe `somas_de_hash` como argumento opcional (`None` não grava o campo), para a tarefa atual seguir verde sem tocar o PR B; o PR B passa a exigi-lo.
- O fake `OrigemFalsa` de `tests/tasks/test_task_mes_fechado.py` ganhou os dois métodos novos da porta.
- Tipo `Assinatura(linhas, soma_de_hash)` criado para `conferir_reproducao`.

## Decisões que viraram ADR ou correção
Issues filhas previstas (nenhuma edição em `docs/` nos PRs de implementação):
- `update_docs`: ordem do fechamento e janela sem proteção (ADR 0011, HLD 5.2, LLD 4.1); reexecução gravando na viva (LLD §3).
- `documentation`: tirar a aprovação da Controladoria e o sensor (LLD 4.2 e 5.2, HLD 5.2, ADR 0011); destino do limite de rejeitados do fechamento; lacuna da quarentena regenerada de `rejeitados/` (60 dias) contra o limite de 5 anos da revisão.

Pontos em aberto (verificar na implementação): `OBJECT_CONSTRUCT(*)` e a conversão hex do hash (teste 6); dia do mês sem partição como no-op no Soda e no dbt; consumidores lendo a viva do mês fechado durante uma reexecução que falha.

## Evidência da revisão (PR B)
### PR B (fases da tarefa e DAG de fechamento)
Gate local: 402 testes, `ruff check` e `ruff format`, gitleaks, gate de citações e shellcheck do script passam. Nada em `docs/` mudou, então `impacto.py` não se aplica. As DAGs não foram carregadas no Airflow (não está instalado no ambiente local): os testes delas leem o arquivo, e o comportamento real (`.partial().expand()`, XCom da última linha do log do ECS) fica para o PR C.

Revisão por subagente de contexto novo (pedido, código, política e checklist da seção 4.7). Achados e tratamento:
- Alta: `descartar_copia` era a única folha da DAG, e o Airflow dá o estado do run pelas folhas; com a comparação falhando e o descarte bem-sucedido, o run terminava em `success` e o roteiro saía com 0. Corrigido: `fechamento_concluido`, folha única com a regra padrão, depois de `comparar_e_travar` e `descartar_copia`; teste da cadeia e da regra.
- Média: o JSON da fase `copiar` era impresso antes de `conexao.close()`, que loga. Corrigido: imprime depois do `finally`.
- Média: `comparar` com a cópia já apagada (XCom antigo) gravaria `metadados.json` sem nenhum Parquet. Corrigido: nível com linhas e sem objeto no bucket aborta; teste.
- Média, risco aceito: a reexecução sobrescreve a viva, então rodar de novo depois de uma divergência copia o resultado reexecutado e passa por construção; o número original se perde (consequência da decisão de reexecutar na viva; entra nos pontos em aberto).
- Média, para o teste real: a reexecução roda o Soda de todos os dias e depois o dbt de todos os dias, e o fluxo diário os alterna por dia; um modelo que dependa de dias seguintes pode divergir pela ordem.
- Baixa: mês sem dia com partição compara 0 contra 0 e trava (`eliminar_hmac_de_novo` com `none_failed` evita só que a DAG termine sem comparar); `descartar` abre conexão no Snowflake só para listar os níveis; tipos frouxos em `tarefa_mapeada`; item 15 da checklist sem teste de propriedade para a ida e volta do JSON.
- Checklist 4.7: itens 2, 4, 6, 12 sim; 13 não se aplica; 3 sim na tarefa e (após a correção) na ordem da DAG; 5, 7, 8, 10, 11 parciais nos testes de DAG, que leem o texto do arquivo (único meio sem Airflow instalado); 1 sim; 9 e 14 parciais (faltam `main`, `dias=[]` e `--copia` ausente, do teste real); 15 não, sem justificativa além de a ida e volta ter casos de borda fixos.

## Desvios do PR B
- 2026-12-04: a fábrica `_tarefa` fica duplicada nas duas DAGs (e `_tarefa_mapeada` só na do fechamento), sem módulo compartilhado: com duas DAGs não compensa um arquivo a mais em `airflow/dags/`, que o Airflow varre como se fosse DAG. O diff tem 10 arquivos.
- 2026-12-04: `ops/fechar-mes-sintetico.sh` é um roteiro fino só para o fechamento: fixa `DAG=fechar_mes_sintetico` e delega ao `rodar-fluxo-sintetico.sh`, que segue aceitando `DAG` por variável.
- 2026-12-04: `metadados()` no domínio segue com `somas_de_hash` opcional (o PR A o deixou assim); a tarefa sempre o passa. Tornar obrigatório custaria dois arquivos e passaria do limite de 10; fica para uma correção própria.
- 2026-12-04: a saída da fase `copiar` leva também a contagem por nível (`linhas`) e os dias com partição, além da soma em texto, porque `conferir_reproducao` compara as duas; a fase `comparar` recebe a linha inteira por `--copia`, lida do XCom.
- 2026-12-04: a `fluxo_sintetico` perdeu também o `eliminar_hmac`, que só fazia sentido antes da cópia; o fechamento o roda duas vezes. O teto de 60 dias da quarentena sem HMAC passa a depender do fechamento.
- 2026-12-04: `eliminar_hmac_de_novo` usa `none_failed` e a DAG tem a folha `fechamento_concluido`, para um mês sem partição e para o descarte não esconderem a falha; não estavam no plano.

## Pontos em aberto do PR B
- Teste real: XCom da última linha do log do ECS, `.partial().expand()`, ordem Soda e dbt por dia contra todos os dias, mês sem partição (PR C).
- Reexecução depois de uma divergência passa por construção, porque a viva já tem o resultado novo; decidir se o descarte exige registro.
