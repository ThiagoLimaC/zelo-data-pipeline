# Contexto de Negócio — Pipeline v1

> **Status:** v1.0 · fechado como fonte de verdade da intenção do projeto
> **Escopo:** intenção e negócio. Este documento **não decide arquitetura nem ferramentas**; ele descreve as forças que a arquitetura terá de atender.

## 0. Como ler este documento

Cada afirmação carrega uma marca de origem:

- 🔗 **Pesquisado:** tem fonte verificável (seção 14).
- 🧭 **Projetado:** inferência de domínio, sem fonte direta. Não é fato confirmado.
- 🧮 **Premissa:** número ou cenário inventado, com derivação explícita (seção 3). Nunca é apresentado como fato.

## 1. Resumo

Uma **fintech de crédito ao consumidor** fictícia (SCD, empréstimo pessoal digital) tem os dados da carteira espalhados em sistemas que não conversam. O resultado é que **não existe rentabilidade líquida confiável por cliente, produto e safra**, e o fechamento gerencial demora dias e diverge da contabilidade. A Resolução CMN 4.966, em vigor desde 1º/1/2025, agrava o problema ao exigir provisão por perda esperada (🔗) — regime que já se aplica na prática a SCDs reais, não só a bancos grandes (🔗, seção 14).

O pipeline v1 consolida seis fontes numa visão única, com qualidade, reprodutibilidade de mês fechado e trilha de auditoria. Ele **não** implementa o modelo de provisão. O negócio cresce em três estágios: fontes fragmentadas (v1), volume crescente com o transacional sob carga analítica, e conta e cartão com vários donos de dado. Isso dá ao v1 um caminho natural de escala.

## 2. Empresa fictícia

| Item | Definição |
| --- | --- |
| Nome | Zelo Crédito |
| Natureza | fintech de crédito ao consumidor, operando como SCD — regime real, criado pela Res. CMN 4.656/2018 (🔗, seção 14) |
| Produto | empréstimo pessoal digital não consignado |
| Originação | mista: app próprio + 2 a 3 parceiros integrados por API |
| Funding | capital próprio + cessão de carteira a instituições financeiras, fundos de investimento ou securitizadoras — não é hipótese, é regra do regime da SCD (🔗, seção 14) |
| Porte | médio: ~150 mil contratos ativos, carteira ~R$ 450 mi (🧮, plausível frente ao mercado — ver seção 3) |
| Time de dados | 2 a 4 pessoas, BI e análise, **sem engenheiro de dados dedicado** |
| Foco do negócio | reduzir custos e ampliar faturamento |
| Papel simulado pelo Thiago | o engenheiro de dados que o pacote de orçamento contrata |

## 3. Premissas numeradas (🧮) e verificação de mercado

| ID  | Premissa | Valor | Derivação |
| --- | --- | --- | --- |
| P1  | Contratos ativos | 150.000 | premissa de partida |
| P2  | Saldo médio por contrato | R$ 3.000 | premissa de partida |
| P3  | Carteira | R$ 450 mi | P1 × P2 = 150.000 × 3.000 |
| P4  | Prazo médio | 12 meses | premissa de partida |
| P5  | Novos contratos por mês | ~12.500 | P1 ÷ P4 (regime estável: ativos = novos por mês × prazo) |
| P6  | Taxa de aprovação | 30% | premissa de partida |
| P7  | Propostas por mês | ~42 mil | P5 ÷ P6 = 41,7 mil, arredondado para ~42 mil |
| P8  | Consultas de bureau por mês | 40 a 60 mil | 1 a 1,5 consulta por proposta (P7) |
| P9  | Parcelas dos contratos ativos | ~1,8 mi | P1 × P4 = 150.000 × 12 |
| P10 | Parcelas em aberto | ~0,9 mi | P1 × 6 parcelas restantes em média |
| P11 | Pagamentos por mês | ~150 mil | uma parcela por contrato ativo por mês |
| P12 | Horas de fechamento manual e conciliação | 200 h/mês | premissa de partida |
| P13 | Custo carregado por hora | R$ 90 | premissa de partida — 🔗 consistente com mercado (ver abaixo) |
| P14 | Custo das horas | R$ 216 mil/ano | P12 × P13 × 12 = 18.000 × 12 |
| P15 | Custo carregado do engenheiro de dados | R$ 18 mil/mês (R$ 216 mil/ano) | premissa de partida — 🔗 consistente com mercado (ver abaixo) |
| P16 | Fração das horas capturável | 70% | premissa de partida |
| P17 | Vazamento de margem por decisões com número errado | 0,10% / 0,25% / 0,50% da carteira por ano (conservador / base / otimista) | premissa; a mais incerta de todas — sem taxa de mercado publicada |
| P18 | Fração do vazamento capturável | 20% / 30% / 40% | estimativa, sem base empírica |
| P19 | Baseline de K1 (dias úteis para fechar a rentabilidade do mês) | 6 dias úteis | premissa de partida |
| P20 | Baseline de K2 (% de divergência gerencial × contábil) | ~3% | premissa de partida |
| P21 | Baseline de K6 (% da carteira com rentabilidade atribuída) | ~70% | premissa de partida |
| P22 | Baseline de K7 (% de fechamentos com todas as fontes no prazo) | ~50% | premissa de partida |

