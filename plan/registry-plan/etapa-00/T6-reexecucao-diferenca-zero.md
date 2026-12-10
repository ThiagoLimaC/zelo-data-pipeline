# Épico T6: Reexecução com diferença zero

Etapa: 00. Tarefa: T6. Issue-mãe: nenhuma, etapa fechada antes do formato novo. Data de abertura: 2026-12-03.
Estado: concluído em 2026-12-08.

## Desvios
- Nenhum.

## Issue #102: adicionar reexecução com diferença zero

Data de abertura: 2026-12-03.

### Plano aprovado
Três PRs (limite de 10 arquivos por branch), na ordem da pilha.

- **PR A, soma de hash e comparação.** `domain/mes_fechado.py` ganha `ReproducaoDivergente`, `conferir_reproducao` (contagem e soma por nível) e `somas_de_hash` no `metadados`. A porta `OrigemDoMesFechado` ganha `soma_de_hash` e `dias_com_particao`. O adaptador do Snowflake calcula a soma por SQL sobre a mesma relação que o `COPY INTO` lê (`SHA2` de `TO_JSON(OBJECT_CONSTRUCT(*))`, 64 bits somados em `NUMBER`). Testes de domínio (TDD), do SQL gerado e do canário.
- **PR B, fases da tarefa e DAG de fechamento.** `task_mes_fechado` com `--fase copiar | comparar | descartar`. DAG nova `fechar_mes_sintetico`: eliminar HMAC, copiar, `medir_qualidade` e `transformar_no_dbt` por dia do mês (mapeamento dinâmico), eliminar HMAC de novo, comparar e travar, e `descartar_copia` em falha. A DAG `fluxo_sintetico` perde o `fechar_o_mes`. `ops/rodar-fluxo-sintetico.sh` aceita `DAG` por variável de ambiente.
- **PR C, roteiro em ambiente real.** `tests/ambiente_real/` com os testes 1 a 4 e 6 a 9 do LLD de consistência e o caso de falha (reextrair um dia com outra semente depois da cópia). O desenvolvedor roda e cola o resultado aqui. Marca `[x]` da T6 no tópico.

Ordem do fechamento: eliminar HMAC, copiar sem trava (e calcular a soma), reexecutar na viva pelo mesmo caminho do dia a dia, eliminar HMAC de novo, comparar, e só então travar e gravar o `metadados.json`. Falha antes da trava apaga a cópia.

### Desvios
- 2026-12-03: o `metadados.json` da T6 leva só a soma de hash. A aprovação da Controladoria e o sensor da marca saem do projeto (domínio sintético, sem esse ator). Motivo: decisão do desenvolvedor, de escopo. Substitui: nenhuma tarefa da etapa 0.
- 2026-12-03: a divisão em PRs passou de dois para três, só pelo limite de 10 arquivos por branch.

### Evidência da revisão
#### PR A (soma de hash e comparação)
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

### Desvios do PR A
- 2026-12-04 (Q8): `dias_com_particao` devolve a união das `data_particao` do mês no mart, no par e nas visões da quarentena sem HMAC, sem grant novo. Motivo: cobre o dia em que tudo foi rejeitado; a `stg` traz `id_substituto` e `cpf_motivo` e o papel não a lê. Descartadas: grant de SELECT na `stg` e ler só o mart.
- 2026-12-04 (Q9): `somas_de_hash` vai no `metadados.json` como texto decimal por nível (`dict[str, str]`), para leitor com double não perder precisão. O domínio tem `soma_em_texto` e `soma_do_texto` como ponto único de conversão; o PR B grava e compara como inteiro.
- `metadados` recebe `somas_de_hash` como argumento opcional (`None` não grava o campo), para a tarefa atual seguir verde sem tocar o PR B; o PR B passa a exigi-lo.
- O fake `OrigemFalsa` de `tests/tasks/test_task_mes_fechado.py` ganhou os dois métodos novos da porta.
- Tipo `Assinatura(linhas, soma_de_hash)` criado para `conferir_reproducao`.

### Decisões que viraram ADR ou correção
Issues filhas previstas (nenhuma edição em `docs/` nos PRs de implementação):
- `update_docs`: ordem do fechamento e janela sem proteção (ADR 0011, HLD 5.2, LLD 4.1); reexecução gravando na viva (LLD §3).
- `documentation`: tirar a aprovação da Controladoria e o sensor (LLD 4.2 e 5.2, HLD 5.2, ADR 0011); destino do limite de rejeitados do fechamento; lacuna da quarentena regenerada de `rejeitados/` (60 dias) contra o limite de 5 anos da revisão.

