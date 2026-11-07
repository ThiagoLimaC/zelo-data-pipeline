---
Status: Em vigor
Versão: 1.5
Atualizado em: 2026-11-07
---

# 0011. Congelar o mês fechado como cópia imutável e versionada

## Contexto e problema

O mês fechado é a versão definitiva da rentabilidade, publicada depois que a Controladoria aprova a conciliação, em até D+5 (valor da data desta decisão, [contexto de negócio, seção 8.1](../intention/business-context.md#previa-gerencial-e-mes-fechado)). A Controladoria precisa reconstruir um mês fechado "exatamente como foi" ([US3](../intention/user-stories.md)), e a Res. CMN 4.966 pede guarda por no mínimo 5 anos dos dados e documentos de provisão e dos critérios de classificação e mensuração (art. 68; ver [normas](../normas.md)). A pergunta é: o que guarda o número fechado, de modo que ele não mude depois, mudanças posteriores fiquem rastreáveis e a reprodução seja demonstrável?

## Forças da decisão

- Um mês fechado é sempre reproduzível ([restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). É a restrição mais exigente do v1 em frescor ([seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources), "Leitura").
- A exigência do projeto é maior que a da norma: o art. 68 manda manter dados e documentos à disposição do BCB, sem pedir reexecução idêntica, e a US3 pede o número "exatamente como foi" ([normas](../normas.md)).
- A correção de um registro da quarentena depois do fechamento é uma revisão nova do mês, com rastro, e não uma sobrescrita ([engineering guidelines, seção 2.3, item 7](../design/engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)).
- O mês fechado reproduz com valores e identificador substituto, e a exclusão de um titular remove só o elo na tabela de mapeamento ([security design, seção 6.3](../design/security-design/retencao-e-exclusao.md#63-mês-fechado)).
- O armazenamento é S3, com o mês fechado em Parquet imutável.
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e custo dentro do teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)): o mês fechado é pequeno (~3,6 GB por ano no v1, [seção 10](../intention/business-context.md#trajetoria-crescimento)).

## Opções consideradas

- **Opção 1: viagem no tempo e tags do Iceberg sobre a camada tratada.** Não duplica o dado. A garantia depende da retenção de snapshots do Iceberg, que a manutenção da tabela (expiração e compactação) pode apagar, e o catálogo é mutável. O número fechado passa a depender de uma rotina de manutenção não ser executada. A camada tratada era Iceberg quando esta opção foi avaliada. Hoje ela é tabela nativa do Redshift, sem viagem no tempo, e a opção deixa de existir.
- **Opção 2: cópia imutável do mês fechado em Parquet versionado, com trava de exclusão e metadados.** Um conjunto de arquivos por mês e por versão, que ninguém reescreve, fora do alcance da manutenção da camada tratada.
- **Opção 3: não guardar o número e reproduzi-lo sob demanda a partir da camada bruta.** Sem armazenamento extra. A reprodução depende de o código, as regras, as versões das ferramentas e o ambiente ainda rodarem daqui a anos, e uma divergência não teria o número original para comparar.

## Decisão

Opção escolhida: "Opção 2", porque é a única que guarda o número fechado fora de qualquer rotina de manutenção, e a [restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel) pede exatamente isso. A reexecução sobre a camada bruta, que é imutável, vira o teste de reprodutibilidade e não o único meio de guardar o número.

- **Cópia:** o mês fechado é gravado em Parquet no S3, num prefixo por mês de referência e por versão (v1, v2 e seguintes). A origem é a camada tratada, e a saída da tabela do Redshift para o Parquet é por `UNLOAD ... FORMAT PARQUET` 🧭. A cópia leva o N1, o N0, o par contrato e parcelas do `int` e a quarentena do mês (depois de eliminado o HMAC), em prefixos separados por nível ([LLD](../design/lld/consistencia-mes-fechado.md#copia-do-mes-fechado)). A versão 1 é a publicada na aprovação da conciliação, que chega ao pipeline por uma marca de aprovação no S3 ([LLD](../design/lld/consistencia-mes-fechado.md#marca-de-aprovacao)). Uma versão nova só nasce de correção, nunca de sobrescrita, e a anterior continua guardada ([guidelines, seção 2.3, item 7](../design/engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)).
- **Trava de exclusão:** o bucket usa versionamento e o S3 Object Lock, que impede a exclusão permanente de uma versão protegida. No modo governança, só uma permissão específica contorna o bloqueio, e no modo conformidade nem a conta raiz exclui antes do prazo. O v1 adota o modo governança, sem dar a permissão de contorno à identidade do pipeline, e a Controladoria decide se passa ao modo conformidade 🧭. A trava dura 5 anos, igual à retenção mínima da camada bruta 🧭. Fica descartada a trava de 10 anos, alinhada à guarda contábil, que dobraria o volume protegido para 72 GB, cerca de R$ 16 por mês (conta da IA, mesmo preço e câmbio da tabela de custo).
- **Metadados de cada versão:** mês de referência, número da versão, motivo (publicação inicial ou um dos motivos de correção da [lista fechada do LLD](../design/lld/consistencia-mes-fechado.md#gatilho-da-revisao)), hash do commit do código, versões das regras de qualidade, versão da imagem das ferramentas, contagem de linhas e soma de verificação por unidade de consistência, instante da publicação e o registro da aprovação da Controladoria, que é a marca de aprovação do mês e da versão. Nenhum campo traz dado pessoal.
- **Teste de reprodutibilidade:** reexecutar o mesmo período, com o código e as versões fixados, sobre a camada bruta e comparar a contagem e a soma de verificação com a cópia, com diferença zero ([guidelines, seção 4.5](../design/engineering-guidelines.md#reprodutibilidade-mes-fechado)). A camada bruta é guardada por pelo menos 5 anos ([security design, linha da camada bruta](../design/security-design/retencao-e-exclusao.md#retencao-camada-bruta) e [seção 5.5](../design/security-design/retencao-e-exclusao.md#55-donos-dos-prazos-copiados)), o que sustenta a reexecução. O limite de tempo de uma revisão é essa retenção, e a revisão só segue se a reexecução do período, com o código e as versões fixados da versão anterior, a reproduz com diferença zero ([LLD](../design/lld/consistencia-mes-fechado.md#limite-da-revisao)).
- **Consumo:** o mart de mês fechado lê a versão mais recente, pelo registro de versões.

## Consequências

### Positivas

- O número fechado não depende de manutenção da camada tratada, de ambiente nem de ferramenta para existir.
- Cada correção é uma versão nova com rastro, e a anterior permanece como evidência.
- O teste de reprodutibilidade é uma comparação simples de contagem e soma, repetível e automatizável.
- A exclusão de um titular não obriga a mexer no mês fechado: o dado guarda só o identificador substituto.

### Negativas

- O dado fica duplicado entre a camada tratada e o mês fechado, o que o volume pequeno torna barato.
- O Object Lock exige versionamento no bucket, e as versões protegidas acumulam armazenamento. No modo conformidade, uma cópia errada não pode ser removida antes do prazo.
- O prazo da trava é de 5 anos, igual à retenção mínima da bruta, premissa 🧭 da Controladoria e de Compliance. O prazo contábil é premissa de 10 anos no security design ([ponto 2 da seção 9](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)), e a trava não o acompanha enquanto a Controladoria ou Compliance não o exigirem.
- O teste de reprodutibilidade exige que a camada bruta e o código fixado continuem disponíveis pelo prazo, e isso vira regra de retenção e de arquivo do repositório.

## Custo mensal

Preço conferido na tabela oficial da AWS para São Paulo: S3 Standard US$ 0,0405 por GB por mês. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura). Premissas 🧮: retenção de 5 anos e até 2 versões por mês de referência. O preço do Object Lock não foi conferido: a documentação diz que as versões protegidas são cobradas como armazenamento comum.

| | Volume guardado | v1 |
| --- | --- | --- |
| Mês fechado, 5 anos, até 2 versões por mês | 36 GB | **R$ 8** |

No v1 é menos de 0,01% do teto base (~R$ 301 mil) e cerca de 0,01% do conservador (~R$ 95 mil). Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma).

## Mais informações

- Fonte: [AWS, S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html) (versionamento obrigatório, modos governança e conformidade, retenção fixa ou variável, bloqueio legal), lida em 2026-10-11.
- Gatilho de revisão: a Controladoria ou Compliance exigirem imutabilidade de conformidade, ou o prazo contábil de guarda mudar o prazo da trava.