O alvo de cada baseline (para onde o indicador deve ir) está na tabela da seção 5, junto com a alavanca de cada um — aqui fica só o ponto de partida.

**O que o mercado confirma (🔗):**

- **Custo de pessoal (P13, P15) está bem ancorado.** Salário de analista de dados pleno no Brasil em 2026 fica entre R$ 7.000 e R$ 12.000/mês (Insper/State of Data 2024-2025; JobRise); com encargos CLT (~80-100% sobre o bruto), o custo carregado por hora (160h/mês) fica entre R$ 78 e R$ 135 — P13 (R$ 90) está no terço inferior dessa faixa. Salário CLT de engenheiro de dados pleno fica entre R$ 9.000 e R$ 18.000/mês, mediana nacional ~R$ 14.000 (JobRise; ctaio.dev); R$ 18 mil de custo carregado (P15) corresponde a um salário bruto de ~R$ 10 a 11 mil — pleno inicial, plausível para o papel simulado.
- **Ticket de crédito (P2, P4) é plausível, mas fica no piso do mercado.** A parcela mensal média nacional de empréstimo pessoal é R$ 419,41 (Serasa Experian, Cadastro Positivo, maio/2024); a Geru, fintech de crédito real, opera com tickets de R$ 2 mil a R$ 50 mil, prazos de 12 a 36 meses, juros de 2% a 9,5% a.m. Um contrato de R$ 3.000 em 12 meses gera parcela na faixa de R$ 280 a R$ 330 — abaixo da média nacional, mas dentro da faixa real de produto, como ticket de entrada. Se preferir aproximar do centro do mercado, um ticket de R$ 4 a 5 mil fica mais próximo da média.
- **Eficiência de cobrança tem uma referência de mercado, mas não uma baseline fechada.** A taxa de sucesso das cobranças no mercado brasileiro gira em torno de 56% (SPC Brasil/Meu Bolso Feliz); cobrança automatizada via Open Finance eleva a recuperação em ~20% e reduz o custo por dívida recuperada em até 60% frente à régua tradicional (Belvo, "Da originação à cobrança", 2026). Dá uma faixa de eficiência para comparar o "antes/depois" do pipeline, mas não fecha K5 em R$ por real recuperado.

**O que não tem fonte pública (❌) — permanece estimativa própria, e fica registrado como tal:**

- **Preço por consulta de bureau** (Serasa, Boa Vista, Quod) para pessoa jurídica: é informação comercial negociada por contrato, não publicada. A consulta ao SCR do Banco Central em si é gratuita para a instituição financeira que a alimenta, mas os birôs privados que compõem P8 não divulgam preço. K4 (custo de bureau por contrato aprovado) segue sem baseline numérica — só a estrutura do indicador.
- **Comissão de assessorias de cobrança terceirizadas:** não encontrada publicamente. K5 segue com a faixa de eficiência acima, sem valor em reais.
- **Vazamento de margem (P17)** e **taxa de aprovação específica de fintechs de crédito**: nenhuma das duas é reportada publicamente como taxa de mercado — o setor divulga inadimplência e recuperação, não essas duas métricas.

## 4. A dor

