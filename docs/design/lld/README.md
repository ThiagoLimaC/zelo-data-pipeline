---
Status: Em vigor
Versão: 1.6
Atualizado em: 2026-11-02
---

# Low-level design (LLD) de dados do pipeline v1: índice

> **Escopo:** reúne os documentos do LLD de dados, que detalham abaixo do [HLD](../system-design-hld.md) as camadas, o modelo temporal, as cargas, o dicionário de dados e os contratos por source, a consistência e o mês fechado, o modelo dimensional dos marts e do `int` e o rateio, e é o dono do critério para dividir o LLD em documentos por tema. Não repete o conteúdo dos documentos que lista.

<a name="indice"></a>
## 1. Índice

O LLD tem duas faces. A das **sources** diz o que entra e como: cargas, dicionário e contrato. A do **modelo dimensional** diz como o dado se organiza depois da borda: camadas, modelo temporal, `int` e marts. A consistência e o mês fechado ficam na raiz, sem face definida por enquanto.

### Face das sources

| Documento | Tema |
|---|---|
| [`sources/cargas.md`](./sources/cargas.md) | A ficha de carga de cada source (extração, chave natural, grão, deduplicação e atraso), as regras de "igual", de mudança de esquema e de dado tardio, e a matriz que liga cada defeito a um mecanismo. |
| [`sources/dicionario-das-sources.md`](./sources/dicionario-das-sources.md) | O dicionário de dados das sources do v1: as tabelas e as colunas que cada source entrega, com tipo, chave, nulabilidade, papel de negócio e regras de negócio, e as colunas de cada tabela que o critério de "igual" ignora. É o dono do fato "coluna da source". |
| [`sources/contrato-por-source.md`](./sources/contrato-por-source.md) | O contrato de dados de cada source, com as colunas pelo nome real (obrigatoriedade, papel e origem), o dono do fato de quais colunas têm dado pessoal e a versão do contrato. |

### Face do modelo dimensional

| Documento | Tema |
|---|---|
| [`modelo-dimensional/camadas-e-modelo-temporal.md`](./modelo-dimensional/camadas-e-modelo-temporal.md) | As camadas e quem escreve em cada uma, e o modelo temporal (eixos de tempo, histórico derivado, junção temporal e roteiro do `check_cols`). O grão dos marts é do modelo dimensional dos marts. |
| [`modelo-dimensional/modelo-dimensional-intermediate.md`](./modelo-dimensional/modelo-dimensional-intermediate.md) | O modelo dimensional lógico do `int` e dos fatos próprios de funding, cessão e lançamento: os históricos, os fatos atômicos e os fatos próprios, com grão, chaves, colunas, origem e aditividade, a forma da ficha e a lista das colunas que abrem versão. É o dono do fato "coluna de tabela do `int`". |
| [`modelo-dimensional/modelo-dimensional-marts.md`](./modelo-dimensional/modelo-dimensional-marts.md) | O modelo dimensional lógico dos marts: as dimensões, o N1 e o N0, a lista final das medidas com a aditividade, o rateio dos custos de grão mais agregado e a matriz de rastreabilidade de K2 a K6. É o dono do grão dos marts, do fato "coluna de dimensão, de N1 e de N0", da lista final das medidas e da fórmula de cada indicador em colunas. |

### Na raiz

| Documento | Tema |
|---|---|
| [`consistencia-mes-fechado.md`](./consistencia-mes-fechado.md) | A unidade de consistência do par contrato e parcelas (ponto único de leitura e ordem de tentativa do mecanismo de gravação), a reexecução de período e o backfill, a cópia do mês fechado e a marca de aprovação, a revisão de mês fechado, o que é "igual" no teste de reprodutibilidade, a fonte faltante na prévia e o roteiro dos testes em ambiente real. |

<a name="gatilho-de-divisao"></a>
## 2. Gatilho de divisão

O LLD é uma pasta de documentos por tema, e cada documento precisa caber numa leitura. Um documento se divide em dois quando uma destas condições se cumpre:

- o arquivo passa de 60 KB;
- um PR toca mais de um terço do arquivo.

Ao dividir, cada ID estável continua apontando para o tema que o contém, e os documentos que citam o antigo são atualizados no mesmo PR ([política de referências cruzadas](../../referencias-cruzadas.md)).