Pontos em aberto (verificar na implementação): `OBJECT_CONSTRUCT(*)` e a conversão hex do hash (teste 6); dia do mês sem partição como no-op no Soda e no dbt; consumidores lendo a viva do mês fechado durante uma reexecução que falha.

### Evidência da revisão (PR B)
#### PR B (fases da tarefa e DAG de fechamento)
Gate local: 402 testes, `ruff check` e `ruff format`, gitleaks, gate de citações e shellcheck do script passam. Nada em `docs/` mudou, então `impacto.py` não se aplica. As DAGs não foram carregadas no Airflow (não está instalado no ambiente local): os testes delas leem o arquivo, e o comportamento real (`.partial().expand()`, XCom da última linha do log do ECS) fica para o PR C.

Revisão por subagente de contexto novo (pedido, código, política e checklist da seção 4.7). Achados e tratamento:
- Alta: `descartar_copia` era a única folha da DAG, e o Airflow dá o estado do run pelas folhas; com a comparação falhando e o descarte bem-sucedido, o run terminava em `success` e o roteiro saía com 0. Corrigido: `fechamento_concluido`, folha única com a regra padrão, depois de `comparar_e_travar` e `descartar_copia`; teste da cadeia e da regra.
- Média: o JSON da fase `copiar` era impresso antes de `conexao.close()`, que loga. Corrigido: imprime depois do `finally`.
- Média: `comparar` com a cópia já apagada (XCom antigo) gravaria `metadados.json` sem nenhum Parquet. Corrigido: nível com linhas e sem objeto no bucket aborta; teste.
- Média, risco aceito: a reexecução sobrescreve a viva, então rodar de novo depois de uma divergência copia o resultado reexecutado e passa por construção; o número original se perde (consequência da decisão de reexecutar na viva; entra nos pontos em aberto).
- Média, para o teste real: a reexecução roda o Soda de todos os dias e depois o dbt de todos os dias, e o fluxo diário os alterna por dia; um modelo que dependa de dias seguintes pode divergir pela ordem.
- Baixa: mês sem dia com partição compara 0 contra 0 e trava (`eliminar_hmac_de_novo` com `none_failed` evita só que a DAG termine sem comparar); `descartar` abre conexão no Snowflake só para listar os níveis; tipos frouxos em `tarefa_mapeada`; item 15 da checklist sem teste de propriedade para a ida e volta do JSON.
- Checklist 4.7: itens 2, 4, 6, 12 sim; 13 não se aplica; 3 sim na tarefa e (após a correção) na ordem da DAG; 5, 7, 8, 10, 11 parciais nos testes de DAG, que leem o texto do arquivo (único meio sem Airflow instalado); 1 sim; 9 e 14 parciais (faltam `main`, `dias=[]` e `--copia` ausente, do teste real); 15 não, sem justificativa além de a ida e volta ter casos de borda fixos.

### Desvios do PR B
- 2026-12-04: a fábrica `_tarefa` fica duplicada nas duas DAGs (e `_tarefa_mapeada` só na do fechamento), sem módulo compartilhado: com duas DAGs não compensa um arquivo a mais em `airflow/dags/`, que o Airflow varre como se fosse DAG. O diff tem 10 arquivos.
- 2026-12-04: `ops/fechar-mes-sintetico.sh` é um roteiro fino só para o fechamento: fixa `DAG=fechar_mes_sintetico` e delega ao `rodar-fluxo-sintetico.sh`, que segue aceitando `DAG` por variável.
- 2026-12-04: `metadados()` no domínio segue com `somas_de_hash` opcional (o PR A o deixou assim); a tarefa sempre o passa. Tornar obrigatório custaria dois arquivos e passaria do limite de 10; fica para uma correção própria.
- 2026-12-04: a saída da fase `copiar` leva também a contagem por nível (`linhas`) e os dias com partição, além da soma em texto, porque `conferir_reproducao` compara as duas; a fase `comparar` recebe a linha inteira por `--copia`, lida do XCom.
- 2026-12-04: a `fluxo_sintetico` perdeu também o `eliminar_hmac`, que só fazia sentido antes da cópia; o fechamento o roda duas vezes. O teto de 60 dias da quarentena sem HMAC passa a depender do fechamento.
- 2026-12-04: `eliminar_hmac_de_novo` usa `none_failed` e a DAG tem a folha `fechamento_concluido`, para um mês sem partição e para o descarte não esconderem a falha; não estavam no plano.

