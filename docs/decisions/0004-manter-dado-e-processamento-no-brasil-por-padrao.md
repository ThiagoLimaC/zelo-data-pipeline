---
Status: Em vigor
Versão: 1.3
Atualizado em: 2026-10-20
---

# 0004. Manter dado e processamento no Brasil por padrão

## Contexto e problema

O pipeline guarda e processa dado de uma sociedade de crédito direto (SCD), incluindo dado pessoal de bureau, em um provedor de nuvem. A escolha da região é a primeira decisão de plataforma, porque ela decide quais normas de contratação de nuvem e de transferência internacional de dado se aplicam e o preço de todos os serviços que vêm depois. A pergunta é: em que país o dado e o processamento ficam por padrão, e o que é preciso para abrir uma exceção?

A [Res. CMN 4.893](../normas.md) vale para as instituições autorizadas a funcionar pelo Banco Central do Brasil (BCB), e a SCD não está entre as excluídas ([security design, seção 1.4](../design/security-design/README.md#14-premissas)). Ela trata da contratação de serviço relevante de processamento, armazenamento e nuvem, inclusive prestado no exterior. A LGPD trata da transferência internacional de dado pessoal no art. 33, regulamentado pela Res. CD/ANPD nº 19/2024.

## Forças da decisão

- O dado pessoal de bureau é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)), e o dado entra mascarado na borda. Ainda assim, o conjunto retido contém identificador substituto, e a tabela de mapeamento guarda nome e CPF ([security design, seção 4.1](../design/security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento)).
- O custo mensal precisa caber no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto), [seção 9 do contexto](../intention/business-context.md#orcamento-teto-plataforma)). A região do Brasil custa mais que a dos Estados Unidos nos serviços conferidos (tabela abaixo).
- O sistema é operado por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)). Cada serviço prestado no exterior soma uma trilha regulatória que o time precisa manter.
- A regra da [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md): uma decisão que sai do padrão precisa de um fato do contexto que a exija.

## Opções consideradas

- **Opção 1: região dos Estados Unidos por padrão.** Preço menor. Cada serviço relevante prestado no exterior depende de acordo de troca de informação entre o BCB e o supervisor do país, ou de autorização prévia do BCB, e a transferência de dado pessoal exige a base do art. 33 da LGPD. O time sustentaria essa trilha para todo o pipeline.
- **Opção 2: Brasil por padrão, exterior só por ADR com justificativa e trilha regulatória.** Mantém o caso comum sem trilha de exterior. Um serviço que só existe fora do Brasil, ou que compensa em custo, entra por uma ADR própria que diz que dado vai, por que, e qual é a trilha.
- **Opção 3: Brasil sempre, sem exceção.** A regra mais simples, mas fecha a porta a um serviço sem dado pessoal que só exista fora do Brasil, sem que um fato do contexto o justifique.

## Decisão

Opção escolhida: "Opção 2", porque o caso comum (dado pessoal e processamento) fica sem trilha de exterior, e a exceção continua possível quando um fato a exigir, com a justificativa escrita.

A regra: dado e processamento ficam na região São Paulo (`sa-east-1`). Um serviço fora do Brasil só entra por uma ADR própria que declare as classes de dado envolvidas, a justificativa de custo ou de disponibilidade, e a trilha regulatória (Res. CMN 4.893, arts. 15 a 17, e, se houver dado pessoal, LGPD art. 33 e Res. CD/ANPD nº 19/2024). Esta decisão não muda a [restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado) e não cria uma sexta restrição: ela escolhe onde o dado fica e deixa a exceção por ADR.

## Consequências

### Positivas

- O caso comum não depende de acordo entre supervisores nem de autorização prévia do BCB para serviço prestado no exterior.
- A residência do dado é uma evidência simples para Compliance e o encarregado de proteção de dados (DPO).
- Cada exceção deixa um registro com o fato que a justificou.

### Negativas

- Os serviços conferidos custam mais em São Paulo. Athena: US$ 9 por TB lido, contra US$ 5 nos Estados Unidos (×1,8). Redshift Serverless: US$ 0,5976 por RPU-hora, contra US$ 0,375 (×1,59). Alarme padrão do CloudWatch: US$ 0,135, contra US$ 0,10. Ingestão de log: US$ 0,90 por GB, contra US$ 0,50. RDS para PostgreSQL, instância db.t4g.large: US$ 0,275 por hora, contra US$ 0,129 (×2,13), e disco de uso geral a US$ 0,219 por GB por mês, contra US$ 0,115 (×1,90). O Secrets Manager custa o mesmo (US$ 0,40 por segredo por mês). O preço conferido de cada serviço está na ADR que o escolhe. O motor de consulta do v1 é o Redshift Serverless, e o preço do Athena fica aqui como referência do fator.
- Nem todo serviço existe em São Paulo, e cada falta vira uma ADR de exceção ou uma escolha de outra ferramenta.
- O contrato de nuvem no Brasil ainda pode exigir a comunicação do art. 15 ao BCB, que pede os países e as regiões onde o dado é armazenado ou processado. Isso a confirmar com Compliance.

## Custo mensal

A decisão não tem custo próprio. Ela fixa o preço de lista de São Paulo como a base de todas as ADRs de ferramenta, e os fatores acima mostram que usar o preço dos Estados Unidos subestimaria o custo entre 0% e 80%, conforme o serviço. O [câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) e as demais premissas estão no [documento de infraestrutura](../design/infrastructure-design/README.md).

## Mais informações

- Leitura das normas: os arts. 1º, 3º, 20 e 23 da Res. CMN 4.893 foram lidos no texto oficial do BCB ([security design, seção 8.3](../design/security-design/acesso-segredos-e-logs.md#retencao-de-log)). Os arts. 15 a 17 foram conferidos no portal do BCB (versão vigente de 19/12/2025) e a Res. CD/ANPD nº 19/2024, no portal da ANPD, ambos em 2026-11-03 🔗. Nenhuma das duas leituras é parecer jurídico.
- Resumo do que o texto oficial diz: o art. 15 pede a comunicação ao BCB do contrato de serviço relevante em até dez dias, com os países e regiões; o art. 16 exige, para serviço prestado no exterior, acordo de troca de informação ou autorização prévia do BCB com 60 dias de antecedência; o art. 17 lista as cláusulas do contrato, entre elas países e regiões, segregação de dados e acesso do BCB. O art. 15 não se limita ao exterior: a comunicação vale para todo serviço relevante, e só a indicação de países e regiões é do caso exterior.
- A decisão é revisada quando Compliance validar a aplicação das normas à SCD ([security design, ponto 6 da seção 9](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)).
