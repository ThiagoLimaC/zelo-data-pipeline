# Contexto de negócio do pipeline v1

> **Status:** v1.0 · fechado como fonte de verdade da intenção do projeto
> **Escopo:** intenção e negócio. Este documento **não decide arquitetura nem ferramentas**; ele descreve as forças que a arquitetura terá de atender.

## 0. Como ler este documento

Cada afirmação carrega uma marca de origem:

- 🔗 **Pesquisado:** tem fonte verificável (seção 14).
- 🧭 **Projetado:** inferência de domínio, sem fonte direta. Não é fato confirmado.
- 🧮 **Premissa:** número ou cenário inventado, com derivação explícita (seção 3). Nunca é apresentado como fato.
- ❌ **Sem fonte pública:** informação comercial ou de mercado não encontrada; permanece estimativa própria (seção 3).

## 1. Resumo

Uma **fintech de crédito ao consumidor** fictícia (sociedade de crédito direto, ou SCD, de empréstimo pessoal digital) tem os dados da carteira espalhados em sistemas que não conversam. O resultado é que **não existe rentabilidade líquida confiável por cliente, produto e safra**, e o fechamento gerencial demora dias e diverge da contabilidade. A Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966), em vigor desde 1º/1/2025, agrava o problema ao exigir provisão por perda esperada (🔗), regime que já se aplica na prática a SCDs reais, não só a bancos grandes (🔗, seção 14).

O pipeline v1 consolida seis fontes numa visão única, com qualidade, reprodutibilidade de mês fechado e trilha de auditoria. Ele **não** implementa o modelo de provisão. O negócio cresce em três estágios: fontes fragmentadas (v1), volume crescente com o transacional sob carga analítica e, por fim, conta e cartão com vários donos de dado. Isso dá ao v1 um caminho natural de escala.

## 2. Empresa fictícia

| Item | Definição |
| --- | --- |
| Nome | Zelo Crédito |
| Natureza | fintech de crédito ao consumidor, operando como SCD, regime real criado pela Res. CMN 4.656/2018 (🔗, seção 14) |
| Produto | empréstimo pessoal digital não consignado |
| Originação | mista: app próprio + 2 a 3 parceiros integrados por API |
| Funding | capital próprio + cessão de carteira a instituições financeiras, fundos de investimento ou securitizadoras, o que não é hipótese, e sim regra do regime da SCD (🔗, seção 14) |
| Porte | médio: ~150 mil contratos ativos, carteira ~R$ 450 mi (🧮, plausível frente ao mercado; ver seção 3) |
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
| P13 | Custo carregado por hora | R$ 90 | premissa de partida, 🔗 consistente com mercado (ver abaixo) |
| P14 | Custo das horas | R$ 216 mil/ano | P12 × P13 × 12 = 18.000 × 12 |
| P15 | Custo carregado do engenheiro de dados | R$ 18 mil/mês (R$ 216 mil/ano) | premissa de partida, 🔗 consistente com mercado (ver abaixo) |
| P16 | Fração das horas capturável | 70% | premissa de partida |
| P17 | Vazamento de margem por decisões com número errado | 0,10% / 0,25% / 0,50% da carteira por ano (conservador / base / otimista) | premissa; a mais incerta de todas, sem taxa de mercado publicada |
| P18 | Fração do vazamento capturável | 20% / 30% / 40% | estimativa, sem base empírica |
| P19 | Baseline de K1 (dias úteis para fechar a rentabilidade do mês) | 6 dias úteis | premissa de partida: é o fechamento completo de hoje, com conciliação e sem prévia |
| P20 | Baseline de K2 (% de divergência gerencial × contábil) | ~3% | premissa de partida |
| P21 | Baseline de K6 (% da carteira com rentabilidade atribuída) | ~70% | premissa de partida |
| P22 | Baseline de K7 (% de fechamentos com todas as fontes no prazo) | ~50% | premissa de partida; hoje o prazo não tem definição, e passa a ser o calendário de entrega esperado da seção 8.3 |
| P23 | Teto de dias úteis até o mês fechado | 5 dias úteis (D+5) | premissa de projeto, abaixo do baseline de 6 dias úteis (P19); sem o teto, o mês fechado ficaria aberto pelo tempo que fosse necessário e o K7 não teria régua |
| P24 | Defasagem máxima do acompanhamento de cobrança | 10 dias corridos | 7 dias da cadência semanal do arquivo + 3 dias de atraso tolerado |
| P25 | Defasagem máxima do controle de consultas de bureau | 1 dia | consulta diária (fonte 4), com tolerância de um dia |
| P26 | Datas esperadas de entrega das fontes para o fechamento | fonte 5 até D+1; fonte 7 até D+3; fonte 8 até D+4 | premissa de projeto, para o mês fechado caber em D+5 (P23) com um dia útil para a conciliação |

