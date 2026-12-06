---
Status: Em vigor
Versão: 1.9
Atualizado em: 2026-12-06
---

# Contexto de negócio do pipeline v1

> **Escopo:** intenção e negócio, em vigor como fonte de verdade da intenção do projeto. Este documento **não decide arquitetura nem ferramentas**; ele descreve as forças que a arquitetura terá de atender. 

## 0. Como ler este documento

Cada afirmação carrega uma marca de origem:

- 🔗 **Pesquisado:** tem fonte verificável ([seção 13](#13-fontes)).
- 🧭 **Projetado:** inferência de domínio, sem fonte direta. Não é fato confirmado.
- 🧮 **Premissa:** número ou cenário inventado, com derivação explícita ([seção 3](#premissas-numeradas)). Nunca é apresentado como fato.
- ❌ **Sem fonte pública:** informação comercial ou de mercado não encontrada; permanece estimativa própria ([seção 3](#premissas-numeradas)).

## 1. Resumo

Uma **fintech de crédito ao consumidor** fictícia (sociedade de crédito direto, ou SCD, de empréstimo pessoal digital) tem os dados da carteira espalhados em sistemas que não conversam. O resultado é que **não existe rentabilidade líquida confiável por cliente, produto e safra**, e o fechamento gerencial demora dias e diverge da contabilidade. A Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966), em vigor desde 1º/1/2025, agrava o problema ao exigir provisão por perda esperada (🔗), regime que já se aplica na prática a SCDs reais, não só a bancos grandes (🔗, [seção 13](#13-fontes)).

O pipeline v1 consolida seis sources numa visão única, com qualidade, reprodutibilidade de mês fechado e trilha de auditoria. Ele **não** implementa o modelo de provisão. O negócio cresce em três estágios: sources fragmentadas (v1), volume crescente com o transacional sob carga analítica e, por fim, conta e cartão com vários donos de dado. Isso dá ao v1 um caminho natural de escala.

## 2. Empresa fictícia

| Item | Definição |
| --- | --- |
| Nome | Zelo Crédito |
| Natureza | fintech de crédito ao consumidor, operando como SCD, regime real criado pela Res. CMN 4.656/2018 e hoje regido pela Res. CMN 5.050 (🔗, [seção 13](#13-fontes)) |
| Produto | empréstimo pessoal digital não consignado |
| Originação | mista: app próprio + 2 a 3 parceiros integrados por API |
| Funding | capital próprio (ou repasses do BNDES) + cessão de carteira a instituições financeiras, fundos de investimento exclusivos para investidores qualificados ou securitizadoras, o que não é hipótese, e sim regra do regime da SCD (Res. CMN 5.050, arts. 7º e 8º; 🔗, [seção 13](#13-fontes)) |
| Porte | ~1,5 mi de contratos ativos, carteira ~R$ 4,5 bi (🧮, P1 e P3, [seção 3](#premissas-numeradas)). Sem verificação de mercado para este porte |
| Time de dados | 2 a 4 pessoas, BI e análise, **sem engenheiro de dados dedicado** |
| Foco do negócio | reduzir custos e ampliar faturamento |
| Papel simulado pelo Thiago | o engenheiro de dados que o pacote de orçamento contrata |

<a name="premissas-numeradas"></a>
## 3. Premissas numeradas (🧮) e verificação de mercado

| ID  | Premissa | Valor | Derivação |
| --- | --- | --- | --- |
| P1  | Contratos ativos | 1.500.000 | premissa de partida |
| P2  | Saldo médio por contrato | R$ 3.000 | premissa de partida; é o saldo devedor médio da carteira, e não o valor originado (P27) |
| P3  | Carteira | R$ 4,5 bi | P1 × P2 = 1.500.000 × 3.000 |
| P4  | Prazo médio | 12 meses | premissa de partida |
| P5  | Novos contratos por mês | ~125 mil | P1 ÷ P4 (regime estável: ativos = novos por mês × prazo) |
| P6  | Taxa de aprovação | 30% | premissa de partida |
| P7  | Propostas por mês | ~420 mil | P5 ÷ P6 = 417 mil, arredondado para ~420 mil |
| P8  | Consultas de bureau por mês | 400 a 600 mil | 1 a 1,5 consulta por proposta (P7) |
| P9  | Parcelas dos contratos ativos | ~18 mi | P1 × P4 = 1.500.000 × 12 |
| P10 | Parcelas em aberto | ~9 mi | P1 × 6 parcelas restantes em média |
| P11 | Pagamentos por mês | ~1,5 mi | uma parcela por contrato ativo por mês |
| P12 | Horas de fechamento manual e conciliação | 600 h/mês | premissa de projeto: o esforço manual cresce com as exceções (P20, ~3% de divergência) e não com as linhas, e as sources e as rotinas de fechamento são poucas. 600 h/mês equivalem a ~3,75 pessoas em tempo integral, compatível com o time de dados (2 a 4) mais a Controladoria. Não há dado público que ligue o esforço de fechamento ao volume (🧮; 🔗 só para a ordem de grandeza: a conciliação toma 30% a 40% do ciclo de fechamento, segundo estudos citados pela Velixo, [seção 13](#13-fontes)) |
| P13 | Custo carregado por hora | R$ 90 | premissa de partida, 🔗 consistente com mercado (ver abaixo) |
| P14 | Custo das horas | R$ 648 mil/ano | P12 × P13 × 12 = 54.000 × 12 |
| P15 | Custo carregado do engenheiro de dados | R$ 18 mil/mês (R$ 216 mil/ano) | premissa de partida, 🔗 consistente com mercado (ver abaixo) |
| P16 | Fração das horas capturável | 70% | premissa de partida |
| P17 | Vazamento de margem por decisões com número errado | 0,10% / 0,25% / 0,50% da carteira por ano (conservador / base / otimista) | premissa; a mais incerta de todas, sem taxa de mercado publicada |
| P18 | Fração do vazamento capturável | 20% / 30% / 40% | estimativa, sem base empírica |
| P19 | Baseline de K1 (dias úteis para fechar a rentabilidade do mês) | 6 dias úteis | premissa de partida: é o fechamento completo de hoje, com conciliação e sem prévia |
| P20 | Baseline de K2 (% de divergência gerencial × contábil) | ~3% | premissa de partida |
| P21 | Baseline de K6 (% da carteira com rentabilidade atribuída) | ~70% | premissa de partida |
| P22 | Baseline de K7 (% de fechamentos com todas as sources no prazo) | ~50% | premissa de partida; hoje o prazo não tem definição, e passa a ser o calendário de entrega esperado da [seção 8.3](#calendario-entrega-esperado-sources) |
| P23 | Teto de dias úteis até o mês fechado | 5 dias úteis (D+5) | premissa de projeto, abaixo do baseline de 6 dias úteis (P19); sem o teto, o mês fechado ficaria aberto pelo tempo que fosse necessário e o K7 não teria régua |
| P24 | Defasagem máxima do acompanhamento de cobrança | 10 dias corridos | 7 dias da cadência semanal do arquivo + 3 dias de atraso tolerado |
| P25 | Defasagem máxima do controle de consultas de bureau | 1 dia | consulta diária (source 4), com tolerância de um dia |
| P26 | Datas esperadas de entrega das sources para o fechamento | source 5 até D+1; source 7 até D+3; source 8 até D+4 | premissa de projeto, para o mês fechado caber em D+5 (P23) com um dia útil para a conciliação |
| P27 | Ticket originado médio por contrato | ~R$ 5 mil | derivado de P2 e P4: num contrato de 12 parcelas iguais, o saldo médio ao longo da vida fica entre 56% e 62% do valor originado (juros de 2% a 8,2% a.m.), então R$ 3.000 ÷ ~0,6 ≈ R$ 5 mil; cálculo próprio |
| P28 | Volume bruto em 12 meses | 269,0 GB (v1) | derivado de P1, P7, P8, P10 e P11: linhas por ano e bytes por linha por entidade, na tabela da [seção 10](#trajetoria-crescimento). Os snapshots diários de contratos, de parcelas e de pagamentos são cerca de 98% do volume. Os estágios 1 e 2 não têm multiplicador de volume (A1) |
| P29 | Usuários nominais do consumo analítico (BI e planilha) | 12 no v1 | premissa de projeto: 4 do Time de dados (teto da faixa de 2 a 4, [seção 2](#2-empresa-fictícia)) + 8 dos demais papéis da [seção 6](#6-stakeholders-fictícios) (CFO 1, Risco 2, Controladoria 2, Parcerias 1, Compliance e DPO 1, Cobrança 1). |
| P30 | Fração dos usuários ativos ao mesmo tempo no pico | 25% (3 usuários no v1) | premissa de projeto: o pico é a abertura do painel na prévia gerencial (D+1), e o uso é por consulta pontual, não contínuo. É premissa de negócio, escrita antes da escolha de motor e de ferramenta de consumo |
| P31 | <a name="premissa-bancos-source-1"></a>Bancos da source 1 | 2 | premissa de projeto 🧭, não validada: um banco de crédito (contratos e parcelas) e um banco de pagamentos. A extração lê uma réplica de cada um, e a chave natural leva o banco. Reabre se Operações e Tecnologia mudarem a arquitetura do core |

Premissa de cenário: as áreas fornecedoras (Cobrança, Tesouraria e Controladoria) cumprem o calendário de entrega da [seção 8.3](#calendario-entrega-esperado-sources), e o descumprimento aparece no K7.

O alvo de cada baseline (para onde o indicador deve ir) está na tabela da [seção 5](#5-indicadores), junto com a alavanca de cada um; aqui fica só o ponto de partida.

**O que o mercado confirma (🔗):**

- **Custo de pessoal (P13, P15) está bem ancorado.** Salário de analista de dados pleno no Brasil fica entre R$ 7.000 e R$ 12.000/mês (State of Data 2024-2025, da Data Hackers e da Bain; os valores estão no relatório completo e a faixa não foi reconferida na revisão de 2026-10-09); com encargos da CLT (Consolidação das Leis do Trabalho) (~80-100% sobre o bruto), o custo carregado por hora (160h/mês) fica entre R$ 78 e R$ 150, e P13 (R$ 90) está no terço inferior dessa faixa. Salário CLT de engenheiro de dados pleno fica entre R$ 9.000 e R$ 15.000/mês (JobRise, maio/2026); R$ 18 mil de custo carregado (P15) corresponde a um salário bruto de ~R$ 9 a 10 mil, de nível pleno inicial e plausível para o papel simulado.
- **Ticket de crédito (P2, P27, P4) é plausível.** A parcela mensal média nacional de empréstimo pessoal é R$ 419,41 (Serasa Experian, Cadastro Positivo, maio/2024); a Geru, fintech de crédito real, informa em página sem data valores de R$ 2 mil a R$ 50 mil, prazos de 12 a 36 meses e juros de 2% a 8,2% a.m. A P2 é saldo médio, então a comparação usa o ticket originado da P27 (~R$ 5 mil): em 12 parcelas iguais, com juros de 2% a 8,2% a.m., a parcela fica entre R$ 470 e R$ 670 (cálculo próprio 🧭), acima da média nacional, mas no meio da faixa de produto da Geru. A média nacional mistura prazos em geral mais longos que os 12 meses da P4, então a comparação vale como ordem de grandeza.
- **Eficiência de cobrança tem uma referência de mercado, mas não uma baseline fechada.** A taxa de sucesso das cobranças no mercado brasileiro era de 56% numa pesquisa de fevereiro de 2015 do SPC Brasil e do Meu Bolso Feliz, com 715 inadimplentes e ex-inadimplentes nas 27 capitais (referência histórica); cobrança automatizada via Open Finance eleva a recuperação em ~20% e reduz o custo por dívida recuperada em até 60% frente à régua tradicional (Belvo, "Da originação à cobrança", 2026). Dá uma faixa de eficiência para comparar o "antes/depois" do pipeline, mas não fecha K5 em R$ por real recuperado.

**O que não tem fonte pública (❌) permanece como estimativa própria e fica registrado como tal:**

- **Preço por consulta de bureau** (Serasa, Boa Vista, Quod) para pessoa jurídica: é informação comercial negociada por contrato, não publicada. A consulta ao SCR (Sistema de Informações de Crédito) do Banco Central do Brasil (BC ou BCB) em si é gratuita para a instituição financeira que a alimenta, mas os birôs privados que compõem P8 não divulgam preço. K4 (custo de bureau por contrato aprovado) segue sem baseline numérica, só a estrutura do indicador.
- **Comissão de assessorias de cobrança terceirizadas:** não encontrada publicamente. K5 segue com a faixa de eficiência acima, sem valor em reais.
- **Vazamento de margem (P17)** e **taxa de aprovação específica de fintechs de crédito**: nenhuma das duas é reportada publicamente como taxa de mercado, já que o setor divulga inadimplência e recuperação, não essas duas métricas.

## 4. A dor

**Dor central (estágio 0):** não existe rentabilidade líquida confiável por cliente, produto e safra. Juros, custo de fundos, provisão, custo de cobrança, tarifas e custo de aquisição vivem em sistemas diferentes. O fechamento gerencial demora dias e diverge da contabilidade.

**Face regulatória:** a provisão de perda esperada da Res. CMN 4.966 (art. 40) só é confiável com a carteira consolidada e auditável. A norma (art. 50) prevê duas metodologias: uma simplificada (padrão) e uma completa, facultativa, dirigida a instituições do Segmento 4 (S4). Uma SCD do porte deste contexto tende a se enquadrar no Segmento 5 (S5), que não é banco e usa metodologia simplificada de capital, e por padrão fica na metodologia simplificada de perda esperada também (🔗, [seção 13](#13-fontes) e [normas](../normas.md)). O pipeline entrega a carteira consolidada; **não** calcula PD (probabilidade de inadimplência), LGD (perda em caso de inadimplência) ou EAD (exposição no momento da inadimplência), e não pressupõe qual metodologia a empresa fictícia adota.

**Por que é dor real de negócio:** sem esse número o CFO (Chief Financial Officer) decide tarde, Risco não sabe quais safras e parceiros destroem valor, e Parcerias não consegue realocar volume. Isso liga diretamente a reduzir custo e ampliar faturamento.

**Fora do v1 (backlog, ver [seção 11](#11-user-stories)):** três itens.

1. **Política de crédito que não realimenta o desempenho da carteira (B1).** A fronteira com o v1: o v1 informa a Risco a rentabilidade por safra e produto, e Risco decide limite e política. A realimentação automática da política com o desempenho da carteira é backlog.
2. **Cobrança sem visão única do cliente entre canais (B2).**
3. **Custo de aquisição por canal de marketing fora da rentabilidade (B3).**

## 5. Indicadores

| #   | Indicador | Alavanca | Baseline → alvo |
| --- | --- | --- | --- |
| K1  | Dias úteis para fechar a rentabilidade do mês (D+n; prévia gerencial e mês fechado, [seção 8.1](#previa-gerencial-e-mes-fechado)) | reduz custo (horas) | 6 → 1 na prévia gerencial; 6 → ≤ 5 no mês fechado |
| K2  | % de divergência entre gerencial e contábil, medida no mês fechado ([seção 8.1](#previa-gerencial-e-mes-fechado)) | reduz custo e risco de auditoria | ~3% → < 0,5% |
| K3  | Rentabilidade líquida por safra e por parceiro de originação | amplia receita (realocar volume, reprecificar) | a derivar (dados internos, não de mercado) |
| K4  | Custo de consulta de bureau por contrato aprovado | reduz custo | sem baseline pública ([seção 3](#premissas-numeradas)) |
| K5  | Custo de cobrança por real recuperado | reduz custo | sem baseline em R$; referência de eficiência em % ([seção 3](#premissas-numeradas)) |
| K6  | % da carteira com rentabilidade atribuída *(produto de dados)* | habilita todos | ~70% → ≥ 98% |
| K7  | % de fechamentos com todas as sources no prazo, medido contra o calendário de entrega esperado da [seção 8.3](#calendario-entrega-esperado-sources), em duas réguas (prévia gerencial e mês fechado, [seção 8.1](#previa-gerencial-e-mes-fechado)): prévia gerencial (sources 1, 3, 4 e 5 até D+1) e mês fechado (source 7 até D+3 e source 8 até D+4) *(produto de dados)* | confiança no dado | ~50% → ≥ 95% em cada régua |
| K8  | Tempo até o time de dados ser alertado sobre falha ou atraso de uma source | reduz custo (retrabalho) e risco de fechamento incompleto | sem alerta automatizado hoje (detecção só no fechamento) → alertar até o fim do dia útil em que a source falha ou passa da data esperada ([seção 8.3](#calendario-entrega-esperado-sources)), sempre antes do prazo da régua que a source alimenta: D+1 para a prévia gerencial e D+5 para o mês fechado (🧮) |

Os baselines de K1, K2, K6 e K7 são premissas (🧮), com a derivação em P19 a P22 ([seção 3](#premissas-numeradas)). Os alvos de prazo (5 dias úteis, defasagens e datas esperadas) são premissas de projeto: P23 a P26 ([seção 3](#premissas-numeradas)). K3, K4 e K5 não têm baseline numérica: K3 depende de dados internos, e K4/K5 não têm preço de mercado público ([seção 3](#premissas-numeradas)). K8 também é premissa (🧮), mas leve: o alvo vem do calendário da [seção 8.3](#calendario-entrega-esperado-sources), e a baseline só marca que hoje não existe alerta automatizado.

K1 e K7 usam as definições de prévia gerencial e mês fechado da [seção 8.1](#previa-gerencial-e-mes-fechado). A prévia gerencial sai em D+1 e é o que o CFO usa para decidir sem esperar; o mês fechado é o número definitivo, publicado em até D+5.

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
| **Time de dados** | cliente imediato | hoje monta as planilhas à mão; também precisa saber quando uma source falha ou atrasa antes do fechamento, não só no resultado final |

O CFO simula a "demanda vinda de um gestor" da metodologia. Há atrito natural a explorar nas user stories: Risco quer o dado hoje, Controladoria quer o dado fechado.

## 7. Sources e comportamento

![Processo da Zelo em raias: o cliente e os parceiros solicitam o empréstimo; a Zelo analisa a proposta com o score e o custo entregues pelo bureau e decide se aprova. Se não aprova, a proposta é recusada. Se aprova, concede o empréstimo e decide se o crédito é cedido: se sim, o administrador do fundo compra o crédito; se não, a Zelo segue recebendo as parcelas. Depois das parcelas, a assessoria cobra os atrasados e a Controladoria lança o mês na contabilidade](../assets/svg/business/contexto-processo-zelo.svg)

*Figura 1. Processo da Zelo do pedido do empréstimo à cobrança e à contabilidade, com a raia de cada ator. Azul é a etapa que a Zelo opera e laranja é a etapa de um ator externo (bureau, administrador do fundo e assessoria de cobrança). Cada etapa traz a source que a registra. Fonte editável: [`contexto-processo-zelo.drawio`](../assets/drawio/business/contexto-processo-zelo.drawio).*

### 7.1 Universo de sources

| #   | Source | Natureza | Dono | No v1? |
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

### 7.2 Comportamento das sources do v1 (🧮)

| #   | Volume e cadência | Defeitos realistas a simular | Restrição de acesso |
| --- | --- | --- | --- |
| 1   | ~1,5 mi de contratos ativos, ~9 mi de parcelas em aberto, ~1,5 mi de pagamentos por mês (P1, P10, P11) | renegociação que reescreve o contrato mantendo o ID, estornos, baixa duplicada, status alterado retroativamente | sistema crítico: a extração não pode competir com o atendimento em horário comercial |
| 3   | ~420 mil propostas por mês, por API (P7) | schema alterado sem aviso, reenvio da mesma proposta, campos opcionais que somem | API de terceiros com limite de chamadas e indisponibilidades |
| 4   | 400 a 600 mil consultas por mês (P8), com defasagem máxima de 1 dia (P25) | consulta repetida, score de versões diferentes, indisponibilidade | custo por chamada; LGPD (Lei Geral de Proteção de Dados): guardar só o necessário |
| 5   | arquivo semanal da assessoria; vale o último arquivo recebido, com data de referência, e a defasagem máxima é de 10 dias corridos (P24) | retorno com dias de atraso, formato do contrato inconsistente, acordo que substitui o contrato original | arquivo entregue por terceiro, sem controle de horário |
| 7   | planilha mensal do administrador do fundo | formato que muda entre meses, atraso, contrato cedido que continua sendo cobrado | entrega manual e irregular |
| 8   | fechamento mensal | lançamentos ajustados depois do fechamento, plano de contas alterado | dado só é estável depois da conciliação |

## 8. Frescor por decisão

Frescor é a defasagem tolerável entre o fato acontecer e a decisão poder usá-lo. É um fato de negócio; como atendê-lo é decisão de arquitetura.

<a name="previa-gerencial-e-mes-fechado"></a>
### 8.1 Prévia gerencial e mês fechado

O mês tem duas versões da rentabilidade, e os termos abaixo valem em todos os documentos. **D+n** é o n-ésimo dia útil depois do fim do mês de referência (D+1 é o 1º dia útil).

- **Prévia gerencial:** versão da rentabilidade publicada em D+1, com as sources 1, 3, 4 e 5 e com as sources 7 e 8 estimadas pelo último dado conhecido, marcado como estimado. A prévia sai sempre, mesmo com source faltante, e indica qual source falta e o que foi estimado.
- **Mês fechado:** versão definitiva, publicada em até D+5 (P23). Só fecha com as sources reais, sem estimativa. A Controladoria concilia com a contabilidade na janela de D+4 a D+5, e a conciliação não é etapa do pipeline.

<a name="janela-indisponibilidade-regua"></a>
**Janela tolerada de indisponibilidade (🧮).** O prazo de cada régua, D+1 para a prévia gerencial e D+5 para o mês fechado, é a janela que o negócio tolera para a plataforma ficar indisponível. Uma falha que impeça a publicação dentro do prazo atrasa a decisão do CFO ou a conciliação da Controladoria, e fora dessa janela a indisponibilidade não custa decisão. É premissa de projeto, sem dado de mercado. As metas de RPO e RTO que decorrem dela estão no [documento de infraestrutura](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#metas-rpo-rto).

Esse é o único lugar em que "mês fechado" é definido. K1, K2, K7, US1, US2, US3, US5 e US11 apontam para esta seção. O K7 mede o prazo do calendário abaixo, em duas réguas: a prévia gerencial e o mês fechado.

### 8.2 Frescor por decisão

| Decisão | Persona | Frequência | Frescor tolerável |
| --- | --- | --- | --- |
| Fechamento gerencial | CFO | mensal | prévia gerencial em D+1 |
| Conciliação com a contabilidade | Controladoria | mensal | mês fechado, em até D+5 |
| Trilha auditável para a provisão da Res. CMN 4.966 | Controladoria | mensal | reprodutibilidade de mês fechado: reconstruir o número fechado de meses passados |
| Ajuste de limite e política por safra | Risco | semanal | até o dia anterior; decisão humana de Risco com base na rentabilidade informada (a realimentação automática é backlog, [seção 4](#4-a-dor)) |
| Realocação de volume e reprecificação por parceiro | Parcerias, Risco | mensal, revisão trimestral | mês fechado |
| Controle de consultas de bureau | Risco | semanal, com refresh semanal | até o dia anterior, com defasagem máxima de 1 dia (P25) |
| Acompanhamento de cobrança | Cobrança | semanal, com refresh semanal | último arquivo recebido, com data de referência; defasagem máxima de 10 dias corridos (P24) |

A cadência de atualização (de quanto em quanto tempo o dado é atualizado) é diferente da defasagem máxima (quanto o dado mais antigo pode ter, medido pela data de referência). Para a cobrança, o arquivo chega semanalmente e a defasagem máxima é de 10 dias corridos.

<a name="calendario-entrega-esperado-sources"></a>
### 8.3 Calendário de entrega esperado das sources

| Source | Entrega esperada | Alimenta |
| --- | --- | --- |
| 1, 3 e 4 | diária | prévia gerencial |
| 5 (cobrança) | semanal, até D+1 | prévia gerencial |
| 7 (funding e cessão) | até D+3 | mês fechado (na prévia, entra estimada) |
| 8 (financeiro e contábil) | até D+4 | mês fechado (na prévia, entra estimada); D+4 deixa um dia útil para a conciliação |

A source 5 tem duas regras que não se contradizem: no fechamento ela é esperada até D+1, e no acompanhamento de cobrança vale a defasagem máxima de 10 dias corridos (P24). O alerta do K8 dispara até o fim do dia útil em que a source falha ou passa da data esperada, sempre antes do prazo da régua que a source alimenta (D+1 para a prévia gerencial, D+5 para o mês fechado). Para a source 5, a prévia usa o último arquivo recebido até D+1.

Entre D+1 e D+5, o time de dados e a Controladoria precisam ver, num painel de acesso por papel, o estado de cada source e do fechamento contra as datas esperadas acima, sem acesso ao console da nuvem. O painel complementa o alerta do K8, que avisa quando uma source falha ou passa da data, e mostra o que ainda falta para o mês fechar.

**Leitura:** nenhuma decisão do v1 exige frescor menor que um dia. O requisito mais exigente é a **reprodutibilidade de mês fechado**, vinda da Res. CMN 4.966 e da auditoria. Frescor de minutos só aparece no estágio 2, com fraude em conta e cartão (🧭), e é o argumento de negócio para um v2 de tempo real.

<a name="orcamento-teto-plataforma"></a>
## 9. Orçamento

**Natureza:** pacote incremental aprovado para consolidar os dados da carteira, separado do custo recorrente do time atual. Cobre um engenheiro de dados e a plataforma. O teto da plataforma vem de uma regra de payback de até 12 meses sobre o benefício anual da dor.

**Critérios do negócio além do custo:** previsibilidade de custo mensal, auditabilidade para a Controladoria e LGPD desde o dia 1.

**Derivação (premissas da [seção 3](#premissas-numeradas), custo de pessoal já checado contra o mercado):**

- Benefício anual = 70% das horas (P16 × P14 = 0,7 × 648.000 = R$ 453,6 mil) + fração do vazamento (P17 × P18 × R$ 4,5 bi, a carteira da P3)
- Teto da plataforma = benefício anual − custo do engenheiro (R$ 216 mil/ano)

| Cenário | Vazamento | Captura | Benefício anual | Teto da plataforma |
| --- | --- | --- | --- | --- |
| Conservador | 0,10% (R$ 4,5 mi) | 20% | R$ 1,35 mi | ~R$ 1,14 mi/ano (~R$ 95 mil/mês) |
| **Base** | 0,25% (R$ 11,25 mi) | 30% | R$ 3,83 mi | ~R$ 3,61 mi/ano (~R$ 301 mil/mês) |
| Otimista | 0,50% (R$ 22,5 mi) | 40% | R$ 9,45 mi | ~R$ 9,24 mi/ano (~R$ 770 mil/mês) |

**Uso:** os valores da coluna "Teto da plataforma" são **tetos mensais de gasto da plataforma**, não custo estimado. O design é **um só**, dimensionado pelo teto do cenário base (~R$ 301 mil/mês). O cenário conservador (~R$ 95 mil/mês) é um **teste de sensibilidade desse mesmo design**: mostra se ele continua viável ao reduzir parâmetros ajustáveis, como frequência de carga, retenção e ambientes não produtivos, sem exigir outra stack. O benefício das horas (R$ 453,6 mil por ano, P12) cobre sozinho o custo do engenheiro (R$ 216 mil por ano), então o teto é positivo mesmo sem nenhuma captura de vazamento (~R$ 237,6 mil por ano, ~R$ 20 mil/mês); o vazamento (P17), a premissa mais incerta, define a diferença entre os cenários. O cenário otimista (~R$ 770 mil/mês) não gera requisito de design.

**Ressalvas:** as horas liberadas só viram dinheiro se forem realocadas para trabalho de valor, e a captura do vazamento (P17, P18) é estimativa sem base empírica, pois não há taxa de mercado publicada para "vazamento por decisão com número errado" ([seção 3](#premissas-numeradas)). O custo por ferramenta está calculado em cada ADR de ferramenta e consolidado no [documento de infraestrutura](../design/infrastructure-design/README.md), em R$ por mês, contra os dois tetos.

### 9.1 Donos dos fatos

Os cinco fatos abaixo são copiados em outros documentos. Cada um tem um dono, que o escreve por inteiro, e uma lista fechada de cópias permitidas, como manda a [política de referências cruzadas](../referencias-cruzadas.md#4-dono-do-fato). Além delas, valem as duas exceções da política: o glossário e o snapshot histórico de ADR.

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Tetos mensais da plataforma (~R$ 301 mil no cenário base e ~R$ 95 mil no conservador) | [seção 9](#orcamento-teto-plataforma) | [restrição 4](#restricao-custo-previsivel-dentro-do-teto), [PRD](./prd.md) e [documento de infraestrutura](../design/infrastructure-design/README.md) |
| Prazos da prévia gerencial (D+1) e do mês fechado (D+5) | [seção 8.1](#previa-gerencial-e-mes-fechado) | [seção 15](#15-registro-das-decisões-chave), [user stories](./user-stories.md), [HLD](../design/system-design-hld.md) e [documento de infraestrutura](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#metas-rpo-rto), nas metas de RPO e RTO |
| Janela tolerada de indisponibilidade (o prazo da régua) | [seção 8.1](#janela-indisponibilidade-regua) | [documento de infraestrutura](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#metas-rpo-rto), que deriva dela o RPO e o RTO |
| Sources do v1 (1, 3, 4, 5, 7 e 8) | [seção 7.1](#71-universo-de-sources) | [seção 15](#15-registro-das-decisões-chave), [PRD](./prd.md) e [security design, seção 3.2](../design/security-design/classificacao-e-mascaramento.md#32-campos-pessoais-por-source) |
| Sources com dado pessoal | [contrato por source, dado pessoal e dono do fato](../design/lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato) | [HLD](../design/system-design-hld.md) e [security design, seção 3.2](../design/security-design/classificacao-e-mascaramento.md#32-campos-pessoais-por-source) |

O contexto não decide quais sources têm dado pessoal: essa declaração é do contrato de cada source. A taxonomia das famílias é do security design.

<a name="trajetoria-crescimento"></a>
## 10. Trajetória de crescimento

| Estágio | Arquétipo | Gatilho de negócio | O que muda em volume e demandas |
| --- | --- | --- | --- |
| **0 (v1)** | 1: sources fragmentadas | estado atual da empresa | seis sources, ~1,5 mi de contratos (P1), dor da rentabilidade |
| **1** | 2: transacional sob carga analítica | contrato com varejista grande ou marketplace como canal de originação (crédito embutido na compra) | originação e consultas de bureau crescem de forma acentuada sobre o v1, sem multiplicador de volume até o gatilho ocorrer (A1); o core, que aguenta a operação, passa a sofrer com a carga analítica |
| **2** | 3: domínios e governança | lançamento de conta digital e cartão | novos domínios (conta, cartão, crédito) com donos distintos, LGPD mais pesada, dado como produto e fraude com exigência de tempo real; sem multiplicador de volume até o gatilho ocorrer (A1) |

**Estágio 2, cartão:** a Res. CMN 5.050 (art. 7º, §1º, V) inclui a emissão de instrumento de pagamento pós-pago, como o cartão, entre os serviços que a SCD pode prestar, sem depender de parceiro emissor (🔗, [seção 13](#13-fontes) e [normas](../normas.md)). As opções "licença própria" e "via parceiro emissor" são igualmente plausíveis, e a escolha entre elas segue em aberto 🧭 por não mudar o v1, com o gatilho do estágio 2, o lançamento de conta digital e cartão ([A2, seção 14](#14-pontos-em-aberto)).

**Volume dimensionado do v1 (🧮, P28).** O v1 tem 1,5 mi de contratos ativos, ~9 mi de parcelas em aberto, ~1,5 mi de pagamentos por mês, ~420 mil propostas por mês e 400 a 600 mil consultas de bureau por mês (P1, P7, P8, P10 e P11). A tabela traz o tamanho em Parquet, em linhas e em GB, para o design ser dimensionado por um volume escrito.

| Entidade (source) | Carga | Linhas por ano no v1 | Bytes por linha (🧮) | GB em 12 meses |
| --- | --- | --- | --- | --- |
| Contratos (1) | snapshot diário completo | 547,5 mi (1.500.000 × 365) | 120 | 65,7 |
| Parcelas em aberto (1) | snapshot diário completo | 3.285 mi (9.000.000 × 365) | 40 | 131,4 |
| Pagamentos (1) | snapshot diário da janela (mês corrente e anterior, limite superior) | 1.095 mi (3.000.000 × 365, com P11 × 2 meses) | 60 | 65,7 |
| Propostas (3) | janela deslizante de N dias 🧭 | 5 mi (P7 × 12) | 150 | 0,76 |
| Consultas de bureau (4) | incremental | 6 mi (500 mil por mês, ponto médio de P8, × 12) | 100 | 0,60 |
| Cobrança (5) | arquivo semanal | 7,8 mi (~650 mil linhas por mês, premissa) | 100 | 0,78 |
| Funding e cessão (7) | arquivo mensal | 5,4 mi (~450 mil linhas por mês, premissa) | 80 | 0,43 |
| Financeiro e contábil (8) | arquivo mensal | 36 mi (~3 mi de lançamentos por mês, premissa) | 100 | 3,6 |
| **Total bruto** | | | | **269,0** |
| Mês fechado (cópia imutável) | uma por mês | 18 mi (1,5 mi de contratos × 12 meses) | 200 | 3,6 |

Os snapshots de contratos, de parcelas e de pagamentos somam cerca de 98% do volume bruto (262,8 de 269,0 GB). Os pagamentos usam o limite superior da janela de dois meses (🧮): fora dos dias entre o fim do mês e o fechamento do anterior, a janela é só o mês corrente. As propostas contam cada uma uma vez: a janela deslizante de N dias da source 3 relê a proposta até N vezes, e o volume bruto delas cresce na mesma proporção, e o total de 269,0 GB não o inclui, porque N é premissa 🧭 sem valor no v1. O total cresce com N, sem fixar N nem recalcular (gatilho: o contrato real da API de Parcerias). A largura por linha é premissa de dimensionamento, a ser conferida com dado real na implementação. Os estágios 1 e 2 seguem sem multiplicador, até o gatilho de cada um ocorrer ([A1, seção 14](#14-pontos-em-aberto)).

## 11. User stories

Fonte única de verdade das onze user stories (US) do v1 e das três do backlog (persona, critério de aceite, indicador, frescor): [`user-stories.md`](./user-stories.md).

As onze user stories do v1 cobrem todas as decisões da [seção 8](#8-frescor-por-decisão) e todos os indicadores da [seção 5](#5-indicadores), incluindo a visibilidade operacional (US10/K8) e a síntese em linguagem natural (US11) que fundamentam, sem nomeá-las, ferramentas de observabilidade e de geração de insight citadas no ponto de partida do projeto. O backlog reúne as demandas que aparecem quando o v1 escala.

<a name="restricoes-negocio-inegociaveis"></a>
## 12. Restrições de negócio inegociáveis

1. <a name="restricao-mes-fechado-reproduzivel"></a>Um mês fechado é sempre reproduzível.
2. <a name="restricao-dado-bureau-minimizado-mascarado"></a>Dado pessoal de bureau é minimizado e mascarado.
3. <a name="restricao-extracao-nao-degrada-core"></a>A extração nunca degrada o core operacional.
4. <a name="restricao-custo-previsivel-dentro-do-teto"></a>O custo mensal é previsível e cabe no teto da plataforma: ~R$ 301 mil/mês no cenário base, que dimensiona o design, e ~R$ 95 mil/mês no conservador, que testa a sensibilidade do mesmo design ([seção 9](#orcamento-teto-plataforma)).
5. <a name="restricao-operavel-por-um-engenheiro"></a>O sistema é operável por um engenheiro de dados mais o time atual.

**Tensão LGPD × guarda regulatória:** o titular pode pedir exclusão, mas a lei já prevê a saída para isso: o art. 16, I da LGPD permite conservar o dado quando há obrigação legal ou regulatória, mesmo após o pedido de eliminação (🔗, [seção 13](#13-fontes)). Não existe um prazo único de guarda "de crédito"; o que existe é a combinação de duas obrigações concretas: documentos contábeis e fiscais (sem número fixo: a guarda vai até a prescrição dos créditos tributários, e cada prazo do Código Tributário Nacional, CTN, é de 5 anos; art. 195, parágrafo único) e registros de KYC/PLD-FT (conheça seu cliente e prevenção à lavagem de dinheiro e ao financiamento do terrorismo; 10 anos, Circular BCB nº 3.978/2020, norma específica de PLD-FT para instituições autorizadas a funcionar pelo BC e mais rígida que o prazo genérico de 5 anos da Lei nº 9.613/1998). O prazo de 10 anos do art. 67 da Circular cobre as informações de conhecimento do cliente e também os registros de operação, pagamento e recebimento (arts. 28 a 37), e não é prazo de guarda do contrato em si; a tabela por classe de dado está no [security design doc](../design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado). A premissa de design é manter o mínimo de dado pessoal necessário durante a vida do contrato e, encerrada essa vida, reter apenas o que essas duas obrigações exigirem (10 anos para o KYC e para os registros de operação; para o contábil e fiscal, até a prescrição, sem número fixo), anonimizando ou excluindo o restante. Não verificado (🧭): se o Banco Central fixa, em norma própria, um prazo de guarda para o contrato de crédito em si, distinto da obrigação de KYC/PLD-FT e da contábil.

## 13. Fontes

**Regulação (Res. CMN 4.966, regime da SCD, LGPD):**

- A Res. CMN 4.966/2021 está em vigor desde 1º/1/2025 para todas as instituições financeiras e demais instituições autorizadas a funcionar pelo BC, exceto administradoras de consórcio, instituições de pagamento, sociedades corretoras e distribuidoras de títulos e valores mobiliários e sociedades corretoras de câmbio (art. 1º, §1º; as três últimas excluídas desde 1º/10/2023, pela Res. CMN 5.100). Trouxe classificação, mensuração e baixa de instrumentos financeiros, provisão para perdas esperadas, atualização pela taxa efetiva e interrupção do reconhecimento de juros em ativos em atraso, em substituição ao modelo de perda incorrida (antiga Res. 2.682/1999). [Res. CMN 4.966 no portal do BCB](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=4966) (versão vigente atualizada em 29/8/2025; acesso em 08/10/2026) · [Instrução Normativa BCB nº 464/2024](https://www.legisweb.com.br/legislacao/?id=457700) · [Central de Balanços — Serpro](https://centraldebalancos.estaleiro.serpro.gov.br/centralbalancos/servicesapi/api/Demonstracao/pdf/206016)
- A metodologia de apuração da perda esperada tem uma via simplificada (padrão) e uma completa, facultativa, que exige autorização do BC e é dirigida a instituições do Segmento 4 (S4), de porte inferior a 0,1% do PIB. [Instrução Normativa BCB nº 487/2024, via Demarest](https://www.demarest.com.br/boletim-de-bancos-servicos-financeiros-fintechs-e-ativos-digitais-junho-e-julho-2024/) · [Resolução CMN nº 4.553/2017, art. 2º](https://normativos.bcb.gov.br/Lists/Normativos/Attachments/50335/Res_4553_v4_P.pdf)
- Uma SCD real (Creditas SCD) publica demonstrações financeiras sob a Res. CMN 4.966/2021, confirmando que o regime se aplica na prática a esse tipo de instituição. [Central de Balanços — Serpro, Creditas SCD](https://centraldebalancos.estaleiro.serpro.gov.br/centralbalancos/servicesapi/api/Demonstracao/pdf/307690)
- A SCD opera com recursos de capital próprio ou de repasses e empréstimos do BNDES (Res. CMN 5.050, art. 7º) e financia suas operações por venda ou cessão dos créditos, só para instituições financeiras, fundos de investimento exclusivos para investidores qualificados e companhias securitizadoras que distribuam os ativos exclusivamente a investidores qualificados (art. 8º, §1º). O art. 7º, §1º, V inclui a emissão de instrumento de pagamento pós-pago entre os serviços da SCD. A 5.050 revogou a Res. CMN 4.792/2020 (art. 34, II). [Res. CMN 5.050 no portal do BCB](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=5050) (versão vigente atualizada em 6/11/2025; acesso em 09/10/2026)
- Fintechs de crédito operam como SCD, regime criado pela Res. 4.656/2018; antes disso só podiam atuar como correspondentes bancários. [Migalhas](https://www.migalhas.com.br/depeso/279448/conselho-monetario-nacional-regulamenta-as-fintechs-especializadas-em-operacoes-de-credito)
- LGPD: a regra geral é eliminar o dado ao fim do tratamento (art. 15), mas o art. 16, I permite conservar para cumprir obrigação legal ou regulatória. Documentos contábeis e fiscais seguem o CTN (guarda até a prescrição dos créditos tributários, sem número fixo de anos; cada prazo do CTN é de 5 anos); registros de KYC, de conhecimento de funcionários e parceiros e de operação, pagamento e recebimento, para instituições autorizadas a funcionar pelo BC (caso da SCD fictícia), seguem a Circular BCB nº 3.978/2020 (art. 67), específica de PLD-FT, que fixa retenção de 10 anos, mais rígida que o prazo genérico de 5 anos da Lei nº 9.613/1998. [Mattos Filho — a nova regra do BC contra lavagem de dinheiro](https://www.mattosfilho.com.br/unico/bc-regra-lavagem-de-dinheiro/) · [Confidata — tabela de prazos de guarda e LGPD](https://confidata.com.br/blog/prazo-guarda-documentos-empresa-tabela-lgpd)

**Mercado (salário, ticket de crédito, cobrança, fechamento contábil):**

- Salário de analista e engenheiro de dados no Brasil. [State of Data Brazil 2024/2025 — Data Hackers e Bain](https://www.datahackers.news/p/relatorio2024-2025) (publicado em 17/02/2025; acesso em 09/10/2026; os valores estão no relatório completo, que exige cadastro) · [JobRise — Salário de Engenheiro de Dados 2026](https://jobrise.io/pt/blog/salario-engenheiro-de-dados-brasil-2026/) (publicado em 20/05/2026; acesso em 09/10/2026)
- Ticket de crédito pessoal no Brasil. [Serasa Experian — parcela média de empréstimo pessoal](https://www.serasaexperian.com.br/sala-de-imprensa/servicos-de-credito/media-da-parcela-mensal-de-emprestimos-pessoais-dos-brasileiros-e-de-r-41941-mostra-serasa-experian/) (dados de maio/2024, publicado em 27/11/2024) · [Serasa — Empréstimo Geru: como fazer e como funciona](https://www.serasa.com.br/credito/blog/emprestimo-geru-como-fazer-como-funciona/) (página sem data; acesso em 08/10/2026) · [InfoMoney — comparação de fintechs de crédito](https://www.infomoney.com.br/minhas-financas/nubank-inter-creditas-compare-as-fintechs-que-oferecem-credito-pessoal/)
- Eficiência de cobrança no mercado brasileiro. [SPC Brasil e Meu Bolso Feliz — Pesquisa Recuperação de Crédito e Cobrança](https://www.spcbrasil.org.br/uploads/st_imprensa/cobranca_analise.pdf) (pesquisa de fevereiro de 2015; acesso em 09/10/2026) · [Belvo — Da originação à cobrança, 2026](https://www.letsmoney.com.br/noticias/belvo-cobranca-ia-whatsapp/)
- Esforço de fechamento mensal. [Velixo — anatomia de um fechamento de médio porte](https://www.velixo.com/the-anatomy-of-a-mid-market-close-where-the-days-really-go/) (conciliação em 30% a 40% do ciclo; 10 a 20 h por mês por pessoa; mediana de 6,4 dias úteis; acesso em 12/10/2026) · [Ledge — benchmarks de fechamento 2025](https://ledge.co/content/month-end-close-benchmarks-for-2025) (pesquisa autodeclarada com 100 profissionais; 20 a 50 h por mês na conciliação de caixa; não relaciona esforço a volume; acesso em 12/10/2026)

**Arquétipos de referência:** casos reais de mercado (separação de sistemas transacionais e analíticos em alta escala, consolidação de pipelines, dado como produto) que inspiraram os estágios 1 e 2 da trajetória de crescimento ([seção 10](#trajetoria-crescimento)), levantados em pesquisa e observação de mercado feita à parte deste documento.

**Pesquisado sem sucesso** (informação comercial não publicada): preço por consulta de bureau para pessoa jurídica; comissão de assessorias de cobrança terceirizadas; taxa de aprovação de crédito específica de fintechs.

**Projetado, sem fonte (🧭):** fraude com exigência de tempo real no estágio 2; prazo de guarda do BC específico para o contrato de crédito em si, distinto do CTN (contábil/fiscal) e da Circular BCB 3.978/2020 (KYC/PLD-FT); volume dos estágios 1 e 2 (o do v1 é a premissa P28).

## 14. Pontos em aberto

Os dois itens abaixo são decisões registradas 🧭, não validadas: o projeto decidiu manter cada um em aberto, e cada um tem o gatilho que o reabre. Nenhum muda o v1.

| #   | Decisão registrada | Situação | Gatilho que reabre |
| --- | --- | --- | --- |
| A1  | Volume dos estágios 1 e 2 | sem multiplicador de volume nos dois estágios; o do v1 está na [seção 10](#trajetoria-crescimento) (P28). O ×10 do [design de infraestrutura](../design/infrastructure-design/componentes-e-custo.md#crescimento-x10) segue só como sensibilidade | estágio 1: contrato com varejista grande ou marketplace como canal de originação. Estágio 2: lançamento de conta digital e cartão |
| A2  | Escolha entre licença própria e parceiro emissor para o cartão (estágio 2) | em aberto, não muda o v1 ([seção 10](#trajetoria-crescimento)) | o gatilho do estágio 2: lançamento de conta digital e cartão |

O único ponto de guarda ainda sem fonte é o prazo específico do BC para o contrato de crédito em si (distinto do CTN e da Circular 3.978/2020, [seção 13](#13-fontes)).

## 15. Registro das decisões-chave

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
| Fechamento | prévia gerencial em D+1 e mês fechado em até D+5 ([seção 8.1](#previa-gerencial-e-mes-fechado)) |
| Sources do v1 | 1, 3, 4, 5, 7 e 8 |
| Escopo de user stories | 11 no v1 (US1-US9 de negócio/regulatório, US10 de visibilidade operacional, US11 de síntese em linguagem natural); 3 no backlog |