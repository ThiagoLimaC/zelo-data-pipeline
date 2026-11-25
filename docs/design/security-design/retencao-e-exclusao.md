---
Status: Em vigor
Versão: 1.10
Atualizado em: 2026-11-13
---

# Security design doc: retenção e direito de exclusão

> **Escopo:** parte do [Security design doc: dado pessoal e LGPD](./README.md). Seções 5 e 6.

## 5. Política de retenção

### 5.1 Não existe prazo único de guarda de crédito

Não existe um prazo único de guarda "de crédito". A retenção de cada dado resulta da combinação de obrigações concretas, e o prazo efetivo é o maior entre as obrigações que o alcançam. As duas que mais pesam são:

- **10 anos para os registros de conhecimento do cliente (KYC) e de operação**, pela Circular BCB nº 3.978/2020 [4] 🔗. É a norma específica de prevenção à lavagem de dinheiro e ao financiamento do terrorismo (PLD-FT), mais rígida que o piso de 5 anos da Lei nº 9.613/1998 [5];
- **Documentos contábeis e fiscais: até a prescrição dos créditos tributários**, pelo parágrafo único do art. 195 do Código Tributário Nacional (CTN) [22] 🔗. O CTN não fixa número de anos para a guarda. Os prazos de decadência (art. 173) e de prescrição (art. 174) são de 5 anos cada, e a guarda pode passar disso ([seção 5.2](#prazos-por-classe-de-dado)).

O contexto de negócio chega à mesma conclusão sobre a ausência de prazo único ([seção 12](../../intention/business-context.md#restricoes-negocio-inegociaveis)). Sua seção 12 remete a este documento para o alcance exato dos 10 anos, que cobrem também os registros de operação ([ponto 3 da seção 9](./pontos-em-aberto.md#pontos-em-aberto)).

<a name="prazos-por-classe-de-dado"></a>
### 5.2 Prazos por classe de dado

| Classe de dado | Prazo mínimo | Norma | O que cobre | Situação |
| --- | --- | --- | --- | --- |
| <a name="retencao-kyc"></a>Conhecimento do cliente (KYC) | 10 anos, do primeiro dia do ano seguinte ao término do relacionamento | Circular BCB nº 3.978/2020, art. 67, I [4] | informações coletadas para conhecer o cliente (arts. 13, 16 e 18) | 🔗 texto consolidado lido |
| <a name="retencao-registro-operacao"></a>Registros de operação, pagamento e recebimento | 10 anos, do primeiro dia do ano seguinte ao da operação | Circular BCB nº 3.978/2020, art. 67, III, e arts. 28, 30 e 33 [4] | o registro mínimo de cada operação (art. 28, parágrafo 1): tipo, valor, data, nome e CPF ou CNPJ de titular e beneficiário, e canal. Nos pagamentos, recebimentos e transferências (art. 30, parágrafo 3): nome e CPF ou CNPJ do remetente e do recebedor, códigos das instituições no sistema de liquidação e números das dependências e das contas. Em espécie acima de R$ 2.000 (art. 33): nome e CPF do portador dos recursos. Cobre o registro, não o contrato inteiro | 🔗 texto consolidado lido. Não há valor de corte para registrar ([ponto 4 da seção 9](./pontos-em-aberto.md#pontos-em-aberto)): o valor de R$ 2.000 do art. 33 só acrescenta o portador dos recursos. Campos classificados na nota abaixo da tabela |
| <a name="retencao-documentos-contabeis-fiscais"></a>Documentos contábeis e fiscais | sem número fixo: até a prescrição dos créditos tributários. Cada prazo do CTN é de 5 anos | CTN, arts. 173, 174 e 195, parágrafo único [22] | os livros obrigatórios de escrituração comercial e fiscal e os comprovantes dos lançamentos | 🔗 texto oficial lido. Os 5 anos de cada prazo são referência, e não teto: o prazo de guarda pode passar de 5 anos, porque a decadência e a prescrição se encadeiam e a prescrição pode ser interrompida (art. 174, na redação vigente) 🧭. O projeto adota 10 anos, igual ao do contrato 🧭, a validar com Compliance e a Contabilidade ([seção 9, ponto 2](./pontos-em-aberto.md#pontos-em-aberto)) |
| <a name="retencao-trilha-res-cmn-4966"></a>Trilha, critérios e histórico de risco de crédito e provisão | mínimo de 5 anos no inciso I, ou mais por determinação legal ou regulamentar. O inciso III exige os dados históricos dos últimos 5 anos, no mínimo. O inciso II não traz número de anos | Res. CMN 4.966, art. 68, I a III [6] | critérios de modelo de negócio, classificação e registro contábil, e dados históricos de risco, provisão e recuperação. Sustenta a reprodutibilidade de mês fechado ([US3](../../intention/user-stories.md)) | 🔗 texto oficial do BCB lido. A SCD não é citada pelo nome e não está entre as excluídas (art. 1, §1, I). A aplicação a ela é leitura do texto 🧭 |
| <a name="retencao-camada-bruta"></a>Camada bruta (Parquet já mascarado) | mínimo de 5 anos 🧭 | Posição do projeto, por inferência da Res. CMN 4.966, art. 68 [6]. Nenhuma norma fixa o prazo da camada bruta | o dado bruto já mascarado, guardado sem reescrita. Sustenta a reexecução de um mês fechado ([US3](../../intention/user-stories.md)), porque o mês só se reproduz enquanto a camada de onde ele saiu continua disponível. O payload da consulta não entra: ele existe só em memória até o mascaramento ([seção 2](./README.md#2-princípios)) | decisão do projeto 🧭, a validar com Compliance ([ponto 24 da seção 9](./pontos-em-aberto.md#pontos-em-aberto)) |
| Autorização de consulta ao Sistema de Informações de Crédito (SCR) | 5 anos, da última consulta | Res. CMN 5.037/2022, art. 12, §3 e §4 [9] | a autorização do cliente para a consulta e o documento de manifestação de interesse. Outras guardas de 5 anos do mesmo normativo (procuração, art. 11, §5; comunicação prévia, art. 13, §3, que conta da emissão) não foram avaliadas quanto ao encaixe no pipeline | 🔗 texto oficial do BCB lido. A SCD está no alcance, de forma expressa (art. 4, XX) |
| Contrato de crédito e seus atributos | prazo provisório de 10 anos 🧭 | Código Civil, arts. 205 e 206, §5, I [7]. Base: LGPD, art. 7, VI [1] | dados do contrato necessários à defesa em prazo prescricional | ponto em aberto ([seção 9](./pontos-em-aberto.md#pontos-em-aberto)). Nenhuma norma do Banco Central do Brasil (BCB) ou do CMN que fixe a guarda do contrato em si foi encontrada |
| Registro de incidente e trilha de acesso | mínimo de 5 anos | Res. CD/ANPD nº 15/2024, art. 10 [10], para o registro de incidente. Para a trilha de acesso, posição do projeto 🧭, alinhada a esse piso e ao art. 23, VIII, da Res. CMN 4.893 [21] | o registro do incidente de segurança, inclusive do não comunicado, e a trilha de quem acessou dado pessoal. O art. 10 ressalva as obrigações adicionais que exijam prazo maior | art. 10 conferido em dois espelhos secundários que coincidem. O texto do DOU não abriu para leitura ([seção 9](./pontos-em-aberto.md#pontos-em-aberto)) |
| Log operacional | 5 anos (1827 dias) 🧭 | Posição do projeto, alinhada ao art. 23, VIII, da Res. CMN 4.893 [21] | todo o log operacional | decisão do projeto 🧭, a validar com Compliance ([seção 8.3](./acesso-segredos-e-logs.md#retencao-de-log)) |

Notas sobre a tabela:

- O prazo de 10 anos do art. 67 vale para os registros e as informações listados. Ele não faz do contrato inteiro um documento de 10 anos.
- Os campos do registro de operação (arts. 28, 30, parágrafo 3, e 33) são identificador direto, nas categorias da [seção 3.1](./classificacao-e-mascaramento.md#31-categorias): pessoal para nome, CPF e CNPJ, e financeiro para instituição, dependência e conta, que ligam o titular a uma conta. Ficam só na origem. O pipeline v1 não os ingere nem replica o registro de 10 anos, e a guarda cabe a quem o mantém na origem 🧭.
- Os incisos II (informações sobre funcionários, parceiros e prestadores terceirizados) e IV (dossiê de análise de operação suspeita) do art. 67 não alcançam dado de cliente tratado pelo pipeline v1 🧭 e ficam fora desta tabela [4].
- O contrato tem dois prazos de prescrição civil possíveis. A cobrança de dívida líquida constante de instrumento prescreve em 5 anos (art. 206, §5, I), e o prazo geral é de 10 anos (art. 205) [7]. O prazo provisório de 10 anos é a posição conservadora do projeto 🧭: reter a menos para a defesa é irreversível, e reter a mais é corrigível quando a norma for confirmada.
- O art. 43, §1, do Código de Defesa do Consumidor (5 anos para informação negativa) e o art. 14 da Lei nº 12.414/2011 (15 anos para informação de adimplemento) obrigam o gestor do banco de dados de crédito. Não são prazo de guarda interno da Zelo [3][8] 🔗.
- A Lei nº 9.613/1998 (art. 10, §2) fixa 5 anos como piso para cadastros e registros [5] 🔗. A Circular, mais rígida, prevalece para a Zelo.

### 5.3 Termo inicial

O prazo conta de acordo com a norma de cada linha da tabela. Para o KYC, conta do primeiro dia do ano seguinte ao término do relacionamento com o cliente. Para os registros de operação, conta do primeiro dia do ano seguinte ao da operação [4] 🔗.

O relacionamento termina quando o cliente não tem mais contrato ativo nem pendência 🧭. A definição é interpretação do projeto e fica a confirmar com Compliance, porque ela decide quando o prazo de 10 anos do KYC começa a correr.

### 5.4 Ciclo de vida do dado

1. **Vida do contrato.** Uso analítico pleno, com o mínimo necessário e o identificador substituto no conjunto reproduzido.
2. **Contrato encerrado.** O uso analítico segue só com o identificador substituto. Os identificadores diretos ficam na tabela de mapeamento apenas se alguma linha da [tabela 5.2](#prazos-por-classe-de-dado) os retém, por obrigação ou para a defesa de direitos, e entram em bloqueio: guarda sem uso.
3. **Fim do último prazo aplicável.** Os identificadores diretos e a linha da tabela de mapeamento são eliminados. Os valores dos meses fechados não são eliminados: ficam desvinculados do titular. Se o conjunto passar no teste de reidentificação ([seção 4.5](./classificacao-e-mascaramento.md#anonimizacao-como-resultado)), ele é considerado anonimizado. Se não passar, o que reidentifica é generalizado, ou fica em bloqueio até o fim do prazo da Res. CMN 4.966 ([seção 5.2](#prazos-por-classe-de-dado)).

### 5.5 Donos dos prazos copiados

Os prazos abaixo aparecem em outros documentos. O dono de cada um é a linha da [tabela da seção 5.2](#prazos-por-classe-de-dado) indicada na segunda coluna. Só os documentos da terceira coluna repetem o valor, sempre ao lado do link para essa linha, e os demais apontam para o dono sem repetir o número (regra da [política de referências cruzadas](../../referencias-cruzadas.md#4-dono-do-fato)).

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Camada bruta guardada por pelo menos 5 anos | [linha da camada bruta](#retencao-camada-bruta) | [HLD](../system-design-hld.md), [documento de infraestrutura](../infrastructure-design/README.md), e as ADRs [0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) e [0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md), com o valor da data da decisão |
| Mês fechado guardado por 5 anos | [linha da trilha da Res. CMN 4.966](#retencao-trilha-res-cmn-4966) | [documento de infraestrutura](../infrastructure-design/README.md) e [ADR 0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md), com o valor da data da decisão |
| Registros de conhecimento do cliente e de operação guardados por 10 anos | [linha do KYC](#retencao-kyc) e [linha do registro de operação](#retencao-registro-operacao) | [contexto de negócio](../../intention/business-context.md), [normas](../../normas.md) e [glossário](../../glossario.md) |
| Documentos contábeis e fiscais guardados até a prescrição, com prazos de 5 anos no CTN | [linha dos documentos contábeis e fiscais](#retencao-documentos-contabeis-fiscais) | [contexto de negócio](../../intention/business-context.md), [normas](../../normas.md) e [glossário](../../glossario.md) |

## 6. Direito de exclusão

### 6.1 Enquadramento do pedido

O direito do art. 18, VI, da LGPD é a eliminação dos dados tratados **com consentimento**, ressalvadas as hipóteses do art. 16 [1] 🔗. Os dados de contrato e de crédito da Zelo são tratados por outras bases (art. 7, II, V, IX e X). Um pedido de exclusão desses dados entra então por duas vias:

- o art. 18, IV: anonimização, bloqueio ou eliminação de dado desnecessário, excessivo ou tratado em desconformidade;
- o fim da finalidade do tratamento (art. 15, I).

O art. 16 autoriza conservar o dado após o fim do tratamento nas hipóteses dos incisos I a IV. A que sustenta a guarda regulatória é a do inciso I: cumprimento de obrigação legal ou regulatória [1] 🔗. O exercício regular de direitos não está no art. 16. A retenção para a defesa em prazo prescricional se apoia no art. 7, VI, e nos arts. 6 e 15.

### 6.2 Fluxo

1. **Receber o pedido** pelo canal do DPO e registrar a data. A confirmação e o acesso em formato simplificado são imediatos, e a declaração completa sai em até 15 dias (art. 19) [1] 🔗. O prazo de eliminação será fixado em regulamento da ANPD, ainda não publicado ([seção 9](./pontos-em-aberto.md#pontos-em-aberto)).
2. **Localizar o titular.** A tabela de mapeamento resolve o titular para o identificador substituto. Com ele, procura-se o dado nas sources, no conjunto reproduzido, na quarentena e nas tabelas de apoio.
3. **Classificar cada dado do titular** pela tabela de retenção ([seção 5.2](#prazos-por-classe-de-dado)): retido por obrigação, retido para a defesa de direitos ou eliminável. O fluxo cobre o pipeline. O pipeline elimina só o que é dele. A eliminação nos sistemas de origem (core, cobrança e contabilidade) cabe aos responsáveis por cada um 🧭 ([seção 9, ponto 18](./pontos-em-aberto.md#pontos-em-aberto)).
4. **Caso retido por obrigação legal (art. 16, I).** Aplica-se o bloqueio ao que está retido: os identificadores diretos retidos ficam só na tabela de mapeamento, em bloqueio. A linha da tabela permanece até o fim da última obrigação aplicável. O identificador substituto do titular sai das análises novas (rentabilidade por cliente, safra e parceiro). Ele permanece só onde a obrigação exige: nos meses já fechados e na trilha da Res. CMN 4.966 🧭. O DPO responde ao titular indicando o que foi retido, a obrigação (a norma) e até quando. Quando o prazo termina, o ciclo da [seção 5.4](#54-ciclo-de-vida-do-dado) elimina o dado.
5. **Caso retido para a defesa de direitos (art. 7, VI).** O contrato de crédito e os atributos necessários à defesa em prazo prescricional ficam retidos pelo prazo provisório de 10 anos ([seção 5.2](#prazos-por-classe-de-dado)) 🧭. Aplica-se o bloqueio: a guarda continua sem uso, e a linha da tabela de mapeamento permanece até o fim do prazo. O identificador substituto sai das análises novas, como no passo 4. A base não é o art. 16, I, e sim o art. 7, VI, com os arts. 6 e 15 ([seção 6.1](#61-enquadramento-do-pedido)). O DPO informa o titular do fundamento, do que foi retido e até quando. O prazo e a aplicação a cada pedido ficam a validar com Compliance ([seção 9](./pontos-em-aberto.md#pontos-em-aberto)).
6. **Caso eliminável.** Eliminam-se da tabela de mapeamento os identificadores diretos (nome e CPF) que nenhuma obrigação nem a defesa retêm. Se o titular não tem nenhum dado retido, elimina-se a linha inteira, e o identificador substituto fica sem caminho de volta. Se há dado retido (passo 4 ou 5), o substituto continua ligado à linha, em bloqueio, até o fim do prazo. Os valores dos meses fechados não são eliminados, só desvinculados do titular.
7. **Compartilhamento.** Informam-se de imediato os agentes com quem houve uso compartilhado (art. 18, §6) [1] 🔗: parceiros, assessoria de cobrança e fundo cessionário.
8. **Registro.** Registra-se a execução na trilha de acesso, só com o identificador substituto, e comunica-se o titular.

### 6.3 Mês fechado

O mês fechado reproduz com valores e identificador substituto. Eliminar um titular remove só o elo com o substituto, e os valores do mês permanecem. A soma e a contagem por unidade de consistência não mudam, e o teste de reprodutibilidade ([seção 4.5 das guidelines](../engineering-guidelines.md#reprodutibilidade-mes-fechado)) continua válido. A correção de um registro da quarentena depois do fechamento segue como revisão nova do mês ([seção 2.3, item 7, das guidelines](../engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)) e não conflita com a exclusão.

### 6.4 Quarentena e backup

- **Quarentena.** O registro já está mascarado ([seção 4.4](./classificacao-e-mascaramento.md#quarentena-registro-mascarado)). A eliminação do titular a alcança pela tabela de mapeamento. No Snowflake, o esquema da quarentena é `TRANSIENT`, com retenção de Time Travel 0: numa tabela permanente, o `UPDATE` que elimina o HMAC o deixaria no Time Travel (1 dia na Standard) e no fail-safe (7 dias, recuperável só pela Snowflake) 🧭. Tabela transitória não tem fail-safe e aceita retenção 0. A reexecução da data refaz a partição da quarentena, então o papel de qualidade tem `INSERT`, `DELETE` e `SELECT` nela. O papel que elimina o HMAC tem `UPDATE` e `SELECT` na tabela inteira, porque o Snowflake não tem `UPDATE` por coluna ([papéis no Snowflake](./acesso-segredos-e-logs.md#papeis-e-usuario-do-snowflake)). A quarentena não se reconstrói, só se reprocessa.
- **Backup.** Elimina-se o dado na produção de imediato. Na camada tratada do Snowflake, o Time Travel de 1 dia e o fail-safe de 7 dias são o backup, e o dado eliminado persiste neles até a janela acabar 🧭. O backup pode persistir até ser sobrescrito, desde que o dado fique fora de uso e o titular seja informado do prazo. Essa é a orientação do regulador britânico, o Information Commissioner's Office (ICO) [13] 🔗. A ANPD não tem orientação equivalente, e o projeto adota a do ICO até ela publicar 🧭 ([seção 9, ponto 10](./pontos-em-aberto.md#pontos-em-aberto)).
- **Backup da tabela de mapeamento.** O backup dessa tabela expira em 30 dias 🧭, dentro da faixa de 0 a 35 dias de retenção do RDS ([documento de infraestrutura](../infrastructure-design/pontos-em-aberto.md#pontos-em-aberto-ambientes-operacao-recuperacao)). Reabre quando a ferramenta de backup existir ([seção 9, ponto 17](./pontos-em-aberto.md#pontos-em-aberto)). Uma restauração reaplica o registro de eliminações feitas desde a cópia 🧭. Sem isso, a restauração devolveria o elo que a exclusão removeu.

<a name="object-lock-e-exclusao"></a>
### 6.5 Object Lock e exclusão por titular

A camada bruta e o mês fechado têm Object Lock, que impede apagar uma versão protegida durante a retenção ([documento de infraestrutura, proteção do que não se refaz](../infrastructure-design/ambientes-operacao-e-recuperacao.md#protecao-do-que-nao-se-refaz)). O pedido de exclusão não conflita com a trava, por duas razões 🧭:

- A camada bruta e o mês fechado só têm dado já mascarado: o identificador substituto e os quase-identificadores generalizados ([seção 4.2](./classificacao-e-mascaramento.md#42-técnica-por-família-de-campo)). Nome e CPF ficam só na tabela de mapeamento, que não tem Object Lock.
- A exclusão remove a linha da tabela de mapeamento ([seção 6.2](#62-fluxo), passo 6), e sem ela o substituto não tem caminho de volta ([seção 4.1](./classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento)). O objeto travado permanece, mas não identifica ninguém.

O argumento depende do teste de k-anonimato com k = 4 ([seção 4.5](./classificacao-e-mascaramento.md#anonimizacao-como-resultado)). Se o conjunto não passar, os quase-identificadores podem reidentificar o titular sem o elo, e a compatibilidade deixa de valer. Fica descartado apoiar a compatibilidade na guarda mínima de 5 anos, tratando o dado travado como retido por obrigação. Reabre quando Compliance validar a compatibilidade ([seção 9, ponto 29](./pontos-em-aberto.md#pontos-em-aberto)).