**Dor central (estágio 0):** não existe rentabilidade líquida confiável por cliente, produto e safra. Juros, custo de fundos, provisão, custo de cobrança, tarifas e custo de aquisição vivem em sistemas diferentes. O fechamento gerencial demora dias e diverge da contabilidade.

**Face regulatória:** a provisão de perda esperada da Res. CMN 4.966 só é confiável com a carteira consolidada e auditável. A norma prevê duas metodologias: uma simplificada (padrão) e uma completa, facultativa, dirigida a instituições do Segmento 4 (S4). Uma SCD do porte deste contexto tende a se enquadrar no Segmento 5 (S5) — não é banco e usa metodologia simplificada de capital — e por padrão fica na metodologia simplificada de perda esperada também (🔗, seção 14). O pipeline entrega a carteira consolidada; **não** calcula PD, LGD ou EAD, e não pressupõe qual metodologia a empresa fictícia adota.

**Por que é dor real de negócio:** sem esse número o CFO decide tarde, Risco não sabe quais safras e parceiros destroem valor, e Parcerias não consegue realocar volume. Isso liga diretamente a reduzir custo e ampliar faturamento.

**Fora do v1 (backlog, ver seção 11):** política de crédito que não realimenta o desempenho da carteira (dor c) e cobrança sem visão única do cliente entre canais (dor d).

## 5. Indicadores

| #   | Indicador | Alavanca | Baseline → alvo |
| --- | --- | --- | --- |
| K1  | Dias úteis para fechar a rentabilidade do mês | reduz custo (horas) | 6 → 1 |
| K2  | % de divergência entre gerencial e contábil | reduz custo e risco de auditoria | ~3% → < 0,5% |
| K3  | Rentabilidade líquida por safra e por parceiro de originação | amplia receita (realocar volume, reprecificar) | a derivar (dados internos, não de mercado) |
| K4  | Custo de consulta de bureau por contrato aprovado | reduz custo | sem baseline pública (seção 3) |
| K5  | Custo de cobrança por real recuperado | reduz custo | sem baseline em R$; referência de eficiência em % (seção 3) |
| K6  | % da carteira com rentabilidade atribuída *(produto de dados)* | habilita todos | ~70% → ≥ 98% |
| K7  | % de fechamentos com todas as fontes no prazo *(produto de dados)* | confiança no dado | ~50% → ≥ 95% |
| K8  | Tempo até o time de dados ser alertado sobre falha ou atraso de uma fonte | reduz custo (retrabalho) e risco de fechamento incompleto | sem alerta automatizado hoje, detecção só no fechamento → alertar em até 1 dia útil da falha (🧮) |

Os baselines de K1, K2, K6 e K7 são premissas (🧮), com a derivação em P19 a P22 (seção 3). K3, K4 e K5 não têm baseline numérica: K3 depende de dados internos, e K4/K5 não têm preço de mercado público (seção 3). K8 também é premissa (🧮), mas leve — não entra na tabela formal de premissas da seção 3, só marca que hoje não existe alerta automatizado.

K1 e K2 respondem à dor central, K3 gera receita, K6 e K7 dizem se o pipeline entrega, e K8 dá visibilidade operacional ao time de dados antes do fechamento.

## 6. Stakeholders (fictícios)

| Papel | Relação | O que precisa |
| --- | --- | --- |
| **CFO** | patrocinador | fechamento rápido e confiável da rentabilidade |
| **Diretoria de Crédito e Risco** | consumidor principal | rentabilidade por safra e produto; ajuste de limite e política |
| **Controladoria** | consumidor principal | conciliação, reprodutibilidade do mês fechado, trilha para a 4.966 |
| **Parcerias** | consumidor secundário | rentabilidade por parceiro de originação |
| **Compliance e DPO** | consumidor secundário | dado pessoal identificado, mascarado e com retenção definida |
| **Cobrança** | consumidor secundário | custo de cobrança por real recuperado |
| **Time de dados** | cliente imediato | hoje monta as planilhas à mão; também precisa saber quando uma fonte falha ou atrasa antes do fechamento, não só no resultado final |

O CFO simula a "demanda vinda de um gestor" da metodologia. Há atrito natural a explorar nas histórias: Risco quer o dado hoje, Controladoria quer o dado fechado.

## 7. Fontes e comportamento

### 7.1 Universo de fontes

