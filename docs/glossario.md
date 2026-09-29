# Glossário do projeto

> **Escopo:** referência de terminologia para os documentos de `docs/`. Quando o texto usa uma forma diferente da adotada aqui, é divergência. Termo novo entra neste arquivo no mesmo PR em que aparece no texto.

## Como ler este glossário

Cada tabela traz a forma adotada (com a capitalização a usar), uma definição curta e, quando existe, o que fica de fora. Em cada documento, a sigla aparece por extenso na primeira ocorrência.

## Termos

| Forma adotada | Definição | Ficam de fora |
| --- | --- | --- |
| Reprodutibilidade de mês fechado | reexecutar um período fechado dá o mesmo resultado, e mudanças posteriores ficam rastreáveis | reprodutibilidade histórica, reprodutível |
| Dado pessoal | dado de pessoa natural sujeito à LGPD | PII |
| User story (US) | fatia de entrega tática, com critério de aceite verificável, indicador e frescor | história, User Stories (com S maiúsculo, fora de nome próprio) |
| Até o dia anterior | frescor em que o dado cobre até o dia anterior à decisão | D-1, dia D |
| Res. CMN 4.966 | Resolução 4.966 do Conselho Monetário Nacional, na forma curta depois da primeira ocorrência por extenso em cada documento | 4.966 solto, Res. 4.966 |
| PLD-FT | grafia adotada de prevenção à lavagem de dinheiro e ao financiamento do terrorismo | PLD/FT |

## Siglas de mercado e regulação

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| SCD | sociedade de crédito direto | tipo de instituição da empresa fictícia (Zelo Crédito) |
| CMN | Conselho Monetário Nacional | emite as resoluções citadas, como a Res. CMN 4.966 |
| BC ou BCB | Banco Central do Brasil | regulador; BCB aparece em nomes de normas, como a Circular BCB nº 3.978/2020 |
| LGPD | Lei Geral de Proteção de Dados | base da minimização e do mascaramento de dado pessoal |
| CFO | Chief Financial Officer, diretor financeiro | patrocinador do projeto |
| DPO | Data Protection Officer, encarregado de proteção de dados | stakeholder de Compliance |
| PD | probabilidade de inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| LGD | perda em caso de inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| EAD | exposição no momento da inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| KYC | conheça seu cliente | registros com retenção de 10 anos |
| PLD-FT | prevenção à lavagem de dinheiro e ao financiamento do terrorismo | Circular BCB nº 3.978/2020 |
| CTN | Código Tributário Nacional | regra geral de 5 anos para documentos contábeis e fiscais |
| SCR | Sistema de Informações de Crédito do Banco Central | consulta gratuita para a instituição financeira que o alimenta |
| CLT | Consolidação das Leis do Trabalho | encargos no custo carregado de pessoal |
| CRM | gestão de relacionamento com o cliente | fonte 6, no backlog |
| S4 e S5 | Segmentos 4 e 5 da regulação prudencial | enquadramento da SCD no contexto de negócio |

## Siglas de documentação

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| PRD | Product Requirements Document | `docs/intention/prd.md` |
| HLD | High-Level Design | documento de arquitetura que vem depois do PRD |
| TRD | Technical Requirements Document | especificação técnica de implementação, se fizer sentido |
| ADR | Architecture Decision Record | registro de decisão em `docs/decisions/` |

## Notações do projeto

| Notação | Significado | Onde está definida |
| --- | --- | --- |
| K1 a K8 | indicadores (K vem de indicador) | contexto de negócio, seção 5 |
| US1 a US11 | user stories do v1 | `docs/intention/user-stories.md`, seção 2 |
| B1 a B3 | user stories do backlog | `docs/intention/user-stories.md`, seção 3 |
| CAP1 a CAP6 | capacidades de negócio do PRD, que agrupam user stories | PRD, seção 3 |
| P1 a P22 | premissas numeradas (🧮) | contexto de negócio, seção 3 |
| A1, A2 | pontos em aberto | contexto de negócio, seção 15 |
| Fonte 1 a 9 | universo de fontes de dados, seis delas no v1 | contexto de negócio, seção 7.1 |
| v1 | primeira versão do pipeline, estágio 0 da trajetória | contexto de negócio, seção 10 |
| Estágios 0, 1 e 2 | trajetória de crescimento do negócio | contexto de negócio, seção 10 |

## Marcas de origem

| Marca | Significado |
| --- | --- |
| 🔗 | pesquisado, com fonte verificável |
| 🧭 | projetado, inferência sem fonte direta |
| 🧮 | premissa, número inventado com derivação explícita |
| ❌ | sem fonte pública, permanece estimativa própria |
