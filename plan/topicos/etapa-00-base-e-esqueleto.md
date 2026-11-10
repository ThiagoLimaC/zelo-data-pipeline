---
Status: Em vigor
Versão: 1.2
Atualizado em: 2026-11-09
---

# Etapa 0: base compartilhada e esqueleto

> **Escopo:** plano de tópico da etapa 0. Quebra a etapa em componentes, contratos e dados, pontos de medição e pronto, e lista as tarefas que viram issues. A sequência e o ritmo estão no [plano global](../plano-global.md), e o método está na [metodologia](../metodologia.md). Os termos seguem o [glossário](../../docs/glossario.md).

**Estado:** a executar. Quando a etapa fechar, esta linha passa a "concluída em `<data>`, PR `<link>`" e o arquivo fica congelado.
**Milestone:** uma só para a etapa (tópico, etapa e milestone são 1 para 1 para 1), de 2026-11-09 a 2026-11-20 ([prazo e justificativa](../plano-global.md#milestones)).
**Tempo gasto:** a registrar quando a etapa fechar.

<a name="objetivo-e-fatia"></a>
## 1. Objetivo e fatia

Montar a base que todas as etapas usam e provar, na AWS, um fluxo sintético completo: a borda, a camada bruta, a tratada, um mart e o mês fechado, com reexecução que dá diferença zero. A fatia é vertical e usa dado sintético de semente fixa, sem source real. A etapa não atende user story: entrega a base e o esqueleto, e o que o negócio confere é o resultado do fluxo sintético.

Por que o fluxo vai à AWS desde já: o design marca vários pontos como a confirmar em ambiente real, e só o esqueleto na AWS os exercita cedo. A IA escreve o código e os testes, e o desenvolvedor aplica e executa, conforme o [limite de ação sobre destino real](../../docs/design/engineering-guidelines.md#limites-da-ia).

A camada de prompt (o [`prompt.md`](../prompt.md), a linha do fluxo no `CLAUDE.md`, os hooks e as permissões) é preparada com o plano global. O desenvolvedor instala os hooks e o `settings.json` antes da primeira tarefa, e a camada não é tarefa desta etapa. Os dois subagentes ficam para depois de definidos ([itens adiados](../plano-global.md#itens-adiados)).

<a name="componentes"></a>
## 2. Componentes

Todos em versão mínima, a ampliar nas etapas seguintes. O dono do desenho é o [HLD](../../docs/design/system-design-hld.md#3-contêineres) e o [documento de infraestrutura](../../docs/design/infrastructure-design/componentes-e-custo.md#componentes).

| Componente | O que a etapa constrói |
| --- | --- |
| Rede e região | VPC única em São Paulo, sub-redes pública e privada, NAT ([ambientes](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes)) |
| Armazenamento | buckets de entrada (pouso, sem Object Lock), da camada bruta e do mês fechado (estes com Object Lock) ([ADR 0005](../../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [ADR 0014](../../docs/decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md#decisão)) |
| Segredos e observabilidade | Secrets Manager e CloudWatch com o log estruturado ([ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0012](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão)) |
| Orquestração | Airflow em contêiner próprio, com o banco de metadados, passando a data de processamento ([ADR 0007](../../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão)) |
| Camada tratada e marts | Redshift Serverless, um esquema por nível de acesso ([ADR 0010](../../docs/decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#decisão)) |
| Transformação | dbt Core com versão fixada ([ADR 0009](../../docs/decisions/0009-transformar-com-dbt-core-no-redshift.md#decisão)) |
| Mapa de identificadores | guarda a correspondência entre o identificador e o original mascarado, com acesso restrito; o local está em aberto no design 🧭 ([HLD](../../docs/design/system-design-hld.md#3-contêineres)) |
| Extração e validação | função de extração em Polars, validação do contrato antes da bruta e mascaramento ([ADR 0013](../../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [ADR 0015](../../docs/decisions/0015-validar-o-dado-antes-da-camada-bruta.md#decisão)) |
| Qualidade | verificação de qualidade e quarentena ([ADR 0012](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão)) |
| Mês fechado | cópia em Parquet por mês e versão ([ADR 0011](../../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão)) |
| CI e gates | os gates de código da CI, ao lado dos de links e de citações que já existem ([gates](../../docs/design/engineering-guidelines.md#gates)) |
| Acesso da CI e deploy | papel de acesso à AWS por OIDC, de vida curta e restrito por recurso e por prefixo, e o workflow de deploy no teste e em produção com aprovação manual ([deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao), [segredos e credenciais](../../docs/design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)) |

A ferramenta de infraestrutura como código (IaC) é o Terraform, em escopo mínimo, decidido na [ADR 0016](../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md). O design tratava a IaC como evolução da v2 ([ambientes e recuperação](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes), [pontos em aberto](../../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto)), e a T1 corrigiu esses trechos para apontar para a ADR.

<a name="contratos-e-dados"></a>
## 3. Contratos e dados

- **Dado sintético de semente fixa**, sem dado pessoal real. O fluxo inclui, de propósito, um campo pessoal fictício para provar o mascaramento, um registro que viola a qualidade (para a quarentena) e um lote que viola o contrato (para o aborto) ([origem do dado do teste](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#origem-do-dado-do-teste)).
- **Contrato mínimo** de uma entidade sintética, com esquema, tipos e chaves explícitos ([regra do esquema](../../docs/design/engineering-guidelines.md#regra-esquema-tipos-explicitos)). O formato do contrato é o da ADR 0012.
- **Mês fechado** de um período sintético, gravado como cópia com versão, e reexecução do mesmo período comparada com a versão fechada ([reprodutibilidade de mês fechado](../../docs/design/engineering-guidelines.md#reprodutibilidade-mes-fechado)).

<a name="pontos-de-medicao"></a>
## 4. Pontos de medição

Pontos `ti-` que o fluxo sintético exercita 🧭. O resultado de cada um entra no documento dono pelo fluxo normal de documentação, e nenhum é critério de pronto ([metodologia](../metodologia.md#pronto)).

| Ponto | O que mede | Onde o roteiro está |
| --- | --- | --- |
| [`ti-01`](../../docs/design/lld/consistencia-mes-fechado.md#ti-01-isolamento-redshift) | nível de isolamento padrão do Redshift Serverless | teste 1 do [roteiro em ambiente real](../../docs/design/lld/consistencia-mes-fechado.md#roteiro-ambiente-real) |
| [`ti-02`](../../docs/design/lld/consistencia-mes-fechado.md#ti-02-gravacao-atomica-par) | mecanismo de gravação atômica do par | testes 2 a 4 do roteiro |
| [`ti-03`](../../docs/design/lld/consistencia-mes-fechado.md#ti-03-run-operation-call-troca-esquema) | `run_operation`, `CALL` em post-hook e troca de esquema | testes 2 e 3 do roteiro |
| [`ti-04`](../../docs/design/lld/consistencia-mes-fechado.md#ti-04-unload-object-lock) | `UNLOAD` com Object Lock e dentro de transação | teste 5 do roteiro |
| [`ti-06`](../../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#ti-06-reler-bruta-tabela-externa) | custo e viabilidade de reler a bruta por tabela externa a cada derivação do `int` | transformação do fluxo |
| [`ti-08`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-08-sobrescrita-data-modificacao) | novo envio atualiza a data de modificação do objeto no bucket de entrada | teste no bucket de entrada |
| [`ti-09`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec) | custo e versão mínima do ECS Exec no Fargate | teste no contêiner do Airflow |
| [`ti-10`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-10-trafego-nat) | tráfego do NAT por imagens e chamadas a serviços da AWS | medição durante o fluxo |
| [`ti-11`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-11-soda-aviso-erro), [`ti-12`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-12-odcs-para-soda), [`ti-13`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-13-gx-sqlalchemy2) e [`ti-14`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-14-soda-redshift-instalacao) | verificação de qualidade contra o Redshift no primeiro contrato | primeiro contrato do fluxo |
| [`ti-19`](../../docs/design/infrastructure-design/componentes-e-custo.md#ti-19-capacidade-redshift-64gb) | memória de 64 GB e região do Redshift Serverless | consulta ao workgroup real |

<a name="pronto-da-etapa"></a>
## 5. Pronto da etapa

Todos os critérios se verificam por comando, teste ou gate. A etapa termina com algo consumível: o fluxo sintético reexecutável por um comando e conferível pelo desenvolvedor.

- A infraestrutura da etapa é reproduzível a partir do repositório (código ou roteiro versionado, conforme a ADR da primeira tarefa), e o plano de aplicação roda sem erro.
- A CI roda os gates de código e bloqueia o merge quando um falha.
- O deploy da CI dispara sozinho no ambiente de teste e termina com o run verde, e o de produção para na aprovação manual, sem ser aprovado ([deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)).
- O fluxo sintético percorre borda, bruta, tratada, mart e mês fechado na AWS.
- O lote que viola o contrato aborta e lista todas as violações; o registro que viola a qualidade vai para a quarentena e o lote segue.
- O campo pessoal fictício sai mascarado da borda, e nenhum log contém seu valor ([regra do log sem dado pessoal](../../docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal)).
- Reexecutar o período dá diferença zero contra o mês fechado, incluindo a quarentena ([igual na reprodução](../../docs/design/lld/consistencia-mes-fechado.md#igual-na-reproducao)).

<a name="fora-de-escopo"></a>
## 6. Fora de escopo

- Qualquer source real e qualquer dado pessoal real.
- Grafana, Power BI e o Excel: o consumo entra com a etapa 1.
- Os dois subagentes (banca de revisão e implementador).
- Ambiente de teste efêmero e o resto da IaC da v2.
- Otimização de custo e de desempenho: a medição vem antes ([regra de medir antes de otimizar](../../docs/design/engineering-guidelines.md#regra-medir-antes-de-otimizar)).

<a name="tarefas"></a>
## 7. Tarefas

Cada tarefa é uma issue pequena, com uma branch e um PR com squash, e o PR que a implementa marca a caixa `[x]`. A lista é imutável depois de aprovada: uma tarefa errada é marcada como substituída por outra, e o desvio é registrado no [diário da issue](../registry-plan/TEMPLATE.md) ([tarefa errada](../metodologia.md#tarefa-errada)). O como-fazer sai da rodada curta de design da própria issue ([modo de trabalho](../metodologia.md#modo-de-trabalho)). A IA escreve código, testes e documentação, e o desenvolvedor aplica a infraestrutura e executa o que toca a AWS ([limite de ação sobre destino real](../../docs/design/engineering-guidelines.md#limites-da-ia)).

- [ ] **T1. Decidir a IaC mínima da v1.** Rodada de design curta e ADR nova que decide a ferramenta de infraestrutura como código, em escopo mínimo (só o que a etapa 0 precisa, sem ambiente de teste efêmero nem o resto da IaC da v2), com as opções descartadas e a estrutura do código. A ADR corrige os três trechos do design que tratam a IaC como v2 (a evolução registrada em [pontos em aberto](../../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto), o teste efêmero em [ambientes](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes) e o deploy por CI em [deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)), no PR da T1. Nada é criado na AWS.
  Pronto: a ADR existe em `docs/decisions/` no padrão do `TEMPLATE.md`, `python3 scripts/impacto.py` sobre os trechos corrigidos não deixa dependente desatualizado, `grep -rn <alvo> plan/` não acha dependente desatualizado (o `impacto.py` não lê `plan/`), e os gates de links e de citações passam.
  Rastro: [implantação no HLD](../../docs/design/system-design-hld.md#4-implantação), [ambientes](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes), [pontos em aberto da infraestrutura](../../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto), [ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0016](../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão).

- [ ] **T2. Infraestrutura mínima de rede, armazenamento e segredos.** Código da VPC com as sub-redes e o NAT, dos buckets de entrada (sem Object Lock), bruta e mês fechado (estes com Object Lock), do Secrets Manager e do CloudWatch. A IA escreve; o desenvolvedor aplica.
  Pronto: o `terraform plan` roda sem erro (rodado e lido pelo desenvolvedor), e o `terraform test` com `mock_provider` confere que os buckets da bruta e do mês fechado têm Object Lock e o de entrada não.
  Rastro: [implantação no HLD](../../docs/design/system-design-hld.md#4-implantação), [rede e acesso](../../docs/design/infrastructure-design/rede-e-chegada-dos-arquivos.md#rede-e-acesso), [ADR 0005](../../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [ADR 0014](../../docs/decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md#decisão), [`ti-08`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-08-sobrescrita-data-modificacao), [`ti-10`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-10-trafego-nat).

- [ ] **T3. Redshift Serverless e orquestração.** Código do workgroup do Redshift com esquemas por nível de acesso, e do Airflow em contêiner com o banco de metadados. Inclui o acesso por ECS Exec ao contêiner.
  Pronto: o Airflow dispara uma tarefa de teste que passa a data de processamento, e a consulta de isolamento e de capacidade do workgroup roda.
  Rastro: [contêineres no HLD](../../docs/design/system-design-hld.md#3-contêineres), [ADR 0007](../../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0010](../../docs/decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#decisão), [`ti-01`](../../docs/design/lld/consistencia-mes-fechado.md#ti-01-isolamento-redshift), [`ti-09`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec), [`ti-19`](../../docs/design/infrastructure-design/componentes-e-custo.md#ti-19-capacidade-redshift-64gb).

- [ ] **T4. CI e gates de código.** Esqueleto do projeto de código com dependências de versão fixada, e workflow da CI com testes, varredura de segredo, formato de commit e de título de PR e teste de log sem dado pessoal. Os gates de links e de citações já existem e seguem.
  Pronto: o PR da tarefa mostra cada gate novo falhando em um caso proposital e passando no caso correto.
  Rastro: [gates](../../docs/design/engineering-guidelines.md#gates), [onde os gates rodam](../../docs/design/engineering-guidelines.md#onde-os-gates-rodam), [regra de versão fixada](../../docs/design/engineering-guidelines.md#regra-dependencias-versao-fixada), [regra do log sem dado pessoal](../../docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal).

- [ ] **T5. Fluxo sintético, da borda ao mês fechado.** Gerador de dado sintético de semente fixa, extração com validação do contrato e mascaramento, camada bruta, verificação de qualidade com quarentena, transformação em dbt até um mart e a cópia do mês fechado. Tudo atrás das portas do design.
  Pronto: um comando dispara o fluxo na AWS, e os testes de unidade da regra de contrato e de qualidade passam sobre fixtures, sem AWS.
  Rastro: [fluxo de carga diária no HLD](../../docs/design/system-design-hld.md#51-carga-diária), [ADR 0009](../../docs/decisions/0009-transformar-com-dbt-core-no-redshift.md#decisão), [ADR 0011](../../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão), [ADR 0012](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão), [ADR 0013](../../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [ADR 0015](../../docs/decisions/0015-validar-o-dado-antes-da-camada-bruta.md#decisão), [`ti-06`](../../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#ti-06-reler-bruta-tabela-externa), [`ti-11` a `ti-14`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-11-soda-aviso-erro).

- [ ] **T6. Reexecução com diferença zero.** Roteiro de reexecução do período sintético e da comparação com o mês fechado (contagem e soma de hash, incluindo a quarentena), e os testes em ambiente real do roteiro de consistência.
  Pronto: o desenvolvedor roda o roteiro na AWS e a reexecução dá diferença zero; um caso em que a reprodução falha para o fechamento.
  Rastro: [fluxo de fechamento mensal no HLD](../../docs/design/system-design-hld.md#52-fechamento-mensal), [roteiro em ambiente real](../../docs/design/lld/consistencia-mes-fechado.md#roteiro-ambiente-real), [`ti-02`](../../docs/design/lld/consistencia-mes-fechado.md#ti-02-gravacao-atomica-par), [`ti-03`](../../docs/design/lld/consistencia-mes-fechado.md#ti-03-run-operation-call-troca-esquema), [`ti-04`](../../docs/design/lld/consistencia-mes-fechado.md#ti-04-unload-object-lock).

- [ ] **T7. Registrar o resultado dos pontos `ti-` e o tempo da etapa.** Resultado de cada ponto da etapa nos documentos donos, pelo fluxo normal de documentação com `impacto.py`, e o tempo real informado pelo desenvolvedor, na linha "Tempo gasto" do tópico.
  Pronto: `python3 scripts/impacto.py` sobre os alvos alterados não deixa dependente desatualizado, `grep -rn <alvo> plan/` também não, os gates de links e de citações passam, e a linha "Tempo gasto" do tópico não contém mais "a registrar".
  Rastro: [pontos de medição](#pontos-de-medicao), [pontos em aberto da consistência](../../docs/design/lld/consistencia-mes-fechado.md#pontos-em-aberto), [dono dos fatos da infraestrutura](../../docs/design/infrastructure-design/README.md#donos-dos-fatos).

- [ ] **T8. Papel OIDC e workflow de deploy da CI.** Executa depois da T4, que cria a CI, e fica ao fim da lista porque a lista é imutável. Código do papel de acesso à AWS por OIDC, de vida curta e restrito por recurso e por prefixo, e do workflow de deploy no teste e em produção com aprovação manual. O desenho do papel e do workflow sai da rodada curta de design da própria issue. A IA escreve; o desenvolvedor aplica. Ponto em aberto 🧭: o repositório é privado, e revisor obrigatório em ambiente de repositório privado pode não existir no plano da conta (a documentação do GitHub sobre ambientes e deployments diverge por plano, e a API não expõe o plano); a rodada de design confere e, se faltar, decide como a produção para na aprovação.
  Pronto: o deploy dispara sozinho no ambiente de teste e termina com o run verde, e o de produção para na aprovação manual, sem ser aprovado. O comando que prova a parada na aprovação sai da rodada de design.
  Rastro: [deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao), [segredos e credenciais](../../docs/design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais), [ADR 0016](../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), [onde os gates rodam](../../docs/design/engineering-guidelines.md#onde-os-gates-rodam).