| #   | Fonte | Natureza | Dono | No v1? |
| --- | --- | --- | --- | --- |
| 1   | Core de empréstimos (contratos, parcelas, pagamentos) | banco transacional crítico | Operações e Tecnologia | **sim** |
| 2   | Originação própria (propostas e análise no app) | transacional | Produto | backlog |
| 3   | Parceiros de originação (2 a 3) | API de terceiros | Parcerias | **sim** |
| 4   | Bureaus e bases externas | API com custo por consulta | Risco | **sim** |
| 5   | Cobrança (assessoria, acordos, retornos) | arquivos periódicos | Cobrança | **sim** |
| 6   | CRM e atendimento | SaaS | Relacionamento | backlog |
| 7   | Funding e cessão (relatórios do administrador do fundo) | planilha ou arquivo mensal | Tesouraria | **sim** |
| 8   | Financeiro e contábil | ERP e planilha | Controladoria | **sim** |
| 9   | Marketing (custo de aquisição por canal) | APIs de plataformas de mídia | Marketing | backlog |

O v1 cobre os componentes da rentabilidade (juros e parcelas, custo de aquisição via parceiro, custo de consulta, cobrança, custo de fundos e contabilidade) com quatro comportamentos distintos: transacional crítico, API externa instável, arquivo atrasado e planilha manual.

### 7.2 Comportamento das fontes do v1 (🧮)

| #   | Volume e cadência | Defeitos realistas a simular | Restrição de acesso |
| --- | --- | --- | --- |
| 1   | ~150 mil contratos ativos, ~0,9 mi de parcelas em aberto, ~150 mil pagamentos por mês (P1, P10, P11) | renegociação que reescreve o contrato mantendo o ID, estornos, baixa duplicada, status alterado retroativamente | sistema crítico: a extração não pode competir com o atendimento em horário comercial |
| 3   | ~42 mil propostas por mês, por API (P7) | schema alterado sem aviso, reenvio da mesma proposta, campos opcionais que somem | API de terceiros com limite de chamadas e indisponibilidades |
| 4   | 40 a 60 mil consultas por mês (P8) | consulta repetida, score de versões diferentes, indisponibilidade | custo por chamada; LGPD: guardar só o necessário |
| 5   | arquivo semanal da assessoria | retorno com dias de atraso, formato do contrato inconsistente, acordo que substitui o contrato original | arquivo entregue por terceiro, sem controle de horário |
| 7   | planilha mensal do administrador do fundo | formato que muda entre meses, atraso, contrato cedido que continua sendo cobrado | entrega manual e irregular |
| 8   | fechamento mensal | lançamentos ajustados depois do fechamento, plano de contas alterado | dado só é estável depois da conciliação |

## 8. Frescor por decisão

Frescor é a defasagem tolerável entre o fato acontecer e a decisão poder usá-lo. É um fato de negócio; como atendê-lo é decisão de arquitetura.

| Decisão | Persona | Frequência | Frescor tolerável |
| --- | --- | --- | --- |
| Fechamento gerencial e conciliação com a contabilidade | CFO, Controladoria | mensal | dados fechados no 1º dia útil |
| Trilha auditável para a provisão 4.966 | Controladoria | mensal | reprodutível: reconstruir o número fechado de meses passados |
| Ajuste de limite e política por safra | Risco | semanal | até o dia anterior |
| Realocação de volume e reprecificação por parceiro | Parcerias, Risco | mensal, revisão trimestral | mês fechado |
| Controle de consultas de bureau | Risco | semanal | até o dia anterior |
| Acompanhamento de cobrança | Cobrança | semanal | até o dia anterior |

**Leitura:** nenhuma decisão do v1 exige frescor menor que um dia. O requisito mais exigente é a **reprodutibilidade histórica**, vinda da 4.966 e da auditoria. Frescor de minutos só aparece no estágio 2, com fraude em conta e cartão (🧭), e é o argumento de negócio para um v2 de tempo real.

## 9. Orçamento

**Natureza:** pacote incremental aprovado para consolidar os dados da carteira, separado do custo recorrente do time atual. Cobre um engenheiro de dados e a plataforma. O teto da plataforma vem de uma regra de payback de até 12 meses sobre o benefício anual da dor.