### Pontos em aberto do PR B
- Teste real: XCom da última linha do log do ECS, `.partial().expand()`, ordem Soda e dbt por dia contra todos os dias, mês sem partição (PR C).
- Reexecução depois de uma divergência passa por construção, porque a viva já tem o resultado novo; decidir se o descarte exige registro.

### PR C (roteiro em ambiente real)
#### Plano e escolhas
`tests/ambiente_real/` com o marcador `ambiente_real` (registrado no `pyproject.toml`) e a saída `ZELO_AMBIENTE_REAL=1`: sem a variável o `pytest` do gate local pula os 26 testes. Um teste por número do roteiro de consistência (1 a 4 e 6 a 9; o 5 já foi respondido na T5, no diário da issue do fluxo sintético), mais a conferência da reexecução real e do caso de falha. Cada teste registra o que observou, e o resumo "Observações para o diário" sai no fim da execução. As variáveis de ambiente estão no cabeçalho de `tests/ambiente_real/conftest.py`; o passo a passo do desenvolvedor não é versionado, e os testes ficam como documentação e gatilho.

Escolhas confirmadas pelo desenvolvedor em 2026-12-04: homologação e novembro de 2026, com 17 dias extraídos (1 a 17) e fechamento em 2026-11-30; se faltar volume, o fluxo roda os 30 dias. Na execução, o laço de extração de novembro parou e o fechamento de novembro travou a `v1` com só 2 dias; janeiro falhou por outro laço interrompido; **fevereiro de 2026 (dias 1 a 17, fechamento em 2026-02-28) virou o mês da prova de sucesso**.

#### Desvios do PR C
- 2026-12-04: o caso de falha usa **setembro com um só dia**, e não novembro, e reextrai o dia com outra semente **antes** do fechamento (depois de a viva estar construída), e não "depois da cópia". Motivo: a cópia sai da viva, e a reexecução relê a bruta, então a divergência é a mesma, sem corrida dentro da DAG; e novembro não se gasta, porque a `v1` fica travada por 7 dias e o mês da falha precisa estar livre. Sem gancho de teste no código de produção.
- 2026-12-04: o teste 2B, o 8 e o 9 são de observação: fixam o que não depende da resposta do Snowflake (estado visto pelo leitor) e registram o resto. O post-hook (teste 3) é simulado por duas instruções em autocommit; o SQL que o dbt manda ao hook só se confere pelo log do teste 8.
- 2026-12-06: trava de ambiente. Os testes de `tests/ambiente_real/` só rodam com `ZELO_AMBIENTE=homologacao`; com outro valor ou sem a variável, a execução é recusada (`pytest.exit`) por um fixture de sessão que roda antes de qualquer conexão ao S3 ou ao Snowflake. A função `exigir_homologacao` está em `apoio.py` e tem teste que roda sem ambiente real (`tests/test_trava_ambiente_real.py`). Fecha o ponto aceito "sem trava contra rodar em banco de produção". A trava só cobre quem esquece a variável: quem exporta `homologacao` com credenciais de outro ambiente não é barrado.
- 2026-12-04: o passo a passo `tests/ambiente_real/roteiro.md` não entra no PR (decisão do desenvolvedor); as variáveis de ambiente foram para o cabeçalho do `conftest.py`. A marca da T6 só foi posta depois de o desenvolvedor rodar o passo a passo e a reexecução dar diferença zero.

#### Evidência da revisão (PR C)
Gate local: 402 testes passam e 26 pulam, `ruff check` e `ruff format --check`, gitleaks e gate de citações passam. Nada em `docs/` mudou, então `impacto.py` não se aplica. Os testes não foram executados contra o Snowflake nem a AWS (limite da IA): o SQL e o SQL scripting foram escritos sem execução.

