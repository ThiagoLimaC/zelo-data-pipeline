---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-11-16
---

# 0018. Fixar us-east-2 como região da etapa 0 no portfólio

## Contexto e problema

A [ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md#decisão) manda dado e processamento para São Paulo (`sa-east-1`) e só abre exceção por ADR própria, com as classes de dado, a justificativa e a trilha regulatória. O projeto é a adaptação de um cenário real para um portfólio, e a conta AWS do portfólio tem acesso só a us-east-2 (Ohio): São Paulo exige recursos avançados, um upgrade que não foi ativado ([conta AWS e custo da janela](../../plan/topicos/etapa-00-base-e-esqueleto.md#conta-aws)). O código da infraestrutura da etapa 0 ([ADR 0016](./0016-adotar-terraform-como-iac-minima-da-v1.md#decisão)) precisa de uma região. A pergunta é: em que região a etapa 0 cria os recursos, e como isso convive com a ADR 0004?

## Forças da decisão

- A conta de portfólio só acessa us-east-2, e ativar São Paulo exige um upgrade fora do escopo da etapa 0 ([adaptação de portfólio, plano global, seção 10](../../plan/plano-global.md#execucao-do-portfolio)).
- O dado do portfólio é sintético, de semente fixa, sem dado pessoal real ([adaptação de portfólio, plano global, seção 10](../../plan/plano-global.md#execucao-do-portfolio)). A razão da [ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md#contexto-e-problema) é o dado pessoal de bureau de uma sociedade de crédito direto (SCD), que não existe no portfólio.
- O design de produção segue em São Paulo, então a escolha de região tem de ser fácil de desfazer: uma troca no código, sem refazer o desenho.
- A regra da [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md): sair do padrão pede um fato do contexto, e aqui o fato é o acesso da conta.

## Opções consideradas

- **Opção 1: us-east-2 fixa no código da etapa 0, como adaptação de portfólio.** Roda na conta que existe, sem custo de upgrade. Desvia da ADR 0004 enquanto o projeto for de portfólio, e voltar a São Paulo é trocar a região no código (e, se já houver estado e dado em us-east-2, migrá-los).
- **Opção 2: ativar o upgrade da conta e usar São Paulo.** Mantém a ADR 0004 sem exceção. Exige um upgrade que a conta de portfólio não tem e que a etapa 0 não dimensionou.
- **Opção 3: região como variável sem valor padrão.** Não amarra o código a uma região. O desenvolvedor teria de informá-la em todo `plan` e `apply`, e a região de cada ambiente e do bucket de estado passaria a depender de uma entrada que pode divergir.

## Decisão

Opção escolhida: "Opção 1", porque é a única que roda na conta disponível sem custo novo, e porque o dado é sintético, sem o dado pessoal que motiva a ADR 0004.

A regra: o código da infraestrutura da etapa 0 e os recursos que ele abre ficam em us-east-2, e a região é um valor fixo do código, no provedor, no backend de cada ambiente e no roteiro do estado. Esta ADR é a exceção que a ADR 0004 pede. Ela não declara classe de dado pessoal, porque o portfólio não tem dado pessoal real, e por isso a trilha da LGPD (art. 33) não se aplica a este uso. A trilha da Res. CMN 4.893 (arts. 15 a 17) também não se aplica, porque o portfólio não é uma SCD nem contrata serviço relevante de uma instituição regulada 🧭 (inferência do autor, a confirmar com Compliance como a ADR 0004 já pede). A ADR 0004 segue em vigor para o design de produção.

## Consequências

### Positivas

- A etapa 0 roda na conta de portfólio, sem upgrade.
- A exceção fica registrada com o fato que a justificou e com o limite (dado sintético).
- Voltar a São Paulo é trocar a região no código, sem mexer nos módulos, e migrar o estado e o dado que já existirem.

### Negativas

- Os preços de us-east-2 costumam ser menores que os de São Paulo, com exceção do Secrets Manager, igual nas duas ([fatores de preço da ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md#consequências)), então o custo medido na janela da etapa 0 subestima o de produção.
- Um serviço que exista em us-east-2 e não em São Paulo passaria despercebido na etapa 0.
- A exceção vale só enquanto o dado for sintético: dado pessoal real em us-east-2 exige antes a trilha regulatória da ADR 0004.

## Mais informações

Gatilhos de revisão: a conta ganhar acesso a São Paulo, o projeto deixar de ser de portfólio, ou qualquer dado pessoal real entrar no pipeline. Em qualquer deles, a região volta a `sa-east-1` no código, a ADR 0004 passa a valer sem exceção e esta ADR passa a "Depreciada".

O acesso da conta foi conferido pelo desenvolvedor no console, em 2026-11-14, só para leitura. A leitura das normas continua a da ADR 0004 e não é parecer jurídico.