**Critérios do negócio além do custo:** previsibilidade de custo mensal, auditabilidade para a Controladoria e LGPD desde o dia 1.

**Derivação (premissas da seção 3, custo de pessoal já checado contra o mercado):**

- Benefício anual = 70% das horas (P16 × P14 = 0,7 × 216.000 = R$ 151,2 mil) + fração do vazamento (P17 × P18 × R$ 450 mi)
- Teto da plataforma = benefício anual − custo do engenheiro (R$ 216 mil/ano)

| Cenário | Vazamento | Captura | Benefício anual | Teto da plataforma |
| --- | --- | --- | --- | --- |
| Conservador | 0,10% (R$ 450 mil) | 20% | R$ 241 mil | ~R$ 25 mil/ano (~R$ 2 mil/mês) |
| **Base** | 0,25% (R$ 1,125 mi) | 30% | R$ 489 mil | ~R$ 273 mil/ano (~R$ 23 mil/mês) |
| Otimista | 0,50% (R$ 2,25 mi) | 40% | R$ 1,05 mi | ~R$ 835 mil/ano (~R$ 70 mil/mês) |

**Uso:** o **cenário base é o orçamento do projeto** e o **conservador é o teste de estresse**: o design precisa conseguir rodar reduzido sem quebrar o fechamento. No conservador a plataforma mal se paga, o que mostra por que o orçamento é restrição de design.

**Ressalvas:** as horas liberadas só viram dinheiro se forem realocadas para trabalho de valor, e a captura do vazamento (P17, P18) é estimativa sem base empírica — não há taxa de mercado publicada para "vazamento por decisão com número errado" (seção 3). Nenhum custo por ferramenta foi calculado; isso fica para a fase de arquitetura.

## 10. Trajetória de crescimento

| Estágio | Arquétipo | Gatilho de negócio | O que muda em volume e demandas |
| --- | --- | --- | --- |
| **0 (v1)** | 1: fontes fragmentadas | estado atual da empresa | seis fontes, ~150 mil contratos, dor da rentabilidade |
| **1** | 2: transacional sob carga analítica | contrato com varejista grande ou marketplace como canal de originação (crédito embutido na compra) | originação e consultas de bureau crescem de forma acentuada; o core, que aguenta a operação, passa a sofrer com a carga analítica |
| **2** | 3: domínios e governança | lançamento de conta digital e cartão | novos domínios (conta, cartão, crédito) com donos distintos, LGPD mais pesada, dado como produto e fraude com exigência de tempo real |

**Estágio 2, cartão — atualizado:** a Res. CMN 4.792/2018 já permite a uma SCD emitir meio de pagamento pós-pago (cartão) diretamente, sem depender de parceiro emissor (🔗, seção 14). "Licença própria" deixa de ser a opção mais arriscada e passa a ser tão plausível quanto "via parceiro emissor" — a escolha entre as duas segue em aberto por não mudar o v1 (seção 15).

Os multiplicadores de volume por estágio ainda não foram definidos (seção 15).

## 11. User Stories