Revisão por subagente de contexto novo (pedido, código, política e checklist da seção 4.7). Achados e tratamento:
- Média: a falha forçada do 2B e do 8 só era vista pelo leitor, e a asserção passaria mesmo se o script nem tivesse gravado. Corrigido: o escritor lê o próprio estado antes do `ROLLBACK`, e o valor vai ao registro (0 prova que o `delete` rodou).
- Média: o nome do 2B prometia a transação aberta, que só é observada. Corrigido: renomeado para o que a asserção fixa.
- Média: o leitor do SWAP podia terminar sem ler nada. Corrigido: falha na abertura da sessão vai a `erros`, e o teste exige ao menos uma leitura.
- Média: os esquemas do SWAP vazavam em falha. Corrigido: `DROP SCHEMA IF EXISTS` num `finally`.
- Baixas tratadas: `timeout` no `dbt run`; `DBT_CHAVE_PASSPHRASE` na lista de variáveis exigidas; variáveis `ZELO_*` e o papel do chamador no cabeçalho do `conftest.py`; `# noqa` inócuos removidos; docstrings de `conftest`, `test_reexecucao_real` e `test_delete_insert` encurtadas.
- Aceitos: o post-hook é simulado (desvio acima); `_embrulhado` é heurística (falso negativo é achado legítimo do teste); o teste do limite da soma observa 20 mil linhas e calcula o teto em Python; o teste 6 tem chance de 1/256 de não ter hash com o bit alto ligado (a precondição falha com mensagem clara); `test_soma_de_hash` e `test_transacao_ddl_e_procedimento` seguem com docstring de módulo de 5 a 6 linhas (baixa); a trava contra rodar em outro ambiente veio depois (desvio de 2026-12-06).
- Checklist 4.7: 2, 4, 5, 9, 10, 14 sim; 1 sim com ressalva (o texto serializado vem do próprio Snowflake; nos testes de observação o esperado é a hipótese do LLD); 3 sim só no teste 6; 6 e 15 não se aplicam; 7 sim; 8, 11, 12 parciais (laço de SWAP, `if` do teste 7, asserções agrupadas, `uuid`, `RANDOM()` e thread isolados e justificados); 13 não se aplica nesta camada (a lógica tem teste unitário nos PRs A e B).

#### Pontos em aberto do PR C (verificar na execução)
- Se a extração com outra semente substitui a partição da bruta ou só anexa arquivos; em ambos os casos a comparação deve divergir, e o `test_b` confere o efeito.
- Estado do run no sucesso, com `descartar_copia` e `fechamento_concluido` em `skipped`.
- XCom da última linha do log do ECS, `.partial().expand()`, ordem Soda e dbt por dia, e dia do mês sem partição (herdados do PR B).
- A conversão hex, o limite da soma e `OBJECT_CONSTRUCT(*)` (teste 6): desvio no PR A se alguma hipótese falhar.

#### Resultado do desenvolvedor
Passos 3, 4 e 5 rodados na homologação (banco `ZELO_HOMOLOGACAO`, usuário e papel de serviço do dbt).

**Passo 3: testes 1 a 4 e 6 a 9.** Resultado final: todos passam (o teste do dbt, 8, rodou à parte). O que saiu da execução:
- **Teste 1** (`READ COMMITTED`): o leitor vê 0 linhas antes do `COMMIT` do escritor e 1 depois. Na mesma transação do leitor, a 1ª instrução viu 1 linha e a 2ª viu 2: cada instrução vê o que estava commitado quando começou.
- **Teste 2** (gravação atômica do par): com falha forçada entre contrato e parcelas, o leitor viu `(0, 0)` tanto no procedimento quanto no script `begin/commit`. No script, o escritor viu `(1, 0)` antes do `ROLLBACK`, o que prova que o script começou a gravar.
- **Teste 3** (`SWAP` e post-hook): o `SWAP` de esquema com leitor concorrente deu contagens `[1, 2]` e zero leituras com erro. O post-hook em autocommit deixa o par parcial visível: o leitor viu `(v2, v1)` e depois `(v2, v2)`.
- **Teste 4** (ponto único de leitura): o registro de versões esconde a versão pendente (`v1` durante a gravação e com a pendente já commitada, `v2` só depois de publicar). Duas instruções na mesma transação do leitor podem misturar versões: viu 0 contrato `v2` e depois 1 parcela `v2`.
- **Teste 6** (soma de hash): a soma em SQL bateu com o cálculo independente em Python (`94575803482655694628`). A conversão hexadecimal com `TO_NUMBER`, a serialização de `OBJECT_CONSTRUCT(*)` e a soma em `NUMBER(38)` se confirmaram. A ordem física das colunas não muda o hash, e a coluna nula some da serialização. 20 mil linhas somaram 24 dígitos (acima de 2^64) e o `NUMBER(38)` comporta 5,4 × 10^18 linhas no pior caso. A cópia idêntica dá diferença zero, e a revisão de uma linha e a perda de uma linha divergem em contratos e quarentena. O `NUMBER(12,2)` serializa como `100.5`, sem o zero final, o que não importa porque a viva e a reexecução usam o mesmo motor.
- **Teste 7** (DDL em transação): `TRUNCATE` depois de um `INSERT` na transação é desfeito pelo `ROLLBACK` (3 linhas, como antes). `CREATE OR REPLACE` **não**: a transação já tinha fechado e a tabela ficou com 1 linha em vez de 3.
- **Teste 8** (`delete+insert`): o `dbt run` envia `BEGIN`, o `delete`, o `insert` e `COMMIT`, sem commit no meio. A falha entre o `delete` e o `insert` deixa o dia como estava (2 linhas para o leitor, 0 para o escritor antes do `ROLLBACK`). Sem transação, o dia perde as 2 linhas.
- **Teste 9** (procedimento armazenado): o `ROLLBACK` desfaz o par nos modos `OWNER` e `CALLER`. Um `CREATE TABLE` dentro do bloco **comita** o `INSERT` anterior: o leitor viu 1 contrato e 0 parcela. Um papel sem direito nas tabelas chama o procedimento no modo `OWNER` sem erro, e no modo `CALLER` recebe erro de objeto inexistente ou sem autorização (002003), que prova os direitos do chamador, mas não distingue só a falta de `INSERT`.

