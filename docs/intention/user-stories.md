# User stories do pipeline v1 (Zelo Crédito)

> **Status:** v1.0 · fechado como fonte de verdade da intenção do projeto
> Fonte única de verdade desta granularidade (persona, critério de aceite, frescor). O PRD (Product Requirements Document, [`prd.md` seção 3](./prd.md)) agrupa estas user stories (US) em capacidades de negócio de nível mais alto. Contexto completo (dor, indicadores): [`contexto-de-negocio.md`](./contexto-de-negocio.md).

## 1. Como ler esta tabela

Cada US segue o formato Connextra, **"Como [função], eu posso [capacidade], para que [benefício]"**, mais um critério de aceite verificável, o indicador (K) que atende e o frescor tolerável da decisão de negócio que ela serve.

**Indicador `—`:** US8 não cita indicador porque nenhum dos K1-K8 mede conformidade de dados pessoais, pois são todos indicadores de rentabilidade, custo ou confiabilidade do fechamento (`contexto-de-negocio.md` seção 5). O critério de aceite de US8 permanece verificável (colunas de dado pessoal catalogadas e mascaradas), só não é medido por um K.

O frescor carrega uma marca de origem:

- 🔗 vem direto de uma linha da tabela de frescor por decisão ([`contexto-de-negocio.md` seção 8](./contexto-de-negocio.md)).
- 🧭 a US não tem uma linha correspondente na seção 8; o frescor foi derivado da cadência mais próxima, portanto não é fato confirmado.

## 2. User stories (v1)

| ID | User story | Critério de aceite | Indicador | Frescor tolerável |
| --- | --- | --- | --- | --- |
| US1 | Como CFO (diretor financeiro), eu posso ver a rentabilidade líquida do mês, para que eu decida sem esperar dias. | fechada em ≤ 1 dia útil | K1 | dados fechados no 1º dia útil 🔗 |
| US2 | Como Controladoria, eu posso conciliar o gerencial com o contábil, com divergências explicadas por origem, para que eu feche sem retrabalho. | divergência < 0,5% | K2 | dados fechados no 1º dia útil 🔗 |
| US3 | Como Controladoria, eu posso reconstruir um mês fechado exatamente como foi, para que eu responda à auditoria e à Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966). | reexecutar o mesmo período dá o mesmo resultado; mudanças posteriores ficam rastreáveis | K1, K2 | reprodutibilidade de mês fechado: reconstruir o número fechado de meses passados 🔗 |
| US4 | Como Risco, eu posso ver a rentabilidade por safra e produto, para que eu ajuste limite e política. | ≥ 98% da carteira com rentabilidade atribuída, até o dia anterior | K6 | até o dia anterior 🔗 |
| US5 | Como Parcerias, eu posso ver a rentabilidade por parceiro, incluindo aquisição e consultas, para que eu realoque volume. | por parceiro e por mês | K3 | mês fechado 🔗 |
| US6 | Como Risco, eu posso acompanhar o custo de bureau por contrato aprovado, para que eu corte consulta redundante. | semanal, até o dia anterior | K4 | até o dia anterior 🔗 |
| US7 | Como Time de dados, eu posso saber quando um fechamento está incompleto, para que eu não publique número parcial. | ≥ 95% dos fechamentos com todas as fontes no prazo; fonte faltante sinalizada | K7 | no momento do fechamento mensal (mesma cadência de US1/US2) 🧭 |
| US8 | Como Compliance e DPO (encarregado de proteção de dados), eu posso ter dado pessoal identificado, mascarado e com retenção definida, para que eu cumpra a LGPD (Lei Geral de Proteção de Dados). | colunas de dado pessoal catalogadas e mascaradas para quem não precisa | — | contínuo: não é uma decisão periódica, e o mascaramento vale a cada carga, não só no fechamento 🧭 |
| US9 | Como Cobrança, eu posso ver o custo de cobrança por real recuperado, para que eu cobre melhor. | semanal, até o dia anterior | K5 | até o dia anterior 🔗 |
| US10 | Como Time de dados, eu posso ser alertado quando uma fonte falhar ou atrasar, para que eu aja antes do fechamento, em vez de descobrir a falha só no dia do fechamento. | alerta em até 1 dia útil da falha | K8 | até 1 dia útil da falha (alvo do próprio K8, não vem da tabela da seção 8) 🧭 |
| US11 | Como CFO e Risco, eu posso receber um resumo em texto das causas da variação de rentabilidade do mês, para que eu decida sem interpretar dashboard manualmente. | resumo entregue junto do fechamento, cobrindo as maiores variações por safra e parceiro | K1, K3 | junto do fechamento mensal (mesma cadência de US1) 🧭 |

## 3. Backlog

| ID | User story | Depende de |
| --- | --- | --- |
| B1 | Como Risco, eu posso realimentar a política de crédito com o desempenho da carteira, para que a política de crédito deixe de ficar sem realimentação do desempenho da carteira. | fonte 2 (originação própria) |
| B2 | Como Cobrança, eu posso ter visão única do cliente entre canais, para que a cobrança deixe de ficar sem visão única do cliente entre canais. | fonte 6 (CRM, gestão de relacionamento com o cliente) |
| B3 | Como Marketing, eu posso ver o custo de aquisição por canal na rentabilidade, para que eu avalie eficiência de canal. | fonte 9 (marketing) |
