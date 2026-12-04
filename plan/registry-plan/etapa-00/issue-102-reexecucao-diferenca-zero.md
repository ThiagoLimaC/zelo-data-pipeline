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
