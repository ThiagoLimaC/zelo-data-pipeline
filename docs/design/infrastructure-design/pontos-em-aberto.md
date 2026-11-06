---
Status: Em vigor
Versão: 1.4
Atualizado em: 2026-11-06
---

# Infrastructure design doc do pipeline v1: pontos em aberto

> **Escopo:** parte do [Infrastructure design doc do pipeline v1](./README.md). Seção 9.

<a name="pontos-em-aberto"></a>
## 9. Pontos em aberto

<a name="pontos-em-aberto-ambientes-operacao-recuperacao"></a>
### 9.1 Ambientes, operação e recuperação

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| **Object Lock e a exclusão por titular:** o repositório diz que a bruta guarda só dado mascarado e que a exclusão remove o elo, mas a validação é de Compliance. O [ponto 24 do security design](../security-design/pontos-em-aberto.md#pontos-em-aberto) cobre só o prazo de guarda da bruta, e esta compatibilidade não tem ponto escrito lá. | Compliance | Compliance validar a compatibilidade |
| <a name="ti-18-medicao-rpo-rto-n"></a>**Medição real:** os valores de RPO e RTO, o valor de N (20 h) e o dimensionamento do teste reduzido são 🧮 até a implementação medir o reprocesso e o uso. | desenvolvedor | a implementação medir o reprocesso e o uso |
| **Rollback de tarefa avulsa:** a exigência de manter a revisão anterior ativa tem fonte. Voltar a ela como procedimento é inferência, sem página da AWS que use o termo "rollback" para tarefa avulsa. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Backup da réplica de leitura:** a documentação lida diz só que a réplica nasce de um snapshot da origem e não descreve backup dela. Sem efeito, porque ela se recria. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Retenção do RDS e RTO do orquestrador:** o período de retenção é parâmetro registrado (faixa de 0 a 35 dias na API), e o RTO de 1 dia útil do orquestrador segue premissa 🧮. O padrão de 7 dias do console não foi confirmado em página lida. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Fonte da matriz de falhas:** não foi localizada uma página da AWS sobre análise de modos de falha (REL12-BP04 trata de engenharia do caos). A matriz se apoia nas práticas 6.2 a 6.4 do Data Analytics Lens, e o formato das colunas é proposta do projeto. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Ensaio de restauração:** o Data Analytics Lens recomenda testar o backup restaurando-o periodicamente (BP 6.5, sugestão 6.5.3). O v1 não tem ensaio agendado, que foi descartado junto com o RTO de 4 horas úteis. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Evolução registrada:** a cópia SRR da bruta, a DAG de reprocesso própria e a infraestrutura como código da v2 ficam como gatilhos de revisão, sem decisão tomada. | desenvolvedor | sem gatilho, revisar se aparecer caso real |

<a name="pontos-em-aberto-rede-e-chegada"></a>
### 9.2 Rede e chegada dos arquivos

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-05-power-bi-refresh-gateway"></a>**Teste do refresh agendado do Power BI:** só o teste real diz se a tag regional `PowerBI.BrazilSouth` cobre a origem do refresh do conector Redshift e se o gateway é exigido. Resolve na implementação, e o plano B é o gateway de dados padrão ([seção 7.5](./rede-e-chegada-dos-arquivos.md#power-bi-workgroup-publico)). | desenvolvedor | a implementação executar o teste ou a medição |
| **Lista de IPs das sources 3 e 4:** nenhum documento diz se as APIs exigem lista de permissão do lado delas, e depende do fornecedor. O NAT dá o IP fixo, caso exijam ([seção 7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede)). | fornecedor da API | o contrato com o fornecedor dizer se exige lista de permissão |
| **Prazo de expiração do bucket de entrada:** o número de dias e a base legal da guarda são do security design ([ponto 25](../security-design/pontos-em-aberto.md#pontos-em-aberto)). A verificação de que nenhum objeto passou do prazo, por inventário do S3, é a implementar 🧭. | Compliance | ver o [ponto 25 do security design](../security-design/pontos-em-aberto.md#pontos-em-aberto) |
| **Login do Grafana:** do security design ([ponto 26](../security-design/pontos-em-aberto.md#pontos-em-aberto)). | desenvolvedor | ver o [ponto 26 do security design](../security-design/pontos-em-aberto.md#pontos-em-aberto) |
| **Domínio e certificado TLS do balanceador:** decisão do desenvolvedor, que a documentação não fecha. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Autenticação dos remetentes:** do security design ([ponto 27](../security-design/pontos-em-aberto.md#pontos-em-aberto)). Os remetentes estão na [seção 8.1](./rede-e-chegada-dos-arquivos.md#bucket-de-entrada). | desenvolvedor | ver o [ponto 27 do security design](../security-design/pontos-em-aberto.md#pontos-em-aberto) |
| <a name="ti-07-papeis-replica"></a>**Propagação de papéis do primário para a réplica:** apoiada na documentação do PostgreSQL, sem confirmação na do RDS 🧭 ([seção 7.2](./rede-e-chegada-dos-arquivos.md#credencial-da-extracao)). | desenvolvedor | a implementação executar o teste ou a medição |
| **Cobertura da service tag no refresh do conector Redshift:** inferência 🧭 ([seção 7.5](./rede-e-chegada-dos-arquivos.md#power-bi-workgroup-publico)). | desenvolvedor | ver [TI-05](#ti-05-power-bi-refresh-gateway) |
| <a name="ti-08-sobrescrita-data-modificacao"></a>**Sobrescrita e data de modificação:** que um novo envio atualize a data de modificação do objeto é inferência 🧭, a testar na implementação ([seção 8.2](./rede-e-chegada-dos-arquivos.md#deteccao-da-chegada)). | desenvolvedor | a implementação executar o teste ou a medição |
| <a name="ti-09-ecs-exec"></a>**ECS Exec:** o custo e a versão mínima da plataforma do Fargate não constam na documentação lida ([seção 7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow)). | desenvolvedor | a implementação executar o teste ou a medição |
| <a name="ti-10-trafego-nat"></a>**Tráfego do NAT:** o v1 conta 30 GB por mês (APIs mais log). O tráfego de imagens e de chamadas a serviços da AWS pelo NAT não está contado 🧭, e se mede na implementação. | desenvolvedor | a implementação executar o teste ou a medição |
