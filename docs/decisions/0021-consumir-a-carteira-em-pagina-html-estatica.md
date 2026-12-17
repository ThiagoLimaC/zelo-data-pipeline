---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-12-16
---

# 0021. Consumir a carteira em página HTML estática gerada do mart N0

## Contexto e problema

A [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) escolheu o Snowflake e, no trecho "Consumo", o Power BI em modo de importação, com o Excel sobre o modelo dele. Esta ADR substitui só esse trecho. O warehouse, os marts N0 e N1 e a permissão por esquema da ADR 0017 seguem como estão.

A etapa 1 é a primeira fatia com consumível, e o desenvolvedor trocou o Power BI por uma página HTML simples: o Power BI tem peso baixo no portfólio (premissa do desenvolvedor 🧭). Além disso, o consumo em Power BI depende de dois pontos que nunca foram medidos, a necessidade de gateway no refresh agendado ([`ti-30`](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-30-gateway-do-power-bi)) e a cobertura da service tag e do par de chaves no refresh ([`ti-37`](../design/infrastructure-design/pontos-em-aberto.md#ti-37-power-bi-refresh-snowflake)). A pergunta é: como as pessoas leem a carteira na v1, sem Power BI e sem Excel?

## Forças da decisão

- Nenhuma decisão do v1 exige frescor menor que um dia ([calendário de entrega esperado](../intention/business-context.md#calendario-entrega-esperado-sources)), então o consumo não pede consulta ao vivo.
- O consumo é pequeno: 12 usuários nominais e 3 simultâneos no pico ([premissas P29 e P30](../intention/business-context.md#premissas-numeradas)).
- Uma pessoa opera o pipeline ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), então a decisão não deve criar um host nem uma credencial nova a operar.
- Dado pessoal é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). Um arquivo estático não passa pelo `GRANT` do Snowflake, então só o que é público para o nível dele pode virar arquivo: o N0 agregado, sem dado pessoal ([níveis de acesso](../design/security-design/acesso-segredos-e-logs.md#71-níveis-de-acesso)).
- O custo fica dentro do teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)), e a licença de Power BI e de Excel, que era do cliente, deixa de existir.
- Reexecutar uma etapa com a mesma data de processamento dá a mesma saída ([regra de determinismo](../design/engineering-guidelines.md#regra-determinismo-idempotencia)), e o dado de uma carga incremental é provisório até o fechamento do mês ([limite de rejeitados e fechamento mensal](../design/engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)).

## Opções consideradas

- **Opção 1: página estática gerada por uma tarefa do DAG a partir do mart N0 e gravada no S3.** Ganha: não cria host, e o frescor de um dia é o do próprio batch. Custa: a página é código nosso a manter, e a pergunta nova que ninguém previu pede mudança no código.
- **Opção 2: página que consulta o Snowflake ao vivo por uma API.** Daria frescor menor que um dia, que nenhuma decisão exige. Custa um serviço de API a operar e uma credencial de leitura sempre ativa fora do batch.
- **Opção 3: uma página por nível, N0 e N1.** Daria ao Risco, à Controladoria e à Cobrança o consumo que hoje só o N1 atende. O N1 é por contrato, com identificador substituto, e em arquivo estático ele sairia do `GRANT` do Snowflake, de modo que o controle de quem lê passaria a ser só o do bucket.
- **Opção 4: manter o Power BI e o Excel da ADR 0017.** Mantém o consumo interativo e o modelo por nível. Custa o gateway possível, a network policy com a service tag regional e a rotina semanal que a atualiza, e depende de `ti-30` e `ti-37`, que nunca foram medidos.
- **Opção 5: exportar um CSV do mart N0 no lugar do Excel.** Cobriria quem usa planilha. Fica descartada porque o desenvolvedor decidiu que o Excel sai junto com o Power BI, sem substituto na v1.

## Decisão

Opção escolhida: "Opção 1", porque entrega o consumível da etapa 1 com o menor número de peças a operar, sem host e sem credencial nova, e porque o N0 agregado pode virar arquivo sem passar pelo `GRANT`.

- **Geração.** Uma tarefa do DAG, depois da transformação do dbt, lê o `MART_N0` e grava uma página HTML estática no S3. A data de processamento é parâmetro, e gerar de novo a mesma data dá a mesma página. A página mostra a data de processamento e o estado do mês (provisório ou fechado), como a regra do dado provisório pede.
- **Conteúdo.** Só o N0 agregado: a carteira por safra e produto, que é a base da US4. O N1 fica fora, e o consumo dele segue pelo `GRANT` do papel `ZELO_<ambiente>_LEITOR_N1` no próprio Snowflake, a quem a matriz de papéis autoriza ([papéis do Snowflake](../design/security-design/acesso-segredos-e-logs.md#papeis-e-usuario-do-snowflake)).
- **Credencial.** A tarefa lê o N0 pelo papel `ZELO_<ambiente>_LEITOR_N0`, que já existe, com autenticação por par de chaves de um usuário `SERVICE`, como a do dbt. O par de chaves que seria do Power BI passa a ser o da tarefa da página, e a contagem de dois pares não muda ([segredos e credenciais](../design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)).
- **Rede.** A tarefa sai pelo NAT, o mesmo da origem do dbt. A network policy do Snowflake admite só o IP do NAT: a service tag regional do Power BI e a rotina semanal que a atualizava deixam de existir.
- **Armazenamento.** A página vai para um bucket do S3 próprio, sem Object Lock, porque ela se refaz do mart a qualquer momento. O desenho do bucket é 🧭 e fica para a rodada de design da implementação da página, na etapa 1.
- **Excel.** Sai junto com o Power BI, sem substituto na v1.
- **Pontos `ti-`.** O `ti-30` e o `ti-37` fecham como não necessários, no padrão do `ti-28`, porque o consumo que os motivava deixou de existir.

## Consequências

### Positivas

- Nenhum host novo, nenhum gateway, nenhuma licença e nenhuma rotina semanal de service tag: o consumo roda dentro do batch que já existe.
- O arquivo só contém o N0, sem dado pessoal, e é regenerável do mart quando a página se perde.
- A rede do Snowflake fica com uma origem só, o NAT, e a network policy encolhe.
- Os dois pontos que nunca foram medidos, `ti-30` e `ti-37`, saem da fila da etapa 1.

### Negativas

- A leitura é fixa: a carteira por safra e produto. Qualquer pergunta nova pede mudança no código da página, sem exploração interativa e sem planilha.
- Risco, Controladoria e Cobrança, que leem o N1, não têm página nem planilha na v1, e consultam o Snowflake direto.
- O controle de quem lê o N0 passa do `GRANT` do Snowflake para o acesso ao objeto no S3. Como quem lê chega ao objeto ainda não está decidido (ponto em aberto abaixo), a fronteira de acesso do N0 fica a fechar na implementação da página 🧭.
- O frescor é o do último batch. Se a tarefa falhar, a página mostra a data de processamento antiga, e o alerta de falha do DAG é o que avisa ([US10](../intention/user-stories.md#2-user-stories-v1)).
- A página é código a manter pelo time ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)).

## Custo mensal

Sem linha nova na tabela de custo. A geração roda como tarefa em contêiner, dentro do dimensionamento que a ADR 0008 já tem, e o S3 guarda alguns megabytes de HTML, da ordem de centavos por mês 🧮. A licença de Power BI e de Excel era do cliente e estava fora do [teto da plataforma](../intention/business-context.md#orcamento-teto-plataforma). O gateway, que a ADR 0017 listava como "não calculado", sai.

## Mais informações

- Substitui o trecho "Consumo" da ADR 0017 (a decisão do Power BI e do Excel), que sobe para a versão 1.5 e segue Em vigor. O trecho equivalente da [ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), Depreciada, não é alterado.
- Gatilhos de revisão: uma decisão que exija frescor menor que um dia; o N1 ou uma exploração interativa virarem exigência de consumo; ou o cliente real exigir uma ferramenta de BI, caso em que uma ADR nova deprecia esta.
- Pontos em aberto, a decidir na implementação da página, na etapa 1:
  - o nome do bucket da página, o caminho do objeto e quantas páginas antigas ficam guardadas;
  - como quem lê chega ao objeto no S3 (acesso por papel, URL pré-assinada ou outro caminho) e como o acesso respeita o nível N0 🧭.