Premissa de cenário: as áreas fornecedoras (Cobrança, Tesouraria e Controladoria) cumprem o calendário de entrega da seção 8.3, e o descumprimento aparece no K7.

O alvo de cada baseline (para onde o indicador deve ir) está na tabela da seção 5, junto com a alavanca de cada um; aqui fica só o ponto de partida.

**O que o mercado confirma (🔗):**

- **Custo de pessoal (P13, P15) está bem ancorado.** Salário de analista de dados pleno no Brasil em 2026 fica entre R$ 7.000 e R$ 12.000/mês (Insper/State of Data 2024-2025; JobRise); com encargos da CLT (Consolidação das Leis do Trabalho) (~80-100% sobre o bruto), o custo carregado por hora (160h/mês) fica entre R$ 78 e R$ 135, e P13 (R$ 90) está no terço inferior dessa faixa. Salário CLT de engenheiro de dados pleno fica entre R$ 9.000 e R$ 18.000/mês, mediana nacional ~R$ 14.000 (JobRise; ctaio.dev); R$ 18 mil de custo carregado (P15) corresponde a um salário bruto de ~R$ 9 a 10 mil, de nível pleno inicial e plausível para o papel simulado.
- **Ticket de crédito (P2, P4) é plausível, mas fica no piso do mercado.** A parcela mensal média nacional de empréstimo pessoal é R$ 419,41 (Serasa Experian, Cadastro Positivo, maio/2024); a Geru, fintech de crédito real, opera com tickets de R$ 2 mil a R$ 50 mil, prazos de 12 a 36 meses, juros de 2% a 9,5% a.m. Um contrato de R$ 3.000 em 12 meses gera parcela na faixa de R$ 280 a R$ 330, abaixo da média nacional, mas dentro da faixa real de produto, como ticket de entrada. Se preferir aproximar do centro do mercado, um ticket de R$ 4 a 5 mil fica mais próximo da média.
- **Eficiência de cobrança tem uma referência de mercado, mas não uma baseline fechada.** A taxa de sucesso das cobranças no mercado brasileiro gira em torno de 56% (SPC Brasil/Meu Bolso Feliz); cobrança automatizada via Open Finance eleva a recuperação em ~20% e reduz o custo por dívida recuperada em até 60% frente à régua tradicional (Belvo, "Da originação à cobrança", 2026). Dá uma faixa de eficiência para comparar o "antes/depois" do pipeline, mas não fecha K5 em R$ por real recuperado.

**O que não tem fonte pública (❌) permanece como estimativa própria e fica registrado como tal:**

- **Preço por consulta de bureau** (Serasa, Boa Vista, Quod) para pessoa jurídica: é informação comercial negociada por contrato, não publicada. A consulta ao SCR (Sistema de Informações de Crédito) do Banco Central do Brasil (BC ou BCB) em si é gratuita para a instituição financeira que a alimenta, mas os birôs privados que compõem P8 não divulgam preço. K4 (custo de bureau por contrato aprovado) segue sem baseline numérica, só a estrutura do indicador.
- **Comissão de assessorias de cobrança terceirizadas:** não encontrada publicamente. K5 segue com a faixa de eficiência acima, sem valor em reais.
- **Vazamento de margem (P17)** e **taxa de aprovação específica de fintechs de crédito**: nenhuma das duas é reportada publicamente como taxa de mercado, já que o setor divulga inadimplência e recuperação, não essas duas métricas.

