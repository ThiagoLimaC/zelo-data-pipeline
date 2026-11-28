---
Status: Em vigor
Versão: 1.5
Atualizado em: 2026-11-13
---

# Infrastructure design doc do pipeline v1: rede e chegada dos arquivos

> **Escopo:** parte do [Infrastructure design doc do pipeline v1](./README.md). Seções 7 e 8.

<a name="rede-e-acesso"></a>
## 7. Rede e acesso

Toda a plataforma roda numa VPC (rede virtual privada da AWS) única, na conta única da [seção 4.1](./ambientes-operacao-e-recuperacao.md#ambientes), em São Paulo. As subseções seguem o caminho do dado: a ligação com o core (7.1), a credencial da extração (7.2), a saída de rede das tarefas (7.3), o acesso das pessoas (7.4) e o caminho do Power BI (7.5). Quem pode fazer o quê segue o [security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais), sem repetir valor aqui.

<a name="ligacao-core-aws"></a>
### 7.1 Ligação entre o core e a AWS

A premissa de projeto é que o core roda na mesma conta AWS e na mesma VPC do pipeline: a [ADR 0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) supõe Postgres gerenciado "na nuvem do projeto", e a conta é única. A réplica de leitura nasce ao lado do primário, uma por banco, e a extração a alcança por rede privada. Não há componente de ligação nem linha de custo própria: as réplicas já estão na [tabela 3.2](./componentes-e-custo.md#custo-mensal).

Ficam descartadas duas alternativas, que valem como caminho se a premissa mudar:

- **VPC peering**, para um core em outra conta ou VPC. Criar o peering não custa nada, e o tráfego dentro da mesma zona é gratuito. Ele não aceita CIDR (faixa de endereços) sobreposto nem roteamento transitivo, e exige rotas nos dois lados ([AWS, VPC peering](https://docs.aws.amazon.com/vpc/latest/peering/vpc-peering-basics.html)).
- **VPN ou PrivateLink**, para um core fora da AWS ou com CIDR sobreposto. O PrivateLink conecta a VPC a serviços e recursos entre VPCs e contas ([AWS, PrivateLink](https://docs.aws.amazon.com/vpc/latest/privatelink/what-is-privatelink.html)). Os dois têm custo fixo por hora, e o preço de São Paulo não foi achado nas páginas de preço da AWS (seção [3.6](./componentes-e-custo.md#36-pontos-em-aberto-do-custo)).

A documentação lida de réplica do RDS trata de réplica na mesma conta e entre regiões e não diz nada sobre réplica entre contas, o que reforça a premissa de conta única.

<a name="credencial-da-extracao"></a>
### 7.2 Credencial da extração

A [restrição 3](../../intention/business-context.md#restricao-extracao-nao-degrada-core) exige que a extração da source 1 nunca toque o banco primário. A credencial é um usuário somente leitura, com `SELECT` só nas tabelas do [dicionário](../lld/sources/dicionario-das-sources.md#dicionario-source-1). A senha fica no Secrets Manager e é rotacionada, como pede o item 2 da [seção 8.1 do security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais).

A restrição à réplica vem da rede, e não do usuário. A réplica é uma cópia física do primário. O PostgreSQL diz que os papéis são globais ao cluster ([PostgreSQL, papéis](https://www.postgresql.org/docs/current/database-roles.html)) e que os comandos administrativos se executam no primário e chegam à réplica por propagação ([PostgreSQL, hot standby](https://www.postgresql.org/docs/current/hot-standby.html)). O usuário é então criado no primário, pelo dono do core, e vale nos dois bancos. Que `CREATE ROLE` seja barrado na réplica é inferência 🧭, e a documentação do RDS não confirma a propagação dos papéis. Por isso o security group faz o corte:

- o security group da réplica aceita conexão só da tarefa de extração;
- o security group do primário não aceita a tarefa de extração.

Esta é a proposta de cumprir a [restrição 3](../../intention/business-context.md#restricao-extracao-nao-degrada-core), a confirmar na implementação: a extração só aponta para a réplica porque só alcança a rede dela. Fica descartada a autenticação IAM do RDS, que troca a senha por um token de 15 minutos. Ela pede de 300 a 1000 MiB de memória extra no banco, não aceita condição de IP, e a documentação lida não diz se vale em réplica de leitura ([AWS, autenticação IAM do RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.IAMDBAuth.html)).

<a name="saida-de-rede"></a>
### 7.3 Saída de rede e VPC

As tarefas em contêiner ficam em sub-redes privadas. As sources 3 e 4 são APIs de terceiros ([HLD, contexto](../system-design-hld.md#2-contexto-do-sistema)), então as tarefas precisam de saída para a internet, e endpoints de rede só alcançam serviços da AWS. A saída é um NAT (tradução de endereço de rede) em uma zona, com um endereço IPv4 público fixo. O IP fixo é necessário por dois motivos: a network policy do Snowflake o lista como a origem do dbt ([seção 7.5](#power-bi-workgroup-publico)), e vale também se uma API das sources 3 e 4 exigir lista de permissão do lado dela 🧭. Nenhum documento do projeto diz se alguma API exige, e a resposta depende do fornecedor. Reabre quando o contrato com o fornecedor disser. O tráfego para o S3 não passa pelo NAT: o endpoint de gateway do S3 não tem cobrança adicional ([AWS, endpoints de gateway](https://docs.aws.amazon.com/vpc/latest/privatelink/vpce-gateway.html)).

O custo está na [tabela 3.2](./componentes-e-custo.md#custo-mensal): R$ 373 de horas, R$ 20 do endereço e R$ 15 de tráfego. Se a zona do NAT cair, as cargas falham até ela voltar, e o [backfill](./ambientes-operacao-e-recuperacao.md#backfill) cobre o dia, dentro do RTO de 1 dia útil ([seção 6.1](./ambientes-operacao-e-recuperacao.md#metas-rpo-rto)).

A homologação divide a VPC com a produção, em sub-redes e security groups próprios, e usa o NAT da produção, sem custo adicional. O isolamento fica na política, no security group e no prefixo `homologacao-`, como na [seção 4.1](./ambientes-operacao-e-recuperacao.md#ambientes).

Ficam descartadas quatro alternativas:

- **Dois NAT, um por zona.** É o máximo plausível do [cenário pessimista](./componentes-e-custo.md#custo-pessimista), com R$ 747 por mês só de horas. A alta disponibilidade não paga, porque o RTO de 1 dia útil já aceita a queda de uma zona.
- **Tarefas em sub-rede pública, com IP público por tarefa e sem NAT.** O IP muda a cada execução, o que fecha a porta da lista de permissão, e o isolamento é mais fraco.
- **VPC própria da homologação, com endpoints de interface e sem NAT.** Quatro endpoints (ECR API, ECR de imagens, Secrets Manager e CloudWatch Logs) custariam cerca de R$ 340 por mês, cobrados com a homologação desligada. Os quatro serviços são premissa 🧮.
- **VPC própria da homologação, com NAT ligado só nas N horas.** Custaria cerca de R$ 11 por mês, mas exige criar e remover o NAT a cada ciclo da homologação, um procedimento que a [seção 4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao) deixa para a implementação. É o próximo passo se o isolamento de rede virar exigência.

<a name="acesso-grafana-airflow"></a>
### 7.4 Acesso ao Grafana e ao Airflow

A Controladoria e o time de dados precisam ver o estado das sources e do fechamento sem acesso ao console da nuvem ([contexto, seção 8.3](../../intention/business-context.md#calendario-entrega-esperado-sources)). Um balanceador de aplicação (ALB) com HTTPS fica na frente do Grafana, em duas zonas, e custa R$ 181 por mês, mais R$ 40 dos dois endereços IPv4 (tabela [3.2](./componentes-e-custo.md#custo-mensal)). O ALB atende num subdomínio de um domínio da Zelo, com certificado público do ACM validado por registro no DNS da Zelo 🧭 ([AWS, listener HTTPS do ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/create-https-listener.html) e [AWS, preços do ACM](https://aws.amazon.com/certificate-manager/pricing/)). Os documentos não dizem se a Zelo tem domínio, e a premissa reabre se não tiver ou se ninguém puder criar o registro no DNS. Ficam descartados um domínio novo no Route 53, que cria uma zona a operar, o nome padrão do ALB com certificado autoassinado e um certificado de CA externa importado. O login do Grafana segue ponto em aberto da [seção 9.2](./pontos-em-aberto.md#pontos-em-aberto-rede-e-chegada).

O Airflow não é exposto. O engenheiro de dados entra no contêiner por ECS Exec e roda o comando do [backfill](./ambientes-operacao-e-recuperacao.md#backfill) (`airflow backfill create`, com `--dag-id`, `--from-date`, `--to-date` e `--reprocess-behavior`, na [referência do Airflow](https://airflow.apache.org/docs/apache-airflow/stable/cli-and-env-variables-ref.html)). O ECS Exec abre um shell ou roda comando em contêiner Fargate ([AWS, ECS Exec](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-exec.html)), com estes requisitos de implementação:

- ser habilitado ao criar ou atualizar o serviço, e não vale para tarefa já em execução;
- a tarefa ter um papel com as permissões do Session Manager, e um endpoint de `ssmmessages` se houver endpoints de interface;
- a sessão ociosa expira em 20 minutos, e o comando roda como `root`.

A documentação lida não lista o custo do ECS Exec nem a versão mínima da plataforma do Fargate. Ficam descartados um ALB para os dois serviços, que expõe a interface do Airflow à internet com restrição só por IP, e dois ALB no v1, que dobram o custo sem ganho de acesso. O pessimista mantém dois ALB como máximo plausível.

<a name="power-bi-workgroup-publico"></a>
### 7.5 Power BI e endpoint público do Snowflake

O Power BI Service precisa alcançar o Snowflake para o refresh agendado. O Snowflake é um serviço fora da AWS e já tem endpoint público, então o caminho de partida é esse endpoint, com uma network policy (lista de IP permitidos da conta) que admite só a origem do Power BI e a do dbt. É o único caminho sem host novo a operar ([restrição 5](../../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e não cria linha de custo de rede: não há internet gateway, IP público nem endereço a pagar do lado da AWS. A documentação do Snowflake sobre [OAuth com o Power BI](https://docs.snowflake.com/en/user-guide/oauth-powerbi) e sobre [network policies](https://docs.snowflake.com/en/user-guide/network-policies) foi lida por resumo, e o texto da página não foi conferido 🧭.

A network policy usa a service tag regional `PowerBI.BrazilSouth` ([Microsoft, service tags](https://learn.microsoft.com/en-us/fabric/security/security-service-tags)) mais o IP fixo do NAT, que é a origem do dbt ([seção 7.3](#saida-de-rede)). No arquivo de service tags publicado em 2026-11-03 (versão 2026.11.02), a tag regional tem 19 faixas IPv4 e 4 IPv6. A tag global `PowerBI` tem 939 faixas, 726 delas IPv4, e muda toda semana. A Microsoft atualiza o arquivo toda semana ([Microsoft, arquivo de service tags](https://www.microsoft.com/download/details.aspx?id=56519)), então uma rotina semanal do engenheiro de dados atualiza a policy. O limite de entradas de uma network policy do Snowflake não foi lido 🧭. As mitigações do endpoint público são:

- a network policy, que barra qualquer origem fora das duas listas;
- um usuário de leitura do Power BI que alcança só os marts, com autenticação por par de chaves ([security design, seção 8.1](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)): o usuário é do tipo `SERVICE`, que não expira, e a chave se rotaciona com a segunda chave pública (`RSA_PUBLIC_KEY_2`) sem parar o refresh ([Microsoft, conector do Snowflake](https://learn.microsoft.com/en-us/power-query/connectors/snowflake), lida por resumo 🧭);
- a homologação na mesma conta Snowflake, em database, warehouse e papel próprios ([seção 4.1](./ambientes-operacao-e-recuperacao.md#ambientes)).

Que a tag regional cubra a origem do refresh do conector do Snowflake é inferência 🧭, e que o par de chaves funcione no refresh agendado do Power BI Service também não foi confirmado 🧭. O teste do refresh decide, e fica como ponto em aberto [`ti-37`](./pontos-em-aberto.md#ti-37-power-bi-refresh-snowflake). Se a tag não cobrir a origem ou se o gateway for exigido, o caminho passa a ser o **gateway de dados padrão**, um host em contêiner na VPC, que cria uma linha nova de custo e de operação. Se o par de chaves não valer no refresh, o plano B é o token de acesso programático (PAT) do Snowflake, que expira e pede uma rotina de renovação.

Ficam descartados:

- **Endpoint sem lista de IP.** Deixaria a conta aberta à internet inteira, com a senha ou a chave como única barreira.
- **Gateway de dados na VPC como caminho de partida.** Cria um host a operar sem fato que o exija.
- **PrivateLink.** Exige a edição Business Critical, e a ADR 0017 escolhe a Standard. A disponibilidade em `sa-east-1` também não foi confirmada 🧭, e o preço não foi achado ([seção 3.6](./componentes-e-custo.md#36-pontos-em-aberto-do-custo)).
- **Autenticação do Power BI por token de acesso programático (PAT), por senha ou por Entra ID.** O PAT expira e pede rotina de renovação. A senha vale só para o usuário `LEGACY_SERVICE`, que passa a `SERVICE`, tipo que bloqueia senha. O Entra ID só vale em DirectQuery, e o projeto usa importação.

<a name="chegada-dos-arquivos"></a>
## 8. Chegada dos arquivos

As sources 5, 7 e 8 chegam como arquivos, nas datas esperadas do [contexto de negócio](../../intention/business-context.md#calendario-entrega-esperado-sources): source 5 até D+1, source 7 até D+3 e source 8 até D+4. A entrega é feita por pessoas ou por um terceiro, sem horário controlado.

<a name="bucket-de-entrada"></a>
### 8.1 Onde caem e quem os grava

Os arquivos caem num **bucket de entrada** próprio, sem Object Lock. Eles chegam antes de a função de extração validar o contrato e descartar a coluna não declarada, então não podem cair na camada bruta, que guarda Parquet já mascarado e tem Object Lock de 5 anos no bucket inteiro ([seção 6.2](./ambientes-operacao-e-recuperacao.md#protecao-do-que-nao-se-refaz)). Cada source tem um prefixo, e um papel do IAM restringe a escrita ao prefixo da sua source. Quem grava é quem entrega:

| Source | Quem grava | Observação |
| --- | --- | --- |
| 5 (cobrança) | Cobrança | recebe o arquivo semanal da assessoria e o sobe |
| 7 (funding e cessão) | Tesouraria | recebe a planilha mensal do administrador do fundo e a sobe |
| 8 (financeiro e contábil) | Controladoria | sobe o arquivo do fechamento |

Cada remetente grava com um usuário federado ou um papel assumido. A forma de autenticar cada um é do [security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais). O ambiente de homologação tem o seu bucket de entrada, com a mesma política por prefixo e a mesma expiração, e o gerador-de-dados grava nele ([seção 4.2](./ambientes-operacao-e-recuperacao.md#origem-do-dado-da-homologacao)). O [contrato por source](../lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato) não declara dado pessoal nas sources 5, 7 e 8, mas o arquivo pode trazer coluna de identificação que a função descarta em memória, e até lá ela fica em repouso no bucket. Por isso o bucket é separado da camada bruta e tem expiração por ciclo de vida, sem versionamento, de modo que a remoção é permanente ([ADR 0014](../../decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md)). O bucket expira os arquivos em 7 dias corridos 🧭. Isso cobre os 4 dias úteis da maior janela (D+4), que chegam a 6 dias corridos sem feriado (conta do projeto), com folga de 1 dia. Feriados no meio do prazo consomem essa folga, e a premissa reabre se a verificação de atraso acusar objeto expirado antes da chegada. A contagem do prazo pelo S3 não foi confirmada na página lida da AWS. Ficam descartados 10 dias e deixar o número como parâmetro. A premissa reabre quando a Compliance fixar os dias e a base legal da guarda ([ponto 25 do security design](../security-design/pontos-em-aberto.md#pontos-em-aberto)). A verificação de que nenhum objeto passou do prazo, por inventário do S3, é a implementar 🧭. A camada bruta só recebe o que passou pelo contrato ([ADR 0015](../../decisions/0015-validar-o-dado-antes-da-camada-bruta.md)).

Ficam descartadas duas alternativas:

- **SFTP gerenciado (AWS Transfer Family).** A assessoria e o administrador do fundo gravariam direto, com um cliente SFTP comum ([AWS, Transfer Family](https://docs.aws.amazon.com/transfer/latest/userguide/what-is-aws-transfer-family.html)). Cobra por hora o mês inteiro: US$ 0,30 por hora na Virgínia do Norte, cerca de R$ 1.200 por mês ([AWS, preços](https://aws.amazon.com/aws-transfer-family/pricing/)). O preço de São Paulo não foi achado. É uma evolução possível se a assessoria precisar gravar direto.
- **URL pré-assinada de PUT, emitida pelo time de dados a cada entrega.** O remetente não precisa de credencial AWS, mas a URL vale como senha até expirar, e sobrescreve objeto de mesma chave ([AWS, URL pré-assinada](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)). Cada entrega vira um passo manual do time de dados.

<a name="deteccao-da-chegada"></a>
### 8.2 Detecção da chegada

A verificação diária de atraso do [HLD](../system-design-hld.md#53-alerta-de-atraso) lista o prefixo da source no bucket de entrada e usa a data de modificação do objeto como data de chegada. Ela compara essa data com a data esperada e grava o estado na tabela de controle de sources. O objeto tem a data de criação ou a da última modificação, a mais recente ([AWS, metadados do S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html)). Que uma sobrescrita atualize essa data é inferência 🧭, a testar na implementação. Como o objeto expira, o prazo de expiração precisa ser maior que a maior janela de atraso (D+4). Os 7 dias corridos da [seção 8.1](#bucket-de-entrada) cumprem isso, com folga de 1 dia sobre os 6 corridos de 4 dias úteis. Se a Compliance fixar um prazo menor, a função registra a chegada (nome e data, sem dado de negócio) nos metadados antes da expiração 🧭 ([ADR 0014](../../decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md)).

Os prazos são em dias (D+1, D+3 e D+4) e o alerta sai até o fim do dia útil, então a resolução diária é suficiente e não cria componente novo. Fica descartado o evento do S3 com EventBridge e uma função que grava o estado: a entrega é "at least once" e pode levar um minuto ou mais ([AWS, eventos do S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html)), e é um componente a mais. Vira evolução se o prazo passar a ser em horas.
