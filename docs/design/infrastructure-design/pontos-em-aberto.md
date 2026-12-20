---
Status: Em vigor
Versão: 1.11
Atualizado em: 2026-12-19
---

# Infrastructure design doc do pipeline v1: pontos em aberto

> **Escopo:** parte do [Infrastructure design doc do pipeline v1](./README.md). Seção 9.

<a name="pontos-em-aberto"></a>
## 9. Pontos em aberto

<a name="pontos-em-aberto-ambientes-operacao-recuperacao"></a>
### 9.1 Ambientes, operação e recuperação

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-18-medicao-rpo-rto-n"></a>**Medição real:** os valores de RPO e RTO, o valor de N (20 h) e o dimensionamento da homologação reduzida são 🧮 até a implementação medir o reprocesso e o uso. | desenvolvedor | a implementação medir o reprocesso e o uso |
| **Rollback de tarefa avulsa:** a exigência de uma revisão ativa para rodar a tarefa tem fonte. Voltar ao digest anterior pelo Terraform, com `tag_imagem`, como procedimento é inferência, sem página da AWS que use o termo "rollback" para tarefa avulsa. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Backup da réplica de leitura:** a documentação lida diz só que a réplica nasce de um snapshot da origem e não descreve backup dela. Sem efeito, porque ela se recria. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Retenção do RDS e RTO do orquestrador:** o período de retenção é parâmetro registrado (faixa de 0 a 35 dias na API), e o RTO de 1 dia útil do orquestrador segue premissa 🧮. O padrão de 7 dias do console não foi confirmado em página lida. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Fonte da matriz de falhas:** não foi localizada uma página da AWS sobre análise de modos de falha (REL12-BP04 trata de engenharia do caos). A matriz se apoia nas práticas 6.2 a 6.4 do Data Analytics Lens, e o formato das colunas é proposta do projeto. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Ensaio de restauração:** o Data Analytics Lens recomenda testar o backup restaurando-o periodicamente (BP 6.5, sugestão 6.5.3). O v1 não tem ensaio agendado, que foi descartado junto com o RTO de 4 horas úteis. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Evolução registrada:** a cópia SRR da bruta, a DAG de reprocesso própria e o resto da infraestrutura como código da v2 (a homologação efêmera entre eles) ficam como gatilhos de revisão, sem decisão tomada. A IaC mínima da v1 está decidida na [ADR 0016](../../decisions/0016-adotar-terraform-como-iac-minima-da-v1.md). | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| <a name="ti-40-retry-escrita-s3"></a>**Camadas de retry na escrita no S3** ([seção 6.4](./ambientes-operacao-e-recuperacao.md#retry-escrita-s3)): o que a documentação não resolve e o teste com o dlt real mediu só em parte. O teste (marcador `retry_dlt`, servidor HTTP local, espera real do botocore, cerca de 5 s) conta as chamadas da listagem do estado (`GET` no bucket, `_dlt_pipeline_state`), porque o `pipeline.run` falha nela antes de chegar ao envio do arquivo. **Medido na listagem do estado:** 3 chamadas sob 503 e 1 sob `AccessDenied`. Com isso, (1) o `config_kwargs.retries` em `destination.filesystem.kwargs` chega ao `S3FileSystem` (a documentação do dlt cita `kwargs` e `config_kwargs`, mas não `retries`), (2) o botocore 1.43.117 usa o modo `standard` com o `Config` explícito, sem variável `AWS_*` (o efeito de `AWS_NEW_RETRIES_2026` não foi medido) e (3) o `S3FileSystem.retries = 1` tira a camada do `s3fs`. **Sem medição, só no código instalado:** o `put` do job de carga; o efeito do `raise_on_max_retries = 1` (a documentação do dlt só o cita como exemplo, com 5); `_dlt_loads`, `_dlt_version` e `init`; e as páginas seguintes da listagem. | desenvolvedor | medir o `put` do job de carga e os outros caminhos, ou o teste passar de ~5 s |

<a name="pontos-em-aberto-rede-e-chegada"></a>
### 9.2 Rede e chegada dos arquivos

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-05-power-bi-refresh-gateway"></a>**Teste do refresh agendado do Power BI:** substituído pelo [`ti-37`](#ti-37-power-bi-refresh-snowflake). | desenvolvedor | ver [`ti-37`](#ti-37-power-bi-refresh-snowflake) |
| <a name="ti-37-power-bi-refresh-snowflake"></a>**Refresh do Power BI no Snowflake:** só o teste real diz (1) se a tag regional `PowerBI.BrazilSouth` cobre a origem do refresh do conector do Snowflake, (2) se o par de chaves do usuário `SERVICE` vale no refresh agendado do Power BI Service, com o PAT como plano B, (3) se a network policy com a tag e o IP do NAT cabe no limite de entradas e (4) se o gateway é exigido. Se a conectividade privada virar exigência, o PrivateLink pede a edição Business Critical, e o [`ti-30` da ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-30-gateway-do-power-bi) aponta o gateway. Fechado como não necessário em 2026-12-16, por decisão do desenvolvedor: o consumo trocou o Power BI pela página HTML da [ADR 0021](../../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md), então não há refresh, tag regional, gateway nem token do Power BI a testar ([seção 7.5](./rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake)). | desenvolvedor | fechado |
| **Acesso de leitura da página da carteira:** como quem lê chega ao objeto no S3 (papel, URL pré-assinada ou outro caminho) e como o acesso respeita o nível N0. Sem decisão 🧭 ([ADR 0021](../../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md)). | desenvolvedor | a implementação da página, na etapa 1 |
| **Login do Grafana:** do security design ([ponto 26](../security-design/pontos-em-aberto.md#pontos-em-aberto)). | desenvolvedor | ver o [ponto 26 do security design](../security-design/pontos-em-aberto.md#pontos-em-aberto) |
| **Autenticação dos remetentes:** do security design ([ponto 27](../security-design/pontos-em-aberto.md#pontos-em-aberto)). Os remetentes estão na [seção 8.1](./rede-e-chegada-dos-arquivos.md#bucket-de-entrada). | desenvolvedor | ver o [ponto 27 do security design](../security-design/pontos-em-aberto.md#pontos-em-aberto) |
| <a name="ti-07-papeis-replica"></a>**Propagação de papéis do primário para a réplica:** apoiada na documentação do PostgreSQL, sem confirmação na do RDS 🧭 ([seção 7.2](./rede-e-chegada-dos-arquivos.md#credencial-da-extracao)). Fechado como não necessário em 2026-12-16, por decisão do desenvolvedor: a fonte da etapa 1 é um RDS único e simulado, sem primário e réplica, então o teste mediria pouco. | desenvolvedor | fechado |
| **Cobertura da service tag no refresh do conector Redshift:** substituído pelo [`ti-37`](#ti-37-power-bi-refresh-snowflake). | desenvolvedor | ver [`ti-37`](#ti-37-power-bi-refresh-snowflake) |
| <a name="ti-08-sobrescrita-data-modificacao"></a>**Sobrescrita e data de modificação:** que um novo envio atualize a data de modificação do objeto é inferência 🧭 ([seção 8.2](./rede-e-chegada-dos-arquivos.md#deteccao-da-chegada)). Não medido na etapa 0, que usa dado sintético sem remetente real. | desenvolvedor | o primeiro envio real ao bucket de entrada, na etapa 1 |
| <a name="ti-09-ecs-exec"></a>**ECS Exec:** o custo e a versão mínima da plataforma do Fargate não constam na documentação lida ([seção 7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow)). Verificado em 2026-11-18: o acesso por ECS Exec ao serviço do Airflow funcionou na plataforma 1.4.0. O custo não foi medido na etapa 0. | desenvolvedor | a primeira fatura com o Airflow ligado, na etapa 1 |
| <a name="ti-10-trafego-nat"></a>**Tráfego do NAT:** o v1 conta 30 GB por mês (APIs mais log). O tráfego de imagens e de chamadas a serviços da AWS pelo NAT não está contado 🧭. Não medido na etapa 0: o fluxo sintético rodou, mas o tráfego do NAT não foi lido. | desenvolvedor | a medição do NAT no primeiro mês de fluxo, na etapa 1 |
| <a name="ti-41-network-policy-por-ambiente"></a>**Network policy do Snowflake por ambiente:** não existe policy criada, nem no Terraform nem à mão (desenvolvedor, 2026-12-18) 🧭. Cada ambiente tem o IP do próprio NAT ([seção 7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede)), então a policy, quando existir, lista o IP de cada ambiente. Fica aberto se ela é uma por usuário de serviço ou uma da conta com os dois IPs ([seção 7.5](./rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake)). | desenvolvedor | a criação da network policy |