## 4. A dor

**Dor central (estágio 0):** não existe rentabilidade líquida confiável por cliente, produto e safra. Juros, custo de fundos, provisão, custo de cobrança, tarifas e custo de aquisição vivem em sistemas diferentes. O fechamento gerencial demora dias e diverge da contabilidade.

**Face regulatória:** a provisão de perda esperada da Res. CMN 4.966 só é confiável com a carteira consolidada e auditável. A norma prevê duas metodologias: uma simplificada (padrão) e uma completa, facultativa, dirigida a instituições do Segmento 4 (S4). Uma SCD do porte deste contexto tende a se enquadrar no Segmento 5 (S5), que não é banco e usa metodologia simplificada de capital, e por padrão fica na metodologia simplificada de perda esperada também (🔗, seção 14). O pipeline entrega a carteira consolidada; **não** calcula PD (probabilidade de inadimplência), LGD (perda em caso de inadimplência) ou EAD (exposição no momento da inadimplência), e não pressupõe qual metodologia a empresa fictícia adota.

**Por que é dor real de negócio:** sem esse número o CFO (Chief Financial Officer) decide tarde, Risco não sabe quais safras e parceiros destroem valor, e Parcerias não consegue realocar volume. Isso liga diretamente a reduzir custo e ampliar faturamento.

**Fora do v1 (backlog, ver seção 11):** três itens.

1. **Política de crédito que não realimenta o desempenho da carteira (B1).** A fronteira com o v1: o v1 informa a Risco a rentabilidade por safra e produto, e Risco decide limite e política. A realimentação automática da política com o desempenho da carteira é backlog.
2. **Cobrança sem visão única do cliente entre canais (B2).**
3. **Custo de aquisição por canal de marketing fora da rentabilidade (B3).**

## 5. Indicadores

| #   | Indicador | Alavanca | Baseline → alvo |
| --- | --- | --- | --- |
| K1  | Dias úteis para fechar a rentabilidade do mês (D+n; prévia gerencial e mês fechado, seção 8.1) | reduz custo (horas) | 6 → 1 na prévia gerencial; 6 → ≤ 5 no mês fechado |
| K2  | % de divergência entre gerencial e contábil, medida no mês fechado (seção 8.1) | reduz custo e risco de auditoria | ~3% → < 0,5% |
| K3  | Rentabilidade líquida por safra e por parceiro de originação | amplia receita (realocar volume, reprecificar) | a derivar (dados internos, não de mercado) |
| K4  | Custo de consulta de bureau por contrato aprovado | reduz custo | sem baseline pública (seção 3) |
| K5  | Custo de cobrança por real recuperado | reduz custo | sem baseline em R$; referência de eficiência em % (seção 3) |
| K6  | % da carteira com rentabilidade atribuída *(produto de dados)* | habilita todos | ~70% → ≥ 98% |
| K7  | % de fechamentos com todas as fontes no prazo, medido contra o calendário de entrega esperado da seção 8.3, em duas réguas (prévia gerencial e mês fechado, seção 8.1): prévia gerencial (fontes 1, 3, 4 e 5 até D+1) e mês fechado (fonte 7 até D+3 e fonte 8 até D+4) *(produto de dados)* | confiança no dado | ~50% → ≥ 95% em cada régua |
| K8  | Tempo até o time de dados ser alertado sobre falha ou atraso de uma fonte | reduz custo (retrabalho) e risco de fechamento incompleto | sem alerta automatizado hoje (detecção só no fechamento) → alertar até o fim do dia útil em que a fonte falha ou passa da data esperada (seção 8.3), sempre antes do prazo da régua que a fonte alimenta: D+1 para a prévia gerencial e D+5 para o mês fechado (🧮) |

