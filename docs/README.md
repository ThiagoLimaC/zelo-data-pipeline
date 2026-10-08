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

- [`intention/contexto-de-negocio.md`](./intention/contexto-de-negocio.md): contexto de negócio (v1.0), com a dor, os indicadores, os stakeholders e as restrições que a arquitetura do pipeline vai precisar atender. Não decide arquitetura nem ferramentas.
- [`intention/prd.md`](./intention/prd.md): PRD (Product Requirements Document) do pipeline v1 (v1.0), com requisitos em alto nível do produto, que incluem os funcionais (capacidades de negócio), os não-funcionais e as restrições, para público de negócio. Encaminha para a arquitetura sem decidi-la.
- [`intention/user-stories.md`](./intention/user-stories.md): user stories do pipeline v1 (v1.0), com as 11 user stories do v1 e as 3 do backlog, no formato Connextra, com critério de aceite e frescor tolerável por user story e indicador (K) quando aplicável. Fonte única de verdade dessa granularidade.
- [`design/engineering-guidelines.md`](./design/engineering-guidelines.md): engineering guidelines (v1.0), que definem como a inteligência artificial (IA) agêntica e o desenvolvedor trabalham nos cinco pilares (coding standards, code review, testing, CI/CD (integração e entrega contínuas) e gitflow), adaptados a engenharia de dados e sem exigir ferramenta específica. O [`CLAUDE.md`](../CLAUDE.md) da raiz resume as regras inegociáveis e aponta para as seções do documento.
- [`design/security-design.md`](./design/security-design.md): security design doc (v0.1), com a política de dado pessoal do pipeline v1: classificação por fonte, mascaramento, retenção, exclusão, acesso por papel, segredos e logs. Não escolhe ferramenta.
- [`decisions/0001-adotar-fluxo-trunk-based-com-squash.md`](./decisions/0001-adotar-fluxo-trunk-based-com-squash.md): primeira ADR, com a adoção do fluxo trunk-based e do squash em `main`.
- [`decisions/0002-definir-camadas-de-teste-sem-proporcao-prescrita.md`](./decisions/0002-definir-camadas-de-teste-sem-proporcao-prescrita.md): segunda ADR, com as camadas de teste definidas por restrição, o gate de dados à parte e nenhuma proporção prescrita entre as camadas.
- [`decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md`](./decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md): terceira ADR, com a regra de que um padrão de arquitetura só entra se um fato do contexto de negócio o exige, e o mapa de forças e padrões que saiu do contexto.
- [`glossario.md`](./glossario.md): forma adotada para cada termo dos documentos, com as siglas de mercado, de engenharia e de documentação e as notações do projeto (K, US, P, CAP, B, A, N), a definição curta e as formas que ficam de fora.

## Fluxo de branches

Toda mudança nasce de uma branch curta de issue criada a partir de `main` (numa pilha, da branch da issue bloqueadora), vai por Pull Request (PR) direto para `main` e entra por **squash merge**: um commit por PR, e o título do PR (em padrão semântico) é a mensagem de commit. Não existe branch `dev`. Uma **tag de versão** (`vX.Y`) marca em `main` o fim de um bloco de issues relacionadas, no lugar de uma branch `release/` dedicada.

As regras completas (proteção de `main`, nome de branch, revert, PR empilhado) estão na [seção 6 das engineering guidelines](./design/engineering-guidelines.md#6-gitflow), e a decisão está na [ADR 0001](./decisions/0001-adotar-fluxo-trunk-based-com-squash.md).
