---
Status: Em vigor
Versão: 1.9
Atualizado em: 2026-12-06
---

# 0011. Congelar o mês fechado como cópia imutável e versionada

## Contexto e problema

O mês fechado é a versão definitiva da rentabilidade, publicada em até D+5 (valor da data desta decisão, [contexto de negócio, seção 8.1](../intention/business-context.md#previa-gerencial-e-mes-fechado)). A Controladoria precisa reconstruir um mês fechado "exatamente como foi" ([US3](../intention/user-stories.md)), e a Res. CMN 4.966 pede guarda por no mínimo 5 anos dos dados e documentos de provisão e dos critérios de classificação e mensuração (art. 68; ver [normas](../normas.md)). A pergunta é: o que guarda o número fechado, de modo que ele não mude depois, mudanças posteriores fiquem rastreáveis e a reprodução seja demonstrável?

## Forças da decisão

- Um mês fechado é sempre reproduzível ([restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). É a restrição mais exigente do v1 em frescor ([seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources), "Leitura").
- A exigência do projeto é maior que a da norma: o art. 68 manda manter dados e documentos à disposição do BCB, sem pedir reexecução idêntica, e a US3 pede o número "exatamente como foi" ([normas](../normas.md)).
- A correção de um registro da quarentena depois do fechamento é uma revisão nova do mês, com rastro, e não uma sobrescrita ([engineering guidelines, seção 2.3, item 7](../design/engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)).
- O mês fechado reproduz com valores e identificador substituto, e a exclusão de um titular remove só o elo na tabela de mapeamento ([security design, seção 6.3](../design/security-design/retencao-e-exclusao.md#63-mês-fechado)).
- O armazenamento é S3, com o mês fechado em Parquet imutável.
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e custo dentro do teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)): o mês fechado é pequeno (~3,6 GB por ano no v1, [seção 10](../intention/business-context.md#trajetoria-crescimento)).

## Opções consideradas

- **Opção 1: viagem no tempo e tags do Iceberg sobre a camada tratada.** Não duplica o dado. A garantia depende da retenção de snapshots do Iceberg, que a manutenção da tabela (expiração e compactação) pode apagar, e o catálogo é mutável. O número fechado passa a depender de uma rotina de manutenção não ser executada. A camada tratada era Iceberg quando esta opção foi avaliada. Hoje ela é tabela nativa do Snowflake na edição Standard, sem a viagem no tempo longa que só a edição Enterprise traz ([ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)), e a opção deixa de existir.
- **Opção 2: cópia imutável do mês fechado em Parquet versionado, com trava de exclusão e metadados.** Um conjunto de arquivos por mês e por versão, que ninguém reescreve, fora do alcance da manutenção da camada tratada.
- **Opção 3: não guardar o número e reproduzi-lo sob demanda a partir da camada bruta.** Sem armazenamento extra. A reprodução depende de o código, as regras, as versões das ferramentas e o ambiente ainda rodarem daqui a anos, e uma divergência não teria o número original para comparar.

## Decisão

Opção escolhida: "Opção 2", porque é a única que guarda o número fechado fora de qualquer rotina de manutenção, e a [restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel) pede exatamente isso. A reexecução sobre a camada bruta, que é imutável, vira o teste de reprodutibilidade e não o único meio de guardar o número.

- **Cópia:** o mês fechado é gravado em Parquet no S3, num prefixo por mês de referência e por versão (v1, v2 e seguintes). A origem é a camada tratada, e a saída da tabela do Snowflake para o Parquet é por `COPY INTO <location>` direto no bucket final, um por nível (N1, N0, o par contrato e parcelas do `int` e a quarentena do mês, depois de eliminado o HMAC), cada um no seu prefixo ([LLD](../design/lld/consistencia-mes-fechado.md#copia-do-mes-fechado)). O comando usa `INCLUDE_QUERY_ID = TRUE`, `DETAILED_OUTPUT = TRUE`, que devolve a contagem de linhas por arquivo, e `HEADER = TRUE`, e não usa `PARTITION BY`: as colunas de partição ficam em logs internos que podem sair da região ([ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)). A compatibilidade do `COPY INTO` com o Object Lock não consta na documentação do Snowflake 🧭. A versão 1 é a publicada quando a comparação dá diferença zero, num fechamento que o time de dados dispara ([LLD](../design/lld/consistencia-mes-fechado.md#disparo-e-limite-de-rejeitados)). Uma versão nova só nasce de correção, nunca de sobrescrita, e a anterior continua guardada ([guidelines, seção 2.3, item 7](../design/engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)).
- **Trava de exclusão:** o bucket usa versionamento e o S3 Object Lock, que impede a exclusão permanente de uma versão protegida. No modo governança, só uma permissão específica contorna o bloqueio, e no modo conformidade nem a conta raiz exclui antes do prazo. O v1 adota o modo governança, sem dar a permissão de contorno à identidade do pipeline, e a Controladoria decide se passa ao modo conformidade 🧭. A trava dura 5 anos, igual à retenção mínima da camada bruta 🧭. Fica descartada a trava de 10 anos, alinhada à guarda contábil, que dobraria o volume protegido para 72 GB, cerca de R$ 16 por mês (conta da IA, mesmo preço e câmbio da tabela de custo).
- **Trava por objeto, sem retenção padrão no bucket:** o bucket do mês fechado tem Object Lock e versionamento, mas não tem retenção padrão 🧭. Com retenção padrão, um unload que falha pela metade deixaria arquivos parciais travados por 5 anos. O pipeline trava depois da reexecução e da comparação: quando a contagem por arquivo do `COPY INTO` bate com a contagem da tabela de origem e a reexecução reproduz a cópia com diferença zero, ele aplica `PutObjectRetention` em cada objeto. O fechamento só publica a versão no registro de versões depois de conferir a retenção de cada objeto com `GetObjectRetention`. Um unload que falha é apagado antes de ser travado, com `DeleteObjectVersion`, porque `DeleteObject` em bucket versionado só cria uma marca de exclusão.
- **Permissões no bucket do mês fechado:** o Snowflake recebe `s3:PutObject` e `s3:DeleteObject`, que a documentação do unload exige. O pipeline recebe `s3:PutObjectRetention`, `s3:GetObjectRetention` e `s3:DeleteObjectVersion`. Ninguém recebe a permissão de contorno do modo governança. O Snowflake usa as suas duas permissões pela chave de acesso de um usuário IAM de escrita, restrito a este bucket, e não por integração de storage ([ADR 0020](./0020-acessar-o-s3-do-snowflake-por-chave-de-acesso.md)). Com a retenção padrão, o pipeline não precisaria dessas três permissões. `DeleteObjectVersion` não alcança uma versão já travada.
- **Ordem do fechamento:** aplicar o limite de rejeitados ([guidelines, seção 2.3](../design/engineering-guidelines.md#limite-rejeitados-efeito-incremental-e-mensal)), eliminar o HMAC da quarentena, copiar sem trava (e calcular a soma de verificação), reexecutar o período na tabela viva, eliminar o HMAC de novo, comparar e só então travar e gravar os metadados. Uma falha antes da trava apaga a cópia destravada.
- **Janela sem proteção:** entre a escrita do arquivo pelo Snowflake e a aplicação da retenção, o objeto existe sem trava. Com a ordem acima, a trava vem depois da reexecução e da comparação, então a janela dura todo esse tempo (a DAG inteira do fechamento, num mês com 17 dias extraídos, levou cerca de 1 h 10 min na homologação), e não só a conferência de contagem. Quem pode apagar nela é quem tem `DeleteObjectVersion`, o pipeline. Ela é o preço de não travar um unload parcial nem uma cópia que a reexecução ainda pode reprovar.
- **Metadados de cada versão:** mês de referência, número da versão, motivo (publicação inicial ou um dos motivos de correção da [lista fechada do LLD](../design/lld/consistencia-mes-fechado.md#gatilho-da-revisao)), hash do commit do código, versões das regras de qualidade, versão da imagem das ferramentas, contagem de linhas e soma de verificação por unidade de consistência, e instante da publicação. Nenhum campo traz dado pessoal.
- **Teste de reprodutibilidade:** reexecutar o mesmo período, com o código e as versões fixados, sobre a camada bruta e comparar a contagem e a soma de verificação com a cópia, com diferença zero ([guidelines, seção 4.5](../design/engineering-guidelines.md#reprodutibilidade-mes-fechado)). A reexecução grava na tabela viva pelo mesmo caminho do dia a dia ([LLD](../design/lld/consistencia-mes-fechado.md#reexecucao-e-backfill)), e por isso o resultado anterior da viva se perde: reexecutar de novo depois de uma divergência copia o resultado já refeito e passa por construção 🧭. A camada bruta é guardada por pelo menos 5 anos ([security design, linha da camada bruta](../design/security-design/retencao-e-exclusao.md#retencao-camada-bruta) e [seção 5.5](../design/security-design/retencao-e-exclusao.md#55-donos-dos-prazos-copiados)), o que sustenta a reexecução. O limite de tempo de uma revisão é essa retenção, e a revisão só segue se a reexecução do período, com o código e as versões fixados da versão anterior, a reproduz com diferença zero ([LLD](../design/lld/consistencia-mes-fechado.md#limite-da-revisao)).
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
- A trava por objeto abre uma janela sem proteção entre a escrita e a retenção, que dura até o fim da reexecução e da comparação, e o pipeline ganha permissões a mais (`PutObjectRetention`, `GetObjectRetention` e `DeleteObjectVersion`) no bucket do mês fechado.
- A trava depende de a retenção ser conferida a cada fechamento. Se a conferência não rodar, a versão não é publicada.
- O prazo da trava é de 5 anos, igual à retenção mínima da bruta, premissa 🧭 da Controladoria e de Compliance. O prazo contábil é premissa de 10 anos no security design ([ponto 2 da seção 9](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)), e a trava não o acompanha enquanto a Controladoria ou Compliance não o exigirem.
- O teste de reprodutibilidade exige que a camada bruta e o código fixado continuem disponíveis pelo prazo, e isso vira regra de retenção e de arquivo do repositório.

## Custo mensal

Preço conferido na tabela oficial da AWS para São Paulo: S3 Standard US$ 0,0405 por GB por mês. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura). Premissas 🧮: retenção de 5 anos e até 2 versões por mês de referência. O preço do Object Lock não foi conferido: a documentação diz que as versões protegidas são cobradas como armazenamento comum.

| | Volume guardado | v1 |
| --- | --- | --- |
| Mês fechado, 5 anos, até 2 versões por mês | 36 GB | **R$ 8** |

No v1 é menos de 0,01% do teto base (~R$ 301 mil) e cerca de 0,01% do conservador (~R$ 95 mil). Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma).

## Mais informações

- Fontes: [AWS, S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html) (versionamento obrigatório, modos governança e conformidade, retenção fixa ou variável, bloqueio legal), lida em 2026-10-11. Documentação do Snowflake sobre [`COPY INTO <location>`](https://docs.snowflake.com/en/sql-reference/sql/copy-into-location) e [unload para o S3](https://docs.snowflake.com/en/user-guide/data-unload-s3) (lidas em texto bruto). A retenção por objeto e o `DeleteObject` em bucket versionado vêm da documentação da AWS (S3 Object Lock e exclusão de versões de objeto), lida só em resultados de busca 🧭.
- Revisão de 2026-11-27 (versão 1.7): o Snowflake grava o mês fechado por stage com chave de acesso de usuário IAM, e não por integração de storage, pelo motivo e com o escopo da [ADR 0020](./0020-acessar-o-s3-do-snowflake-por-chave-de-acesso.md). A decisão sobre a cópia imutável não mudou.
- Revisão de 2026-12-06 (versão 1.8): a ordem do fechamento passou a travar só depois da reexecução e da comparação, e a janela sem proteção cresceu com ela. A decisão sobre a cópia imutável não mudou.
- Revisão de 2026-12-06 (versão 1.9): a aprovação da Controladoria e o sensor da marca saem do projeto, que é de portfólio e não tem a aprovação como etapa. A versão 1 passa a ser publicada pela comparação de diferença zero, e o limite de rejeitados passa a ser um passo do fechamento, antes da eliminação do HMAC. A decisão sobre a cópia imutável não mudou.
- Gatilho de revisão: a Controladoria ou Compliance exigirem imutabilidade de conformidade, ou o prazo contábil de guarda mudar o prazo da trava.
- Pontos em aberto, a verificar na implementação:
  - <a name="ti-35-reexecucao-apos-divergencia"></a>**Reexecução depois de divergência:** decidir se o descarte da cópia que divergiu exige registro, já que uma nova execução passa por construção ([LLD, seção 3](../design/lld/consistencia-mes-fechado.md#reexecucao-e-backfill)).
  - <a name="ti-33-saida-do-mes-fechado"></a>**Saída do mês fechado:** testar no ambiente real (a) o `COPY INTO <location>` num bucket com Object Lock e versionamento; (b) a aplicação de `PutObjectRetention` por objeto depois da conferência; (c) se o Snowflake precisa mesmo de `s3:DeleteObject`, já que a documentação do unload o exige e a decisão de dar só `PutObject` foi descartada; (d) a limpeza de um unload falho com `DeleteObjectVersion`; (e) o unload dentro de um bloco de transação; (f) a contagem por arquivo de `DETAILED_OUTPUT`. Substitui o `ti-04` do [LLD de consistência e mês fechado](../design/lld/consistencia-mes-fechado.md#ti-04-unload-object-lock).