Os baselines de K1, K2, K6 e K7 são premissas (🧮), com a derivação em P19 a P22 (seção 3). Os alvos de prazo (5 dias úteis, defasagens e datas esperadas) são premissas de projeto: P23 a P26 (seção 3). K3, K4 e K5 não têm baseline numérica: K3 depende de dados internos, e K4/K5 não têm preço de mercado público (seção 3). K8 também é premissa (🧮), mas leve: o alvo vem do calendário da seção 8.3, e a baseline só marca que hoje não existe alerta automatizado.

K1 e K7 usam as definições de prévia gerencial e mês fechado da seção 8.1. A prévia gerencial sai em D+1 e é o que o CFO usa para decidir sem esperar; o mês fechado é o número definitivo, publicado depois da conciliação aprovada, em até D+5.

K1 e K2 respondem à dor central, K3 gera receita, K6 e K7 dizem se o pipeline entrega, e K8 dá visibilidade operacional ao time de dados antes do fechamento.

## 6. Stakeholders (fictícios)

| Papel | Relação | O que precisa |
| --- | --- | --- |
| **CFO** | patrocinador | fechamento rápido e confiável da rentabilidade |
| **Diretoria de Crédito e Risco** | consumidor principal | rentabilidade por safra e produto; ajuste de limite e política |
| **Controladoria** | consumidor principal | conciliação, reprodutibilidade de mês fechado, trilha para a Res. CMN 4.966 |
| **Parcerias** | consumidor secundário | rentabilidade por parceiro de originação |
| **Compliance e DPO (encarregado de proteção de dados)** | consumidor secundário | dado pessoal identificado, mascarado e com retenção definida |
| **Cobrança** | consumidor secundário | custo de cobrança por real recuperado |
| **Time de dados** | cliente imediato | hoje monta as planilhas à mão; também precisa saber quando uma fonte falha ou atrasa antes do fechamento, não só no resultado final |

O CFO simula a "demanda vinda de um gestor" da metodologia. Há atrito natural a explorar nas user stories: Risco quer o dado hoje, Controladoria quer o dado fechado.

## 7. Fontes e comportamento

### 7.1 Universo de fontes

| #   | Fonte | Natureza | Dono | No v1? |
| --- | --- | --- | --- | --- |
| 1   | Core de empréstimos (contratos, parcelas, pagamentos) | banco transacional crítico | Operações e Tecnologia | **sim** |
| 2   | Originação própria (propostas e análise no app) | transacional | Produto | backlog |
| 3   | Parceiros de originação (2 a 3) | API de terceiros | Parcerias | **sim** |
| 4   | Bureaus e bases externas | API com custo por consulta | Risco | **sim** |
| 5   | Cobrança (assessoria, acordos, retornos) | arquivos periódicos | Cobrança | **sim** |
| 6   | CRM (gestão de relacionamento com o cliente) e atendimento | SaaS | Relacionamento | backlog |
| 7   | Funding e cessão (relatórios do administrador do fundo) | planilha ou arquivo mensal | Tesouraria | **sim** |
| 8   | Financeiro e contábil | ERP e planilha | Controladoria | **sim** |
| 9   | Marketing (custo de aquisição por canal) | APIs de plataformas de mídia | Marketing | backlog |

O v1 cobre os componentes da rentabilidade (juros e parcelas, custo de aquisição via parceiro, custo de consulta, cobrança, custo de fundos e contabilidade) com quatro comportamentos distintos: transacional crítico, API externa instável, arquivo atrasado e planilha manual.

### 7.2 Comportamento das fontes do v1 (🧮)

