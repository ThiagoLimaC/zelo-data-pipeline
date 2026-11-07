---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-11-04
---

# 0015. Validar o dado antes da camada bruta, em vez de guardar tudo cru

## Contexto e problema

A camada bruta é a entrada do teste de reprodutibilidade do mês fechado e é guardada por pelo menos 5 anos, com Object Lock ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) e [ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). A pergunta é o que entra nela: tudo o que a source entrega, para validar depois, ou só o que passou pelo contrato e pelo mascaramento?

Duas referências de mercado guardam o dado cru primeiro e validam adiante. A arquitetura medalhão da Databricks diz que a camada bronze faz validação mínima, e a AWS põe a validação entre a camada bruta e a intermediária, feita por um job que lê a bruta ([Databricks, medalhão](https://learn.microsoft.com/en-us/azure/databricks/lakehouse/medallion) e [AWS, camadas do data lake](https://docs.aws.amazon.com/prescriptive-guidance/latest/defining-bucket-names-data-lakes/data-layer-definitions.html), as duas lidas só pelo resultado da busca 🧭). Esse desenho tem uma vantagem: nada se perde, e qualquer camada se refaz da bruta sem voltar à source. O custo, neste projeto, é guardar por anos, sem poder apagar, o que ninguém validou.

## Forças da decisão

- O dado pessoal de bureau é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)), e o que o contrato não declara só existe em memória, com a exceção do arquivo cru das sources 5, 7 e 8 até a expiração do bucket de pouso ([security design, seção 2](../design/security-design/README.md#2-princípios) e [ponto 25](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)).
- A camada bruta não se reescreve e tem Object Lock. O que entra nela não sai mais ([infrastructure design, seção 6.2](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#protecao-do-que-nao-se-refaz)).
- Violação de contrato aborta o lote, e violação de qualidade de registro vai para a quarentena ([engineering guidelines, regra 12](../design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)).
- O dado que falha na qualidade precisa ser corrigível com rastro, sem reescrever a bruta ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).

## Opções consideradas

- **Opção 1: guardar tudo cru na camada bruta e validar adiante (bronze).** Não perde dado e refaz tudo da bruta. Mas o dado sem validar, e o que o contrato não declara, ficam presos por 5 anos num lugar sem exclusão, o que é incompatível com a [restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado).
- **Opção 2: validar o contrato e mascarar antes da camada bruta.** A camada bruta só recebe o que passou, já mascarado. O dado cru existe só em memória (sources de API e banco) ou num bucket de pouso descartável (sources de arquivo, [ADR 0014](./0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md)).
- **Opção 3: guardar o cru num bucket separado, sem prazo.** Mantém o cru para reprocessar, sem Object Lock. Resolve a trava, mas deixa o dado não declarado guardado sem prazo e sem dono.

## Decisão

Opção escolhida: "Opção 2", porque é a única que cumpre a [restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado) sem guardar para sempre o que ninguém validou. A ordem é contrato, mascaramento e qualidade ([ADR 0012](./0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).

- **Violação de contrato** (esquema, tipo, chave ausente ou nula) aborta o lote, e o dado que não passou não chega à camada bruta. A camada bruta recebe só o que passou pelo contrato e pelo mascaramento. A violação de qualidade de registro segue a [regra 12](../design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena) e vai para a quarentena, com o lote seguindo.
- **O que se perde em relação à opção 1:** o lote abortado não deixa cópia na camada bruta. Ele volta a ser extraído da source depois da correção.
- **Coluna não declarada:** a função a descarta em memória antes de gravar. Nas sources de arquivo, o arquivo cru fica só no bucket de pouso até expirar.

## Consequências

### Positivas

- A camada bruta só tem dado que passou pelo contrato e pelo mascaramento, e o Object Lock não prende dado indevido.
- A [restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado) vale sem exceção para a camada que dura 5 anos.

### Negativas

- Quem precisar de um lote abortado, ou de uma coluna que o contrato não declara, não a encontra na bruta. Uma coluna nova exige mudar o contrato e extrair de novo da source.
- A função de extração concentra a validação, o mascaramento e a gravação, e cada defeito dela vira dado perdido ou lote abortado.
- A diferença para o medalhão da Databricks e para o guia da AWS precisa ser lembrada por quem chega de fora.

## Mais informações

Gatilho de revisão: um requisito de guardar dado como a source entregou, por exemplo uma norma que exija a cópia fiel, o que reabriria a opção 3. A base legal da retenção do cru nas sources de arquivo é da Compliance ([security design, ponto 25](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)).