**Ajustes feitos nos testes durante a execução (desvios):**
- Teste 8: a heurística procurava o texto `begin;` e `commit;`, e o dbt manda `BEGIN` e `COMMIT` como instruções soltas. Passou a procurar a palavra inteira e foi conferida contra o log real do dbt.
- Teste 6: a preparação usava `'linha' || CHR(10) || 'dois'` dentro de `VALUES`, que o Snowflake recusa. Passou a usar `'linha\ndois'`.
- Teste 9, chamador sem direito: com papéis secundários ligados (padrão do usuário), a sessão do chamador herdava o `INSERT` do dono das tabelas e o `CALLER` não negava. O teste passou a executar `USE SECONDARY ROLES NONE` na sessão do chamador. Achado de desenho: quem chama um procedimento no modo `CALLER` herda os direitos dos papéis secundários da sessão.
- Para criar o esquema temporário, o papel do dbt não tinha `CREATE SCHEMA` no banco: foi concedido só para o teste (revogar depois). O papel do chamador do teste 9 é um papel de teste criado à parte (sem `INSERT`, com `USAGE` no banco e no warehouse, dado ao usuário que conecta e apagado no fim).

**Passo 4: caso de falha (setembro, dia 15 com outra semente).** A DAG `fechar_mes_sintetico` falhou em `comparar_e_travar`, e `descartar_copia` rodou com sucesso: nenhum objeto ficou no bucket de mês fechado, não houve `metadados.json` e nada foi travado. O `test_b` passou. Não foram colados o código de saída do roteiro nem a mensagem de divergência do log da tarefa.

**Passo 5: mês de sucesso (fevereiro de 2026).**
- Novembro de 2026 fechou com só 2 partições na bruta (o laço de extração parou antes do fim), então a `v1` dele ficou travada com 2 dias e não serve de prova. Janeiro também não serviu (o laço foi interrompido, e o dia 1 ficou sem contratos na bruta, provavelmente por um defeito plantado num contrato único do dia, hipótese não confirmada no bucket de rejeitados).
- Fevereiro, 17 dias extraídos (1 a 17): DAG `fechar_mes_sintetico` em `success`, duração de 1 h 10 min. `eliminar_hmac`, `copiar_mes`, as duas tarefas de sobrescrita, `eliminar_hmac_de_novo` e `comparar_e_travar` em sucesso, com `medir_qualidade` e `transformar_no_dbt` mapeadas por dia. `descartar_copia` e `fechamento_concluido` em `skipped`, como previsto para o sucesso; o run termina em `success`.
- O roteiro passou de 3600 s sem a DAG terminar e avisou para conferir na interface; a DAG terminou em `success` depois disso. O tempo por dia (Soda e dbt em série) leva o fechamento a mais de uma hora.
- `test_a` com `ZELO_MES=2026-02`: **diferença zero** em linhas e soma de hash nas quatro relações, com 17 dias cobertos de 28 (a `v1` fica retida em modo GOVERNANCE até 2026-12-12):

  | Relação | Linhas | Soma de hash |
  | --- | --- | --- |
  | `mart_n0_contratos` | 85 | 769291750686393988960 |
  | `int_contrato_parcelas` | 1462 | 13442345112817881639762 |
  | `quarentena_contratos` | 17 | 171113259287068980138 |
  | `quarentena_parcelas` | 17 | 175101050789553702614 |