| #   | Volume e cadência | Defeitos realistas a simular | Restrição de acesso |
| --- | --- | --- | --- |
| 1   | ~150 mil contratos ativos, ~0,9 mi de parcelas em aberto, ~150 mil pagamentos por mês (P1, P10, P11) | renegociação que reescreve o contrato mantendo o ID, estornos, baixa duplicada, status alterado retroativamente | sistema crítico: a extração não pode competir com o atendimento em horário comercial |
| 3   | ~42 mil propostas por mês, por API (P7) | schema alterado sem aviso, reenvio da mesma proposta, campos opcionais que somem | API de terceiros com limite de chamadas e indisponibilidades |
| 4   | 40 a 60 mil consultas por mês (P8), com defasagem máxima de 1 dia (P25) | consulta repetida, score de versões diferentes, indisponibilidade | custo por chamada; LGPD (Lei Geral de Proteção de Dados): guardar só o necessário |
| 5   | arquivo semanal da assessoria; vale o último arquivo recebido, com data de referência, e a defasagem máxima é de 10 dias corridos (P24) | retorno com dias de atraso, formato do contrato inconsistente, acordo que substitui o contrato original | arquivo entregue por terceiro, sem controle de horário |
| 7   | planilha mensal do administrador do fundo | formato que muda entre meses, atraso, contrato cedido que continua sendo cobrado | entrega manual e irregular |
| 8   | fechamento mensal | lançamentos ajustados depois do fechamento, plano de contas alterado | dado só é estável depois da conciliação |

## 8. Frescor por decisão

Frescor é a defasagem tolerável entre o fato acontecer e a decisão poder usá-lo. É um fato de negócio; como atendê-lo é decisão de arquitetura.

### 8.1 Prévia gerencial e mês fechado

O mês tem duas versões da rentabilidade, e os termos abaixo valem em todos os documentos. **D+n** é o n-ésimo dia útil depois do fim do mês de referência (D+1 é o 1º dia útil).

- **Prévia gerencial:** versão da rentabilidade publicada em D+1, com as fontes 1, 3, 4 e 5 e com as fontes 7 e 8 estimadas pelo último dado conhecido, marcado como estimado. A prévia sai sempre, mesmo com fonte faltante, e indica qual fonte falta e o que foi estimado.
- **Mês fechado:** versão definitiva, publicada depois que a Controladoria aprova a conciliação, em até D+5 (P23). Só fecha com as fontes reais, sem estimativa.

Esse é o único lugar em que "mês fechado" é definido. K1, K2, K7, US1, US2, US3, US5 e US11 apontam para esta seção. O K7 mede o prazo do calendário abaixo, em duas réguas: a prévia gerencial e o mês fechado.

### 8.2 Frescor por decisão

| Decisão | Persona | Frequência | Frescor tolerável |
| --- | --- | --- | --- |
| Fechamento gerencial | CFO | mensal | prévia gerencial em D+1 |
| Conciliação com a contabilidade | Controladoria | mensal | mês fechado, em até D+5 |
| Trilha auditável para a provisão da Res. CMN 4.966 | Controladoria | mensal | reprodutibilidade de mês fechado: reconstruir o número fechado de meses passados |
| Ajuste de limite e política por safra | Risco | semanal | até o dia anterior; decisão humana de Risco com base na rentabilidade informada (a realimentação automática é backlog, seção 4) |
| Realocação de volume e reprecificação por parceiro | Parcerias, Risco | mensal, revisão trimestral | mês fechado |
| Controle de consultas de bureau | Risco | semanal, com refresh semanal | até o dia anterior, com defasagem máxima de 1 dia (P25) |
| Acompanhamento de cobrança | Cobrança | semanal, com refresh semanal | último arquivo recebido, com data de referência; defasagem máxima de 10 dias corridos (P24) |

A cadência de atualização (de quanto em quanto tempo o dado é atualizado) é diferente da defasagem máxima (quanto o dado mais antigo pode ter, medido pela data de referência). Para a cobrança, o arquivo chega semanalmente e a defasagem máxima é de 10 dias corridos.

### 8.3 Calendário de entrega esperado das fontes

| Fonte | Entrega esperada | Alimenta |
| --- | --- | --- |
| 1, 3 e 4 | diária | prévia gerencial |
| 5 (cobrança) | semanal, até D+1 | prévia gerencial |
| 7 (funding e cessão) | até D+3 | mês fechado (na prévia, entra estimada) |
| 8 (financeiro e contábil) | até D+4 | mês fechado (na prévia, entra estimada); D+4 deixa um dia útil para a conciliação |

