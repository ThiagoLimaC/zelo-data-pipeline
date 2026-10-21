---
Status: Em vigor
Versão: 1.1
Atualizado em: 2026-10-21
---

# User stories do pipeline v1 (Zelo Crédito)

> Em vigor como fonte de verdade da intenção do projeto. Fonte única de verdade desta granularidade (persona, critério de aceite, frescor). O PRD (Product Requirements Document, [requisitos funcionais do PRD](./prd.md#3-requisitos-funcionais)) agrupa estas user stories (US) em capacidades de negócio de nível mais alto. Contexto completo em `business-context.md`: [dor](./business-context.md#4-a-dor) e [indicadores](./business-context.md#5-indicadores).

## 1. Como ler esta tabela

Cada US segue o formato Connextra, **"Como [função], eu posso [capacidade], para que [benefício]"**, mais um critério de aceite verificável, o indicador (K) que atende e o frescor tolerável da decisão de negócio que ela serve.

**Indicador `—`:** US8 não cita indicador porque nenhum dos K1-K8 mede conformidade de dados pessoais, pois são todos indicadores de rentabilidade, custo ou confiabilidade do fechamento ([`business-context.md` seção 5](./business-context.md#5-indicadores)). O critério de aceite de US8 permanece verificável (colunas de dado pessoal catalogadas e mascaradas), só não é medido por um K.

**Prévia gerencial, mês fechado e D+n:** os três termos são definidos em [`business-context.md` seção 8.1](./business-context.md#previa-gerencial-e-mes-fechado). A prévia gerencial sai em D+1, e o mês fechado (versão definitiva, depois da conciliação) sai em até D+5.

O frescor carrega uma marca de origem:

- 🔗 vem direto de uma linha da tabela de frescor por decisão ([`business-context.md` seção 8.2](./business-context.md#82-frescor-por-decisão)).
- 🧭 a US não tem uma linha correspondente na [seção 8.2](./business-context.md#82-frescor-por-decisão); o frescor foi derivado da cadência mais próxima, portanto não é fato confirmado.

## 2. User stories (v1)

| ID | User story | Critério de aceite | Indicador | Frescor tolerável |
| --- | --- | --- | --- | --- |
| US1 | Como CFO (diretor financeiro), eu posso ver a rentabilidade líquida do mês, para que eu decida sem esperar dias. | prévia gerencial em ≤ 1 dia útil (D+1) ([`business-context.md` seção 8.1](./business-context.md#previa-gerencial-e-mes-fechado)) | K1 | prévia gerencial em D+1 🔗 |
| US2 | Como Controladoria, eu posso conciliar o gerencial com o contábil, com divergências explicadas por origem, para que eu feche sem retrabalho. | divergência < 0,5% no mês fechado ([`business-context.md` seção 8.1](./business-context.md#previa-gerencial-e-mes-fechado)) | K2 | mês fechado, em até D+5 🔗 |
| US3 | Como Controladoria, eu posso reconstruir um mês fechado exatamente como foi, para que eu tenha auditabilidade, com evidência para a auditoria, e a guarda de dados e documentos do art. 68 da Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966; ver [normas](../normas.md)). | reexecutar o mesmo período dá o mesmo resultado; mudanças posteriores ficam rastreáveis | K1, K2 | reprodutibilidade de mês fechado: reconstruir o número fechado de meses passados (mês fechado, [`business-context.md` seção 8.1](./business-context.md#previa-gerencial-e-mes-fechado)) 🔗 |
| US4 | Como Risco, eu posso ver a rentabilidade por safra e produto, para que eu ajuste limite e política. | ≥ 98% da carteira com rentabilidade atribuída, até o dia anterior | K6 | até o dia anterior 🔗 |
| US5 | Como Parcerias, eu posso ver a rentabilidade por parceiro, incluindo aquisição e consultas, para que eu realoque volume. | por parceiro e por mês | K3 | mês fechado ([`business-context.md` seção 8.1](./business-context.md#previa-gerencial-e-mes-fechado)) 🔗 |
| US6 | Como Risco, eu posso acompanhar o custo de bureau por contrato aprovado, para que eu corte consulta redundante. | refresh semanal; defasagem máxima de 1 dia (P25) | K4 | até o dia anterior 🔗 |
| US7 | Como Time de dados, eu posso saber quando um fechamento está incompleto, para que eu não feche o mês com número parcial. | ≥ 95% no prazo do calendário de entrega ([`business-context.md` seção 8.3](./business-context.md#calendario-entrega-esperado-sources)), em cada régua; a prévia gerencial sai marcada onde faltar dado, e o mês fechado só fecha com as sources reais | K7 | no momento do fechamento mensal (mesma cadência de US1/US2) 🧭 |
| US8 | Como Compliance e DPO (encarregado de proteção de dados), eu posso ter dado pessoal identificado, mascarado e com retenção definida, para que eu cumpra a LGPD (Lei Geral de Proteção de Dados). | colunas de dado pessoal catalogadas e mascaradas para quem não precisa | — | contínuo: não é uma decisão periódica, e o mascaramento vale a cada carga, não só no fechamento 🧭 |
| US9 | Como Cobrança, eu posso ver o custo de cobrança por real recuperado, para que eu cobre melhor. | refresh semanal; defasagem máxima de 10 dias corridos da data de referência do arquivo (P24) | K5 | último arquivo recebido, com data de referência 🔗 |
| US10 | Como Time de dados, eu posso ser alertado quando uma source falhar ou atrasar, para que eu aja antes do fechamento, em vez de descobrir a falha só no dia do fechamento. | alerta até o fim do dia útil da falha ou do atraso da data esperada ([seção 8.3](./business-context.md#calendario-entrega-esperado-sources)), antes do prazo da régua que a source alimenta | K8 | até o fim do dia útil da falha (alvo do próprio K8, ancorado no calendário da [seção 8.3](./business-context.md#calendario-entrega-esperado-sources)) 🧭 |
| US11 | Como CFO e Risco, eu posso receber um resumo em texto das causas da variação de rentabilidade do mês, para que eu decida sem interpretar dashboard manualmente. | duas entregas: com a prévia gerencial, resumo das maiores variações por safra; com o mês fechado, resumo atualizado das maiores variações por safra e parceiro (definições em [`business-context.md` seção 8.1](./business-context.md#previa-gerencial-e-mes-fechado)) | K1, K3 | junto da prévia gerencial (D+1) e do mês fechado (mesma cadência de US1 e US2) 🧭 |

## 3. Backlog

| ID | User story | Depende de |
| --- | --- | --- |
| B1 | Como Risco, eu posso realimentar a política de crédito com o desempenho da carteira, para que a política de crédito deixe de ficar sem realimentação do desempenho da carteira. | source 2 (originação própria) |
| B2 | Como Cobrança, eu posso ter visão única do cliente entre canais, para que a cobrança deixe de ficar sem visão única do cliente entre canais. | source 6 (CRM, gestão de relacionamento com o cliente) |
| B3 | Como Marketing, eu posso ver o custo de aquisição por canal na rentabilidade, para que eu avalie eficiência de canal. | source 9 (marketing) |