**Ajustes feitos nos testes e nos scripts durante o passo 5 (desvios):**
- O guarda de log da regra 17 reprovou o `test_a` no encerramento: o log DEBUG do botocore tem números hexadecimais longos (assinaturas, identificadores de requisição) que passam por acaso na conferência de CPF, e o log ainda traz a chave de acesso. O `conftest.py` de `tests/ambiente_real` passou a limitar `botocore`, `boto3`, `urllib3` e `snowflake` a WARNING durante o teste. O `test_a` rodado de novo passou limpo.
- `ops/rodar-fluxo-sintetico.sh` reaproveita o túnel do Airflow se a API já responde na porta, em vez de abrir outro. Não confere o ambiente do túnel aberto.

**Surpresas e achados para a Manutenção:** não existe script em `ops/` para reextrair com `--semente` (o caso de falha usou a CLI da AWS direto); o `fluxo_sintetico` não tem parâmetro de semente; `metadados()` ainda aceita `somas_de_hash` opcional; nada impede os testes reais de rodar contra um banco de produção; o laço de extração pode parar sem aviso; o gerador planta defeito mesmo em dia com poucos contratos e pode zerar a bruta de contratos do dia; o `rodar-fluxo-sintetico.sh` reaproveita qualquer túnel na porta.

**Marca da T6:** `[x]`, porque o desenvolvedor rodou o roteiro e o fechamento de fevereiro deu diferença zero.

## Issue #225: chore: endurecer o fechamento e o roteiro do fluxo sintético

Data de abertura: 2026-12-08. Sem tarefa `T#` no plano antigo (achados da T6, issue 102).

### Plano aprovado
A issue vai em dois PRs por tema (limite de 10 arquivos): o PR A é o roteiro e a operação, e o PR B o fechamento e os metadados. Este diário cobre o PR A e o PR B.

- **Gerador:** de 1 a 5 contratos novos por dia de origem (`dias_de_origem=30`, `contratos_por_dia_max=5`), ids sequenciais, só a semente decide. Defeito de CPF e de valor negativo só entra em lote com mais de um registro, porque o dia 1 tinha um contrato e o defeito zerava a bruta. Descartados: zero contratos num dia, sortear só o total.
- **DAG `fluxo_sintetico`:** `Param` `semente` (padrão 7) e `somente_extracao` (padrão falso), `--semente {{ params.semente }}` na extração e um porteiro de curto-circuito entre a extração e a qualidade. Com `somente_extracao`, `medir_qualidade` e `transformar_no_dbt` ficam `skipped`. Descartados: DAG nova e `aws ecs run-task` direto.
- **Roteiro `ops/rodar-fluxo-sintetico.sh`:** `SEMENTE` e `SOMENTE_EXTRACAO` no `conf`; espera padrão por DAG (3600 s no fluxo, 10800 s no fechamento), com `ESPERA_MAXIMA` mandando; estouro sai com código 3 ("a DAG segue rodando"); túnel só reaproveitado com `REUTILIZAR_TUNEL=<ambiente>` igual ao argumento, e porta ocupada sem isso aborta com código 2; aviso de que rodar de novo depois de falha do fechamento passa por construção.
- **`ops/reextrair-dia.sh <ambiente> AAAA-MM-DD --semente N`:** delega ao roteiro com `SOMENTE_EXTRACAO=1`. O `somente_extracao` é necessário: rodar o fluxo inteiro refaria a viva e não divergiria.
- **Testes:** `tests/adapters/test_gerador_sintetico.py` novo, escrito antes do código (TDD: a regra está escrita e o contrato é estável); `tests/tasks/test_task_extracao.py` e `tests/integration/test_fluxo_sintetico.py` só trocam os números do semente 7 por propriedades calculadas do lote lido; `tests/airflow/test_dag_fluxo_sintetico.py` confere a cadeia com o porteiro, os parâmetros e a semente na extração, por leitura estática.
- **Fora do escopo:** o laço de extração que avisa ao parar (foi um Ctrl+C do desenvolvedor, não defeito); o teste que carrega as DAGs (decisão do desenvolvedor: o sandbox do pré-voo com Airflow descartável é dele; sem dependência Airflow nem job novo na CI); `eliminar_hmac` no fluxo diário; a ordem Soda e dbt; `docs/`. `metadados()`, `comparar` e o log da divergência são do PR B (seção abaixo).