| ID  | Persona | Quero → para | Aceite | Escopo |
| --- | --- | --- | --- | --- |
| US1 | CFO | ver a rentabilidade líquida do mês → decidir sem esperar dias | fechada em ≤ 1 dia útil (K1) | v1  |
| US2 | Controladoria | conciliar gerencial e contábil, com divergências explicadas por origem → fechar sem retrabalho | divergência < 0,5% (K2) | v1  |
| US3 | Controladoria | reconstruir um mês fechado exatamente como foi → responder auditoria e a 4.966 | reexecutar o mesmo período dá o mesmo resultado; mudanças posteriores ficam rastreáveis | v1  |
| US4 | Risco | ver a rentabilidade por safra e produto → ajustar limite e política | ≥ 98% da carteira com rentabilidade atribuída (K6), até D-1 | v1  |
| US5 | Parcerias | ver a rentabilidade por parceiro, incluindo aquisição e consultas → realocar volume | por parceiro e por mês (K3) | v1  |
| US6 | Risco | acompanhar o custo de bureau por contrato aprovado → cortar consulta redundante | semanal, até D-1 (K4) | v1  |
| US7 | Time de dados | saber quando um fechamento está incompleto → não publicar número parcial | ≥ 95% dos fechamentos com todas as fontes no prazo (K7); fonte faltante sinalizada | v1  |
| US8 | Compliance e DPO | ter dado pessoal identificado, mascarado e com retenção definida → cumprir a LGPD | colunas de PII catalogadas e mascaradas para quem não precisa | v1  |
| US9 | Cobrança | ver o custo de cobrança por real recuperado → cobrar melhor | semanal, até D-1 (K5) | v1 (prioridade menor) |
| US10 | Time de dados | ser alertado quando uma fonte falhar ou atrasar → agir antes do fechamento, não descobrir só no dia D | alerta em até 1 dia útil da falha (K8) | v1  |
| US11 | CFO, Risco | receber um resumo em texto das causas da variação de rentabilidade do mês → decidir sem interpretar dashboard manualmente | resumo entregue junto do fechamento (K1), cobrindo as maiores variações por safra e parceiro (K3) | v1  |
| B1  | Risco | realimentar a política de crédito com o desempenho da carteira (dor c) | exige a fonte 2 (originação própria) | backlog |
| B2  | Cobrança | ter visão única do cliente entre canais (dor d) | exige a fonte 6 (CRM) | backlog |
| B3  | Marketing | ver o custo de aquisição por canal na rentabilidade | exige a fonte 9 | backlog |

As onze histórias do v1 cobrem todas as decisões da seção 8 e todos os indicadores da seção 5, incluindo a visibilidade operacional (US10/K8) e a síntese em linguagem natural (US11) que fundamentam, sem nomeá-las, ferramentas de observabilidade e de geração de insight citadas no ponto de partida do projeto. O backlog reúne as demandas que aparecem quando o v1 escala.

## 12. Restrições de negócio inegociáveis

1. Um mês fechado é sempre reproduzível.
2. Dado pessoal de bureau é minimizado e mascarado.
3. A extração nunca degrada o core operacional.
4. O custo mensal é previsível e cabe no teto (base ~R$ 23 mil; conservador ~R$ 2 mil).
5. O sistema é operável por um engenheiro de dados mais o time atual.

**Tensão LGPD × guarda regulatória:** o titular pode pedir exclusão, mas a lei já prevê a saída para isso: o art. 16, I da LGPD permite conservar o dado quando há obrigação legal ou regulatória, mesmo após o pedido de eliminação (🔗, seção 14). Não existe um prazo único de guarda "de crédito"; o que existe é a combinação de duas obrigações concretas — documentos contábeis e fiscais (regra geral de 5 anos, CTN) e registros de KYC/PLD-FT (10 anos, Circular BCB nº 3.978/2020 — norma específica de PLD/FT para instituições autorizadas a funcionar pelo BC, mais rígida que o prazo genérico de 5 anos da Lei nº 9.613/1998). A premissa de design é manter o mínimo de dado pessoal necessário durante a vida do contrato e, encerrada essa vida, reter apenas o que essas duas obrigações exigirem — 10 anos para KYC, 5 para contábil/fiscal — anonimizando ou excluindo o restante. Não verificado (🧭): se o Banco Central fixa, em norma própria, um prazo de guarda para o contrato de crédito em si, distinto da obrigação de KYC/PLD-FT e da contábil.

## 13. Forças de negócio → padrões de arquitetura

Os padrões abaixo vêm de um mapa de padrões obtido com pesquisa e observação de mercado; servem como referência de desenho, não como retrato neutro do mercado. A regra desta etapa: um padrão só entra no projeto se um fato deste contexto o exigir.

| Padrão de referência | Fato do contexto que o exige |
| --- | --- |
| SCD Type 2 e JOINs temporais | renegociação reescreve o contrato mantendo o ID; status muda retroativamente; safra e parceiro mudam de regra |
| Reprodutibilidade de mês fechado | exigência da Controladoria e da 4.966 (K2, seção 8) |
| Dedup e dead-letter | proposta reenviada por parceiro, consulta de bureau repetida, baixa duplicada no core |
| Dado atrasado | arquivo da cobrança e planilha do fundo chegam fora de hora |
| Data contracts | schema de parceiro muda sem aviso; planilha do fundo muda de formato |
| Apagar cliente (LGPD) | dado pessoal de bureau e direito de exclusão (seção 12) |
| Build × Buy × Open Source | time sem engenheiro de dados e teto de plataforma (base ~R$ 23 mil/mês; conservador ~R$ 2 mil/mês) |
| Domínios e mesh | só a partir do estágio 2, com conta e cartão |
| Observabilidade operacional (logging, métricas, alertas) | falha ou atraso de fonte só era percebido no fechamento mensal, não durante a execução (US10, K8) |
| Sumarização / geração de linguagem natural | CFO e Risco precisam da causa da variação de rentabilidade sem interpretar dashboard manualmente (US11) |

