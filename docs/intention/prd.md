---
Status: Em vigor
Versão: 1.1
Atualizado em: 2026-10-23
---

# PRD do pipeline v1 (Zelo Crédito)

> **Escopo:** este PRD (Product Requirements Document) reúne os requisitos em alto nível do produto, que são os funcionais, os não-funcionais e as restrições, para um público de negócio (CFO patrocinador, Risco, Controladoria, Parcerias, Compliance/DPO, Cobrança) e para o Time de dados, num total de sete atores. Está em vigor como fonte de verdade da intenção do projeto.

## 1. Propósito e escopo do produto

O produto é a **rentabilidade líquida consolidada da carteira**, por cliente, produto e safra, hoje inexistente porque juros, custo de fundos, provisão, cobrança, tarifas e aquisição vivem em sistemas diferentes. O v1 consolida seis sources numa visão única, com qualidade, reprodutibilidade de mês fechado e trilha de auditoria. Ele **não** calcula o modelo de provisão de perda esperada exigido pela Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966, art. 40), usualmente modelado via PD, LGD e EAD (probabilidade de inadimplência, perda em caso de inadimplência e exposição no momento da inadimplência), mas entrega a carteira consolidada que esse modelo, quando existir, vai consumir.

Detalhe completo da dor e do porquê ela é real: [`business-context.md` seção 1](./business-context.md#1-resumo) e [seção 4](./business-context.md#4-a-dor).

## 2. Stakeholders e consumidores

CFO (Chief Financial Officer, patrocinador), Diretoria de Crédito e Risco e Controladoria (consumidores principais), Parcerias, Compliance/DPO (encarregado de proteção de dados) e Cobrança (consumidores secundários), Time de dados (cliente imediato, que hoje monta as planilhas à mão). Papel e necessidade de cada um: [`business-context.md` seção 6](./business-context.md#6-stakeholders-fictícios).

## 3. Requisitos funcionais

Capacidades de negócio, em nível de produto. Elas não têm o mesmo nível de detalhe da user story (US), que é a fatia de entrega tática, com critério de aceite verificável e frescor. A fonte única de verdade dessa granularidade é [`user-stories.md`](./user-stories.md). Cada capacidade agrupa as user stories que a compõem:

| # | Capacidade | O que cobre | User stories | Indicadores |
| --- | --- | --- | --- | --- |
| CAP1 | Fechamento e conciliação da rentabilidade | Consolidar, fechar e conciliar a rentabilidade líquida do mês entre gerencial e contábil, com reprodutibilidade de mês fechado para auditoria | US1, US2, US3 | K1, K2 |
| CAP2 | Rentabilidade segmentada | Expor a rentabilidade por safra/produto e por parceiro de originação, para ajuste de política e realocação de volume | US4, US5 | K3, K6 |
| CAP3 | Custos operacionais da cadeia de crédito | Expor o custo de bureau por contrato aprovado e o custo de cobrança por real recuperado | US6, US9 | K4, K5 |
| CAP4 | Confiabilidade do fechamento | Sinalizar fechamento incompleto, alertar o time de dados sobre falha ou atraso de source antes do fechamento e mostrar, num painel, o estado de cada source contra a data esperada ([contexto de negócio, seção 8.3](./business-context.md#calendario-entrega-esperado-sources)) | US7, US10 | K7, K8 |
| CAP5 | Conformidade de dados pessoais | Catalogar e mascarar dado pessoal de bureau conforme a LGPD (Lei Geral de Proteção de Dados) | US8 | — |
| CAP6 | Síntese e comunicação executiva | Gerar resumo em linguagem natural das causas de variação de rentabilidade do mês | US11 | K1, K3 |

## 4. Requisitos não-funcionais

Qualidades que o produto deve ter, independentemente de qual dado específico está sendo entregue: três delas vêm das restrições inegociáveis do contexto de negócio (são qualidade, não escopo funcional) e as outras duas são adicionais:

| Requisito não-funcional | Detalhe |
| --- | --- |
| Reprodutibilidade de mês fechado | reexecutar o mesmo período dá o mesmo resultado; mudanças posteriores ficam rastreáveis ([restrição de negócio: um mês fechado é sempre reproduzível](./business-context.md#restricao-mes-fechado-reproduzivel)) |
| Minimização e mascaramento de dado pessoal | dado pessoal de bureau é minimizado e mascarado desde a ingestão ([restrição de negócio: dado pessoal de bureau é minimizado e mascarado](./business-context.md#restricao-dado-bureau-minimizado-mascarado), LGPD) |
| Extração não degrada o core operacional | a extração da source 1 (core de empréstimos) não pode competir com o atendimento em horário comercial ([restrição de negócio: a extração nunca degrada o core operacional](./business-context.md#restricao-extracao-nao-degrada-core)) |
| Auditabilidade | trilha auditável suficiente para manter os dados e documentos à disposição do Banco Central do Brasil (Res. CMN 4.966, art. 68; ver [normas](../normas.md)), sem implementar o modelo de provisão em si |
| Frescor por decisão | cada decisão de negócio tem um frescor tolerável diferente (nenhuma exige menos que um dia); tabela completa: [`business-context.md` seção 8.2](./business-context.md#82-frescor-por-decisão) |

## 5. Restrições

Limites externos ao escopo funcional, que correspondem às outras duas restrições inegociáveis do contexto de negócio, de recurso e orçamento, não de qualidade do sistema:

| Restrição | Detalhe |
| --- | --- |
| Custo mensal previsível dentro do teto | tetos mensais da plataforma, não custo estimado: ~R$ 301 mil no cenário base, que dimensiona o design, e ~R$ 95 mil no conservador, que testa se o mesmo design continua viável com menos orçamento ([restrição de negócio: o custo mensal é previsível e cabe no teto](./business-context.md#restricao-custo-previsivel-dentro-do-teto); derivação completa: [`business-context.md` seção 9](./business-context.md#orcamento-teto-plataforma)) |
| Operabilidade por um engenheiro de dados | o sistema é operável pelo engenheiro de dados contratado mais o time atual (2 a 4 pessoas, sem engenheiro de dados dedicado) ([restrição de negócio: o sistema é operável por um engenheiro de dados mais o time atual](./business-context.md#restricao-operavel-por-um-engenheiro)) |

## 6. Encaminhamento para arquitetura

Este documento não decide arquitetura nem ferramentas. Ele define o que o produto precisa fazer e com que qualidade, para que o próximo documento da cadeia (**High-Level Design**, ou HLD, seguido pelos **ADRs** (Architecture Decision Records) de decisões técnicas específicas) tenha requisitos estáveis para desenhar contra. A cadeia de dependência tem sempre a mesma direção:

**Contexto de negócio (em vigor) → PRD (este documento) → HLD/ADRs (arquitetura) → LLD (design detalhado de dados) → TRD (Technical Requirements Document) ou especificação técnica (implementação, se fizer sentido)**

Cada documento depende do anterior, nunca o contrário: um PRD não justifica arquitetura, e um ADR não redefine escopo de produto.
