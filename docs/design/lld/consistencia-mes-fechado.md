---
Status: Em vigor
Versão: 1.3
Atualizado em: 2026-11-12
---

# Low-level design (LLD) de consistência e mês fechado

> **Escopo:** define como o contrato e as parcelas fecham juntos, como um período se reexecuta (inclusive backfill e revisão de mês fechado), como o mês fechado é copiado e aprovado, e como a prévia sinaliza a fonte faltante. Detalha o que as [ADRs 0009](../../decisions/0009-transformar-com-dbt-core-no-redshift.md) e [0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) decidiram e não as reabre. O mecanismo de gravação atômica é **provisório**: a escolha final depende de teste no Redshift real ([seção 8](#roteiro-ambiente-real)). A terminologia segue o [glossário](../../glossario.md).

<a name="escopo-e-nao-metas"></a>
## 1. Escopo e não-metas

**Entra neste documento:**

- a unidade de consistência, o ponto único de leitura e a ordem de tentativa do mecanismo de gravação do par ([seção 2](#unidade-de-consistencia));
- a reexecução de período e o backfill ([seção 3](#reexecucao-e-backfill));
- a cópia do mês fechado e a marca de aprovação ([seção 4](#mes-fechado));
- a revisão de mês fechado, com motivo, versão e limite ([seção 5](#revisao));
- o que é "igual" no teste de reprodutibilidade ([seção 6](#igual-na-reproducao));
- a sinalização de fonte faltante na prévia ([seção 7](#fonte-faltante));
- o roteiro dos testes que exigem ambiente real ([seção 8](#roteiro-ambiente-real)).

**Não-metas:**

- Não escolhe o mecanismo final de atomicidade: registra a ordem de tentativa, e o teste decide.
- Não define as camadas, o grão dos marts nem o modelo temporal: o dono é [camadas e modelo temporal](./modelo-dimensional/camadas-e-modelo-temporal.md).
- Não define a ficha de carga, o critério de "igual" da deduplicação nem o dado tardio: o dono é [cargas](./sources/cargas.md).
- Não define o contrato nem as colunas que ele exige: o dono é o [contrato por source](./sources/contrato-por-source.md).
- Não define o formato do hash por linha nem a ferramenta que a Controladoria usa para gravar a marca de aprovação: são detalhes de implementação.
- Não copia valor de outro documento: aponta para o dono do fato.

<a name="unidade-de-consistencia"></a>
## 2. Unidade de consistência

A [unidade de consistência](../../glossario.md) tem dois tipos ([guidelines, seção 4.2](../engineering-guidelines.md#unidade-de-consistencia)): por entidade e por partição. Neste LLD a unidade por entidade é o **par contrato e parcelas** da [source 1](./sources/cargas.md#ficha-source-1-credito), e a unidade por partição é o mês fechado. Esta seção trata do par.

<a name="ponto-unico-de-leitura"></a>
### 2.1 Ponto único de leitura

O leitor externo (marts, consumo, teste de invariante) lê o par pela **versão publicada no registro de versões**: uma tabela que diz, para cada mês de referência, qual versão da publicação está publicada. Uma versão pendente não aparece nela, e por isso não aparece para o leitor. Esse desenho vale com qualquer mecanismo de escrita por baixo e não depende do resultado do teste de transação.

**Alerta.** A garantia só vale se o leitor lê as duas tabelas na mesma query ou na mesma transação. Dois `SELECT` em autocommit podem cair um de cada lado do `COMMIT` de quem escreve ([AWS, isolamento](https://docs.aws.amazon.com/redshift/latest/dg/c_serial_isolation.html)). Todo consumo do par passa pela visão que junta contrato e parcelas e filtra a versão publicada, em uma só query.

<a name="gravacao-atomica"></a>
### 2.2 Gravação atômica do par no `int`

O `int` precisa gravar contrato e parcelas de modo que nenhum estado parcial fique à vista. Os fatos que limitam o desenho, segundo as fontes citadas:

- O Redshift tem transação multitabela, e o leitor só vê o snapshot já commitado ([AWS, `BEGIN`](https://docs.aws.amazon.com/redshift/latest/dg/r_BEGIN.html)).
- `TRUNCATE` faz commit. Um procedimento armazenado chamado dentro de um bloco de transação roda na transação de quem chamou e não pode emitir `COMMIT`, `ROLLBACK` nem `TRUNCATE` ([AWS, procedimentos e transação](https://docs.aws.amazon.com/redshift/latest/dg/stored-procedure-transaction-management.html)).
- O dbt-redshift roda cada modelo em um `BEGIN` e `COMMIT` próprios, e o pedido de uma transação que cubra vários modelos está aberto e bloqueado ([dbt-adapters#636](https://github.com/dbt-labs/dbt-adapters/issues/636)).
- Os hooks de um modelo rodam na transação desse modelo ([dbt, hooks](https://docs.getdbt.com/reference/resource-configs/pre-hook-post-hook)).

Nenhuma fonte oficial fecha a questão, então o projeto fixa uma **ordem de tentativa** 🧭, e o teste da [seção 8](#roteiro-ambiente-real) decide:

| Ordem | Candidata | Como grava o par | Limite conhecido |
| --- | --- | --- | --- |
| 1 | A: procedimento armazenado | um `CALL` grava contrato e parcelas num só bloco | não pode emitir `COMMIT`, `ROLLBACK` nem `TRUNCATE`, então a substituição usa `DELETE` e `INSERT` |
| 2 | B: macro com `BEGIN` e `COMMIT` via `run-operation` | a macro abre o bloco, executa as duas gravações e fecha | o dbt gerencia a própria transação, e o encaixe da macro com ela precisa de teste |
| 3 | E: post-hook do modelo do contrato | o hook grava as parcelas na transação do modelo | o `run_query` e o OID de relação em hook têm relato de problema ([dbt-adapters#642](https://github.com/dbt-labs/dbt-adapters/issues/642)) |

**Descartada:** a candidata C, troca de esquema com `RENAME`. Não há afirmação oficial de atomicidade para o leitor, e a issue [dbt-adapters#2162](https://github.com/dbt-labs/dbt-adapters/issues/2162) relata `relation does not exist` nesse padrão. O teste 3 da seção 8 só confirma a exclusão.

**Descartada:** escolher A, B ou E agora, sem teste. Se o teste mostrar que nenhuma das três evita o estado parcial, o ponto único de leitura da seção 2.1 continua protegendo o leitor, e a invariante entre as duas tabelas passa a ser testada sobre a versão publicada.

<a name="reexecucao-e-backfill"></a>
## 3. Reexecução de período e backfill

Reexecutar um período, fazer backfill e fechar o mês usam **o mesmo caminho**. O período é parâmetro (`--vars` do dbt, [dbt, `var`](https://docs.getdbt.com/reference/dbt-jinja-functions/var)), e a execução sobrescreve por partição, como manda a [regra 1](../engineering-guidelines.md#regra-determinismo-idempotencia). Um só código, sem segundo caminho que possa divergir.

- **Sobrescrita por partição.** O dbt-redshift suporta as estratégias `append`, `merge`, `delete+insert` e `microbatch`, e `delete+insert` é o padrão quando há `unique_key` ([dbt, configurações do Redshift](https://docs.getdbt.com/reference/resource-configs/redshift-configs)). O caminho é `delete+insert` por `unique_key`: apaga as linhas do período e insere as novas ([dbt, estratégias incrementais](https://docs.getdbt.com/docs/build/incremental-strategy)). A página de configurações do Redshift não lista `insert_overwrite`, e a AWS descreve para tabela nativa o padrão de staging com `DELETE` por junção e `INSERT` ([AWS, staging](https://docs.aws.amazon.com/redshift/latest/dg/t_updating-inserting-using-staging-tables-.html)).
- **Período no mês corrente ou na prévia.** A reexecução reescreve as mesmas linhas, porque a bruta é imutável e a data de processamento é parâmetro ([camadas, reexecução](./modelo-dimensional/camadas-e-modelo-temporal.md#camadas)).
- **Período que toca mês fechado.** Nunca sobrescreve a versão fechada. Gera uma versão nova, pela [revisão da seção 5](#revisao).
- **Backfill.** É a mesma reexecução com um intervalo maior. Não existe caminho próprio nem limite de "só até o mês corrente". Quem limita o alcance para trás é a retenção da bruta e a pré-condição da [seção 5.2](#limite-da-revisao).

O fluxo de falha e recuperação do [HLD, seção 5.4](../system-design-hld.md#54-falha-e-recuperação) aponta para este caminho.

<a name="mes-fechado"></a>
## 4. Mês fechado: cópia e marca de aprovação

<a name="copia-do-mes-fechado"></a>
### 4.1 Conteúdo da cópia

A cópia do mês fechado leva **N1, N0, o par contrato e parcelas do `int` e a quarentena do mês**, cada um em prefixo próprio por nível no S3. O N1 traz o identificador substituto do cliente e o N0 não, então o acesso à cópia segue o acesso por nível ([camadas e modelo temporal](./modelo-dimensional/camadas-e-modelo-temporal.md#camadas)).

O par entra porque a [ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) pede contagem e soma de verificação por unidade de consistência, e a unidade é o par: sem ele na cópia, o teste não teria com o que comparar. A quarentena entra porque a [regra 12 das guidelines](../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena) a põe no que se reproduz no mês fechado. Ela só é copiada **depois de o papel separado eliminar o HMAC** do campo omitido ([security design, quarentena](../security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)), então a cópia guarda o registro mascarado, a regra violada, a versão da regra e, nos campos omitidos, só o motivo. O acesso ao prefixo da quarentena é o do N1, porque o registro traz o identificador substituto. A ordem do fechamento é: eliminar o HMAC, copiar, reexecutar e comparar.

Os pagamentos ficam de fora, porque a bruta guarda a origem pelo prazo de retenção do [security design](../security-design/retencao-e-exclusao.md#retencao-camada-bruta).

A saída para o Parquet é por `COPY INTO <location>` direto no bucket final, um comando por nível (N1, N0, par e quarentena), sem `PARTITION BY`, com `INCLUDE_QUERY_ID = TRUE`, `HEADER = TRUE` e `DETAILED_OUTPUT = TRUE`, que devolve a contagem de linhas por arquivo ([Snowflake, `COPY INTO <location>`](https://docs.snowflake.com/en/sql-reference/sql/copy-into-location)). O bucket não tem retenção padrão: o pipeline aplica a retenção em cada objeto depois que a contagem por arquivo bate, e só publica a versão depois de conferir a retenção ([ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). Se o unload falha, o pipeline apaga os arquivos antes de travar. O comportamento do `COPY INTO` com Object Lock não está documentado 🧭 (teste 5 da seção 8).

<a name="marca-de-aprovacao"></a>
### 4.2 Marca de aprovação

A aprovação da conciliação pela Controladoria chega ao pipeline por uma **marca de aprovação** no S3: um arquivo pequeno com o mês de referência, a versão e o aprovador, sem dado pessoal, gravado num prefixo próprio com versionamento e Object Lock. Um sensor do Airflow detecta a marca.

- **Registro da aprovação.** A marca é o registro da aprovação que a [ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) pede nos metadados de cada versão, e vira evidência imutável para a [US3](../../intention/user-stories.md).
- **Versão 1.** A marca do mês e da versão 1 dispara o fechamento do [HLD, seção 5.2](../system-design-hld.md#52-fechamento-mensal): construção do par, limite de rejeitados, eliminação do HMAC da quarentena, cópia, reexecução e comparação.
- **Versão n+1.** A construção é disparada pela revisão ([seção 5](#revisao)), e a versão só é publicada no registro de versões com a marca do mês e da versão.

**Descartadas:** parâmetro manual da DAG, porque a aprovação viraria um clique do time de dados. **Até a Controladoria ter ferramenta de escrita** 🧭, a aprovação vale como uma linha de aprovação no registro de versões, que pede uma interface que a Controladoria não tem hoje ([seção 9](#pontos-em-aberto)).

<a name="revisao"></a>
## 5. Revisão de mês fechado

A **revisão** é a versão nova de um mês já fechado. O número fechado só muda com a Controladoria, e a versão anterior continua guardada ([guidelines, seção 2.3, item 7](../engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)).

<a name="gatilho-da-revisao"></a>
### 5.1 Gatilho e motivo

O **time de dados dispara** a DAG com o período e um **motivo de lista fechada**, que vai para os metadados da versão:

1. registro da quarentena corrigido;
2. dado tardio ([cargas, dado tardio](./sources/cargas.md#dado-tardio));
3. estorno depois do fechamento ([cargas, source 1](./sources/cargas.md#ficha-source-1-pagamentos));
4. ajuste contábil depois do fechamento ([cargas, source 8](./sources/cargas.md#ficha-source-8));
5. correção de código.

A versão n+1 fica pendente e **só é publicada com a marca de aprovação do mês e da versão** ([seção 4.2](#marca-de-aprovacao)). A Controladoria continua dona do número, sem canal novo, e o registro da aprovação fica completo em toda versão.

**Descartadas:** revisão direta pelo desenvolvedor, e pedido e aprovação pela Controladoria em canal novo.

<a name="limite-da-revisao"></a>
### 5.2 Limite de tempo e pré-condição

O limite de tempo da revisão é a **retenção da bruta** do [security design](../security-design/retencao-e-exclusao.md#retencao-camada-bruta), sem número novo ([ADR 0003](../../decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md)). Além do tempo, vale uma **pré-condição**: a reexecução do período, com o código e as versões fixados daquela versão, reproduz a versão anterior com diferença zero ([seção 6](#igual-na-reproducao)). Se não reproduz, a revisão para e o desenvolvedor investiga antes de seguir.

**Descartadas:** um número fixo de meses com exceção, e limite só por tempo. A Controladoria pode fixar um prazo menor que a retenção ([seção 9](#pontos-em-aberto)).

<a name="igual-na-reproducao"></a>
## 6. O que é "igual" no teste de reprodutibilidade

O teste compara a reexecução com a cópia por **contagem de linhas** e por **soma de verificação**, ambas por unidade de consistência ([guidelines, seção 4.5](../engineering-guidelines.md#reprodutibilidade-mes-fechado)). O que entra na soma:

- **Todas as colunas do contrato, exceto as listadas como fora do critério de igual no dicionário** ([dicionário](./sources/dicionario-das-sources.md#forma-do-dicionario)). É a mesma regra de "igual" da duplicata ([cargas, critério de igual](./sources/cargas.md#igual-e-deduplicacao)): um critério só.
- **Quarentena.** O "igual" é o registro mascarado, a regra violada e a versão da regra, sem o HMAC, que já foi eliminado antes da cópia e fica fora da soma ([security design](../security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)).
- **Um hash por linha, somado.** A soma não depende da ordem das linhas, então a ordenação não entra no resultado. O formato do hash é detalhe de implementação.

**Descartadas:** só chaves e medidas, porque um atributo descritivo mudaria sem ser visto; linha completa com as colunas fora do critério de igual, porque exigiria que elas fossem determinísticas e daria falso alarme.

<a name="fonte-faltante"></a>
## 7. Fonte faltante na prévia

A [US7](../../intention/user-stories.md) pede saber quando um fechamento está incompleto. O estado de cada source é guardado numa **tabela de controle de sources**, com uma linha por source e mês de referência:

| Coluna | Papel |
| --- | --- |
| source | a source do v1 |
| mês de referência | o mês a que o estado se refere |
| estado | `recebida`, `atrasada` ou `estimada` |
| data esperada | a data do [calendário de entrega](../../intention/business-context.md#calendario-entrega-esperado-sources) |

- **Prévia.** Uma visão sobre os marts lê a tabela e marca, em cada publicação, o que falta e o que foi estimado. A tabela fica fora do grão do N1 e do N0, porque o estado do lote não é grão de negócio, e uma linha do N0 mistura várias sources. A estimativa das sources 7 e 8 segue as regras das fichas ([source 7](./sources/cargas.md#ficha-source-7), [source 8](./sources/cargas.md#ficha-source-8)).
- **Fechamento.** O fechamento consulta a mesma tabela e só fecha com todas as sources em `recebida`.
- **Alerta.** A métrica do CloudWatch do [alerta de atraso](../system-design-hld.md#53-alerta-de-atraso) é gerada a partir da tabela, para haver uma só fonte de verdade.

**Descartadas:** coluna de estado no mart, e coluna no mart mais tabela.

<a name="roteiro-ambiente-real"></a>
## 8. Roteiro dos testes em ambiente real

A IA escreve os testes, e o desenvolvedor os roda no ambiente real, com dado sintético de semente fixa ([guidelines, seção 4.5](../engineering-guidelines.md#reprodutibilidade-mes-fechado)). A IA não executa em ambiente real.

| # | Teste | Resultado esperado | Decide |
| --- | --- | --- | --- |
| 1 | Consultar `stv_db_isolation_level` e `svv_redshift_databases` no workgroup | o nível de isolamento padrão do Redshift Serverless | a divergência entre as páginas da AWS ([seção 9](#pontos-em-aberto)) |
| 2 | Para cada candidata (A, B, E), forçar uma falha entre a gravação do contrato e a das parcelas, e ler com outro leitor | nenhum estado parcial visível ao leitor | a candidata da [seção 2.2](#gravacao-atomica) |
| 3 | Testar o `RENAME` de esquema como publicação | o leitor vê estado inexistente ou parcial | a exclusão da candidata C |
| 4 | Ler contrato e parcelas na mesma query e na mesma transação, e confirmar que o registro de versões esconde a versão pendente | o leitor nunca vê a versão pendente | o ponto único de leitura ([seção 2.1](#ponto-unico-de-leitura)) |
| 5 | `COPY INTO <location>` de N1, N0, do par e da quarentena (com o HMAC já eliminado) para Parquet, por prefixo, com `DETAILED_OUTPUT = TRUE`, com e sem Object Lock, com a retenção por objeto aplicada depois da conferência, com a limpeza de um unload falho e dentro de bloco de transação | arquivos, contagem por arquivo e retenção por prefixo conferem | a cópia da [seção 4.1](#copia-do-mes-fechado) |
| 6 | Reexecutar um período e comparar contagem e soma de hash com a versão fechada, incluindo a quarentena, um caso de revisão e um caso em que a reprodução falha | diferença zero na reprodução, e parada quando ela falha | a regra "igual" ([seção 6](#igual-na-reproducao)) e o limite da [seção 5.2](#limite-da-revisao) |

<a name="pontos-em-aberto"></a>
## 9. Premissas e pontos em aberto

A linha com 🧭 é premissa do projeto, não validada, com o gatilho que a reabre. As demais são pontos em aberto.

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-02-gravacao-atomica-par"></a>Mecanismo de gravação atômica do par no `int`. O plano de volta segue a ordem A, B, E conforme o teste | desenvolvedor | testes 2 a 4 da seção 8, antes de implementar o `int` |
| <a name="ti-01-isolamento-redshift"></a>Nível de isolamento padrão do Redshift Serverless. As páginas da AWS divergem: isolamento e `CREATE DATABASE` dizem `SNAPSHOT`, e `BEGIN` diz `SERIALIZABLE` | desenvolvedor | teste 1 da seção 8, no workgroup real |
| <a name="ti-03-run-operation-call-troca-esquema"></a>Não confirmado nas fontes lidas: o código de `run_operation`, um exemplo oficial de `CALL` em post-hook e padrões de troca de esquema em Redshift. Materialização customizada com duas relações não tem suporte documentado | desenvolvedor | testes 2 e 3 da seção 8 |
| 🧭 Até a Controladoria fixar o prazo mínimo para aceitar uma revisão, o limite é a retenção da bruta, de 5 anos ([ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)) | Controladoria | a Controladoria fixar o prazo |
| 🧭 A marca de aprovação é gravada como linha de aprovação no registro de versões, até a Controladoria ter ferramenta para gravá-la no S3 ([seção 4.2](#marca-de-aprovacao)) | Controladoria | definir a ferramenta de escrita |
| 🧭 A leitura do prefixo do N1 é por papel, e as versões antigas do mês fechado ficam só no S3, com o Redshift guardando a vigente | Controladoria e desenvolvedor | antes de implementar o `UNLOAD` |
| <a name="ti-04-unload-object-lock"></a>Substituído pelo [`ti-33`](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#ti-33-saida-do-mes-fechado) da ADR 0011: `COPY INTO` com Object Lock, retenção por objeto, `DeleteObject`, unload falho e unload dentro de bloco de transação | desenvolvedor | teste 5 da seção 8 |

Os pontos herdados seguem nos documentos donos: o roteiro do `check_cols` e o custo de reler a bruta em [camadas e modelo temporal](./modelo-dimensional/camadas-e-modelo-temporal.md#pontos-em-aberto), e a premissa da marca `tardio` em [cargas](./sources/cargas.md#pontos-em-aberto).

<a name="fontes"></a>
## 10. Fontes

1. AWS, Amazon Redshift: [staging para atualizar dados](https://docs.aws.amazon.com/redshift/latest/dg/t_updating-inserting-using-staging-tables-.html), [`BEGIN`](https://docs.aws.amazon.com/redshift/latest/dg/r_BEGIN.html), [isolamento serializável](https://docs.aws.amazon.com/redshift/latest/dg/c_serial_isolation.html), [procedimentos armazenados e transação](https://docs.aws.amazon.com/redshift/latest/dg/stored-procedure-transaction-management.html) e [`UNLOAD`](https://docs.aws.amazon.com/redshift/latest/dg/r_UNLOAD.html): transação multitabela, regras de `COMMIT` e `TRUNCATE` em procedimento, e manifesto com contagem por arquivo.
2. dbt Labs: [hooks](https://docs.getdbt.com/reference/resource-configs/pre-hook-post-hook), [`run_query`](https://docs.getdbt.com/reference/dbt-jinja-functions/run_query), [`var`](https://docs.getdbt.com/reference/dbt-jinja-functions/var), [estratégias incrementais](https://docs.getdbt.com/docs/build/incremental-strategy) e [configurações do Redshift](https://docs.getdbt.com/reference/resource-configs/redshift-configs): transação do modelo, passagem do período e estratégias suportadas. A página de configurações do Redshift foi lida inteira em 2026-10-29. A tabela de estratégias por adaptador da página de estratégias não foi conferida célula a célula.
3. dbt-adapters, issues [#636](https://github.com/dbt-labs/dbt-adapters/issues/636) (transações no dbt-redshift), [#642](https://github.com/dbt-labs/dbt-adapters/issues/642) (OID em hook) e [#2162](https://github.com/dbt-labs/dbt-adapters/issues/2162) (`RENAME`): relatos de comportamento, não documentação oficial.