### Decisões de design sem código neste PR
- **Descarte depois de divergência:** sem registro novo. Rodar o fechamento de novo depois de uma divergência passa por construção, porque a viva já tem o resultado novo; o roteiro avisa, e o `comparar` passa a logar a assinatura das duas pontas no PR B. Descartados: registro no S3 (exige Terraform) e bloqueio por parâmetro (exige estado).
- **`eliminar_hmac` não volta ao fluxo diário:** o security design elimina o HMAC no fechamento. O teto de 60 dias depende de fechar no prazo; fica só o registro aqui e a issue filha proposta abaixo. Descartados: eliminar todo dia (contraria o design) e aviso de prazo (feature nova).
- **Ordem "Soda de todos os dias, depois dbt de todos" mantida.** Evidência: fevereiro de 2026, 17 dias, diferença zero nas quatro relações. Uma divergência aborta o fechamento e não fecha errado.
- **Fechamento lento:** 1 h 10 min para 17 dias (fevereiro de 2026, homologação). Sem otimizar a DAG, porque a regra 11 pede medição antes e depois e não há ganho pedido; a resposta é a espera padrão de 10800 s e o código 3 no estouro.

### Verificação de documentação do Airflow
A imagem é a do Airflow 3.3.2. A página consultada foi a da versão estável (3.4.0 na consulta) e a do provedor standard 1.22.1: `from airflow.sdk import DAG, Param`; `Param(7, type="integer")` e `Param(False, type="boolean")` seguem o exemplo da página; `ShortCircuitOperator` em `airflow.providers.standard.operators.python`, com `ignore_downstream_trigger_rules` verdadeiro por padrão (pula todos os tarefas abaixo); a `conf` do dagRun sobrescreve os `params` (depende de `core.dag_run_conf_overrides_params`, verdadeiro por padrão); `{{ params.semente }}` renderiza como texto, o que serve para a linha de comando. Não foi conferida a página da 3.3.2 em si, e o carregamento da DAG num Airflow real é do desenvolvedor.

### Desvios
- 2026-12-08: o desenvolvedor retirou do escopo o teste que carrega as DAGs (já no handoff de design). Motivo: o sandbox do pré-voo, com Airflow descartável, é dele. Substitui: o critério "um teste carrega as DAGs" da issue.
- 2026-12-08: a revisão por subagente recebeu a issue, as regras e a checklist coladas no pedido, e o diff por `git diff` e pela leitura dos dois arquivos novos, porque ele cabe melhor lido do disco. Motivo: o diff passa de 400 linhas. Substitui: nenhuma tarefa.

### Evidência da revisão
Revisão por subagente (contexto novo, obrigatória: testes criados, reprocessamento e gate): sem achado alto nem médio; pedido atendido, sem escopo extra. Tratados: a semente com zero à esquerda (`007`) passava na regex e quebrava o `jq` sem mensagem (regex agora `^(0|[1-9][0-9]*)$` nos dois scripts); o limiar `> 1` dos contratos não tinha teste de fronteira (caso de exatamente dois contratos) e o das parcelas não era alcançável com 3 parcelas por contrato (teste com `PARCELAS_POR_CONTRATO` trocada para 1); a asserção de `bons.height` recalculava a fórmula do código (agora `lido.height - 2`, com o motivo: um CPF malformado e uma duplicata exata); os códigos de saída entraram no cabeçalho do `reextrair-dia.sh`. Sem tratamento: o achado de função longa apontou `_gerar`, que não existe (`_base` tem cerca de 30 linhas); o teste do porteiro que confere o texto-fonte é a limitação aceita do teste estático, sem Airflow; o nome do teste do import mistura duas asserções (baixa); o laço de busca de semente nos testes de borda falha de forma explícita se nenhuma serve.

Checklist da seção 4.7 aplicada pelo revisor: itens 4 a 6, 9 a 15 em sim ou não se aplica; itens 1 e 8 com "parcial" nas asserções que derivam do lote lido (aceito: o tamanho do lote deixou de ser constante de propósito, e o `-1`, o `1` e o `-2` fixam a regra); item 3 tratado com os dois testes de fronteira; item 7 com a limitação do teste estático.