Essa tabela é a ponte para a fase de arquitetura: a escolha de ferramentas será avaliada contra as forças e restrições deste documento, não o contrário.

## 14. Fontes

**Regulação (Res. CMN 4.966, regime da SCD, LGPD):**

- A Res. CMN 4.966/2021 está em vigor desde 1º/1/2025 para todas as instituições financeiras e demais instituições autorizadas a funcionar pelo BC, exceto administradoras de consórcio e instituições de pagamento. Trouxe classificação, mensuração e baixa de instrumentos financeiros, provisão para perdas esperadas, atualização pela taxa efetiva e interrupção do reconhecimento de juros em ativos em atraso — substituindo o modelo de perda incorrida (antiga Res. 2.682/1999). [Instrução Normativa BCB nº 464/2024](https://www.legisweb.com.br/legislacao/?id=457700) · [Central de Balanços — Serpro](https://centraldebalancos.estaleiro.serpro.gov.br/centralbalancos/servicesapi/api/Demonstracao/pdf/206016)
- A metodologia de apuração da perda esperada tem uma via simplificada (padrão) e uma completa, facultativa, que exige autorização do BC e é dirigida a instituições do Segmento 4 (S4) — porte inferior a 0,1% do PIB. [Instrução Normativa BCB nº 487/2024, via Demarest](https://www.demarest.com.br/boletim-de-bancos-servicos-financeiros-fintechs-e-ativos-digitais-junho-e-julho-2024/) · [Resolução CMN nº 4.553/2017, art. 2º](https://normativos.bcb.gov.br/Lists/Normativos/Attachments/50335/Res_4553_v4_P.pdf)
- Uma SCD real (Creditas SCD) publica demonstrações financeiras sob a Res. CMN 4.966/2021, confirmando que o regime se aplica na prática a esse tipo de instituição. [Central de Balanços — Serpro, Creditas SCD](https://centraldebalancos.estaleiro.serpro.gov.br/centralbalancos/servicesapi/api/Demonstracao/pdf/307690)
- A SCD só pode operar com recursos de capital próprio, e pode ceder os créditos originados a instituições financeiras, fundos de investimento e companhias securitizadoras; a Res. CMN 4.792/2018 ampliou a cessão de "só FIDCs" para qualquer fundo e passou a permitir que a SCD emita cartão diretamente, sem parceiro emissor. [Resolução CMN nº 4.656/2018, via Estratégia Concursos](https://www.estrategiaconcursos.com.br/blog/?p=128310) · [Jornal Contábil sobre a Res. 4.792](https://jornalcontabil.com.br/noticia/negocios-especialista-avalia-medidas-da-cmn-para-fintechs/)
- Fintechs de crédito operam como SCD, regime criado pela Res. 4.656/2018; antes disso só podiam atuar como correspondentes bancários. [Migalhas](https://www.migalhas.com.br/depeso/279448/conselho-monetario-nacional-regulamenta-as-fintechs-especializadas-em-operacoes-de-credito)
- LGPD: a regra geral é eliminar o dado ao fim do tratamento (art. 15), mas o art. 16, I permite conservar para cumprir obrigação legal ou regulatória. Documentos contábeis e fiscais seguem o CTN (regra geral de 5 anos); registros de KYC e de conhecimento de funcionários/parceiros, para instituições autorizadas a funcionar pelo BC — caso da SCD fictícia —, seguem a Circular BCB nº 3.978/2020, específica de PLD/FT, que fixa retenção de 10 anos, mais rígida que o prazo genérico de 5 anos da Lei nº 9.613/1998. [Mattos Filho — a nova regra do BC contra lavagem de dinheiro](https://www.mattosfilho.com.br/unico/bc-regra-lavagem-de-dinheiro/) · [Confidata — tabela de prazos de guarda e LGPD](https://confidata.com.br/blog/prazo-guarda-documentos-empresa-tabela-lgpd)

**Mercado (salário, ticket de crédito, cobrança):**

- Salário de analista e engenheiro de dados no Brasil em 2026. [Insper — Data Analytics: carreiras, salários e perspectivas](https://www.insper.edu.br/pt/conteudos/dados/data-analytics-carreiras-salarios-e-perspectivas-de-atuacao) · [JobRise — Salário de Engenheiro de Dados 2026](https://jobrise.io/pt/blog/salario-engenheiro-de-dados-brasil-2026/)
- Ticket de crédito pessoal no Brasil. [Serasa Experian — parcela média de empréstimo pessoal](https://www.serasaexperian.com.br/sala-de-imprensa/servicos-de-credito/media-da-parcela-mensal-de-emprestimos-pessoais-dos-brasileiros-e-de-r-41941-mostra-serasa-experian/) · [InfoMoney — comparação de fintechs de crédito](https://www.infomoney.com.br/minhas-financas/nubank-inter-creditas-compare-as-fintechs-que-oferecem-credito-pessoal/)
- Eficiência de cobrança no mercado brasileiro. [SPC Brasil — Pesquisa Recuperação de Crédito e Cobrança](https://www.spcbrasil.org.br/uploads/st_imprensa/cobranca_analise.pdf) · [Belvo — Da originação à cobrança, 2026](https://www.letsmoney.com.br/noticias/belvo-cobranca-ia-whatsapp/)

**Arquétipos de referência:** casos reais de mercado (separação de sistemas transacionais e analíticos em alta escala, consolidação de pipelines, dado como produto) que inspiraram os estágios 1 e 2 da trajetória de crescimento (seção 10), levantados em pesquisa e observação de mercado feita à parte deste documento.

**Pesquisado sem sucesso** (informação comercial não publicada): preço por consulta de bureau para pessoa jurídica; comissão de assessorias de cobrança terceirizadas; taxa de aprovação de crédito específica de fintechs.

**Projetado, sem fonte (🧭):** fraude com exigência de tempo real no estágio 2; prazo de guarda do BC específico para o contrato de crédito em si, distinto do CTN (contábil/fiscal) e da Circular BCB 3.978/2020 (KYC/PLD-FT); multiplicador de volume dos estágios 1 e 2.

## 15. Pontos em aberto

| #   | Ponto | Situação |
| --- | --- | --- |
| A1  | Multiplicadores de volume por estágio (1 e 2) | não definidos |

Os demais pontos levantados nas sessões anteriores (metodologia de provisão aplicável, retenção de KYC/PLD-FT, escolha entre licença própria e parceiro emissor no cartão, preço de bureau e comissão de cobrança) já têm a evidência disponível incorporada nas seções 3, 4, 9, 10, 12 e 14 — não exigem mais rodada de pesquisa. O único ponto de guarda ainda sem fonte é o prazo específico do BC para o contrato de crédito em si (distinto do CTN e da Circular 3.978/2020, seção 14); o que continua sem fonte pública está registrado como tal em cada seção.

## 16. Registro das decisões-chave

| Decisão | Definição |
| --- | --- |
| Ordem de trabalho | contexto de negócio → forças → só então arquitetura e ferramentas |
| Cenário | empresa totalmente fictícia; dor ancorada em evidência citada; números marcados como premissa com derivação |
| Narrativa | empresa de produto; alternativas descartadas registradas nas ADRs |
| Setor | fintech de crédito ao consumidor, com conta e cartão no estágio 2 |
| Arquétipos | 1 como eixo do v1; 2 e 3 como estágios de crescimento |
| Dor central | rentabilidade líquida por cliente, produto e safra |
| Escopo regulatório | 4.966 e LGPD como requisitos reais; sem modelo de provisão |
| Orçamento | pacote incremental; teto pelo payback de 12 meses; cenário base como orçamento e conservador como estresse |
| Fontes do v1 | 1, 3, 4, 5, 7 e 8 |
| Escopo de histórias | 11 no v1 (US1-US9 de negócio/regulatório, US10 de visibilidade operacional, US11 de síntese em linguagem natural); 3 no backlog |