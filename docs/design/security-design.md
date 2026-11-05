---
Status: Em vigor
Versão: 1.8
Atualizado em: 2026-11-04
---

# Security design doc: dado pessoal e LGPD

> **Escopo:** define como o pipeline v1 classifica, mascara, retém, exclui e controla o acesso a dado pessoal, e como trata segredos e logs. Não escolhe ferramenta (isso está nas ADRs (Architecture Decision Records) [0004 a 0012](../decisions/)), não implementa o modelo de provisão e não é parecer jurídico. A terminologia segue o [glossário](../glossario.md).
>
> **Convenção:** 🔗 marca afirmação com fonte lida ([seção 10](#10-referências)). 🧭 marca posição do projeto ou inferência sem fonte direta, sujeita a revisão. "A confirmar" marca fonte que não foi conferida no texto oficial. `[n]` remete à referência correspondente na [seção 10](#10-referências).

## 1. Escopo e premissas

### 1.1 Objetivo

Compliance e o encarregado de proteção de dados (DPO) exigem dado pessoal identificado, mascarado e com retenção definida ([US8](../intention/user-stories.md)). O [contexto de negócio](../intention/business-context.md#restricoes-negocio-inegociaveis) impõe ainda a minimização do dado de bureau ([restrição 2 da seção 12](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). Este documento fixa a política antes de qualquer desenho de armazenamento, porque a tensão entre o pedido de exclusão do titular e a guarda regulatória não se resolve depois.

A base legal é a Lei Geral de Proteção de Dados (LGPD, Lei nº 13.709/2018) [1]. A autoridade que a regulamenta é a Autoridade Nacional de Proteção de Dados (ANPD).

### 1.2 O que o documento decide

- a classificação dos campos pessoais das sources 1, 3, 4, 5, 7 e 8 do v1, por família de campo;
- a técnica de mascaramento e o identificador substituto;
- a regra dos artefatos do ddf versionados;
- a política de retenção, por classe de dado;
- o fluxo de exclusão, com a guarda regulatória;
- os níveis de acesso por papel;
- os princípios para segredos, credenciais e logs.

### 1.3 O que o documento não decide

- **Ferramenta, formato e adaptador.** Cada etapa é descrita pelo contrato que cumpre. A ferramenta é decisão de ADR (ingestão: [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md); segredos: [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md); motor de consulta e consumo por nível: [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md); contrato e observabilidade: [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).
- **O modelo de provisão.** O v1 não calcula a probabilidade de inadimplência (PD), a perda em caso de inadimplência (LGD) nem a exposição no momento da inadimplência (EAD).
- **Os papéis de controlador e operador dos terceiros** (parceiros, bureau, assessoria e fundo). Dependem de contrato e ficam como ponto em aberto ([seção 9](#pontos-em-aberto)).
- **A validação jurídica.** As bases legais e os prazos aqui são propostas a validar com Compliance e o DPO.

### 1.4 Premissas

1. A Zelo Crédito é tratada como agente de tratamento comum 🧭. Ela tem cerca de 1,5 mi de contratos ativos (P1 do contexto de negócio) e decide crédito com score. Por isso não se assume o benefício de agente de pequeno porte da Resolução CD/ANPD nº 2/2022 [11]. A Resolução afasta o benefício de quem faz tratamento de alto risco (art. 3, I), e o art. 4 inclui entre os critérios específicos a decisão tomada unicamente por tratamento automatizado que define perfil de crédito, quando combinada com larga escala ou efeito significativo sobre o titular [11] 🔗. A premissa fica a confirmar com Compliance.
2. As normas que sustentam a política são a LGPD [1], a Circular BCB nº 3.978/2020 [4] e a Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966) [6]. A sociedade de crédito direto (SCD) entra na Circular pelo critério genérico "instituições autorizadas a funcionar pelo Banco Central do Brasil" (art. 1) [4]. Conferido no texto consolidado, a SCD não é citada pelo nome em nenhum artigo da Circular, e a aplicação a ela é leitura do projeto 🧭. A Res. CMN 5.037 cita a SCD expressamente (art. 4, XX) [9] 🔗. As Res. CMN 4.966 e 4.893 valem para as "instituições autorizadas a funcionar pelo Banco Central do Brasil", e a SCD não está entre as excluídas por elas (4.966, art. 1, §1, I; 4.893, art. 1, parágrafo único) [6][21] 🔗.
3. A empresa é fictícia (contexto de negócio, seção 2). As normas citadas são reais, e o texto trata a Zelo como se estivesse sujeita a elas.

## 2. Princípios

1. **Minimização.** Durante a vida do contrato, guarda-se o mínimo de dado pessoal necessário. Encerrada essa vida, retém-se só o que uma obrigação legal ou regulatória exige. A premissa vem da [seção 12 do contexto de negócio](../intention/business-context.md#restricoes-negocio-inegociaveis) e do princípio da necessidade (LGPD, art. 6, III) [1].
2. **Mascarar na borda de entrada**, depois da validação de contrato e antes da validação de qualidade, inclusive para o que vai à quarentena ([regra 6 das engineering guidelines](./engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda)). O payload bruto existe só em memória até o mascaramento, em todas as sources ([seção 4.3](#43-bureau), para o bureau). A exceção é o arquivo cru das sources 5, 7 e 8, que fica em repouso no bucket de entrada até a expiração ([ponto 25](#pontos-em-aberto)).
3. **Segregar o identificador direto.** O conjunto que se reproduz no mês fechado guarda só o identificador substituto. Os identificadores diretos ficam numa tabela de mapeamento de acesso restrito.
4. **Reprodutibilidade de mês fechado sem dado pessoal em claro.** O mês fechado reproduz com valores e identificador substituto, não com nome ou CPF.
5. **Acesso mínimo por papel.** Dado pessoal em claro só por acesso excepcional, com trilha.
6. **Retenção por classe de dado**, cada uma com a norma que a sustenta. Nenhum prazo é adotado sem fonte ou sem marca 🧭.

## 3. Classificação de dados

### 3.1 Categorias

A issue pede classificação em três categorias: pessoal, financeiro e sensível. A tabela abaixo as detalha em quatro, porque o dado pessoal comum se divide em identificador direto e quase-identificador, e cada um pede um controle diferente.

| Categoria | Definição | Fundamento |
| --- | --- | --- |
| Pessoal, identificador direto | identifica o titular sozinho: nome, CPF, número de documento, e-mail, telefone | dado pessoal comum (LGPD, art. 5, I) 🔗 |
| Pessoal, quase-identificador | não identifica sozinho, mas identifica combinado com outros: data de nascimento, CEP, faixa de renda, safra e valor numa carteira pequena | dado pessoal comum. A divisão em dois subtipos é convenção interna 🧭 |
| Financeiro | dado de contrato, parcela, pagamento, consulta e score do titular | não é categoria da LGPD. É dado pessoal comum com proteção adicional do sigilo das operações financeiras (Lei Complementar nº 105/2001, art. 1) [2] e, no bureau, dos limites da Lei nº 12.414/2011 (art. 3, §3, e art. 7-A) [3] 🔗 |
| Sensível | origem racial ou étnica, convicção religiosa, opinião política, filiação sindical, saúde, vida sexual, dado genético ou biométrico | LGPD, arts. 5, II, e 11 🔗 |

Esta taxonomia é convenção interna do projeto e não enquadra juridicamente nenhum dado. A LGPD só distingue dado pessoal, dado pessoal sensível e dado anonimizado. O dado anonimizado deixa de ser dado pessoal, salvo se o processo de anonimização for revertido (art. 12) [1].

### 3.2 Campos pessoais por source

O contexto de negócio descreve cada source só pelo comportamento, e o [dicionário de dados das sources](./lld/sources/dicionario-das-sources.md) descreve as colunas. Por isso este documento classifica por **família de campo**, e não por coluna. As famílias e a lista que cada source provavelmente traz são projeção 🧭. O dono do fato de quais colunas têm dado pessoal é o [contrato por source](./lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato), que declara só os CPFs das sources 1, 3 e 4. Este documento continua dono da taxonomia (as famílias, as categorias e a base legal proposta) e da técnica de mascaramento.

| Família de campo | Campos típicos | Categoria |
| --- | --- | --- |
| Identificação | nome, CPF, número de documento, data de nascimento | identificador direto (a data de nascimento é quase-identificador) |
| Contato e endereço | e-mail, telefone, endereço, CEP | identificador direto (o CEP é quase-identificador) |
| Renda e vínculo | renda declarada, ocupação, empregador | quase-identificador e financeiro |
| Contrato, parcela e pagamento | identificador do contrato, valores, datas, status, forma de pagamento | financeiro |
| Consulta e score de bureau | resultado e versão do score, restrições, data da consulta | financeiro |
| Cobrança e acordo | acionamento, acordo, retorno da assessoria | financeiro (pessoal quando carrega contato) |
| Cessão e funding | contrato cedido, cessionário, condição da cessão | financeiro |
| Lançamento contábil | valor, conta contábil, contrato ou cliente de origem | financeiro |

| Source | Famílias de campo prováveis | Categorias | Base legal proposta (LGPD, art. 7) 🧭 |
| --- | --- | --- | --- |
| 1. Core de empréstimos | identificação; contato e endereço; renda e vínculo; contrato, parcela e pagamento | pessoal e financeiro | execução do contrato (V) para contrato, parcelas e pagamentos. Obrigação legal ou regulatória (II) para os registros de conhecimento do cliente e de operação da Circular BCB nº 3.978/2020 |
| 3. Parceiros de originação | identificação; contato e endereço; renda e vínculo; contrato (proposta) | pessoal e financeiro | procedimentos preliminares ao contrato e execução do contrato (V). O papel do parceiro está em aberto ([seção 9](#pontos-em-aberto)) |
| 4. Bureaus e bases externas | identificação (chave de consulta); consulta e score | pessoal e financeiro | proteção do crédito (X), com os limites da Lei nº 12.414/2011 [3] |
| 5. Cobrança | identificação; contato e endereço; contrato; cobrança e acordo | pessoal e financeiro | execução do contrato (V). Exercício regular de direitos (VI) quando há medida judicial ou administrativa |
| 7. Funding e cessão | contrato; cessão e funding; identificação só se o relatório do fundo a traz | financeiro (pessoal quando há identificação) | a validar com Compliance. Candidatas: V e IX |
| 8. Financeiro e contábil | lançamento contábil, com contrato ou cliente de origem | financeiro (pessoal quando identifica o cliente) | obrigação legal ou regulatória (II), pela escrituração e pela Res. CMN 4.966 |

O cálculo da rentabilidade por cliente, produto e safra é um tratamento do próprio pipeline e tem finalidade distinta da de cada source. A base mais provável é o legítimo interesse (IX), que exige avaliação documentada. Usar o identificador substituto ([seção 4](#4-mascaramento)) reduz o impacto sobre o titular. A avaliação fica como ponto em aberto ([seção 9](#pontos-em-aberto)).

### 3.3 Dado sensível e dado excessivo

O pipeline v1 não precisa de dado sensível. Se o onboarding capturar biometria ou selfie, o campo é sensível pelo art. 5, II [1] e não entra no pipeline 🧭. Se uma source enviar um campo sensível, o envio viola o contrato de dados, e a [regra 12 das guidelines](./engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena) manda abortar o lote. O campo não é gravado em nenhum destino.

No bureau, a Lei nº 12.414/2011 proíbe anotar informação excessiva e informação sensível (art. 3, §3) [3]. O score não pode usar dado sem vínculo com a análise de risco (art. 7-A) [3]. O score é decisão automatizada, e o art. 20 da LGPD trata da revisão dessas decisões. O art. 20 dá ao titular o direito de pedir a revisão de decisão tomada unicamente por tratamento automatizado, incluída a que define o perfil de crédito, e obriga o controlador a informar os critérios e os procedimentos, ressalvados os segredos comercial e industrial (§1) [1] 🔗. O texto vigente não exige que a revisão seja feita por pessoa natural 🔗. A ANPD tem a regulamentação do art. 20 na agenda regulatória, em andamento [12] 🔗.

<a name="artefatos-do-ddf-e-dado-pessoal"></a>
### 3.4 Artefatos do ddf e dado pessoal

Os artefatos do ddf são o conjunto de arquivos que o [ddf](https://github.com/ThiagoLimaC/ddf) gera ao ler um banco relacional (hoje, os dois PostgreSQL da source 1): a documentação em Markdown por tabela, o contexto em JSON e o projeto de testes do dbt. Esta seção fixa o critério para guardar esses artefatos no repositório. Ela trata do artefato, e não de quem o gera: o que a IA pode fazer durante o desenvolvimento está nos [limites da IA](./engineering-guidelines.md#limites-da-ia).

**Por que o critério existe.** O ddf mede, por coluna, o tipo, o percentual de nulo e de único, o mínimo, o máximo, o formato detectado e os valores frequentes, e grava o resultado literalmente nos artefatos. Um artefato gerado de uma base com dado pessoal real contém esse dado em claro (um CPF frequente, um intervalo de datas de nascimento), e o repositório não tem retenção, acesso por papel nem exclusão por titular ([seções 5 a 7](#5-política-de-retenção)) 🧭.

**O critério** tem duas condições, e as duas valem:

1. **Origem.** O artefato só entra no repositório se foi gerado de uma base sem dado pessoal real. No v1, é a base sintética do projeto, com semente fixa ([regra 1 das guidelines](./engineering-guidelines.md#regra-determinismo-idempotencia)). Um artefato gerado de um banco real fica fora do repositório, em armazenamento sujeito à [política de retenção](#5-política-de-retenção) e ao [acesso por papel](#7-acesso-por-papel), e o que o repositório guarda daquela source é o contrato escrito, sem medida.
2. **Conteúdo.** Mesmo de base sintética, o que o ddf mede se divide pelo risco de o mesmo artefato ser gerado, um dia, de uma base real:

| Conteúdo do artefato | Entra no repositório |
| --- | --- |
| nome de tabela e de coluna, tipo, chaves e relacionamentos | sim, é estrutura e não dado |
| percentual de nulo e de único, total de linhas | sim |
| mínimo e máximo | sim, exceto em coluna de data de nascimento e de renda, que são quase-identificadores |
| valores frequentes e formato detectado | só em coluna de domínio: o conjunto fechado de valores declarado no [contrato por source](./lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato), como o status. Nas demais colunas são omitidos |

**O formato detectado serve de sinal, e não de classificação.** Ele sugere a família de uma coluna nova, e quem declara se a coluna tem dado pessoal é o contrato. Um perfil medido em amostra confere o contrato, e não o define.

## 4. Mascaramento

<a name="identificador-substituto-e-mapeamento"></a>
### 4.1 Identificador substituto e tabela de mapeamento

O identificador substituto é um valor aleatório que representa o titular no conjunto reproduzido. Ele não tem relação matemática com o dado original. A tabela de mapeamento liga cada identificador substituto aos identificadores diretos do titular, que são o nome e o CPF, e fica em armazenamento de acesso restrito, fora do conjunto reproduzido. O contato (e-mail, telefone e endereço) não entra na tabela nem no pipeline: é descartado na borda de entrada e continua só nos sistemas de origem 🧭.

O substituto é gerado na borda de entrada e é o mesmo para o mesmo titular em todas as sources. A tabela resolve o CPF para o substituto, e é assim que as sources se juntam sem carregar o CPF.

Eliminar um titular significa eliminar a linha da tabela de mapeamento. Sem ela, o substituto não tem caminho de volta. Esse é o motivo de a política adotar o identificador aleatório com tabela e não um hash:

- **Hash simples do CPF** não protege. O CPF tem cerca de 10⁹ valores válidos (9 dígitos livres e 2 verificadores, cálculo do projeto 🧭). A Agência da União Europeia para a Cibersegurança (ENISA) mostra que o hash de um espaço de entrada pequeno cede a força bruta [14] 🔗.
- **Hash com chave (HMAC)** resiste à força bruta, mas quem tem a chave e um CPF recalcula o substituto. Como as sources de origem continuam com o CPF durante a retenção, o substituto continuaria sendo dado pessoal mesmo depois da exclusão 🧭. O HMAC só aparece na quarentena, como evidência de campo omitido, e nunca como identificador ([seção 4.4](#quarentena-registro-mascarado)).

Duas ressalvas valem para o desenho:

- O identificador só é irreversível depois da exclusão se nenhuma cópia da tabela de mapeamento ficar acessível, inclusive em backup ([seção 6.4](#64-quarentena-e-backup)).
- A eliminação do identificador não basta para anonimizar o conjunto. Um quase-identificador ainda pode reidentificar o titular, e a anonimização exige teste ([seção 4.5](#anonimizacao-como-resultado)).

A ANPD, no Estudo Preliminar de Anonimização e Pseudonimização (versão 1.0, dez/2023, submetido à consulta pública), trata a criptografia como técnica de pseudonimização e não como anonimização (nota do item 3.3, p. 22) [12]. A confirmar no PDF: números de página e seção vêm de leitura por resumo. A mesma nota ressalva que algoritmos de processamento unidirecional podem atender aos requisitos de anonimização, desde que os dados cifrados sejam úteis. A escolha deste documento é coerente com a leitura geral, porque o identificador substituto é aleatório e vem de uma tabela de mapeamento, e não de cifra. A porta de gerar e resolver o identificador substituto é descrito aqui, e a ferramenta que o cumpre é decisão de ADR.

### 4.2 Técnica por família de campo

| Família de campo | Técnica no conjunto reproduzido | Observação |
| --- | --- | --- |
| Identificação | substituída pelo identificador substituto. Data de nascimento em faixa etária | o identificador direto só existe na tabela de mapeamento |
| Contato e endereço | descartado na borda de entrada, fora do conjunto reproduzido. A região é derivada do endereço ou do CEP antes do descarte, quando a análise precisar | o contato do devedor continua nos sistemas de origem, como o de cobrança, fora do pipeline e da tabela de mapeamento |
| Renda e vínculo | renda em faixa. Ocupação e empregador fora, salvo necessidade registrada | generaliza o quase-identificador |
| Contrato, parcela e pagamento | valores e datas ficam, ligados só ao identificador substituto | sozinhos não identificam o titular, mas contam como quase-identificador em carteira pequena |
| Consulta e score de bureau | só os campos necessários à decisão e ao custo por contrato aprovado (K4) | ver [seção 4.3](#43-bureau) |
| Cobrança e acordo | acordo e retorno ligados ao identificador substituto | sem contato |
| Cessão e funding | contrato cedido ligado ao identificador substituto | |
| Lançamento contábil | ligado ao contrato, com o identificador substituto quando identifica o cliente | |

O mascaramento parcial (por exemplo, exibir só os últimos dígitos do CPF) vale só para exibição a quem tem acesso excepcional. Ele não substitui o identificador substituto, porque o dado completo continua na origem.

### 4.3 Bureau

O bureau é a source em que a minimização pesa mais ([contexto de negócio, seção 7.2](../intention/business-context.md#72-comportamento-das-sources-do-v1-), e [restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). A política tem três regras:

1. Guardam-se só os campos necessários à decisão de crédito e ao indicador K4 (custo de bureau por contrato aprovado). A lista exata é definida no contrato de dados da source 4 🧭.
2. O payload bruto da consulta existe só em memória, o tempo de validar o contrato e mascarar. Nada dele é gravado antes do mascaramento, e a quarentena recebe o registro já mascarado ([seção 4.4](#quarentena-registro-mascarado)).
3. O prazo de guarda do banco de dados do bureau (Código de Defesa do Consumidor, CDC, art. 43, §1; Lei nº 12.414/2011, art. 14) é obrigação do gestor desse banco, e não prazo de guarda interno da Zelo [3][8] 🔗.

<a name="quarentena-registro-mascarado"></a>
### 4.4 Quarentena

A quarentena guarda o registro já mascarado, a regra violada e a versão da regra. A ordem das etapas é contrato, mascaramento e qualidade. A violação de contrato aborta o lote. A violação de qualidade manda o registro para a quarentena, e o lote segue. Como o mascaramento vem antes da validação de qualidade, a quarentena nunca tem dado pessoal em claro. Isso torna coerentes a [regra 6](./engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda) e a [regra 12](./engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena) das guidelines 🧭.

**Campo omitido.** Quando o defeito está no próprio campo de identificação, o valor é retirado do registro, e no lugar fica só o motivo da rejeição. O exemplo é o CPF malformado. O formato do CPF é validado no mascaramento, que é a única etapa a lê-lo em claro, e um valor malformado não gera um substituto confiável. O registro vai então para a quarentena com o CPF omitido e sem substituto, e o resto do registro segue mascarado como nos demais casos 🧭.

**Evidência do defeito.** No lugar do valor omitido guarda-se também o HMAC dele, só como evidência de que o campo existia com defeito. O HMAC permite reconhecer que dois registros trouxeram o mesmo valor ruim sem guardar o valor. Ele nunca é identificador substituto, nunca serve de junção e nunca vai para log. É eliminado no fechamento do mês ou no reprocessamento, o que vier primeiro, e fica fora da soma de verificação do mês fechado ([seção 4.5 das guidelines](./engineering-guidelines.md#reprodutibilidade-mes-fechado)). O mês fechado guarda só o campo omitido e o motivo. O teto em dias do HMAC é parâmetro de implementação ([seção 9, ponto 17](#pontos-em-aberto)) 🧭.

**Reprocessamento.** Depende do tipo de defeito. O registro com defeito de qualidade reprocessa a partir do próprio registro mascarado na quarentena. O registro com campo omitido não se reconstrói, porque o valor original não existe mais no pipeline: refaz-se a extração da source. No bureau, a consulta é paga de novo (K4) 🧭.

**Exclusão por titular.** Como o valor é malformado, a tabela de mapeamento não tem linha para ele, e o alcance da exclusão por titular sobre esse caso é ponto em aberto ([seção 9, ponto 19](#pontos-em-aberto)).

A quarentena continua entrando no que se reproduz no mês fechado ([seção 4.5 das guidelines](./engineering-guidelines.md#reprodutibilidade-mes-fechado)). A eliminação por titular a alcança pela mesma tabela de mapeamento. A ordem das etapas é requisito para o design de alto nível (HLD), que a cumpre na [carga diária](./system-design-hld.md#51-carga-diária).

<a name="anonimizacao-como-resultado"></a>
### 4.5 Anonimização como resultado

Mascarar não é anonimizar. A anonimização é o resultado de um processo que exige teste de reidentificação, porque safras ou parceiros pequenos ainda reidentificam por combinação de quase-identificadores. O Instituto Nacional de Padrões e Tecnologia dos Estados Unidos (NIST) descreve técnicas e a governança de desidentificação [15], e o Estudo Preliminar da ANPD afirma que não há técnica de anonimização com eficácia plena (item 61 da p. 18) [12]. A confirmar no PDF. O método do teste e o limite de tamanho de grupo ficam para o design de testes (seção 9).

## 5. Política de retenção

### 5.1 Não existe prazo único de guarda de crédito

Não existe um prazo único de guarda "de crédito". A retenção de cada dado resulta da combinação de obrigações concretas, e o prazo efetivo é o maior entre as obrigações que o alcançam. As duas que mais pesam são:

- **10 anos para os registros de conhecimento do cliente (KYC) e de operação**, pela Circular BCB nº 3.978/2020 [4] 🔗. É a norma específica de prevenção à lavagem de dinheiro e ao financiamento do terrorismo (PLD-FT), mais rígida que o piso de 5 anos da Lei nº 9.613/1998 [5];
- **Documentos contábeis e fiscais: até a prescrição dos créditos tributários**, pelo parágrafo único do art. 195 do Código Tributário Nacional (CTN) [22] 🔗. O CTN não fixa número de anos para a guarda. Os prazos de decadência (art. 173) e de prescrição (art. 174) são de 5 anos cada, e a guarda pode passar disso ([seção 5.2](#prazos-por-classe-de-dado)).

O contexto de negócio chega à mesma conclusão sobre a ausência de prazo único ([seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). Sua seção 12 remete a este documento para o alcance exato dos 10 anos, que cobrem também os registros de operação ([ponto 3 da seção 9](#pontos-em-aberto)).

<a name="prazos-por-classe-de-dado"></a>
### 5.2 Prazos por classe de dado

| Classe de dado | Prazo mínimo | Norma | O que cobre | Situação |
| --- | --- | --- | --- | --- |
| <a name="retencao-kyc"></a>Conhecimento do cliente (KYC) | 10 anos, do primeiro dia do ano seguinte ao término do relacionamento | Circular BCB nº 3.978/2020, art. 67, I [4] | informações coletadas para conhecer o cliente (arts. 13, 16 e 18) | 🔗 texto consolidado lido |
| <a name="retencao-registro-operacao"></a>Registros de operação, pagamento e recebimento | 10 anos, do primeiro dia do ano seguinte ao da operação | Circular BCB nº 3.978/2020, art. 67, III, e arts. 28, 30 e 33 [4] | o registro mínimo de cada operação (art. 28, parágrafo 1): tipo, valor, data, nome e CPF ou CNPJ de titular e beneficiário, e canal. Nos pagamentos, recebimentos e transferências (art. 30, parágrafo 3): nome e CPF ou CNPJ do remetente e do recebedor, códigos das instituições no sistema de liquidação e números das dependências e das contas. Em espécie acima de R$ 2.000 (art. 33): nome e CPF do portador dos recursos. Cobre o registro, não o contrato inteiro | 🔗 texto consolidado lido. Não há valor de corte para registrar ([ponto 4 da seção 9](#pontos-em-aberto)): o valor de R$ 2.000 do art. 33 só acrescenta o portador dos recursos. Campos classificados na nota abaixo da tabela |
| <a name="retencao-documentos-contabeis-fiscais"></a>Documentos contábeis e fiscais | sem número fixo: até a prescrição dos créditos tributários. Cada prazo do CTN é de 5 anos | CTN, arts. 173, 174 e 195, parágrafo único [22] | os livros obrigatórios de escrituração comercial e fiscal e os comprovantes dos lançamentos | 🔗 texto oficial lido. Os 5 anos de cada prazo são referência, e não teto: o prazo de guarda pode passar de 5 anos, porque a decadência e a prescrição se encadeiam e a prescrição pode ser interrompida (art. 174, na redação vigente) 🧭. O prazo a adotar pela Zelo fica a validar com Compliance e a Contabilidade ([seção 9](#pontos-em-aberto)) |
| <a name="retencao-trilha-res-cmn-4966"></a>Trilha, critérios e histórico de risco de crédito e provisão | mínimo de 5 anos no inciso I, ou mais por determinação legal ou regulamentar. O inciso III exige os dados históricos dos últimos 5 anos, no mínimo. O inciso II não traz número de anos | Res. CMN 4.966, art. 68, I a III [6] | critérios de modelo de negócio, classificação e registro contábil, e dados históricos de risco, provisão e recuperação. Sustenta a reprodutibilidade de mês fechado ([US3](../intention/user-stories.md)) | 🔗 texto oficial do BCB lido. A SCD não é citada pelo nome e não está entre as excluídas (art. 1, §1, I). A aplicação a ela é leitura do texto 🧭 |
| <a name="retencao-camada-bruta"></a>Camada bruta (Parquet já mascarado) | mínimo de 5 anos 🧭 | Posição do projeto, por inferência da Res. CMN 4.966, art. 68 [6]. Nenhuma norma fixa o prazo da camada bruta | o dado bruto já mascarado, guardado sem reescrita. Sustenta a reexecução de um mês fechado ([US3](../intention/user-stories.md)), porque o mês só se reproduz enquanto a camada de onde ele saiu continua disponível. O payload da consulta não entra: ele existe só em memória até o mascaramento ([seção 2](#2-princípios)) | decisão do projeto 🧭, a validar com Compliance ([ponto 24 da seção 9](#pontos-em-aberto)) |
| Autorização de consulta ao Sistema de Informações de Crédito (SCR) | 5 anos, da última consulta | Res. CMN 5.037/2022, art. 12, §3 e §4 [9] | a autorização do cliente para a consulta e o documento de manifestação de interesse. Outras guardas de 5 anos do mesmo normativo (procuração, art. 11, §5; comunicação prévia, art. 13, §3, que conta da emissão) não foram avaliadas quanto ao encaixe no pipeline | 🔗 texto oficial do BCB lido. A SCD está no alcance, de forma expressa (art. 4, XX) |
| Contrato de crédito e seus atributos | prazo provisório de 10 anos 🧭 | Código Civil, arts. 205 e 206, §5, I [7]. Base: LGPD, art. 7, VI [1] | dados do contrato necessários à defesa em prazo prescricional | ponto em aberto ([seção 9](#pontos-em-aberto)). Nenhuma norma do Banco Central do Brasil (BCB) ou do CMN que fixe a guarda do contrato em si foi encontrada |
| Registro de incidente e trilha de acesso | mínimo de 5 anos | Res. CD/ANPD nº 15/2024, art. 10 [10], para o registro de incidente. Para a trilha de acesso, posição do projeto 🧭, alinhada a esse piso e ao art. 23, VIII, da Res. CMN 4.893 [21] | o registro do incidente de segurança, inclusive do não comunicado, e a trilha de quem acessou dado pessoal. O art. 10 ressalva as obrigações adicionais que exijam prazo maior | art. 10 conferido em dois espelhos secundários que coincidem. O texto do DOU não abriu para leitura ([seção 9](#pontos-em-aberto)) |
| Log operacional | não fixado | | | ponto em aberto ([seção 8.3](#retencao-de-log)) |

Notas sobre a tabela:

- O prazo de 10 anos do art. 67 vale para os registros e as informações listados. Ele não faz do contrato inteiro um documento de 10 anos.
- Os campos do registro de operação (arts. 28, 30, parágrafo 3, e 33) são identificador direto, nas categorias da [seção 3.1](#31-categorias): pessoal para nome, CPF e CNPJ, e financeiro para instituição, dependência e conta, que ligam o titular a uma conta. Ficam só na origem. O pipeline v1 não os ingere nem replica o registro de 10 anos, e a guarda cabe a quem o mantém na origem 🧭.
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
3. **Fim do último prazo aplicável.** Os identificadores diretos e a linha da tabela de mapeamento são eliminados. Os valores dos meses fechados não são eliminados: ficam desvinculados do titular. Se o conjunto passar no teste de reidentificação ([seção 4.5](#anonimizacao-como-resultado)), ele é considerado anonimizado. Se não passar, o que reidentifica é generalizado, ou fica em bloqueio até o fim do prazo da Res. CMN 4.966 ([seção 5.2](#prazos-por-classe-de-dado)).

### 5.5 Donos dos prazos copiados

Os prazos abaixo aparecem em outros documentos. O dono de cada um é a linha da [tabela da seção 5.2](#prazos-por-classe-de-dado) indicada na segunda coluna. Só os documentos da terceira coluna repetem o valor, sempre ao lado do link para essa linha, e os demais apontam para o dono sem repetir o número (regra da [política de referências cruzadas](../referencias-cruzadas.md#4-dono-do-fato)).

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Camada bruta guardada por pelo menos 5 anos | [linha da camada bruta](#retencao-camada-bruta) | [HLD](./system-design-hld.md), [documento de infraestrutura](./infrastructure-design.md), e as ADRs [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) e [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md), com o valor da data da decisão |
| Mês fechado guardado por 5 anos | [linha da trilha da Res. CMN 4.966](#retencao-trilha-res-cmn-4966) | [documento de infraestrutura](./infrastructure-design.md) e [ADR 0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md), com o valor da data da decisão |
| Registros de conhecimento do cliente e de operação guardados por 10 anos | [linha do KYC](#retencao-kyc) e [linha do registro de operação](#retencao-registro-operacao) | [contexto de negócio](../intention/business-context.md), [normas](../normas.md) e [glossário](../glossario.md) |
| Documentos contábeis e fiscais guardados até a prescrição, com prazos de 5 anos no CTN | [linha dos documentos contábeis e fiscais](#retencao-documentos-contabeis-fiscais) | [contexto de negócio](../intention/business-context.md), [normas](../normas.md) e [glossário](../glossario.md) |

## 6. Direito de exclusão

### 6.1 Enquadramento do pedido

O direito do art. 18, VI, da LGPD é a eliminação dos dados tratados **com consentimento**, ressalvadas as hipóteses do art. 16 [1] 🔗. Os dados de contrato e de crédito da Zelo são tratados por outras bases (art. 7, II, V, IX e X). Um pedido de exclusão desses dados entra então por duas vias:

- o art. 18, IV: anonimização, bloqueio ou eliminação de dado desnecessário, excessivo ou tratado em desconformidade;
- o fim da finalidade do tratamento (art. 15, I).

O art. 16 autoriza conservar o dado após o fim do tratamento nas hipóteses dos incisos I a IV. A que sustenta a guarda regulatória é a do inciso I: cumprimento de obrigação legal ou regulatória [1] 🔗. O exercício regular de direitos não está no art. 16. A retenção para a defesa em prazo prescricional se apoia no art. 7, VI, e nos arts. 6 e 15.

### 6.2 Fluxo

1. **Receber o pedido** pelo canal do DPO e registrar a data. A confirmação e o acesso em formato simplificado são imediatos, e a declaração completa sai em até 15 dias (art. 19) [1] 🔗. O prazo de eliminação será fixado em regulamento da ANPD, ainda não publicado ([seção 9](#pontos-em-aberto)).
2. **Localizar o titular.** A tabela de mapeamento resolve o titular para o identificador substituto. Com ele, procura-se o dado nas sources, no conjunto reproduzido, na quarentena e nas tabelas de apoio.
3. **Classificar cada dado do titular** pela tabela de retenção ([seção 5.2](#prazos-por-classe-de-dado)): retido por obrigação, retido para a defesa de direitos ou eliminável. O fluxo cobre o pipeline. A propagação para os sistemas de origem (core, cobrança e contabilidade) cabe aos responsáveis por esses sistemas e fica em aberto ([seção 9](#pontos-em-aberto)).
4. **Caso retido por obrigação legal (art. 16, I).** Aplica-se o bloqueio ao que está retido: os identificadores diretos retidos ficam só na tabela de mapeamento, em bloqueio. A linha da tabela permanece até o fim da última obrigação aplicável. O identificador substituto do titular sai das análises novas (rentabilidade por cliente, safra e parceiro). Ele permanece só onde a obrigação exige: nos meses já fechados e na trilha da Res. CMN 4.966 🧭. O DPO responde ao titular indicando o que foi retido, a obrigação (a norma) e até quando. Quando o prazo termina, o ciclo da [seção 5.4](#54-ciclo-de-vida-do-dado) elimina o dado.
5. **Caso retido para a defesa de direitos (art. 7, VI).** O contrato de crédito e os atributos necessários à defesa em prazo prescricional ficam retidos pelo prazo provisório de 10 anos ([seção 5.2](#prazos-por-classe-de-dado)) 🧭. Aplica-se o bloqueio: a guarda continua sem uso, e a linha da tabela de mapeamento permanece até o fim do prazo. O identificador substituto sai das análises novas, como no passo 4. A base não é o art. 16, I, e sim o art. 7, VI, com os arts. 6 e 15 ([seção 6.1](#61-enquadramento-do-pedido)). O DPO informa o titular do fundamento, do que foi retido e até quando. O prazo e a aplicação a cada pedido ficam a validar com Compliance ([seção 9](#pontos-em-aberto)).
6. **Caso eliminável.** Eliminam-se da tabela de mapeamento os identificadores diretos (nome e CPF) que nenhuma obrigação nem a defesa retêm. Se o titular não tem nenhum dado retido, elimina-se a linha inteira, e o identificador substituto fica sem caminho de volta. Se há dado retido (passo 4 ou 5), o substituto continua ligado à linha, em bloqueio, até o fim do prazo. Os valores dos meses fechados não são eliminados, só desvinculados do titular.
7. **Compartilhamento.** Informam-se de imediato os agentes com quem houve uso compartilhado (art. 18, §6) [1] 🔗: parceiros, assessoria de cobrança e fundo cessionário.
8. **Registro.** Registra-se a execução na trilha de acesso, só com o identificador substituto, e comunica-se o titular.

### 6.3 Mês fechado

O mês fechado reproduz com valores e identificador substituto. Eliminar um titular remove só o elo com o substituto, e os valores do mês permanecem. A soma e a contagem por unidade de consistência não mudam, e o teste de reprodutibilidade ([seção 4.5 das guidelines](./engineering-guidelines.md#reprodutibilidade-mes-fechado)) continua válido. A correção de um registro da quarentena depois do fechamento segue como revisão nova do mês ([seção 2.3, item 7, das guidelines](./engineering-guidelines.md#limite-rejeitados-correcao-quarentena-mes-fechado)) e não conflita com a exclusão.

### 6.4 Quarentena e backup

- **Quarentena.** O registro já está mascarado ([seção 4.4](#quarentena-registro-mascarado)). A eliminação do titular a alcança pela tabela de mapeamento.
- **Backup.** Elimina-se o dado na produção de imediato. O backup pode persistir até ser sobrescrito, desde que o dado fique fora de uso e o titular seja informado do prazo. Essa é a orientação do regulador britânico, o Information Commissioner's Office (ICO) [13] 🔗. A ANPD não tem orientação equivalente ([seção 9](#pontos-em-aberto)).
- **Backup da tabela de mapeamento.** O backup dessa tabela expira em prazo definido, e uma restauração reaplica o registro de eliminações feitas desde a cópia 🧭. Sem isso, a restauração devolveria o elo que a exclusão removeu.

## 7. Acesso por papel

### 7.1 Níveis de acesso

Os níveis são convenção interna do projeto 🧭.

| Nível | Define | O que o titular do acesso vê |
| --- | --- | --- |
| N0 | agregado, sem dado pessoal | rentabilidade por safra, produto ou parceiro, em agregado |
| N1 | pseudonimizado | dado por contrato, ligado ao identificador substituto, com quase-identificadores generalizados |
| N2 | caso do N3 com finalidade fixa: exclusão | a tabela de mapeamento (nome e CPF), só para executar o fluxo de exclusão ([seção 6.2](#62-fluxo)). Herda os controles do N3 ([seção 7.3](#73-acesso-excepcional)) |
| N3 | acesso excepcional | dado em claro, com justificativa, segundo aprovador, janela curta e trilha |

Na camada de consumo, o N0 e o N1 viram dois marts, um esquema por nível, e o N0 é derivado do N1. A convenção, o teste de soma e o consumo em Power BI e Excel estão na [ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), e a permissão de cada nível é por esquema do motor. O N2 e o N3 não têm mart: o acesso em claro é pela tabela de mapeamento, na forma da [seção 7.3](#73-acesso-excepcional).

### 7.2 Matriz de papéis

A matriz cobre os sete papéis da seção 6 do contexto de negócio e a identidade de serviço da ingestão, que não é papel humano. Nenhum papel humano tem N2 permanente.

| Papel | Nível permanente | Acesso excepcional (N3) | Justificativa |
| --- | --- | --- | --- |
| CFO | N0 | não | decide sobre a rentabilidade do mês, em agregado ([US1](../intention/user-stories.md)) |
| Diretoria de Crédito e Risco | N1 | não | ajusta limite e política por safra e produto (US4, US6) |
| Controladoria | N1 | não prevista para si. Aprova o N3 dos demais papéis | a conciliação e a reconstrução de mês fechado usam valores e identificador substituto (US2, US3) |
| Parcerias | N0 | não | rentabilidade por parceiro e por mês (US5) |
| Compliance e DPO | N0, mais dicionário, política e trilha de acesso | não | audita a trilha e não acessa o dado em claro, para preservar a independência do encarregado 🧭 |
| Cobrança | N1 | não | custo de cobrança por real recuperado (US9). O contato do devedor não entra no pipeline e fica nos sistemas de cobrança |
| Time de dados | N1 | sim, para incidente e depuração, com aprovação da Controladoria por pedido. O N2, para a exclusão, segue a mesma aprovação | opera o pipeline e, em incidente, pode precisar do dado em claro |
| Identidade de serviço da ingestão | fora de N0 a N3 | não | só resolve o CPF para o identificador substituto e cria linha na tabela de mapeamento, na borda de entrada. Não lê em lote nem exporta. Cada uso entra na trilha ([seção 7.4](#74-trilha)) 🧭 |

O N2 é o N3 com finalidade fixa, a exclusão. O engenheiro de dados o executa, com escopo apenas na tabela de mapeamento, e a Controladoria o aprova por pedido, como em qualquer N3 🧭. A Controladoria aprova por ser independente da operação do pipeline 🧭. O DPO audita a trilha e não executa nem aprova acesso, para preservar a independência do encarregado 🧭. A identidade de serviço da ingestão tem escopo próprio, só de resolver e criar, e a trilha registra cada uso 🧭. A validação final dessa divisão é de Compliance ([seção 9](#pontos-em-aberto)).

### 7.3 Acesso excepcional

O N3 exige:

1. justificativa registrada antes do acesso;
2. a aprovação da Controladoria por pedido, distinta de quem solicita;
3. janela curta, aberta por execução, de duração definida na implementação 🧭;
4. trilha de quem acessou, quando, qual identificador substituto e para qual finalidade, sem o valor do dado;
5. revisão periódica da trilha, porque o acesso excepcional vira regra se ninguém o revisa.

O N2 cumpre os mesmos cinco itens. A finalidade (exclusão) e o escopo (tabela de mapeamento) já vêm fixados, e o registro do pedido do titular ([seção 6.2](#62-fluxo), passo 1) serve de justificativa 🧭.

### 7.4 Trilha

A trilha registra identificador substituto, nunca o valor do dado. Seu piso de retenção é de 5 anos ([seção 5.2](#prazos-por-classe-de-dado)). O DPO tem acesso de leitura a ela.

### 7.5 Modelo adotado

O modelo é controle de acesso por papel (RBAC), com mascaramento por coluna como padrão e acesso excepcional auditado 🧭. O padrão do NIST para RBAC é o INCITS 359 [16]. O controle por atributos (ABAC, NIST SP 800-162) [17] foi descartado. O NIST o descreve como fácil de configurar e complexo de gerenciar. A equipe de um engenheiro de dados mais o time atual ([restrição 5 do contexto de negócio](../intention/business-context.md#restricao-operavel-por-um-engenheiro)) tem pouco espaço para testar e auditar políticas por atributo.

A LGPD exige medidas de segurança aptas a proteger de acesso não autorizado (art. 46) e a demonstração de medidas eficazes (art. 6, VII e X) [1] 🔗.

## 8. Segredos, credenciais e logs

### 8.1 Segredos e credenciais

1. Nenhum segredo entra no repositório. A varredura de segredo é gate de merge ([seção 5.2 das guidelines](./engineering-guidelines.md#gates)).
2. As credenciais têm acesso mínimo e, quando possível, vida curta com rotação automática. Cada acesso a um segredo é registrado (quem, quando e de onde) [18] 🔗.
3. A credencial chega à execução por injeção do ambiente, a partir de um gerenciador de segredos. A ferramenta é o AWS Secrets Manager ([ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)). A injeção por variável de ambiente só é aceitável se a origem for esse gerenciador [20].
4. Em caso de vazamento, revoga-se a credencial e remove-se o segredo do histórico do repositório e dos logs [18] 🔗.
5. A CI acessa a AWS por OIDC, assumindo um papel de vida curta, sem chave guardada no repositório nem na CI. O papel de cada ambiente é restrito por recurso e por prefixo, e o de produção só é assumido depois da aprovação do desenvolvedor ([documento de infraestrutura, deploy e promoção](./infrastructure-design.md#deploy-e-promocao)) 🧭.
6. A credencial da extração da source 1 é um usuário somente leitura, com a senha no gerenciador de segredos, e a rede só a deixa alcançar a réplica de leitura, nunca o banco primário ([documento de infraestrutura, credencial da extração](./infrastructure-design.md#credencial-da-extracao)) 🧭.
7. Quem entrega arquivo das sources 5, 7 e 8 grava com um papel restrito ao prefixo da sua source no bucket de entrada, sem acesso a outro prefixo nem à camada bruta ([documento de infraestrutura, chegada dos arquivos](./infrastructure-design.md#bucket-de-entrada)).
8. O workgroup de produção do Redshift Serverless é público, com lista de permissão para o Power BI Service, exige conexão com SSL e dá ao Power BI um usuário que lê só os marts ([documento de infraestrutura, Power BI](./infrastructure-design.md#power-bi-workgroup-publico)) 🧭.

### 8.2 Logs

1. O log registra só metadados: instante, nome da etapa, id da execução, contagem e código de erro ([regra 16 das guidelines](./engineering-guidelines.md#regra-log-estruturado)).
2. O log nunca registra o valor de um campo pessoal, inclusive em mensagem de exceção e em amostra de linha com erro ([regra 17 das guidelines](./engineering-guidelines.md#regra-log-sem-dado-pessoal)) [19] 🔗. Usa-se o identificador substituto, a contagem ou o código de erro. O HMAC da quarentena ([seção 4.4](#quarentena-registro-mascarado)) também não vai para o log.
3. Um filtro de saneamento na camada de log, que mascara padrões como o de CPF, é rede de segurança. Ele falha diante de um formato novo e não substitui o item 2 desta lista 🧭.
4. O teste de log sem dado pessoal bloqueia o merge ([seção 5.2 das guidelines](./engineering-guidelines.md#gates)).

<a name="retencao-de-log"></a>
### 8.3 Retenção de log

- A trilha de acesso e o registro de incidente têm piso de 5 anos ([seção 5.2](#prazos-por-classe-de-dado)).
- O log operacional não tem prazo fixado. A Resolução CMN nº 4.893/2021, com a redação da Resolução CMN nº 5.274/2025, exige que os mecanismos de rastreabilidade incluam trilhas de auditoria do processamento fim a fim, com geração de logs, a definição do tempo de retenção conforme o tipo de processamento e a retenção segura das trilhas (art. 3, §7, I a III). Ela não fixa número de anos para log [21] 🔗.
- O art. 23, VIII, da mesma resolução fixa 5 anos para os dados, registros e informações dos mecanismos de acompanhamento e de controle do art. 21. Se o log for a evidência desses mecanismos, o prazo de 5 anos o alcança 🧭.
- A Res. CMN 5.274 altera a 4.893, que segue em vigor, e fixou o prazo de adequação em 1º de março de 2026 [21] 🔗.
- O prazo do log operacional fica para a issue de observabilidade, e a [regra 17 das guidelines](./engineering-guidelines.md#regra-log-sem-dado-pessoal) já reduz o risco desse log ([seção 9](#pontos-em-aberto)).

### 8.4 Incidente de segurança

Um incidente de segurança com risco ou dano relevante ao titular deve ser comunicado à ANPD e ao titular. O prazo é de 3 dias úteis do conhecimento, e dado financeiro está entre os critérios de risco relevante (Res. CD/ANPD nº 15/2024, arts. 5, 6 e 9) [10]. O art. 6 ressalva a existência de prazo de comunicação previsto em legislação específica. A comunicação ao titular segue no mesmo prazo de 3 dias úteis (art. 9). O texto foi conferido em dois espelhos secundários que coincidem, e o texto do DOU não abriu para leitura [10]. A Res. CMN 4.893 exige comunicação tempestiva ao BCB do incidente relevante que configure situação de crise (art. 20, III) e não fixa prazo numérico. A 5.274, que a altera, também não fixa. Sem prazo numérico nessas duas normas, o prazo de 3 dias úteis da ANPD é o único encontrado 🧭. A leitura do art. 20 foi feita em cópia não oficial do texto original, e a conferência no portal do BCB fica a confirmar ([seção 9](#pontos-em-aberto)) [21]. Identificador substituto e dado ininteligível atenuam a gravidade (LGPD, art. 48, §3) [1] 🔗.

<a name="pontos-em-aberto"></a>
## 9. Pontos em aberto e sujeitos a revisão

Os pontos estão em duas tabelas: os decididos pelo projeto, alguns ainda a validar, e os abertos. A numeração é única nas duas e estável: um ponto nunca é renumerado, e o ponto novo recebe o próximo número livre, para que as remissões de outras seções e de outros documentos continuem valendo. Em 02/10/2026 foram conferidos no texto oficial os pontos que dependiam só de fonte. Os que dependem de Compliance, de contrato, de outra issue ou de regulamento ainda inexistente seguem abertos. Nenhum foi resolvido por suposição.

### 9.1 Decididos e confirmados

| # | Ponto | Decisão |
| --- | --- | --- |
| 1 | Prazo de guarda do contrato de crédito em si | prazo provisório de 10 anos ([seção 5.2](#prazos-por-classe-de-dado)), posição conservadora 🧭 confirmada pelo desenvolvedor. Nenhuma norma do BCB ou do CMN que fixe a guarda do contrato foi encontrada. A validar com Compliance |
| 3 | Divergência com o contexto de negócio | a [seção 12 do contexto](../intention/business-context.md#restricoes-negocio-inegociaveis) trata os 10 anos como prazo de KYC e de PLD-FT, e a [seção 13](../intention/business-context.md#13-fontes) acrescenta o conhecimento de funcionários e parceiros. O art. 67 da Circular BCB nº 3.978/2020 cobre também os registros de operação (inciso III). O contexto marca o prazo de 5 anos do CTN como pesquisado (🔗). O texto oficial do CTN, lido em 02/10/2026, não fixa 5 anos para a guarda (art. 195, parágrafo único), e a frase do contexto estava imprecisa. A frase foi ajustada no contexto (seção 12 e nota de fontes), que também ganhou o alcance exato dos 10 anos, com remissão a este documento. A marca 🔗 do CTN no contexto foi mantida, porque agora há fonte oficial lida |
| 4 | Valor de corte dos registros de pagamento e transferência | **confirmado em 02/10/2026.** Não há valor de corte: o art. 28 exige registrar todas as operações, e os arts. 29 e 30 não trazem valor mínimo. O valor de R$ 2.000 do art. 33 se refere a recursos em espécie e só acrescenta ao registro o nome e o CPF do portador dos recursos [4] 🔗 |
| 9 | Execução da exclusão e aprovação do acesso excepcional | decidido 🧭 ([seção 7.2](#72-matriz-de-papéis)): o engenheiro de dados executa o N2, que é o N3 com finalidade fixa, e a Controladoria aprova cada pedido de N2 e de N3. A validar com Compliance |
| 14 | Lista de campos necessários do bureau e contrato por coluna | decidido 🧭 ([contrato por source](./lld/sources/contrato-por-source.md#contrato-por-source-colunas)): cada source tem um contrato com as colunas que o pipeline exige, e o da source 4 é a lista fechada do que fica do bureau. As colunas de cada source estão no [dicionário](./lld/sources/dicionario-das-sources.md#forma-do-dicionario), e a da source 4 é a lista fechada do que fica do bureau ([dicionário de consultas](./lld/sources/dicionario-das-sources.md#dicionario-source-4-consultas)) |
| 20 | Uso analítico do dado pseudonimizado de titular com pedido parcialmente retido | decidido 🧭 ([seção 6.2](#62-fluxo), passo 4): o substituto sai das análises novas e permanece só onde a obrigação exige. A validar com Compliance |
| 21 | Contato do devedor | decidido 🧭 (seções [4.1](#identificador-substituto-e-mapeamento) e [4.2](#42-técnica-por-família-de-campo)): descartado na borda de entrada e mantido só nos sistemas de origem. A tabela de mapeamento guarda só nome e CPF |
| 22 | Uso do HMAC | decidido 🧭 ([seção 4.4](#quarentena-registro-mascarado)): só como evidência de campo omitido na quarentena, eliminado no fechamento do mês ou no reprocessamento. Nunca é identificador, junção nem log. Segue descartado como identificador substituto ([seção 4.1](#identificador-substituto-e-mapeamento)) |
| 23 | Guarda do registro de operação de 10 anos | decidido 🧭 ([seção 5.2](#prazos-por-classe-de-dado)): a guarda cabe à origem, e o pipeline v1 não replica o registro dos arts. 28, 30 e 33 da Circular. A validar com Compliance |
| 24 | Prazo de guarda da camada bruta | mínimo de 5 anos ([seção 5.2](#retencao-camada-bruta)), posição do projeto 🧭 confirmada pelo desenvolvedor. Nenhuma norma fixa o prazo da camada bruta. A inferência vem do art. 68 da Res. CMN 4.966, porque reproduzir o mês fechado exige a camada. O custo de armazenamento da camada depende do prazo. A validar com Compliance |

### 9.2 Abertos

| # | Ponto | Situação | Dono | Gatilho |
| --- | --- | --- | --- | --- |
| 2 | Prazo efetivo de guarda dos documentos contábeis e fiscais | o texto oficial do CTN foi lido ([seção 5.2](#prazos-por-classe-de-dado)): não fixa número de anos, e a guarda vai até a prescrição dos créditos tributários. O prazo a adotar depende de Compliance e da Contabilidade, e a tabela da [seção 5.2](#prazos-por-classe-de-dado) muda se a conclusão for outra | Compliance e Contabilidade | Compliance fixar o prazo de guarda dos documentos contábeis e fiscais |
| 5 | Aplicação da Circular BCB nº 3.978/2020 à SCD | o art. 1 foi relido no texto oficial: o alcance é "instituições autorizadas a funcionar pelo Banco Central do Brasil", e a SCD não aparece pelo nome em nenhum ponto da Circular. A leitura de que a SCD entra pela autorização é do projeto 🧭. Confirmar com Compliance | Compliance | Compliance confirmar a leitura de que a SCD entra pela autorização |
| 6 | Aplicação de normas do CMN e da ANPD à SCD | as Res. CMN 5.037, 4.966 e 4.893 (esta com a alteração da 5.274) foram conferidas no texto oficial do BCB em 02/10/2026 🔗: a 5.037 cita a SCD (art. 4, XX), e a 4.966 e a 4.893 valem para as instituições autorizadas pelo BCB sem excluir a SCD. A 4.893 segue em vigor. Falta Compliance confirmar a aplicação à SCD. A Res. CD/ANPD nº 15/2024 só foi lida em espelhos secundários, porque o DOU não abriu. A 4.893 e a 5.274 não fixam prazo numérico para comunicação de incidente ao BCB ([seção 8.4](#84-incidente-de-segurança)), e a conferência do art. 20 da 4.893 no portal do BCB fica a confirmar | Compliance | Compliance confirmar a aplicação à SCD, ou o DOU abrir para leitura da Res. CD/ANPD nº 15/2024 |
| 7 | Papéis de controlador e operador | parceiros de originação, bureau, assessoria de cobrança e fundo cessionário. Dependem de contrato, e não do rótulo | Compliance | os contratos com parceiros, bureau, assessoria e fundo existirem |
| 8 | Base legal por source | a [seção 3.2](#32-campos-pessoais-por-source) é proposta 🧭. A avaliação do legítimo interesse (art. 7, IX) deve ser documentada, e a validação cabe a Compliance. Lidos em 02/10/2026 🔗: o art. 18, §2, permite a oposição ao tratamento com dispensa de consentimento só em caso de descumprimento da LGPD, e o art. 20 está resumido na [seção 3.3](#33-dado-sensível-e-dado-excessivo) | Compliance | Compliance validar a base legal por source da seção 3.2 |
| 10 | Backup e eliminação | não há orientação da ANPD. A referência é a do ICO [13] | desenvolvedor | a ANPD publicar orientação sobre backup e eliminação |
| 11 | Regulamentos da ANPD em andamento | pela agenda regulatória da ANPD, atualizada em 25/09/2026 [12] 🔗: o regulamento de direitos dos titulares e eliminação está em elaboração interna, sem consulta feita. O guia de anonimização e pseudonimização está em andamento, sem versão final. Os padrões técnicos mínimos de segurança (art. 46, §1) estão em elaboração. O art. 18, §5, remete os prazos de atendimento a regulamento que ainda não existe. A Lei nº 15.352/2026, em vigor desde 25/02/2026, transformou a ANPD em agência reguladora, alterou na LGPD o art. 5, VIII e XIX, e acrescentou o art. 55-A [23]. Os arts. 7, 11, 15, 16, 18, 19, 20 e 46 a 49 não têm marca de alteração no texto do Planalto. O texto da Lei foi lido só em resumo. O documento mantém a sigla ANPD. Segue aberto até a publicação dos regulamentos | desenvolvedor | a ANPD publicar os regulamentos em andamento |
| 12 | Enquadramento como agente comum | premissa 🧭 da [seção 1.4](#14-premissas). Os arts. 3 e 4 da Res. CD/ANPD nº 2/2022 a apoiam 🔗, mas o art. 2, que define o agente de pequeno porte, não foi lido. Confirmar com Compliance | Compliance | Compliance confirmar o enquadramento, após ler o art. 2 da Res. CD/ANPD nº 2/2022 |
| 13 | Prazo do log operacional | a definir na issue de observabilidade | desenvolvedor | a issue de observabilidade abrir |
| 15 | Método do teste de reidentificação e limite de tamanho de grupo | a definir no design de testes | desenvolvedor | o design de testes começar |
| 16 | Definição de "término do relacionamento" com o cliente | interpretação do projeto ([seção 5.3](#53-termo-inicial)) 🧭, a confirmar com Compliance, porque decide quando o prazo do KYC começa | Compliance | Compliance confirmar a definição de "término do relacionamento" |
| 17 | Parâmetros de implementação | prazo de expiração do backup da tabela de mapeamento ([seção 6.4](#64-quarentena-e-backup)), duração da janela do acesso excepcional ([seção 7.3](#73-acesso-excepcional)) e teto em dias do HMAC da quarentena ([seção 4.4](#quarentena-registro-mascarado)). Dependem da ferramenta de backup, do fluxo de aprovação com a Controladoria e do calendário do fechamento, que ainda não existem | desenvolvedor | a ferramenta de backup, o fluxo de aprovação com a Controladoria e o calendário do fechamento existirem |
| 18 | Propagação da exclusão para os sistemas de origem | core, cobrança e contabilidade guardam o CPF e outros dados. Quem elimina ou bloqueia nesses sistemas fica a definir | Operações e Tecnologia | o core indicar quem elimina nos sistemas de origem |
| 19 | Exclusão por titular sobre registro com campo omitido | o campo foi omitido, e a tabela de mapeamento não tem linha para ele ([seção 4.4](#quarentena-registro-mascarado)). O alcance da exclusão por titular sobre esse registro fica a definir | desenvolvedor | chegar um pedido de exclusão sobre registro com campo omitido |
| 25 | Prazo de expiração do bucket de entrada | o arquivo cru das sources 5, 7 e 8 pode trazer coluna de identificação que o contrato não declara. A função a descarta em memória, e até lá ela fica em repouso no bucket de entrada, o que tensiona a regra de que o dado não declarado só existe em memória. O mecanismo está decidido: bucket separado da camada bruta, sem versionamento, com expiração por ciclo de vida ([ADR 0014](../decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md)), e a camada bruta só recebe o que passou pelo contrato ([ADR 0015](../decisions/0015-validar-o-dado-antes-da-camada-bruta.md)). Falta o número de dias, maior que D+4, e a base legal dessa guarda, que dependem de Compliance | Compliance | Compliance fixar o número de dias (maior que D+4) e a base legal da guarda |
| 26 | Login do Grafana | método de autenticação do painel por papel atrás do balanceador ([documento de infraestrutura](./infrastructure-design.md#acesso-grafana-airflow)). A Controladoria e o time de dados precisam entrar sem o console da nuvem | desenvolvedor | a implementação do painel de operação |
| 27 | Autenticação dos remetentes dos arquivos | usuário federado ou papel assumido, para cada área que grava no bucket de entrada, com vida curta quando possível (item 2 da [seção 8.1](#81-segredos-e-credenciais)) | desenvolvedor | a implementação do bucket de entrada, com as áreas remetentes definidas |
| 28 | Serviço de nuvem relevante (Res. CMN 4.893, art. 15) | Compliance precisa dizer se o serviço de nuvem é "relevante" e se a comunicação do art. 15 se aplica a uma contratação no Brasil ([ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md), [normas citadas](../normas.md)) | Compliance | Compliance dizer se o serviço de nuvem é "relevante" e se o art. 15 se aplica a uma contratação no Brasil |

**Gatilho de revisão.** Este documento é revisto em dois casos. O primeiro é a publicação, pela ANPD, do regulamento de eliminação e direitos do titular ou da versão final do guia de anonimização. O segundo é a validação, por Compliance, das bases legais e das premissas da [seção 1.4](#14-premissas).

## 10. Referências

Cada linha diz o que a fonte cobre e por que é confiável. As normas do BCB e do CMN foram lidas literalmente no texto oficial do portal do BCB, e o CTN, no Planalto, em 02/10/2026. Onde a linha diz "resumo" ou "espelho", a leitura foi indireta. Reconfira os artigos no texto oficial antes de citá-los literalmente.

1. Brasil, [Lei nº 13.709/2018 (LGPD)](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm): texto legal oficial do Planalto. Cobre as definições (art. 5), os princípios (art. 6), as bases legais (art. 7), anonimização (art. 12), eliminação e conservação (arts. 15 e 16), direitos do titular (arts. 18 e 19), revisão de decisão automatizada (art. 20), segurança (arts. 46 a 49). Os arts. 18, §2, e 20 foram relidos em 02/10/2026.
2. Brasil, [Lei Complementar nº 105/2001](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp105.htm): texto oficial. Cobre o sigilo das operações financeiras (art. 1) e as exceções (§3).
3. Brasil, [Lei nº 12.414/2011 (Cadastro Positivo)](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2011/lei/l12414.htm): texto oficial. Cobre a proibição de informação excessiva e sensível (art. 3, §3), o score (art. 7-A) e o prazo de 15 anos (art. 14).
4. Banco Central do Brasil, [Circular nº 3.978/2020, texto consolidado](https://normativos.bcb.gov.br/Lists/Normativos/Attachments/50905/Circ_3978_v6_P.pdf): norma do regulador, lida literalmente na versão com notas de alteração até a Resolução BCB nº 344/2023, e relida em 02/10/2026 (arts. 1, 28 a 37 e 67). Cobre o alcance (art. 1), o registro de operações (art. 28), o dossiê (art. 43, §2) e a guarda de 10 anos (art. 67).
5. Brasil, [Lei nº 9.613/1998](https://www.planalto.gov.br/ccivil_03/leis/l9613.htm): texto oficial. Cobre o piso de 5 anos para cadastros e registros (art. 10, §2).
6. Conselho Monetário Nacional, [Resolução CMN nº 4.966/2021](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=4966): texto vigente oficial do portal do BCB, lido literalmente em 02/10/2026 (versão 5, de 29/8/2025). Cobre o alcance (art. 1) e a guarda de critérios e de dados históricos de risco (art. 68).
7. Brasil, [Código Civil (Lei nº 10.406/2002)](https://www.planalto.gov.br/ccivil_03/leis/2002/l10406compilada.htm): texto oficial. Cobre a prescrição geral de 10 anos (art. 205) e a de 5 anos para cobrança de dívida líquida (art. 206, §5, I).
8. Brasil, [Código de Defesa do Consumidor (Lei nº 8.078/1990)](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm): texto oficial. Cobre o prazo de 5 anos da informação negativa (art. 43, §1).
9. Conselho Monetário Nacional, [Resolução CMN nº 5.037/2022](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=5037): texto vigente oficial do portal do BCB, lido literalmente em 02/10/2026. Cobre a SCD no alcance (art. 4, XX) e a guarda da autorização de consulta ao SCR (art. 12, §3 e §4).
10. Autoridade Nacional de Proteção de Dados, [Resolução CD/ANPD nº 15/2024](https://okai.com.br/documento/2024-04-26/resolucao-cd-anpd-n%C2%BA-15-de-24-de-abril-de-2024): lida em dois espelhos secundários que coincidem (esse e o [Legisweb](https://www.legisweb.com.br/legislacao/?id=458235)), porque o texto do [DOU](https://www.in.gov.br/en/web/dou/-/resolucao-cd/anpd-n-15-de-24-de-abril-de-2024-556243024) não abriu para leitura. A [página oficial da ANPD](https://www.gov.br/anpd/pt-br/canais_atendimento/agente-de-tratamento/comunicado-de-incidente-de-seguranca-cis) confirma o regulamento em vigor. Cobre a comunicação de incidente (arts. 5, 6, 9 e 10).
11. Autoridade Nacional de Proteção de Dados, [Resolução CD/ANPD nº 2/2022](https://www.gov.br/palmares/pt-br/midias/arquivos-menu-acesso-a-informacao/legislacao/resolucao-cd-anpd-n2-2022.pdf): arts. 3 e 4 lidos em cópia do PDF publicada em site gov.br de outro órgão. O art. 2, que define o agente de pequeno porte, não foi lido. Cobre as exclusões do regime diferenciado e os critérios de alto risco. A [página da ANPD](https://www.gov.br/anpd/pt-br/acesso-a-informacao/institucional/atos-normativos/regulamentacoes_anpd/resolucao-cd-anpd-no-2-de-27-de-janeiro-de-2022) lista o ato.
12. Autoridade Nacional de Proteção de Dados, [Agenda regulatória 2025-2026](https://www.gov.br/anpd/pt-br/assuntos/regulacao/agenda-regulatoria-1) (tabela atualizada em 25/09/2026, lida na íntegra), o [Estudo Preliminar de Anonimização e Pseudonimização](https://www.gov.br/participamaisbrasil/blob/baixar/37060) (versão 1.0, dez/2023, lido em 09/10/2026 por resumo automático, com os números de seção e página a conferir no PDF), a [Nota Técnica 6/2024](https://www.gov.br/anpd/pt-br/acesso-a-informacao/participacao-social/outras-acoes/ts-01-2024-nota-tenica-6-de-abertura.pdf/@@display-file/file) (páginas 1 a 5) e a [página de direitos dos titulares](https://www.gov.br/anpd/pt-br/assuntos/titular-de-dados-1/direito-dos-titulares): documentos oficiais. O estudo é a fonte das duas afirmações da ANPD usadas nas seções [4.1](#identificador-substituto-e-mapeamento) e [4.5](#anonimizacao-como-resultado). Ele está na plataforma Participa + Brasil, já desativada, e o link pode estar fora do ar. A nota é o encaminhamento da minuta do guia, e não o texto do guia, e não traz essas afirmações. A agenda mostra que não há guia final de anonimização nem regulamento de direitos dos titulares. Estudo e nota não são vinculantes. A página confirma o prazo de 15 dias e a remissão a regulamento futuro.
13. Information Commissioner's Office, [Right to erasure](https://ico.org.uk/for-organisations/guide-to-dp/guide-to-the-uk-gdpr/individual-rights/right-to-erasure): regulador britânico, orientação oficial. Cobre a eliminação em backup com o dado fora de uso. É referência de outro país, usada por falta de orientação da ANPD.
14. ENISA, [Pseudonymisation techniques and best practices](https://www.enisa.europa.eu/publications/pseudonymisation-techniques-and-best-practices_it) (2019): relatório da agência europeia. Cobre o risco de hash em espaço de entrada pequeno e o uso de HMAC.
15. NIST, [SP 800-188, De-identifying Government Datasets](https://csrc.nist.gov/pubs/sp/800/188/final) (2023): publicação oficial do instituto. Cobre técnicas e governança de desidentificação.
16. NIST, [Role Based Access Control](https://csrc.nist.gov/projects/role-based-access-control): projeto oficial. Cobre o padrão INCITS 359.
17. NIST, [SP 800-162, Guide to Attribute Based Access Control](https://csrc.nist.gov/pubs/sp/800/162/upd2/final): publicação oficial. Cobre o ABAC e a comparação com o RBAC.
18. Open Worldwide Application Security Project (OWASP), [Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html): referência de segurança mantida pela OWASP Foundation. Cobre gestão, rotação, acesso mínimo e resposta a vazamento.
19. OWASP, [Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html): mesma origem. Cobre o que não registrar em log.
20. [The Twelve-Factor App, config](https://12factor.net/config): metodologia amplamente adotada. Cobre a configuração e as credenciais fora do código.
21. Conselho Monetário Nacional, [Resolução CMN nº 4.893/2021](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=4893), com a redação da [Resolução CMN nº 5.274/2025](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=5274): textos vigentes oficiais do portal do BCB, lidos literalmente em 02/10/2026. A 5.274 foi publicada em 22/12/2025 e altera a 4.893. Cobre a rastreabilidade e a retenção de trilhas por tipo de processamento (art. 3, §7) e os 5 anos do art. 23. O Voto CMN 88/2025 não foi lido e saiu da referência.
22. Brasil, [Código Tributário Nacional (Lei nº 5.172/1966)](https://www.planalto.gov.br/ccivil_03/leis/l5172compilado.htm): texto oficial compilado, lido literalmente em 02/10/2026. Cobre a decadência (art. 173), a prescrição (art. 174) e a guarda dos livros e comprovantes até a prescrição (art. 195, parágrafo único). A redação do art. 174 foi alterada pela Lei Complementar nº 236/2026.
23. Brasil, [Lei nº 15.352/2026](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/lei/l15352.htm): texto do Planalto, lido em resumo. Cobre a transformação da ANPD em agência reguladora e as alterações da LGPD. A [ANPD confirma a conversão](https://www.gov.br/anpd/pt-br/assuntos/noticias/anpd-publica-relatorio-de-acompanhamento-e-execucao-da-agenda-regulatoria-no-1o-semestre-deste-ano) da Medida Provisória nº 1.317/2025 na lei.