Gates locais (2026-12-08): `uv run pytest` com 552 passando e 26 pulados; `uv run ruff check --no-cache .` e `uv run ruff format --check --no-cache .` limpos; `uv run lint-imports` com 2 contratos mantidos; `shellcheck ops/*.sh` sem achado; `gitleaks dir` sem vazamento; `python3 .github/checks/gate_citacoes.py` ok. O desenvolvedor roda o que exige ambiente real: `ops/reextrair-dia.sh homologacao <data> --semente N` deve deixar `medir_qualidade` e `transformar_no_dbt` em `skipped`; o roteiro com a porta ocupada e sem `REUTILIZAR_TUNEL` deve abortar com 2; um fechamento longo deve sair com 0 ou 3, nunca com 1 por tempo. A IA só exercitou as recusas de argumento, que saem antes de abrir `.env` ou túnel.

### Decisões que viraram ADR ou correção
Nenhuma neste PR. Uma só issue filha `update_docs`, por decisão do desenvolvedor em 2026-12-08, acumula o que o PR A e o PR B pedirem e só é aberta depois do PR B. Do PR A entram a seção 3 do LLD (rodar de novo depois de divergência passa por construção) e a seção 4.4 do security design (o teto do HMAC depende de fechar no prazo).

### PR B: fechamento e metadados
Escopo: `metadados()` com `somas_de_hash` obrigatório e o log da divergência no `comparar`. Quatro arquivos de código e este diário.

- **`metadados()`:** `somas_de_hash` sem padrão e sem o ramo que omitia o campo; o campo entra sempre. O único chamador de produção (`comparar`) já o passava. Teste primeiro (TDD: regra escrita, contrato estável): a chamada sem o argumento levanta `TypeError`.
- **Log da divergência:** em `_medir_de_novo`, ao `conferir_reproducao` levantar `ReproducaoDivergente`, loga um aviso com mês, nível, contagem e soma de hash da cópia e da reexecução, e relança a mesma exceção. Só números e nível, sem dado pessoal. O comportamento do fechamento não muda: a cópia é apagada e nada é travado, como antes. Para no primeiro nível que diverge, e o docstring diz isso.
- **Rodar de novo:** sem registro novo, como decidido no PR A. A viva já tem o resultado novo, então o aviso é o único rastro das duas assinaturas.

### Evidência da revisão (PR B)
Revisão por subagente (contexto novo; obrigatória: testes criados, reprocessamento, dado pessoal em log, gate): sem achado alto; pedido atendido, sem escopo extra. Tratados: o log não trazia o mês (agora `mes=`); só o primeiro nível divergente é logado (aceito, dito no docstring, com teste da divergência só no segundo nível); o teste do canário no cofre não exercia o risco, porque a função só vê inteiros e o nome do nível, e foi removido (a função não recebe nem devolve campo pessoal; o plugin de log sem dado pessoal e `verificar_registros` seguem cobrindo o aviso); o teste do caso "igual" afirmava uma substring fraca (agora nenhum registro de nível aviso ou acima). Sem tratamento (baixa): `match="somas_de_hash"` do `TypeError` depende do texto do Python (estável); o filtro por nível no teste é só seleção; log em `chave=valor` no texto, o padrão do módulo.

Checklist da seção 4.7 aplicada pelo revisor: itens 1, 2, 4 a 6, 9 a 13 em sim; 15 não se aplica; itens 3, 7, 8 e 14 com "parcial" nos pontos acima, tratados ou aceitos.

Gates locais (2026-12-08): `uv run pytest` com 556 passando e 26 pulados; `uv run ruff check --no-cache .` e `uv run ruff format --check --no-cache .` limpos; `uv run lint-imports` com 2 contratos mantidos; `gitleaks dir` sem vazamento; `python3 .github/checks/gate_citacoes.py` ok. Nenhum script alterado, então sem shellcheck. Execução real (fechamento na homologação) é do desenvolvedor.

### Pendências do PR B para a issue filha `update_docs`
A decisão do desenvolvedor de 2026-12-08 mantém uma só issue filha, aberta depois do PR B. Além do que veio do PR A (LLD seção 3 e security design 4.4), o PR B pede: o ponto em aberto da ADR 0011 sobre a reexecução depois de divergência (`ti-35`), que passa a ter resposta (sem registro novo; o `comparar` loga as duas assinaturas); e a linha do LLD que descreve o `metadados.json`, se citar a soma como opcional (conferir). Nada de `docs/` entra neste PR.
