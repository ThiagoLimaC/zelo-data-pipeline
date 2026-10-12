---
Status: Em vigor
Versão: 1.1
Atualizado em: 2026-10-11
---

# Documentação do zelo-data-pipeline

Organização da pasta `docs/` e onde cada tipo de documento vive.

## Estrutura

| Pasta | O que vive aqui |
|---|---|
| [`intention/`](./intention/) | Documentos de intenção e contexto de negócio, a fonte de verdade do "porquê" do projeto |
| [`design/`](./design/) | Documentos de design técnico: arquitetura, modelagem e as engineering guidelines que regem como o projeto é construído |
| `plan/` | Documentos de planejamento e roadmap  |
| [`assets/`](./assets/) | Imagens e diagramas usados pelos documentos, em SVG |
| [`decisions/`](./decisions/) | ADRs (Architecture Decision Records): decisões de arquitetura registradas com status, contexto, alternativas e consequências. Pool único, numeração sequencial, independentemente de a decisão ser sobre intenção, design ou plano |

## Documentos existentes

- [`intention/business-context.md`](./intention/business-context.md): contexto de negócio, com a dor, os indicadores, os stakeholders e as restrições que a arquitetura do pipeline vai precisar atender. Não decide arquitetura nem ferramentas.
- [`intention/prd.md`](./intention/prd.md): PRD (Product Requirements Document) do pipeline v1, com requisitos em alto nível do produto, que incluem os funcionais (capacidades de negócio), os não-funcionais e as restrições, para público de negócio. Encaminha para a arquitetura sem decidi-la.
- [`intention/user-stories.md`](./intention/user-stories.md): user stories do pipeline v1, com as 11 user stories do v1 e as 3 do backlog, no formato Connextra, com critério de aceite e frescor tolerável por user story e indicador (K) quando aplicável. Fonte única de verdade dessa granularidade.
- [`design/engineering-guidelines.md`](./design/engineering-guidelines.md): engineering guidelines, que definem como a inteligência artificial (IA) agêntica e o desenvolvedor trabalham nos cinco pilares (coding standards, code review, testing, CI/CD (integração e entrega contínuas) e gitflow), adaptados a engenharia de dados e sem exigir ferramenta específica. O [`CLAUDE.md`](../CLAUDE.md) da raiz resume as regras inegociáveis e aponta para as seções do documento.
- [`design/security-design.md`](./design/security-design.md): security design doc, com a política de dado pessoal do pipeline v1: classificação por source, mascaramento, retenção, exclusão, acesso por papel, segredos e logs. Não escolhe ferramenta.
- [`decisions/0001-adotar-fluxo-trunk-based-com-squash.md`](./decisions/0001-adotar-fluxo-trunk-based-com-squash.md): primeira ADR, com a adoção do fluxo trunk-based e do squash em `main`.
- [`decisions/0002-definir-camadas-de-teste-sem-proporcao-prescrita.md`](./decisions/0002-definir-camadas-de-teste-sem-proporcao-prescrita.md): segunda ADR, com as camadas de teste definidas por restrição, o gate de dados à parte e nenhuma proporção prescrita entre as camadas.
- [`decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md`](./decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md): terceira ADR, com a regra de que um padrão de arquitetura só entra se um fato do contexto de negócio o exige, e o mapa de forças e padrões que saiu do contexto.
- [`decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md`](./decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md): quarta ADR, com a residência do dado no Brasil por padrão e a exceção só por ADR.
- [`decisions/0005-armazenar-em-s3-com-parquet-e-iceberg-so-na-camada-tratada.md`](./decisions/0005-armazenar-em-s3-com-parquet-e-iceberg-so-na-camada-tratada.md): quinta ADR, com o armazenamento em S3, Parquet no bruto e no mês fechado, e Iceberg só na camada tratada.
- [`decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md`](./decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md): sexta ADR, com a ingestão por snapshot noturno de réplica de leitura e o dlt atrás de porta.
- [`decisions/0007-processar-em-batch-diario-com-sql-serverless.md`](./decisions/0007-processar-em-batch-diario-com-sql-serverless.md): sétima ADR, com o processamento em batch diário com SQL serverless.
- [`decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md`](./decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md): oitava ADR, com a orquestração em Airflow num contêiner próprio e os segredos no Secrets Manager.
- [`decisions/0009-transformar-com-dbt-core-no-athena.md`](./decisions/0009-transformar-com-dbt-core-no-athena.md): nona ADR, com a transformação em dbt Core no Athena.
- [`decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md`](./decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md): décima ADR, com o Athena no v1, os gatilhos para um warehouse dedicado e os marts por nível de acesso.
- [`decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md`](./decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md): décima primeira ADR, com o mês fechado como cópia imutável e versionada.
- [`decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md`](./decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md): décima segunda ADR, com o contrato ODCS, os testes de dados e a observabilidade em CloudWatch e Grafana.
- [`design/matriz-restricoes-e-custo.md`](./design/matriz-restricoes-e-custo.md): matriz das cinco restrições inegociáveis contra as ADRs, com o custo mensal consolidado contra os dois tetos e as premissas de dimensionamento.
- [`normas.md`](./normas.md): tabela única das normas citadas pelo projeto (Res. CMN 4.966, 4.893 e 5.050, Res. CD/ANPD 19/2024, Circular BCB 3.978, CTN e LGPD), com o dispositivo de cada uso, o que o texto oficial diz e os documentos que o citam.
- [`glossario.md`](./glossario.md): forma adotada para cada termo dos documentos, com as siglas de mercado, de engenharia e de documentação e as notações do projeto (K, US, P, CAP, B, A, N), a definição curta e as formas que ficam de fora.

## Fluxo de branches

Toda mudança nasce de uma branch curta de issue criada a partir de `main` (numa pilha, da branch da issue bloqueadora), vai por Pull Request (PR) direto para `main` e entra por **squash merge**: um commit por PR, e o título do PR (em padrão semântico) é a mensagem de commit. Não existe branch `dev`. Uma **tag de versão** (`vX.Y`) marca em `main` o fim de um bloco de issues relacionadas, no lugar de uma branch `release/` dedicada.

As regras completas (proteção de `main`, nome de branch, revert, PR empilhado) estão na [seção 6 das engineering guidelines](./design/engineering-guidelines.md#6-gitflow), e a decisão está na [ADR 0001](./decisions/0001-adotar-fluxo-trunk-based-com-squash.md).

## Cabeçalho dos documentos

Todo documento de `docs/` abre com um bloco de metadados em YAML, que o GitHub mostra como tabela:

```yaml
---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-10-09
---
```

`Status` diz se o documento vale hoje, `Versão` muda quando o conteúdo muda de sentido, e `Atualizado em` traz a data da última alteração. A versão de cada documento está só no cabeçalho dele, e este README não a repete. A ADR não usa esse bloco: ela mantém as seções `Status` e `Data` do modelo em [`decisions/TEMPLATE.md`](./decisions/TEMPLATE.md).

## Verificação de links

Um gate na CI confere os links internos e as âncoras dos documentos, sem acesso à rede ([engineering guidelines, seção 5.2](./design/engineering-guidelines.md#52-gates)). Para rodar localmente, use o [lychee](https://lychee.cli.rs/) com `--offline --include-fragments` sobre `docs/` e os `.md` da raiz.
