---
Status: Em vigor
Versão: 1.18
Atualizado em: 2026-12-23
---

# Infrastructure design doc do pipeline v1: ambientes, operação e recuperação

> **Escopo:** parte do [Infrastructure design doc do pipeline v1](./README.md). Seções 4, 5 e 6, a última com as camadas de retry na escrita no S3.

## 4. Ambientes e implantação por ambiente

<a name="ambientes"></a>
### 4.1 Dois ambientes em uma conta

O v1 tem dois ambientes, produção e homologação, na mesma conta AWS e na região de São Paulo. A AWS recomenda uma conta por ambiente, porque a conta é a fronteira de isolamento mais forte ([AWS, benefícios de várias contas](https://docs.aws.amazon.com/whitepapers/latest/organizing-your-aws-environment/benefits-of-using-multiple-aws-accounts.html)). A conta única custa menos operação para um engenheiro ([restrição 5](../../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e o isolamento mais fraco é compensado por política. O Data Analytics Lens da AWS não traz orientação de ambientes de desenvolvimento e de homologação, então as alternativas desta seção são inferência 🧭.

| Recurso | Produção | Homologação | Como se separa |
| --- | --- | --- | --- |
| Camada bruta e mês fechado (S3) | buckets de produção, com Object Lock | buckets de homologação, com Object Lock em governança e versionamento, e retenção curta em dias (7 dias na bruta, e o mês fechado travado por objeto na mesma retenção 🧭) | bucket próprio: a retenção padrão do Object Lock vale para o bucket inteiro, e a homologação não pode herdar os 5 anos, então usa dias ([seção 6.2](#protecao-do-que-nao-se-refaz)) |
| Arquivos de entrada (S3) | bucket de entrada de produção, sem Object Lock | bucket de entrada de homologação, sem Object Lock | bucket próprio por ambiente, com a mesma política por prefixo de source e a mesma expiração ([seção 8.1](./rede-e-chegada-dos-arquivos.md#bucket-de-entrada)) |
| Página da carteira (S3) | bucket da página de produção, sem Object Lock 🧭 | bucket da página de homologação, sem Object Lock 🧭 | bucket próprio por ambiente, porque a página se refaz do mart e não herda a retenção dos buckets com Object Lock ([ADR 0021](../../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md)) |
| Camada tratada e marts (Snowflake) | database, warehouse XS e papéis de produção, com network policy só para o NAT, origem do dbt e da página da carteira, ainda por criar ([seção 7.5](./rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake)) | database, warehouse e papel de homologação próprios, na mesma conta Snowflake, com resource monitor só no warehouse do agente de IA como teto de créditos | objetos e papéis distintos na mesma conta; conta separada fica descartada, por custo de operação e por duplicar a configuração de rede e de segurança |
| Rede | VPC de produção, o NAT e o balanceador do Grafana | VPC própria da homologação, com NAT e endereço próprios, ligado só enquanto o ambiente está ligado | uma VPC, um NAT e um IP por ambiente, sem depender da rede do outro ([seção 7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede)) |
| Computação | Airflow, tarefas em contêiner e Grafana | Airflow e tarefas em contêiner (as tarefas reduzidas), mais o gerador-de-dados; sem Grafana. O Airflow, o ECR e as task definitions ficam atrás de interruptores no Terraform, como em produção | recursos nomeados com prefixo de ambiente (`prod-` e `homologacao-`) |
| Banco de metadados do Airflow | RDS | RDS micro | instâncias distintas |
| Banco da source 1 | réplicas de leitura do core | banco sintético em RDS micro, na VPC da homologação | a homologação nunca aponta para o core; a réplica é do ambiente e não é compartilhada |

<a name="nomes-do-banco-e-do-warehouse"></a>
**Nomes no Snowflake.** O banco se chama `ZELO_<ambiente>` e o warehouse XS, `ZELO_<ambiente>_XS`, com `<ambiente>` igual a `PROD` ou `HOMOLOGACAO`. Os esquemas estão nos [nomes dos esquemas](../lld/modelo-dimensional/camadas-e-modelo-temporal.md#nomes-dos-esquemas), e os papéis e o usuário do dbt, nos [papéis e usuário do Snowflake](../security-design/acesso-segredos-e-logs.md#papeis-e-usuario-do-snowflake).

A mitigação do isolamento fraco tem três partes, e a implementação as confere:

- **Política de IAM por prefixo de nome e por recurso.** O papel de execução de homologação só alcança o bucket de homologação, o database e o warehouse de homologação do Snowflake e os recursos `homologacao-`. O de produção só alcança os de produção. Os segredos seguem a mesma divisão, e a regra de segredos e credenciais está no [security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais), sem repetir valor aqui.
- **Resource monitor do agente de IA.** É o teto de créditos do warehouse do agente, `ZELO_<ambiente>_IA_XS`, e o do da homologação cobre a leitura e a escrita: um uso do agente que fuja do controle não consome o orçamento de produção. O warehouse do dbt da homologação não tem monitor no código, então o teto vale só para o agente. O monitor `ZELO_<ambiente>_IA_MONITOR` é mensal, com gatilhos de 75%, 90% e 100%, e a cota padrão é de 20 créditos. A suspensão foi medida com a cota em 1 crédito: depois de nove consultas, a décima falhou com "cannot be resumed because resource monitor has exceeded its quota", com 0,98 de 1,00 usado, porque o corte vem um pouco depois da cota. Uma consulta que não usa warehouse, como `SELECT 1`, continua funcionando. Os valores de cota e de gatilho são os do módulo, e o dono da regra de acesso é o [security design](../security-design/acesso-segredos-e-logs.md#credenciais-da-ia).
- **Papel da CI restrito por recurso e por prefixo.** O papel de homologação não alcança produção, e o de produção só é assumido por tag `producao-*` ([seção 5.2](#deploy-e-promocao)).

Duas alternativas ficam fora: uma conta por ambiente, que a AWS recomenda e que custa mais operação, e a homologação efêmera sob demanda, que exige um procedimento repetível de criação e remoção. A infraestrutura como código mínima da v1 está na [ADR 0016](../../decisions/0016-adotar-terraform-como-iac-minima-da-v1.md), e a homologação efêmera fica com o resto da IaC da v2.

A homologação nasceu de uma renomeação do ambiente que se chamava `teste`, que foi destruído antes de criar a homologação.

<a name="ligar-por-ambiente"></a>
**Ligar um ambiente por vez.** O `ops/ambiente.sh ligar prod|homologacao` exige o ambiente e faz um só `apply` na raiz dele, com tudo o que cobra por hora: o NAT, o banco de metadados do Airflow, o Airflow, o serviço e a réplica da source 1. O endereço da réplica chega à extração dentro do mesmo `apply`. O `desligar` sem argumento desliga os dois ambientes (a homologação e depois a produção), e `desligar <ambiente>` desliga só um. O plano gratuito da AWS limita a conta a 2 instâncias de RDS (confirmado pelo desenvolvedor em 2026-12-18), e o Airflow e a réplica de um ambiente já usam as 2, então os dois ambientes não cabem ligados juntos. Antes de qualquer `apply`, o pré-voo recusa o `ligar` se o outro ambiente tiver um RDS (o do Airflow ou o da réplica), porque a AWS só recusaria no meio do `apply`, com o NAT já cobrando. Os bancos são destruídos sem snapshot, então o `ligar` seguinte os cria vazios. O ECR, as imagens e os nomes dos segredos ficam.

<a name="origem-do-dado-da-homologacao"></a>
### 4.2 Origem do dado da homologação

O gerador-de-dados roda como tarefa em contêiner (Fargate) no ambiente de homologação, com semente fixa. Ele semeia um banco pequeno no papel da réplica da source 1 e grava os arquivos das sources 5, 7 e 8 no bucket de homologação.

<a name="semeio-da-source-1"></a>
O semeio da réplica da source 1 não faz parte do `ligar`: é o roteiro à parte `ops/semear-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sem-defeitos]`, para o desenvolvedor escolher quando semear, com qual data e quantas vezes (reexecutar com a mesma data e a mesma opção dá o mesmo banco). Sem `--sem-defeitos`, a réplica recebe os defeitos de qualidade plantados; com a opção, sai sem eles, o que permite provar o caminho em que o limite de rejeitados passa. A opção vale nos dois ambientes e exige uma imagem que já a tenha. O pré-voo confere que o RDS da réplica do ambiente está disponível, que o NAT do ambiente está ligado e que os segredos `source1-leitor` e `source1-mestre` têm valor. A tarefa roda na sub-rede privada do ambiente e sai pelo NAT dele. A imagem é a mais recente que a CI enviou ao repositório `homologacao-tarefas` (a CI só envia imagem ao da homologação), fixada por digest na task definition, e por isso tem de conter o código do semeio. O contrato da tarefa é `SOURCE1_AMBIENTE` (`prod` ou `homologacao`) e `SOURCE1_LEITOR_SENHA`, mais o endereço e o usuário e a senha do mestre. O semeio cria só o papel `leitor_<ambiente>` do próprio ambiente ou renova a senha dele, depois de conferir que os atributos do papel não divergem do esperado (aborta se divergirem), e não mexe no leitor do outro ambiente. Se o semeio falha, a réplica fica com dado parcial e cobrando, e o roteiro manda semear de novo (que converge) ou rodar o `desligar` do ambiente. O dado é sintético e reproduzível, no padrão do [LLD de consistência do mês fechado](../lld/consistencia-mes-fechado.md), e o gerador é versionado junto do pipeline. A homologação roda no ambiente real, com o contrato e a carga de produção.

<a name="extracao-da-source-1"></a>
A extração da réplica da source 1 também é roteiro à parte: `ops/extrair-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sim]`. Quando extrair e com qual data é escolha do desenvolvedor, e ainda não há DAG para a source 1. O pré-voo confere que o RDS da réplica está disponível, que o NAT do ambiente está ligado, que a task definition da extração existe no Terraform (ela só existe com o Airflow ligado) e que os segredos `source1-leitor` e `hmac-chave` têm valor. A réplica precisa estar semeada, porque sem o leitor no banco a tarefa falha na conexão. O roteiro dispara a tarefa Fargate na sub-rede privada do ambiente, com o security group da extração (o único que a réplica aceita), e espera o fim por até 10 minutos. Se a espera estoura, ele para a tarefa. Ao fim, imprime o pico de memória que a tarefa registrou no log. A tarefa lê os dois bancos com o leitor do ambiente, passa as três tabelas pela borda e grava a bruta e os rejeitados em `source1/<tabela>/data=AAAA-MM-DD/lote.parquet` ([cargas, leitura da réplica e layout da bruta](../lld/sources/cargas.md#leitura-da-replica-source-1)). O contrato da tarefa é `SOURCE1_HOST`, `SOURCE1_AMBIENTE` e, por `secrets`, `SOURCE1_LEITOR_SENHA` e `HMAC_CHAVE`; a conexão exige SSL (`SOURCE1_SSLMODE`, padrão `require`, sem verificar o certificado). A tarefa tem 512 de CPU e 1024 MB, e na homologação o pico de memória foi de 264 MB ([ADR 0013](../../decisions/0013-manipular-o-lote-da-extracao-em-polars.md#ti-16-tamanho-tarefa-extracao)). Reexecutar com a mesma data regrava as mesmas partições: a bruta é sempre escrita, mesmo sem registro, e a partição dos rejeitados das tabelas com dado pessoal é apagada antes da gravação. Depois de extrair de novo uma data, a qualidade dela roda de novo. A violação de contrato e a falha de leitura abortam antes de gravar qualquer tabela, e uma falha no meio da gravação no S3 pode deixar só parte delas: rodar de novo com a mesma data converge. A IA nunca executa o roteiro.

<a name="qualidade-e-limite-da-source-1"></a>
A qualidade e o limite de rejeitados da source 1 também são roteiros à parte, que o desenvolvedor dispara e a IA nunca executa:

- `ops/qualidade-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sim]` mede a bruta de uma data já extraída, manda os reprovados e os rejeitados para a quarentena, registra a medição e leva o limite incremental só ao log. Reexecutar refaz a quarentena e a medição daquela data.
- `ops/limite-fechamento.sh --ambiente prod|homologacao --mes AAAA-MM --contratos source1[,outra] [--sim]` conta os rejeitados dos lotes que valem no fechamento de cada source e sai com erro se o mês não pode fechar, por lote ou medição ausente ou por regra acima do limite ([disparo e limite de rejeitados](../lld/consistencia-mes-fechado.md#disparo-e-limite-de-rejeitados)). Não grava dado, só atualiza os metadados das tabelas externas.

Os dois disparam uma tarefa Fargate na sub-rede privada do ambiente. O pré-voo confere que o NAT do ambiente está ligado e que o segredo `<ambiente>-qualidade-chave` tem valor, e a task definition só existe com o Airflow ligado. O roteiro pede confirmação (`--sim` a dispensa), espera o fim por até 10 minutos, para a tarefa se a espera falha e mostra as linhas agregadas do log.

O ddf não roda em ambiente nenhum: continua ferramenta do desenvolvedor, e rodá-lo no pipeline depende de um fato do contexto ([cargas](../lld/sources/cargas.md)). O bucket de entrada de homologação recebe os arquivos que o gerador grava, e o bucket de homologação guarda a camada bruta, que o Airflow grava a partir deles e da réplica sintética, como em produção. Os dois buckets de entrada, o de homologação e o de produção, têm a mesma política por prefixo de source e a mesma expiração ([seção 8.1](./rede-e-chegada-dos-arquivos.md#bucket-de-entrada)), então a homologação exercita o desenho de produção. Se o gerador demorar demais, um snapshot sintético pré-gerado vira otimização, sem mudar o desenho.

<a name="diagrama-de-implantacao"></a>
### 4.3 Diagrama de implantação por ambiente

![Implantação por ambiente: na AWS, duas VPCs, uma por ambiente. Na VPC de produção ficam o core de empréstimos com a réplica de leitura, Grafana atrás de um balanceador, CloudWatch, Airflow e tarefas, buckets com Object Lock, bucket de entrada, bucket da página, NAT e banco de metadados. Na VPC da homologação ficam banco sintético, gerador-de-dados, Airflow e tarefas reduzidos, buckets com Object Lock de retenção curta, bucket de entrada de homologação, bucket da página, banco de metadados e o NAT da homologação. Fora da AWS, em uma conta Snowflake única, ficam o database e o warehouse XS de produção, com network policy para o NAT (ainda por criar), e o database, o warehouse XS e o resource monitor de homologação. Cada ambiente tem o NAT próprio. A CI com acesso por OIDC faz o deploy automático na homologação e, com aprovação, em produção](../../assets/svg/design/infra-implantacao-ambientes.svg)

*Figura 1. Implantação por ambiente. Verde é dado, azul é computação, amarelo é o core, cinza é o que fica fora da AWS e roxo é a CI. A borda tracejada marca o que a homologação liga por N horas (o NAT dela entre eles), e no Snowflake só o warehouse. A figura mostra só o que roda em cada ambiente, sem setas de fluxo. Os caminhos de rede estão na Figura 4 do [HLD](../system-design-hld.md#4-implantação), e o fluxo do dado, na Figura 5 e na seção 5 do HLD. O core fica na VPC de produção ([seção 7.1](./rede-e-chegada-dos-arquivos.md#ligacao-core-aws)). O Secrets Manager e o CloudWatch existem nos dois ambientes (o da homologação custa pouco, conforme a conta abaixo) e só o CloudWatch de produção está desenhado. Fonte editável: [`infra-implantacao-ambientes.drawio`](../../assets/drawio/design/infra-implantacao-ambientes.drawio).*

<a name="custo-nao-producao"></a>
### 4.4 Custo dos ambientes não produtivos

A homologação do v1 é reduzida (RDS micro, tarefas em Fargate mínimo, Airflow no tamanho de produção, NAT próprio, Snowflake em XS) e fica ligada N horas por mês. O valor de N é premissa 🧮: 20 horas, uma hora de execução por dia útil. O cenário pessimista liga tudo o mês inteiro. O Snowflake cobra o warehouse só enquanto ele roda, então "ligado o mês inteiro" vale, para ele, o mesmo uso de produção (60 h, 60 créditos, [uso do Snowflake](./componentes-e-custo.md#premissa-uso-snowflake)). As tarefas em contêiner da homologação vão a 90 h, como as de produção. Em R$ por mês, com os preços da [seção 3.1](./componentes-e-custo.md#31-premissas-de-custo) e o câmbio de R$ 5,50:

| Linha | Premissa 🧮 | Conta | N = 20 h | Ligado o mês inteiro |
| --- | --- | --- | --- | --- |
| Snowflake, computação | XS, 1 crédito por hora; 20 h, ou 60 h | 3,10 × h × 5,50 | R$ 341,00 | R$ 1.023,00 |
| Snowflake, armazenamento | 10 GB | 0,01 × 40,50 × 5,50 | R$ 2,00 | R$ 2,00 |
| Airflow, plano de controle | 2 vCPU e 4 GB; 20 h, ou 730 h | (2 × 0,0696 + 4 × 0,0076) × h × 5,50 | R$ 19,00 | R$ 681,00 |
| Banco de metadados do Airflow | db.t4g.micro e 20 GB; 20 h, ou 730 h | (0,034 × h + 20 × 0,219) × 5,50 | R$ 28,00 | R$ 161,00 |
| Banco sintético (papel da réplica) | db.t4g.micro e 20 GB; 20 h, ou 730 h | (0,034 × h + 20 × 0,219) × 5,50 | R$ 28,00 | R$ 161,00 |
| Tarefas em contêiner e gerador-de-dados | 1 vCPU e 4 GB; 20 h, ou 90 h | (0,0696 + 4 × 0,0076) × h × 5,50 | R$ 11,00 | R$ 50,00 |
| Secrets Manager | 10 segredos, os mesmos nomes de produção com o prefixo `homologacao-` ([segredos por nome](../security-design/acesso-segredos-e-logs.md#segredos-da-v1-por-nome)) | 10 × 0,40 × 5,50 | R$ 22,00 | R$ 22,00 |
| NAT, horas | 1 gateway; 20 h, ou 730 h | 0,093 × h × 5,50 | R$ 10,00 | R$ 373,00 |
| NAT, endereço IPv4 público | 1 endereço, alocado o mês inteiro mesmo com o NAT desligado, 730 h | 0,005 × 730 × 5,50 | R$ 20,00 | R$ 20,00 |
| NAT, tráfego | 1 GB; 30 GB, a mesma premissa de produção | GB × 0,093 × 5,50 | R$ 1,00 | R$ 15,00 |
| ECR (registro de imagens), sempre ligado | 2 repositórios (`airflow` e `tarefas`), cerca de 10 GB | 10 × 0,10 × 5,50 | R$ 5,50 | R$ 5,50 |
| Buckets de homologação (S3), dois travados e versionados | 5 GB | 5 × 0,0405 × 5,50 | R$ 1,00 | R$ 1,00 |
| CloudWatch | 5 alarmes e 1 GB de log | (5 × 0,135 + 1 × 0,90) × 5,50 | R$ 9,00 | R$ 9,00 |
| **Total** | | | **R$ 497,50** | **R$ 2.523,50** |

O primeiro total entra na [tabela 3.2](./componentes-e-custo.md#custo-mensal), e o segundo, no [cenário pessimista](./componentes-e-custo.md#custo-pessimista). A homologação não roda Grafana: a conferência do painel é feita em produção ([seção 5.1](#papeis-e-rotinas)). O disco dos bancos conta o mês inteiro nas duas colunas. O NAT da homologação tem linha própria porque a rede dela deixou de ser a da produção ([seção 7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede)). O endereço entra no mês inteiro nas duas colunas e é estimativa 🧮: a consulta do desenvolvedor ao Cost Explorer mostrou US$ 0 em novembro de 2026, com 235 h de endereço ocioso, então o valor é um teto. O tráfego do NAT da homologação não foi medido 🧭. O bucket de entrada de homologação cabe nos 5 GB dos buckets de homologação. As versões não correntes dos dois buckets travados somam armazenamento que a conta não mede 🧭, e o Airflow da homologação conta nas N horas só enquanto o serviço está ligado. Como ligar e desligar um ambiente está na [seção 4.1](#ligar-por-ambiente).

## 5. Operação

<a name="operacao"></a>
<a name="papeis-e-rotinas"></a>
### 5.1 Papéis e rotinas

A [restrição 5](../../intention/business-context.md#restricao-operavel-por-um-engenheiro) pede operação por um engenheiro de dados mais o time atual. O modelo tem três papéis, sem plantão. O que se espera do time de dados e da Controladoria descreve a expectativa do desenho, e não um compromisso das duas áreas.

| Papel | O que faz | Quando |
| --- | --- | --- |
| Engenheiro de dados | age nos alarmes, cria a tag que promove o deploy em produção e faz o backfill | no alarme, no deploy e quando o painel mostra um período a refazer |
| Time de dados | recebe o alerta de source atrasada e consulta o painel de estado | diariamente, depois da carga |
| Controladoria | consome o estado do fechamento no painel | entre D+1 e D+5 |

Duas rotinas dão dono a cada alarme:

- **Conferência diária.** Depois da carga, o time de dados confere no Grafana o estado de cada source e do lote do dia. Uma carga falha ou uma source atrasada vira ação do engenheiro de dados.
- **Revisão mensal.** Acontece junto da [revisão de custo](./componentes-e-custo.md#revisao-do-custo) e registra as horas gastas operando o Airflow. Essas horas medem o gatilho de revisão da [ADR 0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) (o time gastar mais horas operando o Airflow do que o ganho de custo sobre o MWAA justifica).

O monitoramento em si (alarmes, métricas e o painel por papel) é o da [ADR 0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) e do fluxo de alerta de atraso do [HLD](../system-design-hld.md#53-alerta-de-atraso). Segredos e acesso seguem o [security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais), que é o dono do que cada papel alcança.

<a name="deploy-e-promocao"></a>
### 5.2 Deploy e promoção

O deploy da CI é só de imagem no ECR. A homologação é automática: um push em `main` que muda o que entra nas imagens constrói as imagens e as envia ao ECR da homologação. A produção é por tag: o desenvolvedor cria a tag `producao-<hash12>`, e a CI promove a imagem. A tag é a aprovação de produção, porque o plano da conta é Free e o repositório é privado, e por isso não há environment com revisor obrigatório. A decisão migra para environment quando o repositório ficar público.

O acesso à AWS é por OIDC, sem chave guardada: a CI assume um papel de vida curta, e o papel de cada ambiente está restrito por recurso e por prefixo ([seção 4.1](#ambientes)). O papel `zelo-ci-homologacao` só é assumido por push em `main`, e o `zelo-ci-producao`, só por tag `producao-*`. O papel OIDC aparece no [security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais). A ferramenta de infraestrutura como código é a da [ADR 0016](../../decisions/0016-adotar-terraform-como-iac-minima-da-v1.md), e o Terraform segue dono das task definitions e dos serviços.

O procedimento de base, para cada alteração:

1. A CI constrói a imagem e a envia ao ECR com a tag do hash do commit (12 caracteres). O que fixa a imagem é o digest, o identificador imutável (a tag pode mudar de alvo, o digest não), e a tag é imutável no repositório.
2. A CI só envia a imagem, sem tocar na task definition. O Terraform escolhe o digest da homologação ao ligar o ambiente e registra a task definition apontando para ele.
3. O gerador-de-dados semeia a homologação, a carga roda e os testes de dados conferem o resultado.
4. Com a tag `producao-<hash12>`, a CI promove a mesma imagem: copia o digest de `homologacao-*` para `prod-*` e confere que o digest é igual. O Terraform de produção escolhe esse digest. Nada é reconstruído entre os dois ambientes, então o que foi testado é o que vai para produção.

O `ops/ambiente.sh` é só o interruptor que liga e desliga os ambientes, e não escolhe a imagem.

Ficam descartadas a promoção manual por comando como procedimento final e o checklist no console com tag mutável, que perdem a reprodutibilidade (o aprendizado e a prática de mercado da CI pesaram na escolha). A escolha de empacotar o Airflow e as tarefas em contêiner é da [ADR 0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md).

<a name="rollback"></a>
### 5.3 Rollback

O rollback volta ao digest anterior pelo Terraform: o desenvolvedor fixa `tag_imagem` na tag da versão anterior (por exemplo, `terraform apply -var tag_imagem=<hash12>` na raiz do ambiente) e aplica. A tag anterior serve enquanto estiver entre as dez imagens mais recentes do repositório, que é o que a política de ciclo de vida guarda, e a tag é imutável. A trava persiste: sem ela, o `ligar` seguinte volta à imagem mais recente. O Terraform registra a task definition com esse digest. Vale por tipo de componente:

- **Serviços do ECS (Airflow e Grafana).** O circuit breaker de deploy fica ligado: se o deploy não estabiliza, o ECS reverte sozinho para a última versão estável ([AWS, circuit breaker](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/deployment-circuit-breaker.html)). No Airflow, o rollback manual fixa `tag_imagem` na tag anterior e aplica, e o serviço volta ao digest anterior. O Grafana ainda não tem imagem na CI nem no Terraform 🧭. Isso vale só para serviços.
- **Tarefas avulsas (dlt e dbt).** Não são serviços e não têm circuit breaker. O rollback é fixar `tag_imagem` na tag anterior e aplicar, para que a próxima execução da tarefa use o digest anterior. A tarefa nova só roda numa revisão ativa, porque uma revisão desregistrada passa a INACTIVE e não roda tarefa nova ([AWS, estado da task definition](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-definition-state.html)), e o Terraform é quem registra a revisão. Não há página da AWS que use o termo "rollback" para tarefa avulsa, e o procedimento em si é inferência 🧭, que o Terraform ainda não rodou para voltar um digest.

O rollback de código não desfaz o dado que a versão ruim gravou. Para isso, o engenheiro de dados reexecuta o período pelo [backfill](#backfill), seguro de repetir porque a carga é idempotente por data ([regra 1](../engineering-guidelines.md#regra-determinismo-idempotencia)).

<a name="backfill"></a>
### 5.4 Backfill

O `catchup` fica desligado em todas as DAGs, então o Airflow nunca reprocessa período por conta própria. O backfill é explícito, feito pelo engenheiro de dados com o comando do Airflow `airflow backfill create`, com `--from-date`, `--to-date` e `--reprocess-behavior`. Como a interface do Airflow não é exposta, o comando roda por ECS Exec dentro do contêiner do Airflow, como descreve a [seção 7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow) ([Airflow, DAG runs](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dag-run.html) e [referência da linha de comando](https://airflow.apache.org/docs/apache-airflow/stable/cli-and-env-variables-ref.html)). O `--reprocess-behavior` aceita `none` (padrão), `completed` e `failed`, e diz o que fazer quando já existe execução para a data.

1. Defina o período e o `--reprocess-behavior`. Apagar os DAG runs e depois fazer backfill reexecuta tudo, então apague só o que for refazer.
2. Rode o backfill. O caminho é o mesmo da carga e do fechamento, com o período como parâmetro ([LLD](../lld/consistencia-mes-fechado.md#reexecucao-e-backfill)).
3. Confira a contagem e a soma de verificação por unidade de consistência, com diferença zero ([guidelines](../engineering-guidelines.md#reprodutibilidade-mes-fechado)).

Um período que toca um mês fechado nunca sobrescreve a versão fechada: gera uma versão nova, como a [revisão de mês fechado](../lld/consistencia-mes-fechado.md#revisao) do LLD. Fica descartada, por ora, uma DAG de reprocesso própria. O gatilho de revisão dela é a validação do período virar fonte de erro.

## 6. Falha e recuperação

<a name="metas-rpo-rto"></a>
### 6.1 Metas de RPO e RTO

O RPO (recovery point objective) é a quantidade de dado que se aceita perder, medida em tempo. O RTO (recovery time objective) é o tempo máximo para voltar a operar ([AWS, REL13-BP01](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)). O Data Analytics Lens pede o mesmo caminho para análise: combinar RPO e RTO com o negócio e desenhar a recuperação por camada ([AWS, BP 6.5](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/best-practice-6.5---build-a-disaster-recovery-dr-plan-for-the-analytics-infrastructure-and-the-data..html)). A [ADR 0003](../../decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md) só admite meta com fato no contexto de negócio. O fato é a [janela tolerada de indisponibilidade](../../intention/business-context.md#janela-indisponibilidade-regua): o prazo da régua (prévia gerencial em D+1 e mês fechado em D+5) é o tempo que o negócio tolera esperar. As metas são por camada, porque só a camada bruta guarda o histórico diário.

| Camada | RPO | RTO | Como se cumpre |
| --- | --- | --- | --- |
| Bruta | 0 | 1 dia útil | dado já gravado, imutável e com Object Lock, depois que a retenção por versão cobrir os objetos já gravados ([6.2](#protecao-do-que-nao-se-refaz)) |
| Tratada | 1 dia | 1 dia útil | Time Travel de 1 dia do Snowflake e reexecução do período sobre a bruta; sem cópia agendada |
| Mês fechado | 0 | 1 dia útil | cópia versionada com Object Lock ([ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)) |
| Orquestrador (Airflow) | cerca de 5 minutos no banco de metadados | 1 dia útil | recriado do código; o RDS envia os logs de transação a cada 5 minutos, e sem o backup o histórico de execuções se perde |

Dentro de D+1 a D+5, o RTO é o que cabe antes do prazo da régua. Todos os valores são premissa 🧮 até medir o tempo real do reprocesso na implementação, e o RPO do orquestrador vale enquanto o backup em ponto no tempo estiver ligado. Ficam descartadas uma meta única do pipeline, que esconderia a diferença entre as camadas, e um RTO de 4 horas úteis, que exigiria snapshot agendado e ensaio de restauração.

<a name="protecao-do-que-nao-se-refaz"></a>
### 6.2 Proteção do que não se refaz

Duas coisas não se refazem do código: o dado já gravado na camada bruta e no mês fechado, e o estado do orquestrador. A proteção é:

- **Object Lock na camada bruta**, em modo governança com retenção de 5 anos, o mesmo modo da [ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md). Ele impede a exclusão permanente de uma versão protegida, e só uma permissão específica contorna o bloqueio ([AWS, S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock-overview.html)). A retenção padrão do bucket vale para as versões novas. Na homologação, o mesmo Object Lock em governança tem retenção padrão em dias na bruta, e o mês fechado é travado por objeto com a variável `RETENCAO_DIAS` (ausente, valem os 5 anos). Os objetos já gravados recebem retenção por versão (`PutObjectRetention`) pelo procedimento de ativação. A cópia em outro bucket (replicação na mesma região, SRR) é evolução, sem gatilho definido. O Object Lock é compatível com a exclusão por titular, porque a bruta só tem dado mascarado e a exclusão remove o elo 🧭. A compatibilidade depende do teste de k-anonimato com k = 4 e está no [security design, seção 6.5](../security-design/retencao-e-exclusao.md#object-lock-e-exclusao).
- **Backup automático do RDS** do banco de metadados do Airflow, com recuperação em ponto no tempo dentro do período de retenção ([AWS, backups do RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html)). O RDS envia os logs de transação ao S3 a cada 5 minutos ([AWS, recuperação em ponto no tempo](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)). O período de retenção é parâmetro registrado: o padrão da API é 1 dia, com faixa de 0 a 35 ([AWS, CreateDBInstance](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_CreateDBInstance.html)).
- **Camada tratada sem cópia agendada.** Valem o Time Travel de 1 dia (retenção padrão da edição Standard 🧭) e a reexecução sobre a bruta. O Snowflake mantém ainda um fail-safe de 7 dias, que só a própria Snowflake recupera e que o projeto não conta no RPO ([Snowflake, Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel) e [fail-safe](https://docs.snowflake.com/en/user-guide/data-failsafe), lidas na revisão da ADR 0009). O [security design, seção 6.4](../security-design/retencao-e-exclusao.md#64-quarentena-e-backup) registra as duas janelas. A [ADR 0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) já aponta a reexecução sobre a bruta.

O RDS cria a réplica a partir de um snapshot da origem ([AWS, réplicas de leitura](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html)), então a réplica se recria e a documentação lida não precisa dizer nada sobre o backup dela. O mapa de identificadores segue com o [security design](../security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento), inclusive o backup dele e a reaplicação das eliminações ([seção 6.4](../security-design/retencao-e-exclusao.md#64-quarentena-e-backup)).

<a name="matriz-de-falhas"></a>
### 6.3 Matriz de falhas

Uma linha por cenário de ponta a ponta. A coluna "Meta" aponta para a camada atingida na [tabela de metas](#metas-rpo-rto), sem repetir o número. A detecção, a notificação e a recuperação de cada linha seguem as práticas de monitorar, notificar e automatizar a recuperação das falhas de ETL do Data Analytics Lens ([AWS, princípio 6](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/design-principle-6.html), BP 6.2 a 6.4). O formato das colunas é proposta do projeto, sem fonte. A [seção 5.4 do HLD](../system-design-hld.md#54-falha-e-recuperação) aponta para esta matriz.

| Cenário | Afetados | Detecção | Ação | Dono | Meta |
| --- | --- | --- | --- | --- | --- |
| Source atrasada (5, 7 ou 8) | prévia gerencial e mês fechado | alarme de atraso até o fim do dia útil e painel ([HLD, alerta de atraso](../system-design-hld.md#53-alerta-de-atraso)) | a prévia sai com a source estimada; o time de dados cobra o responsável pela source | time de dados | nenhuma camada perde dado; vale o prazo da régua |
| Carga que falha no meio | lote do dia (bruta e tratada) | falha da tarefa no Airflow e alarme no CloudWatch | o Airflow repete com espera exponencial ([regra 13](../engineering-guidelines.md#regra-retry-so-com-idempotencia)); persistindo, backfill do dia ([5.4](#backfill)) | engenheiro de dados | tratada |
| Réplica de leitura da source 1 indisponível | extração da source 1 | falha da tarefa de extração | recriar a réplica do snapshot da origem e reexecutar o dia; o core não é tocado | engenheiro de dados | bruta (dado já gravado segue intacto) |
| Snowflake indisponível ou com dado perdido | camada tratada, marts e a página da carteira; o painel segue de pé | falha da tarefa do dbt e alarme | esperar o serviço; se houver perda, recuperar pelo Time Travel (até 1 dia) e refazer o período sobre a bruta | engenheiro de dados | tratada |
| Banco de metadados do Airflow perdido | agenda e histórico de execuções; o dado não | scheduler fora do ar e alarme | restaurar do backup em ponto no tempo; sem ele, recriar o Airflow do código e aceitar perder o histórico | engenheiro de dados | orquestrador |
| Camada bruta apagada ou corrompida | reprodutibilidade e backfill | conferência de contagem e soma de verificação na reexecução do período | o Object Lock mantém a versão protegida; restaurar a versão anterior do objeto. Sem cópia fora do bucket, o dado de uma versão não protegida se perde | engenheiro de dados, com a Controladoria informada | bruta |
| Mês fechado apagado ou trocado | mês fechado | conferência de contagem e soma de verificação no fechamento | o Object Lock mantém a versão publicada; restaurar a versão, ou reexecutar o período sobre a bruta | engenheiro de dados, com a Controladoria informada | mês fechado |
| Deploy ruim | Airflow, Grafana ou tarefas avulsas | circuit breaker nos serviços; falha de tarefa e alarme nas avulsas | rollback ao digest anterior ([5.3](#rollback)) e, se houve dado ruim, backfill | engenheiro de dados | orquestrador |
| Saída de rede (NAT) indisponível | extração das sources 3 e 4 e tarefas que usam a internet | falha da tarefa e alarme | esperar a zona voltar e executar o backfill do dia ([7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede)) | engenheiro de dados | tratada |
| Grafana fora do ar | painel por papel | conferência diária do painel pelo time de dados | rollback ou redeploy do serviço; os alarmes seguem pelo CloudWatch | engenheiro de dados | nenhuma camada perde dado |

<a name="retry-escrita-s3"></a>
### 6.4 Camadas de retry na escrita no S3

A [regra 13](../engineering-guidelines.md#regra-retry-so-com-idempotencia) pede uma única camada de retry, porque repetições em camadas multiplicam a carga. Na escrita do dlt no S3, o padrão instalado empilha quatro camadas: o botocore, o aiobotocore, o `s3fs` e o job de carga do dlt. O `GravadorDlt` deixa só o botocore como camada de retry, e a tabela mostra o padrão e o que ficou configurado. Esta seção é o dono dos fatos de retry dessa escrita. A leitura é de 2026-12-07, nas versões dlt 1.32.0, s3fs 2026.9.0, fsspec 2026.9.0, aiobotocore 3.10.0, botocore e boto3 1.43.117. "Código instalado" significa que o comportamento foi lido no código do pacote, sem execução. "Medido" significa que um teste com o dlt real, contra um servidor HTTP local, contou as chamadas, e a única operação contada foi a listagem do estado do pipeline (`GET` no bucket, `_dlt_pipeline_state`), em que o `pipeline.run` falha antes de chegar ao envio do arquivo.

| Camada | Padrão | O que repete | Como configurar | Fonte e status |
| --- | --- | --- | --- | --- |
| botocore, modo `legacy` (o padrão do pacote instalado) | 5 tentativas no total, espera `rand() * 2^(n-1)` s, sem teto | conexão, `ReadTimeoutError`, HTTP 500, 502, 503, 504, 509 e 429, códigos de throttling, `RequestTimeout` e `BadDigest` no S3 | `Config(retries=...)`, `AWS_MAX_ATTEMPTS`, `AWS_RETRY_MODE` | código instalado (`configprovider.py`, `args.py`, `data/_retry.json`, `retryhandler.py`). A [documentação do boto3](https://docs.aws.amazon.com/boto3/latest/guide/retries.html) (1.44.19) diz que o padrão é `standard`, e o [guia dos SDKs](https://docs.aws.amazon.com/sdkref/latest/guide/feature-retry-behavior.html) diz que o comportamento de retry novo exige `AWS_NEW_RETRIES_2026=true`. Qual modo vale no 1.43.117 sem `Config` explícito não foi medido, porque o teste usa `mode: standard` explícito |
| botocore, modo `standard` | 3 tentativas no total, espera de até 20 s, com quota de retry | erros transitórios e throttling (14 códigos) | **Configurado:** `mode: 'standard'` e `total_max_attempts: 3`, passados em `config_kwargs.retries` do destino do dlt. `total_max_attempts` conta as tentativas totais, e `max_attempts` conta só as retentativas | código instalado (`retries/standard.py`), documentação oficial de retries do boto3 e [referência do `Config` do botocore](https://docs.aws.amazon.com/botocore/latest/reference/config.html). Medido na listagem do estado: 3 chamadas sob 503 |
| aiobotocore, usado pelo `s3fs` | modo `legacy`, 5 tentativas | os erros do botocore e os do aiohttp | `config_kwargs={'retries': ...}` do `S3FileSystem`, o mesmo ponto que carrega o `Config` acima | código instalado (`aiobotocore/client.py`) |
| `s3fs`, `_error_wrapper` | 5 execuções, espera de 0,1 a 0,83 s, sem jitter | `S3_RETRYABLE_ERRORS` e `ClientError` com `SlowDown` ou `reduce your request rate` | **Configurado:** `S3FileSystem.retries = 1`, atributo de classe, global do processo; o construtor não o aceita | código instalado (`s3fs/core.py`). A documentação só trata `config_kwargs`. Medido na listagem do estado: 3 chamadas, e não 15 |
| fsspec | sem retry próprio em `asyn.py` | nada | não se aplica | código instalado, só `asyn.py` lido |
| dlt, retry do job de carga | `raise_on_max_retries = 5`, sem espera própria | qualquer exceção do upload que não seja terminal, inclusive `AccessDenied` | **Configurado:** `raise_on_max_retries = 1` (`dlt.config["load.raise_on_max_retries"]`, global do processo; 0 é ilimitado) | código instalado (`load/load.py`, `common/destination/client.py`); a [documentação do dlt](https://dlthub.com/docs/running-in-production/running) confirma o retry do job sem espera e dá 5 só como exemplo de `raise_on_max_retries`, sem declarar o padrão |
| dlt, `runtime.request_*` | 5 tentativas, teto de 300 s | só o cliente HTTP do dlt, não a escrita no S3 | `[runtime]` | código instalado; nenhuma página da documentação do dlt lida cita essas chaves |
| `CofreS3` | 5 no total, espera com jitter e teto de 30 s; o `Config` do cliente usa `total_max_attempts: 1` | `SlowDown`, `RequestTimeout`, `InternalError`, `ServiceUnavailable`, `Throttling`, HTTP 500 ou maior, conexão e leitura | constantes do módulo | `src/zelo_pipeline/adapters/cofre_s3.py` e `tasks/task_mes_fechado.py` |
| `MapaS3` | `Config` com `total_max_attempts: 3`, que dá 3 chamadas; o laço próprio só repete em conflito de ETag | erro transitório, só pelo botocore | `Config` | `src/zelo_pipeline/adapters/mapa_s3.py` e `tasks/task_extracao.py` |

**Pior caso.** A conta supõe erro persistente e retentável, um arquivo pequeno de um `put_object` e nenhuma variável `AWS_*`. Para a escrita do dlt, o que a configuração implementada dá, por operação:

- **Escrita do dlt:** 1 (job do dlt) × 1 (`s3fs`) × 3 (botocore) = 3 chamadas HTTP por operação com erro transitório, e 1 com `AccessDenied`, que o botocore não repete e o job do dlt já não repete. Antes da configuração eram 125 e 5. **Medido** só na listagem do estado: 3 chamadas sob 503 e 1 sob `AccessDenied`. O `put` do job de carga e o efeito do `raise_on_max_retries = 1` seguem como leitura do código instalado, porque o `pipeline.run` falha na listagem antes de chegar ao envio.
- **Outros caminhos do dlt no S3:** `_dlt_loads`, `_dlt_version`, o arquivo `init` e as páginas seguintes da listagem usam o mesmo `S3FileSystem` e não têm retry próprio do dlt, que repete só o job de envio. Pela leitura do código instalado, cada um fica em 3 chamadas, sem medição.
- **`CofreS3`:** 5 (código próprio) × 1 (botocore, `total_max_attempts: 1`) = 5 por operação. Antes eram 10, porque o `max_attempts: 1` antigo contava retentativas, e não chamadas.
- **`MapaS3`:** 3 chamadas por `get_object` ou `put_object` (`total_max_attempts: 3`). Antes eram 6, pela mesma razão.

**Decisão implementada.** O botocore é a única camada de retry da escrita do dlt, no modo `standard` com 3 tentativas no total (`total_max_attempts`), e as outras duas camadas estão em 1: o job do dlt (`raise_on_max_retries`) e o `_error_wrapper` do `s3fs` (`S3FileSystem.retries`). A escolha cumpre a [regra de uma única camada de retry](../engineering-guidelines.md#regra-retry-so-com-idempotencia) sem depender de a tarefa inteira ser idempotente. Duas alternativas ficam fora:

- **Aceitar o desvio e registrá-lo:** mantinha as 125 chamadas e a repetição de `AccessDenied`, contra a regra.
- **Retry só na tarefa, com tudo embaixo em 1:** exige a idempotência da tarefa de ponta a ponta, que não está comprovada.

A configuração do dlt mora em `src/zelo_pipeline/adapters/extrator_dlt.py`, e os `Config` do `MapaS3` e do `CofreS3` em `tasks/`. As duas mudanças globais, `S3FileSystem.retries` e `raise_on_max_retries`, valem para o processo inteiro. O teste `retry_dlt` roda o dlt real contra um servidor HTTP local, com a espera real do botocore, e leva cerca de 5 s. O que a medição confirmou e o que segue sem medição está no [ponto em aberto `ti-40`](./pontos-em-aberto.md#ti-40-retry-escrita-s3), e nenhuma linha marcada só como código instalado é fato de documentação.