A fonte 5 tem duas regras que não se contradizem: no fechamento ela é esperada até D+1, e no acompanhamento de cobrança vale a defasagem máxima de 10 dias corridos (P24). O alerta do K8 dispara até o fim do dia útil em que a fonte falha ou passa da data esperada, sempre antes do prazo da régua que a fonte alimenta (D+1 para a prévia gerencial, D+5 para o mês fechado). Para a fonte 5, a prévia usa o último arquivo recebido até D+1.

**Leitura:** nenhuma decisão do v1 exige frescor menor que um dia. O requisito mais exigente é a **reprodutibilidade de mês fechado**, vinda da Res. CMN 4.966 e da auditoria. Frescor de minutos só aparece no estágio 2, com fraude em conta e cartão (🧭), e é o argumento de negócio para um v2 de tempo real.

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

**Uso:** os valores da coluna "Teto da plataforma" são **tetos mensais de gasto da plataforma**, não custo estimado. O design é **um só**, dimensionado pelo teto do cenário base (~R$ 23 mil/mês). O cenário conservador (~R$ 2 mil/mês) é um **teste de sensibilidade desse mesmo design**: mostra se ele continua viável ao reduzir parâmetros ajustáveis, como frequência de carga, retenção e ambientes não produtivos, sem exigir outra stack. No conservador a plataforma mal se paga, o que mostra por que o orçamento é restrição de design. O cenário otimista (~R$ 70 mil/mês) não gera requisito de design.

**Ressalvas:** as horas liberadas só viram dinheiro se forem realocadas para trabalho de valor, e a captura do vazamento (P17, P18) é estimativa sem base empírica, pois não há taxa de mercado publicada para "vazamento por decisão com número errado" (seção 3). Nenhum custo por ferramenta foi calculado; isso fica para a fase de arquitetura.

## 10. Trajetória de crescimento

| Estágio | Arquétipo | Gatilho de negócio | O que muda em volume e demandas |
| --- | --- | --- | --- |
| **0 (v1)** | 1: fontes fragmentadas | estado atual da empresa | seis fontes, ~150 mil contratos, dor da rentabilidade |
| **1** | 2: transacional sob carga analítica | contrato com varejista grande ou marketplace como canal de originação (crédito embutido na compra) | originação e consultas de bureau crescem de forma acentuada; o core, que aguenta a operação, passa a sofrer com a carga analítica |
| **2** | 3: domínios e governança | lançamento de conta digital e cartão | novos domínios (conta, cartão, crédito) com donos distintos, LGPD mais pesada, dado como produto e fraude com exigência de tempo real |

**Estágio 2, cartão:** a Res. CMN 4.792/2018 permite que uma SCD emita meio de pagamento pós-pago (cartão) diretamente, sem depender de parceiro emissor (🔗, seção 14). As opções "licença própria" e "via parceiro emissor" são igualmente plausíveis, e a escolha entre elas segue em aberto por não mudar o v1 (seção 15).

Os multiplicadores de volume por estágio ainda não foram definidos (seção 15).

## 11. User stories

Fonte única de verdade das onze user stories (US) do v1 e das três do backlog (persona, critério de aceite, indicador, frescor): [`user-stories.md`](./user-stories.md).

As onze user stories do v1 cobrem todas as decisões da seção 8 e todos os indicadores da seção 5, incluindo a visibilidade operacional (US10/K8) e a síntese em linguagem natural (US11) que fundamentam, sem nomeá-las, ferramentas de observabilidade e de geração de insight citadas no ponto de partida do projeto. O backlog reúne as demandas que aparecem quando o v1 escala.

## 12. Restrições de negócio inegociáveis

