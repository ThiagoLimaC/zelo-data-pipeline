---
Status: Em vigor
Versão: 1.8
Atualizado em: 2026-11-09
---

# Documentação do zelo-data-pipeline

Organização da pasta `docs/` e onde cada tipo de documento vive.

## Estrutura

| Pasta | O que vive aqui |
|---|---|
| [`intention/`](./intention/) | Documentos de intenção e contexto de negócio, a fonte de verdade do "porquê" do projeto |
| [`design/`](./design/) | Documentos de design técnico: arquitetura, modelagem e as engineering guidelines que regem como o projeto é construído |
| [`assets/`](./assets/) | Imagens e diagramas usados pelos documentos, em subpastas por formato: `svg/` (imagens), `drawio/` (fonte editável do draw.io) e `mmd/` (fonte em Mermaid) |
| [`decisions/`](./decisions/) | ADRs (Architecture Decision Records): decisões de arquitetura registradas com status, contexto, alternativas e consequências. Pool único, numeração sequencial, independentemente de a decisão ser sobre intenção, design ou plano. Para mudar uma decisão, cria-se uma ADR nova e a antiga passa a `Depreciada` (antes da implementação, a ADR pode ser reescrita no lugar, com a `Versão` subida) |

## Documentos existentes

As ADRs não são listadas aqui: a pasta [`decisions/`](./decisions/) é o índice, e cada ADR traz o `Status` no cabeçalho.

- [`intention/business-context.md`](./intention/business-context.md#1-resumo): contexto de negócio, com a dor, os indicadores, os stakeholders e as restrições que a arquitetura do pipeline vai precisar atender. Não decide arquitetura nem ferramentas.
- [`intention/prd.md`](./intention/prd.md): PRD (Product Requirements Document) do pipeline v1, com requisitos em alto nível do produto, que incluem os funcionais (capacidades de negócio), os não-funcionais e as restrições, para público de negócio. Encaminha para a arquitetura sem decidi-la.
- [`intention/user-stories.md`](./intention/user-stories.md): user stories do pipeline v1, com as 11 user stories do v1 e as 3 do backlog, no formato Connextra, com critério de aceite e frescor tolerável por user story e indicador (K) quando aplicável. Fonte única de verdade dessa granularidade.
- [`design/engineering-guidelines.md`](./design/engineering-guidelines.md): engineering guidelines, que definem como a inteligência artificial (IA) agêntica e o desenvolvedor trabalham nos cinco pilares (coding standards, code review, testing, CI/CD (integração e entrega contínuas) e gitflow), adaptados a engenharia de dados e sem exigir ferramenta específica. O [`CLAUDE.md`](../CLAUDE.md) da raiz resume as regras inegociáveis e aponta para as seções do documento.
- [`design/security-design/`](./design/security-design/README.md): security design doc, com a política de dado pessoal do pipeline v1: classificação por source, mascaramento, retenção, exclusão, acesso por papel, segredos e logs. Não escolhe ferramenta.
- [`design/system-design-hld.md`](./design/system-design-hld.md): system design doc (HLD), com os diagramas de contexto, contêineres e implantação, os três fluxos (carga diária, fechamento mensal e alerta de atraso) e o mapa das cinco restrições inegociáveis aos mecanismos do design e às ADRs. Os diagramas de contexto e de fluxo são escritos em Mermaid, e os de contêineres e implantação, no draw.io (fonte em `assets/`).
- [`design/lld/`](./design/lld/README.md): low-level design (LLD) de dados, dividido por tema numa pasta com índice. Hoje o arquivo [`modelo-dimensional/camadas-e-modelo-temporal.md`](./design/lld/modelo-dimensional/camadas-e-modelo-temporal.md) traz as camadas e quem escreve em cada uma, o modelo temporal (eixos de tempo, histórico derivado dos snapshots diários, junção temporal e o roteiro do teste de `check_cols`), o arquivo [`modelo-dimensional/modelo-dimensional-marts.md`](./design/lld/modelo-dimensional/modelo-dimensional-marts.md) traz o grão e as dimensões dos marts N0 e N1, o arquivo [`sources/cargas.md`](./design/lld/sources/cargas.md) traz a ficha de carga de cada source, as regras comuns (igual, mudança de esquema e dado tardio) e a matriz de defeitos, e o arquivo [`sources/contrato-por-source.md`](./design/lld/sources/contrato-por-source.md) traz o contrato de cada source, com as colunas pelo nome real e o dono do fato de quais colunas têm dado pessoal, e o arquivo [`sources/dicionario-das-sources.md`](./design/lld/sources/dicionario-das-sources.md) traz o dicionário de dados das sources. Detalha o HLD e não repete as ADRs.
- [`design/infrastructure-design/`](./design/infrastructure-design/README.md): infrastructure design doc: componentes e justificativa, custo mensal contra os dois tetos com cenário pessimista, capacidade e crescimento, gestão do custo, ambientes e implantação por ambiente, operação (papéis, deploy, rollback e backfill), falha e recuperação (matriz de falhas, RPO e RTO), rede e acesso, e chegada dos arquivos das sources 5, 7 e 8.
- [`normas.md`](./normas.md): tabela única das normas citadas pelo projeto (Res. CMN 4.966, 4.893 e 5.050, Res. CD/ANPD 19/2024, Circular BCB 3.978, CTN e LGPD), com o dispositivo de cada uso, o que o texto oficial diz e os documentos que o citam.
- [`referencias-cruzadas.md`](./referencias-cruzadas.md): política de referências cruzadas, com o ID estável por âncora, a citação por link, o dono de cada fato, a revisão por subagente em documento com referência cruzada e o uso do script `impacto`.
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

`Status` diz se o documento vale hoje, `Versão` muda quando o conteúdo muda de sentido, e `Atualizado em` traz a data da última alteração. A versão de cada documento está só no cabeçalho dele, e este README não a repete. A ADR usa o mesmo bloco, e o modelo em [`decisions/TEMPLATE.md`](./decisions/TEMPLATE.md) mostra o `Status` da ADR (`Em vigor` ou `Depreciada`). A ADR não repete a data da decisão em seção própria, e o dia fica no histórico do git. As ADRs que ainda mantêm as seções `Status` e `Data` ganham o bloco na próxima revisão de cada uma.

## Verificação de links

Um gate na CI confere os links internos e as âncoras dos documentos, sem acesso à rede ([engineering guidelines, seção 5.2](./design/engineering-guidelines.md#gates)). Para rodar localmente, use o [lychee](https://lychee.cli.rs/) com `--offline --include-fragments` sobre `docs/`, `plan/` e os `.md` da raiz. O job `links` da CI lê as mesmas três listas.
