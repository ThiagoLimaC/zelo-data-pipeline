---
Status: Em vigor
Versão: 1.3
Atualizado em: 2026-12-20
---

# 0013. Manipular o lote da extração em Polars

## Contexto e problema

A função de extração das sources 1, 3, 4, 5, 7 e 8 valida o contrato, descarta em memória a coluna não declarada, troca o CPF pelo identificador substituto e só então entrega a linha ao dlt ([ADR 0006](./0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)). A [ADR 0012](./0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) deriva a validação de borda do contrato ODCS com o Pandera. Nenhuma das duas diz em que estrutura o lote vive dentro da função, e a resposta muda o que o dlt e o Pandera fazem com ele. A pergunta é: o lote é manipulado como itens em Python puro, como DataFrame do Pandas, como tabela Arrow ou como DataFrame do Polars?

## Forças da decisão

- O descarte da coluna não declarada acontece na borda, antes de o dlt receber a linha, e o `discard_value` do dlt é a segunda barreira ([cargas, seção 2.3](../design/lld/sources/cargas.md#mudanca-de-esquema)). A documentação do dlt descreve o `discard_value` na etapa de extração para dados em Arrow, Pandas e Polars, e não diz em que etapa ele age para item em Python puro.
- O dado pessoal é trocado e o payload existe só em memória até o mascaramento ([guidelines, regra 6](../design/engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda), [restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). A estrutura escolhida não pode gravar o lote em disco antes disso.
- O contrato manda abortar o lote quando uma coluna declarada muda de tipo, e a coluna `required: false` pode faltar ([cargas, seção 2.3](../design/lld/sources/cargas.md#mudanca-de-esquema)). Por isso o tipo da coluna não pode mudar por causa de um valor nulo, e o critério de "igual" compara todas as colunas do contrato ([cargas, seção 2.2](../design/lld/sources/cargas.md#igual-e-deduplicacao)). A ADR 0012 registra que a coerção de tipo do Pandera não está implementada para PyArrow.
- A camada bruta é Parquet no S3 ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)), e o dlt grava Parquet a partir de tabela Arrow sem linha a linha.
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)): a escolha não pode somar um componente a operar.
- A regra de negócio é lógica pura, com leitura e escrita nas bordas ([guidelines, regra 2](../design/engineering-guidelines.md#regra-transformacao-separada-de-es)), e a ferramenta fica atrás de uma porta ([guidelines, seção 1.3](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)).

## Opções consideradas

- **Opção 1: itens em Python puro (dicionários).** Sem biblioteca nova. O dlt não documenta em que etapa o `discard_value` age sobre esse formato, a validação e a coerção de tipo coluna a coluna viram código nosso, e o dlt grava o item por linha antes do Parquet.
- **Opção 2: DataFrame do Pandas.** O dlt o aceita direto, e o Pandera o suporta, com integração mais madura que a do Polars. Nos tipos padrão (NumPy), o valor nulo converte a coluna inteira para `float64` e a booleana para `object`. Os tipos que mantêm o tipo com nulo (`Int64`, `ArrowDtype`) existem, mas não são o padrão e precisam ser declarados coluna a coluna ([pandas, dado faltante](https://pandas.pydata.org/docs/user_guide/missing_data.html)). O pandas só avalia de forma imediata e executa em um núcleo.
- **Opção 3: tabela Arrow (PyArrow) direta.** O dlt a aceita direto e a grava como Parquet sem conversão. A coerção de tipo do Pandera não está implementada para PyArrow (ADR 0012), então a coerção seria código nosso.
- **Opção 4: DataFrame do Polars.** O dlt o aceita direto e o converte para Arrow antes da extração. O Pandera o valida, com `coerce=True` documentado. O dado faltante é `null` em todos os tipos e a coluna inteira continua inteira. O Polars é estrito com tipos, guarda o dado no formato Arrow e tem avaliação imediata e lazy ([Polars, migração do pandas](https://docs.pola.rs/user-guide/migration/pandas/)). Por padrão a validação de um `LazyFrame` só confere o esquema, e a de dado exige o `DataFrame` (ou coletar o `LazyFrame` antes).

## Decisão

Opção escolhida: "Opção 4", com o `DataFrame` em avaliação imediata, porque o tipo da coluna do contrato não muda por causa de um nulo (a Opção 2 exige declarar `Int64` ou `ArrowDtype` coluna a coluna para o mesmo efeito), e porque o teste da seção abaixo a mostra mais rápida que o pandas. A Opção 2 continua viável, e a diferença de tempo não é o que decide: a decisão repousa no tratamento de tipo e de nulo.

- **Escopo:** o DataFrame vive só dentro da função de extração. A porta "ler um lote de uma source e gravar a partição" continua sem expor o tipo, e a regra de negócio não importa o Polars.
- **Validação:** a borda usa o `DataFrame` (execução imediata), e não o `LazyFrame`, para o Pandera conferir esquema e dado. O Pandera sobre Polars é o adaptador da validação de borda da ADR 0012.
- **Ordem:** contrato, mascaramento e qualidade, como na [regra 6](../design/engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda). O lote não é gravado em disco antes do mascaramento.

## Teste de desempenho

Teste de bancada para dimensionar a escolha, e não medição do pipeline real.

**Método.** Os dados vêm do banco de teste `ddf_teste` (esquema `loja`, só leitura): a junção de `itens_pedido` e `pedidos`, 12 mil linhas e 9 colunas, replicada 250 vezes com os identificadores deslocados, que dá 3.000.000 de linhas (a ordem de grandeza do limite superior dos pagamentos da source 1, ~3 mi por noite). Sobre ela entram 1% de nulos em uma coluna inteira e 1% em uma coluna de texto, uma coluna não declarada e 30 mil linhas duplicadas e iguais, que levam o lote a 3.030.000 linhas. Cada modo roda o mesmo roteiro em um processo novo, de dois ambientes virtuais separados: ler o Parquet, descartar a coluna não declarada e ajustar os tipos ao contrato, trocar o identificador por um substituto com um mapa de 375 mil linhas (junção), contar violações de qualidade, deduplicar por linha igual e conferir a chave conflitante, e gravar o Parquet (Snappy). A entrada é a mesma, e as contagens de violação e de duplicata saíram idênticas nos três modos. Cada modo rodou 5 vezes, e a tabela traz a mediana, com mínimo e máximo do tempo.

**Ambiente.** Linux, 8 núcleos e 15,8 GB de memória, com outros processos em uso; Python 3.13.5, Polars 2.1.0, pandas 3.1.0, NumPy 2.5.4 e PyArrow 26.0.0.

| Modo | Tempo total (mediana, mín. a máx.) | Pico de memória do processo (mediana) | Tipo da coluna inteira com nulos, ao ler |
| --- | --- | --- | --- |
| pandas (tipos padrão) | 10,3 s (8,5 a 12,6) | 1.170 MB | `float64` |
| Polars, `DataFrame` imediato | 2,1 s (1,7 a 2,4) | 1.359 MB | `Int64` |
| Polars, lazy (`scan_parquet` e `sink_parquet`) | 5,7 s (5,2 a 7,0) | 927 MB | `Int64` |

![Dois gráficos de barras sobre 3.030.000 linhas. Tempo total: pandas 10,3 s, Polars imediato 2,1 s e Polars lazy 5,7 s. Pico de memória: pandas 1.170 MB, Polars imediato 1.359 MB e Polars lazy 927 MB](../assets/svg/decisions/adr-0013-desempenho.svg)

*Figura 1. Tempo total e pico de memória de cada modo. O Polars imediato é o mais rápido e o que mais usa memória, e o lazy usa menos memória que os outros dois.*

**Leitura.**
- O Polars imediato foi cerca de 5 vezes mais rápido que o pandas, e o lazy, cerca de 1,8 vez. Para um lote noturno, 10 s ou 2 s não mudam o desenho, e por isso o tempo não decide.
- O `DataFrame` imediato usou mais memória que o pandas (cerca de 16% a mais), e o lazy usou menos (cerca de 21% a menos). O lazy perdeu em tempo para o imediato porque o plano escrito no teste reavalia a leitura e a deduplicação em cada consulta (a validação, a contagem e a gravação), e não por limite do modo. Um plano que colete uma vez seria outro experimento.
- Com o pandas, a coluna inteira com nulos chega como `float64`, como a documentação diz. O roteiro a converteu para `Int32` em um passo explícito, e o resultado coube no mesmo contrato, então a Opção 2 funciona com esse passo por coluna.
- O Parquet gravado com as opções padrão saiu maior no Polars: 50,1 MB (imediato) e 42,3 MB (lazy), contra 30,8 MB do pandas, com Snappy nos três. A causa não foi investigada (codificação de dicionário ou ordem das linhas são hipóteses). Como a camada bruta é Parquet no S3 ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)), o tamanho entra no volume bruto que o [documento de infraestrutura](../design/infrastructure-design/README.md) usa.

**Limites do teste.** Os dados são 12 mil linhas repetidas, de baixa cardinalidade e sem as colunas reais das sources. Um só lote, de uma tabela, em uma máquina com outros processos, com o roteiro escrito para este teste e sem o dlt, o Pandera e a rede. Os números dimensionam a ordem de grandeza, e não valem como medição do pipeline real.

> **Experiência anterior com o mesmo problema (ddf, projeto do autor).** O [ddf](https://github.com/ThiagoLimaC/ddf) ([documentação](https://thiagolimac.github.io/ddf/)) extrai tabelas de PostgreSQL e MariaDB para DataFrames do Polars. Os registros do projeto, lidos em 2026-10-28, trazem seis pontos que valem para esta decisão. É evidência de um projeto do autor, e não medição independente.
>
> - **Memória.** O pico de ~900 MB (RSS) numa tabela de 4,1 mi de linhas e 778 MB vinha do driver, que materializa o resultado inteiro antes de qualquer leitura, e não do Polars. A correção foi ler em lotes, ligada só acima de 100 mil linhas ou 100 MB. Com 1 mi de linhas o ganho medido foi ~0%, porque a base fixa do processo (~185 MB, com Python, driver e Polars) domina nessa escala. O efeito só apareceu no schema real. A calibração posterior mediu, em processo isolado, de −49% a −56% de RSS em linhas largas e ~0% a 70 mil linhas estreitas. O pico do teste desta ADR também inclui essa base fixa, que não foi separada.
> - **Largura da linha.** A largura média foi subestimada em cerca de 47 vezes numa tabela larga, e os lotes saíram grandes demais. O tamanho da tarefa de extração precisa partir da largura real das colunas.
> - **Fusão de lotes por tipo.** Um lote com a coluna toda nula, seguido de outro com valor real, quebra a concatenação estrita do Polars por divergência de esquema. A solução foi relaxar só o caso `Null` contra o tipo real e deixar qualquer outra divergência (por exemplo `Int64` contra `Utf8`) falhar. Na função de extração, um lote sem valor numa coluna opcional chega como `Null` e não como o tipo do contrato, e a validação de borda tem de tratar esse caso. O roteiro do teste desta ADR não cobriu um lote 100% nulo.
> - **`NUMERIC` sem escala fixa.** Na leitura paralela com `connectorx`, duas linhas com escalas decimais diferentes derrubam a leitura com erro, e o ddf volta para o caminho sequencial. Isso só vale se a extração usar o `connectorx`, que a ADR 0006 não adota (a leitura passa pelo dlt).
> - **Uso do lazy.** O ddf justifica o Polars também pela API lazy, mas o código não usa `LazyFrame`: lê com `DataFrame` imediato. Isso é coerente com a escolha do `DataFrame` imediato desta ADR.
> - **Motivos já documentados no ddf.** Dado em Arrow sem conversão a partir do `connectorx` (o pandas exigiria Arrow para NumPy) e tipos mais estritos. O segundo "não foi o motivo original da escolha", segundo a própria documentação do ddf.

O registro acima é contexto e não sustenta a decisão: o motivo principal vem das documentações oficiais e do teste desta ADR, e a decisão seria a mesma sem ele.

## Consequências

### Positivas

- O tipo da coluna não muda por causa de um nulo, e o critério de "igual" e o aborto por mudança de tipo não dependem de um passo por coluna.
- O descarte da coluna não declarada, a coerção de tipo e a gravação em Parquet usam recursos que as documentações do dlt e do Pandera descrevem, sem código de conversão nosso.
- No teste, o lote de ~3 mi de linhas rodou em cerca de 2 s.
- A porta isola a escolha, e trocar para o Pandas (Opção 2) mexe só na função de extração.

### Negativas

- O lote inteiro de uma tabela fica em memória durante a validação: o teste teve pico de ~1,4 GB para 3 mi de linhas e 9 colunas, e o tamanho da tarefa de extração ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)) depende da medição com as colunas reais.
- O Parquet gravado com as opções padrão do Polars pode ser maior que o do pandas, e a gravação precisa ser ajustada e medida na implementação.
- O Polars e o Pandera são dependências a manter e a fixar em versão. A integração do Pandera com o Polars é menos madura que a do Pandas, e a síntese de dado de teste do Pandera não existe para o Polars.
- O `LazyFrame` não valida dado por padrão. Um uso descuidado dele deixaria a validação de dado de fora.

## Mais informações

- Gatilho de revisão: a medição de memória do primeiro snapshot real passar do que a tarefa de extração comporta (a saída é ler em partes: o Arrow direto da Opção 3 já é o caminho de leitura da réplica da source 1), o Parquet do Polars continuar maior depois do ajuste e pesar no volume bruto, ou o Pandera sobre Polars não cobrir uma checagem do contrato que o Pandas cobre (a saída é a Opção 2).
- Fontes: [Pandera, suporte a Polars](https://pandera.readthedocs.io/en/stable/polars.html), [dlt, tabelas Arrow, Pandas e Polars](https://dlthub.com/docs/dlt-ecosystem/verified-sources/arrow-pandas), [Polars, migração do pandas](https://docs.pola.rs/user-guide/migration/pandas/), [Polars, tipos de dado](https://docs.pola.rs/user-guide/concepts/data-types-and-structures/) e [pandas, dado faltante](https://pandas.pydata.org/docs/user_guide/missing_data.html), lidos em 2026-10-28. Blogs de comparação de desempenho não foram usados como evidência, porque trazem medições próprias e sem método reproduzível aqui.
- Pontos em aberto, a verificar na implementação, ambos fechados pela extração da source 1:
  - <a name="ti-15-polars-coluna-nula"></a>(1) **A coluna 100% nula (fechado).** O leitor da réplica lê em Arrow pelo ADBC (`adbc-driver-postgresql`), com REPEATABLE READ fixado por banco na conexão, e entrega o lote ao Polars já nos tipos do contrato (o NUMERIC do Postgres vira `number`, e o inteiro de 32 bits se alarga para o de 64). Pelo ADBC a coluna toda nula não chega como `Null`, porque o esquema Arrow vem do tipo da coluna no banco, e não do dado. A regra de domínio cobre o caminho em que ela chega: a coluna `Null` é convertida no tipo do contrato antes da validação, a obrigatória 100% nula aborta por nulo, e qualquer outra divergência de tipo segue abortando o lote. Isso move a leitura da réplica para a Opção 3 (tabela Arrow direta) e mantém o Polars como estrutura do lote dentro da função de extração. O `required: false` do contrato continua deixando a coluna faltar ou chegar nula.
  - <a name="ti-16-tamanho-tarefa-extracao"></a>(2) **O tamanho da tarefa (fechado).** Na homologação, com a data de processamento 2026-05-20, a tarefa de extração da source 1 (512 de CPU e 1024 MB) leu 60 contratos, 61 parcelas e 53 pagamentos, e o pico de memória do processo foi de 264 MB, medido por `resource.getrusage` e registrado no log da própria tarefa. O volume é o do dado sintético semeado com a semente padrão, de centenas de linhas: o pico mede sobretudo a base fixa do processo (Python, driver, Polars e dlt), e não a carga de ~1,5 mi de contratos e ~9 mi de parcelas das [premissas de volume](../intention/business-context.md#premissas-numeradas). Por isso 1024 MB comporta o que foi provado, e o gatilho de revisão acima segue valendo para o volume de produção.
- O roteiro do teste e os dados gerados ficam fora do repositório, na área temporária da sessão. O dlt ligado ao Polars não foi medido. O PyArrow direto (Opção 3) é o caminho de leitura da réplica da source 1, provado na homologação (ponto `ti-16`).