1. Um mês fechado é sempre reproduzível.
2. Dado pessoal de bureau é minimizado e mascarado.
3. A extração nunca degrada o core operacional.
4. O custo mensal é previsível e cabe no teto da plataforma: ~R$ 23 mil/mês no cenário base, que dimensiona o design, e ~R$ 2 mil/mês no conservador, que testa a sensibilidade do mesmo design (seção 9).
5. O sistema é operável por um engenheiro de dados mais o time atual.

**Tensão LGPD × guarda regulatória:** o titular pode pedir exclusão, mas a lei já prevê a saída para isso: o art. 16, I da LGPD permite conservar o dado quando há obrigação legal ou regulatória, mesmo após o pedido de eliminação (🔗, seção 14). Não existe um prazo único de guarda "de crédito"; o que existe é a combinação de duas obrigações concretas: documentos contábeis e fiscais (sem número fixo: a guarda vai até a prescrição dos créditos tributários, e cada prazo do Código Tributário Nacional, CTN, é de 5 anos; art. 195, parágrafo único) e registros de KYC/PLD-FT (conheça seu cliente e prevenção à lavagem de dinheiro e ao financiamento do terrorismo; 10 anos, Circular BCB nº 3.978/2020, norma específica de PLD-FT para instituições autorizadas a funcionar pelo BC e mais rígida que o prazo genérico de 5 anos da Lei nº 9.613/1998). O prazo de 10 anos do art. 67 da Circular cobre as informações de conhecimento do cliente e também os registros de operação, pagamento e recebimento (arts. 28 a 37), e não é prazo de guarda do contrato em si; a tabela por classe de dado está no [security design doc](../design/security-design.md#52-prazos-por-classe-de-dado). A premissa de design é manter o mínimo de dado pessoal necessário durante a vida do contrato e, encerrada essa vida, reter apenas o que essas duas obrigações exigirem (10 anos para KYC, 5 para contábil/fiscal), anonimizando ou excluindo o restante. Não verificado (🧭): se o Banco Central fixa, em norma própria, um prazo de guarda para o contrato de crédito em si, distinto da obrigação de KYC/PLD-FT e da contábil.

## 13. Forças de negócio → padrões de arquitetura

O mapa de forças de negócio e padrões de arquitetura saiu deste documento, que não decide arquitetura, e está na [ADR 0003](../decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md). A regra vale daqui em diante: um padrão só entra no projeto se um fato deste contexto o exigir.

## 14. Fontes

**Regulação (Res. CMN 4.966, regime da SCD, LGPD):**

- A Res. CMN 4.966/2021 está em vigor desde 1º/1/2025 para todas as instituições financeiras e demais instituições autorizadas a funcionar pelo BC, exceto administradoras de consórcio e instituições de pagamento. Trouxe classificação, mensuração e baixa de instrumentos financeiros, provisão para perdas esperadas, atualização pela taxa efetiva e interrupção do reconhecimento de juros em ativos em atraso, em substituição ao modelo de perda incorrida (antiga Res. 2.682/1999). [Instrução Normativa BCB nº 464/2024](https://www.legisweb.com.br/legislacao/?id=457700) · [Central de Balanços — Serpro](https://centraldebalancos.estaleiro.serpro.gov.br/centralbalancos/servicesapi/api/Demonstracao/pdf/206016)
- A metodologia de apuração da perda esperada tem uma via simplificada (padrão) e uma completa, facultativa, que exige autorização do BC e é dirigida a instituições do Segmento 4 (S4), de porte inferior a 0,1% do PIB. [Instrução Normativa BCB nº 487/2024, via Demarest](https://www.demarest.com.br/boletim-de-bancos-servicos-financeiros-fintechs-e-ativos-digitais-junho-e-julho-2024/) · [Resolução CMN nº 4.553/2017, art. 2º](https://normativos.bcb.gov.br/Lists/Normativos/Attachments/50335/Res_4553_v4_P.pdf)
- Uma SCD real (Creditas SCD) publica demonstrações financeiras sob a Res. CMN 4.966/2021, confirmando que o regime se aplica na prática a esse tipo de instituição. [Central de Balanços — Serpro, Creditas SCD](https://centraldebalancos.estaleiro.serpro.gov.br/centralbalancos/servicesapi/api/Demonstracao/pdf/307690)
- A SCD só pode operar com recursos de capital próprio, e pode ceder os créditos originados a instituições financeiras, fundos de investimento e companhias securitizadoras; a Res. CMN 4.792/2018 ampliou a cessão de "só FIDCs" para qualquer fundo e passou a permitir que a SCD emita cartão diretamente, sem parceiro emissor. [Resolução CMN nº 4.656/2018, via Estratégia Concursos](https://www.estrategiaconcursos.com.br/blog/?p=128310) · [Jornal Contábil sobre a Res. 4.792](https://jornalcontabil.com.br/noticia/negocios-especialista-avalia-medidas-da-cmn-para-fintechs/)
- Fintechs de crédito operam como SCD, regime criado pela Res. 4.656/2018; antes disso só podiam atuar como correspondentes bancários. [Migalhas](https://www.migalhas.com.br/depeso/279448/conselho-monetario-nacional-regulamenta-as-fintechs-especializadas-em-operacoes-de-credito)
- LGPD: a regra geral é eliminar o dado ao fim do tratamento (art. 15), mas o art. 16, I permite conservar para cumprir obrigação legal ou regulatória. Documentos contábeis e fiscais seguem o CTN (guarda até a prescrição dos créditos tributários, sem número fixo de anos; cada prazo do CTN é de 5 anos); registros de KYC e de conhecimento de funcionários/parceiros, para instituições autorizadas a funcionar pelo BC (caso da SCD fictícia), seguem a Circular BCB nº 3.978/2020, específica de PLD-FT, que fixa retenção de 10 anos, mais rígida que o prazo genérico de 5 anos da Lei nº 9.613/1998. [Mattos Filho — a nova regra do BC contra lavagem de dinheiro](https://www.mattosfilho.com.br/unico/bc-regra-lavagem-de-dinheiro/) · [Confidata — tabela de prazos de guarda e LGPD](https://confidata.com.br/blog/prazo-guarda-documentos-empresa-tabela-lgpd)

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
| A2  | Escolha entre licença própria e parceiro emissor para o cartão (estágio 2) | em aberto, não muda o v1 (seção 10) |

Os demais pontos que estavam em aberto (metodologia de provisão aplicável, retenção de KYC/PLD-FT, preço de bureau e comissão de cobrança) já têm a evidência disponível incorporada nas seções 3, 4, 9, 10, 12 e 14, e não exigem mais rodada de pesquisa. O único ponto de guarda ainda sem fonte é o prazo específico do BC para o contrato de crédito em si (distinto do CTN e da Circular 3.978/2020, seção 14); o que continua sem fonte pública está registrado como tal em cada seção.

## 16. Registro das decisões-chave

| Decisão | Definição |
| --- | --- |
| Ordem de trabalho | contexto de negócio → forças → só então arquitetura e ferramentas |
| Cenário | empresa totalmente fictícia; dor ancorada em evidência citada; números marcados como premissa com derivação |
| Narrativa | empresa de produto; alternativas descartadas registradas nas ADRs (Architecture Decision Records) |
| Setor | fintech de crédito ao consumidor, com conta e cartão no estágio 2 |
| Arquétipos | 1 como eixo do v1; 2 e 3 como estágios de crescimento |
| Dor central | rentabilidade líquida por cliente, produto e safra |
| Escopo regulatório | Res. CMN 4.966 e LGPD como requisitos reais; sem modelo de provisão |
| Orçamento | pacote incremental; teto pelo payback de 12 meses; um design só, dimensionado pelo teto base, com o conservador como teste de sensibilidade do mesmo design |
| Fechamento | prévia gerencial em D+1 e mês fechado em até D+5 (seção 8.1) |
| Fontes do v1 | 1, 3, 4, 5, 7 e 8 |
| Escopo de user stories | 11 no v1 (US1-US9 de negócio/regulatório, US10 de visibilidade operacional, US11 de síntese em linguagem natural); 3 no backlog |