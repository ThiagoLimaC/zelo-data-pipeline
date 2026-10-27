---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-10-27
---

# Low-level design (LLD) de dados do pipeline v1: índice

> **Escopo:** reúne os documentos do LLD de dados, que detalham abaixo do [HLD](../system-design-hld.md) as camadas, o modelo temporal e o grão dos marts, e é o dono do critério para dividir o LLD em documentos por tema. Não repete o conteúdo dos documentos que lista.

<a name="indice"></a>
## 1. Índice

| Documento | Tema |
|---|---|
| [`camadas-modelo-marts.md`](./camadas-modelo-marts.md) | As camadas e quem escreve em cada uma, o modelo temporal (eixos de tempo, histórico derivado, junção temporal e roteiro do `check_cols`) e o grão dos marts N0 e N1. |

Os documentos de cargas e de contratos entram neste índice quando forem escritos.

<a name="gatilho-de-divisao"></a>
## 2. Gatilho de divisão

O LLD é uma pasta de documentos por tema, e cada documento precisa caber numa leitura. Um documento se divide em dois quando uma destas condições se cumpre:

- o arquivo passa de 60 KB;
- um PR toca mais de um terço do arquivo.

Ao dividir, cada ID estável continua apontando para o tema que o contém, e os documentos que citam o antigo são atualizados no mesmo PR ([política de referências cruzadas](../../referencias-cruzadas.md)).
