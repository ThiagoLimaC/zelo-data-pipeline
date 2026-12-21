---
Status: Em vigor
Versão: 1.14
Atualizado em: 2026-12-20
---

# Security design doc: classificação de dados e mascaramento

> **Escopo:** parte do [Security design doc: dado pessoal e LGPD](./README.md). Seções 3 e 4.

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

O contexto de negócio descreve cada source só pelo comportamento, e o [dicionário de dados das sources](../lld/sources/dicionario-das-sources.md) descreve as colunas. Por isso este documento classifica por **família de campo**, e não por coluna. As famílias e a lista que cada source provavelmente traz são projeção 🧭. O dono do fato de quais colunas têm dado pessoal é o [contrato por source](../lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato), que declara só os CPFs das sources 1, 3 e 4. Este documento continua dono da taxonomia (as famílias, as categorias e a base legal proposta) e da técnica de mascaramento.

| Família de campo | Campos típicos | Categoria |
| --- | --- | --- |
| Identificação | nome, CPF, número de documento, data de nascimento | identificador direto (a data de nascimento é quase-identificador) |
| Contato e endereço | e-mail, telefone, endereço, CEP | identificador direto (o CEP é quase-identificador). O estado, que a source 1 entrega e a extração converte em UF, é o único dado da família que o pipeline guarda, generalizado e como quase-identificador 🧭 ([técnica por família](#42-técnica-por-família-de-campo)) |
| Renda e vínculo | renda declarada, ocupação, empregador | quase-identificador e financeiro |
| Contrato, parcela e pagamento | identificador do contrato, valores, datas, status, forma de pagamento | financeiro |
| Consulta e score de bureau | resultado e versão do score, restrições, data da consulta | financeiro |
| Cobrança e acordo | acionamento, acordo, retorno da assessoria | financeiro (pessoal quando carrega contato) |
| Cessão e funding | contrato cedido, cessionário, condição da cessão | financeiro |
| Lançamento contábil | valor, conta contábil, contrato ou cliente de origem | financeiro |

| Source | Famílias de campo prováveis | Categorias | Base legal proposta (LGPD, art. 7) 🧭 |
| --- | --- | --- | --- |
| 1. Core de empréstimos | identificação; contato e endereço; renda e vínculo; contrato, parcela e pagamento | pessoal e financeiro | execução do contrato (V) para contrato, parcelas e pagamentos. Obrigação legal ou regulatória (II) para os registros de conhecimento do cliente e de operação da Circular BCB nº 3.978/2020 |
| 3. Parceiros de originação | identificação; contato e endereço; renda e vínculo; contrato (proposta) | pessoal e financeiro | procedimentos preliminares ao contrato e execução do contrato (V). O papel do parceiro é o que o contrato definir ([seção 9, ponto 7](./pontos-em-aberto.md#pontos-em-aberto)) |
| 4. Bureaus e bases externas | identificação (chave de consulta); consulta e score | pessoal e financeiro | proteção do crédito (X), com os limites da Lei nº 12.414/2011 [3] |
| 5. Cobrança | identificação; contato e endereço; contrato; cobrança e acordo | pessoal e financeiro | execução do contrato (V). Exercício regular de direitos (VI) quando há medida judicial ou administrativa |
| 7. Funding e cessão | contrato; cessão e funding; identificação só se o relatório do fundo a traz | financeiro (pessoal quando há identificação) | a validar com Compliance. Candidatas: V e IX |
| 8. Financeiro e contábil | lançamento contábil, com contrato ou cliente de origem | financeiro (pessoal quando identifica o cliente) | obrigação legal ou regulatória (II), pela escrituração e pela Res. CMN 4.966 |

O cálculo da rentabilidade por cliente, produto e safra é um tratamento do próprio pipeline e tem finalidade distinta da de cada source. A base mais provável é o legítimo interesse (IX), que exige avaliação documentada. Usar o identificador substituto ([seção 4](#4-mascaramento)) reduz o impacto sobre o titular. A avaliação documentada fica com Compliance ([seção 9, ponto 8](./pontos-em-aberto.md#pontos-em-aberto)).

### 3.3 Dado sensível e dado excessivo

O pipeline v1 não precisa de dado sensível. Se o onboarding capturar biometria ou selfie, o campo é sensível pelo art. 5, II [1] e não entra no pipeline 🧭. Se uma source enviar um campo sensível, o envio viola o contrato de dados, e a [regra 12 das guidelines](../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena) manda abortar o lote. O campo não é gravado em nenhum destino.

No bureau, a Lei nº 12.414/2011 proíbe anotar informação excessiva e informação sensível (art. 3, §3) [3]. O score não pode usar dado sem vínculo com a análise de risco (art. 7-A) [3]. O score é decisão automatizada, e o art. 20 da LGPD trata da revisão dessas decisões. O art. 20 dá ao titular o direito de pedir a revisão de decisão tomada unicamente por tratamento automatizado, incluída a que define o perfil de crédito, e obriga o controlador a informar os critérios e os procedimentos, ressalvados os segredos comercial e industrial (§1) [1] 🔗. O texto vigente não exige que a revisão seja feita por pessoa natural 🔗. A ANPD tem a regulamentação do art. 20 na agenda regulatória, em andamento [12] 🔗.

<a name="artefatos-do-ddf-e-dado-pessoal"></a>
### 3.4 Artefatos do ddf e dado pessoal

Os artefatos do ddf são o conjunto de arquivos que o [ddf](https://github.com/ThiagoLimaC/ddf) gera ao ler um banco relacional (hoje, os dois PostgreSQL da source 1): a documentação em Markdown por tabela, o contexto em JSON e o projeto de testes do dbt. Esta seção fixa o critério para guardar esses artefatos no repositório. Ela trata do artefato, e não de quem o gera: o que a IA pode fazer durante o desenvolvimento está na [matriz de ação por ambiente](../engineering-guidelines.md#limites-da-ia).

**Por que o critério existe.** O ddf mede, por coluna, o tipo, o percentual de nulo e de único, o mínimo, o máximo, o formato detectado e os valores frequentes, e grava o resultado literalmente nos artefatos. Um artefato gerado de uma base com dado pessoal real contém esse dado em claro (um CPF frequente, um intervalo de datas de nascimento), e o repositório não tem retenção, acesso por papel nem exclusão por titular ([seções 5 a 7](./retencao-e-exclusao.md#5-política-de-retenção)) 🧭.

**O critério** tem duas condições, e as duas valem:

1. **Origem.** O artefato só entra no repositório se foi gerado de uma base sem dado pessoal real. No v1, é a base sintética do projeto, com semente fixa ([regra 1 das guidelines](../engineering-guidelines.md#regra-determinismo-idempotencia)). Um artefato gerado de um banco real fica fora do repositório, em armazenamento sujeito à [política de retenção](./retencao-e-exclusao.md#5-política-de-retenção) e ao [acesso por papel](./acesso-segredos-e-logs.md#7-acesso-por-papel), e o que o repositório guarda daquela source é o contrato escrito, sem medida.
2. **Conteúdo.** Mesmo de base sintética, o que o ddf mede se divide pelo risco de o mesmo artefato ser gerado, um dia, de uma base real:

| Conteúdo do artefato | Entra no repositório |
| --- | --- |
| nome de tabela e de coluna, tipo, chaves e relacionamentos | sim, é estrutura e não dado |
| percentual de nulo e de único, total de linhas | sim |
| mínimo e máximo | sim, exceto em coluna de data de nascimento e de renda, que são quase-identificadores |
| valores frequentes e formato detectado | só em coluna de domínio: o conjunto fechado de valores declarado no [contrato por source](../lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato), como o status. Nas demais colunas são omitidos |

**O formato detectado serve de sinal, e não de classificação.** Ele sugere a família de uma coluna nova, e quem declara se a coluna tem dado pessoal é o contrato. Um perfil medido em amostra confere o contrato, e não o define.

## 4. Mascaramento

<a name="identificador-substituto-e-mapeamento"></a>
### 4.1 Identificador substituto e tabela de mapeamento

O identificador substituto é um valor aleatório que representa o titular no conjunto reproduzido. Ele não tem relação matemática com o dado original. A tabela de mapeamento liga cada identificador substituto aos identificadores diretos do titular, que são o nome e o CPF, e fica em armazenamento de acesso restrito, fora do conjunto reproduzido: o bucket `mapa` do S3, com o acesso público bloqueado, sem Object Lock (eliminar um titular é reescrever o arquivo) e sem expiração. Só o papel da tarefa de extração o grava, e a leitura da IA nele está registrada na [seção 7.2](./acesso-segredos-e-logs.md#credenciais-da-ia). O contato (e-mail, telefone e endereço) não entra na tabela nem no pipeline: é descartado na borda de entrada e continua só nos sistemas de origem 🧭.

O substituto é gerado na borda de entrada e é o mesmo para o mesmo titular em todas as sources. A tabela resolve o CPF para o substituto, e é assim que as sources se juntam sem carregar o CPF.

Eliminar um titular significa eliminar a linha da tabela de mapeamento. Sem ela, o substituto não tem caminho de volta. Esse é o motivo de a política adotar o identificador aleatório com tabela e não um hash:

- **Hash simples do CPF** não protege. O CPF tem cerca de 10⁹ valores válidos (9 dígitos livres e 2 verificadores, cálculo do projeto 🧭). A Agência da União Europeia para a Cibersegurança (ENISA) mostra que o hash de um espaço de entrada pequeno cede a força bruta [14] 🔗.
- **Hash com chave (HMAC)** resiste à força bruta, mas quem tem a chave e um CPF recalcula o substituto. Como as sources de origem continuam com o CPF durante a retenção, o substituto continuaria sendo dado pessoal mesmo depois da exclusão 🧭. O HMAC só aparece nos rejeitados em S3 e na quarentena, como evidência de campo omitido, e nunca como identificador ([seção 4.4](#quarentena-registro-mascarado)).

Duas ressalvas valem para o desenho:

- O identificador só é irreversível depois da exclusão se nenhuma cópia da tabela de mapeamento ficar acessível, inclusive em backup ([seção 6.4](./retencao-e-exclusao.md#64-quarentena-e-backup)).
- A eliminação do identificador não basta para anonimizar o conjunto. Um quase-identificador ainda pode reidentificar o titular, e a anonimização exige teste ([seção 4.5](#anonimizacao-como-resultado)).

A ANPD, no Estudo Preliminar de Anonimização e Pseudonimização (versão 1.0, dez/2023, submetido à consulta pública), trata a criptografia como técnica de pseudonimização e não como anonimização (nota do item 3.3, p. 22) [12]. A confirmar no PDF: números de página e seção vêm de leitura por resumo. A mesma nota ressalva que algoritmos de processamento unidirecional podem atender aos requisitos de anonimização, desde que os dados cifrados sejam úteis. A escolha deste documento é coerente com a leitura geral, porque o identificador substituto é aleatório e vem de uma tabela de mapeamento, e não de cifra. A porta de gerar e resolver o identificador substituto é descrito aqui, e a ferramenta que o cumpre é decisão de ADR.

### 4.2 Técnica por família de campo

| Família de campo | Técnica no conjunto reproduzido | Observação |
| --- | --- | --- |
| Identificação | substituída pelo identificador substituto. Data de nascimento em faixa etária | o identificador direto só existe na tabela de mapeamento |
| Contato e endereço | descartado na borda de entrada, fora do conjunto reproduzido. O estado, que a source 1 entrega, é convertido em UF na borda e fica no cliente como atributo generalizado, quase-identificador, sem o CEP 🧭 ([contrato por source](../lld/sources/contrato-por-source.md#pontos-em-aberto)) | o contato do devedor continua nos sistemas de origem, como o de cobrança, fora do pipeline e da tabela de mapeamento |
| Renda e vínculo | renda em faixa. Ocupação e empregador fora, salvo necessidade registrada | generaliza o quase-identificador |
| Contrato, parcela e pagamento | valores e datas ficam, ligados só ao identificador substituto | sozinhos não identificam o titular, mas contam como quase-identificador em carteira pequena |
| Consulta e score de bureau | só os campos necessários à decisão e ao custo por contrato aprovado (K4) | ver [seção 4.3](#43-bureau) |
| Cobrança e acordo | acordo e retorno ligados ao identificador substituto | sem contato |
| Cessão e funding | contrato cedido ligado ao identificador substituto | |
| Lançamento contábil | ligado ao contrato, com o identificador substituto quando identifica o cliente | |

O mascaramento parcial (por exemplo, exibir só os últimos dígitos do CPF) vale só para exibição a quem tem acesso excepcional. Ele não substitui o identificador substituto, porque o dado completo continua na origem.

### 4.3 Bureau

O bureau é a source em que a minimização pesa mais ([contexto de negócio, seção 7.2](../../intention/business-context.md#72-comportamento-das-sources-do-v1-), e [restrição 2](../../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). A política tem três regras:

1. Guardam-se só os campos necessários à decisão de crédito e ao indicador K4 (custo de bureau por contrato aprovado). A lista exata é definida no contrato de dados da source 4 🧭.
2. O payload bruto da consulta existe só em memória, o tempo de validar o contrato e mascarar. Nada dele é gravado antes do mascaramento, e a quarentena recebe o registro já mascarado ([seção 4.4](#quarentena-registro-mascarado)).
3. O prazo de guarda do banco de dados do bureau (Código de Defesa do Consumidor, CDC, art. 43, §1; Lei nº 12.414/2011, art. 14) é obrigação do gestor desse banco, e não prazo de guarda interno da Zelo [3][8] 🔗.

<a name="quarentena-registro-mascarado"></a>
### 4.4 Quarentena

A quarentena guarda o registro já mascarado, a regra violada e a versão da regra. A ordem das etapas é contrato, mascaramento e qualidade. A violação de contrato aborta o lote. A violação de qualidade manda o registro para a quarentena, e o lote segue. Como o mascaramento vem antes da validação de qualidade, a quarentena nunca tem dado pessoal em claro. No Snowflake ela é um esquema `TRANSIENT` com retenção de Time Travel 0, para que o `UPDATE` que elimina o HMAC não deixe o valor no Time Travel nem no fail-safe ([retenção e exclusão, seção 6.4](./retencao-e-exclusao.md#64-quarentena-e-backup)) 🧭. Isso torna coerentes a [regra 6](../engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda) e a [regra 12](../engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena) das guidelines 🧭.

**Campo omitido.** Quando o defeito está no próprio campo de identificação, o valor é retirado do registro, e no lugar fica só o motivo da rejeição. O exemplo é o CPF malformado. O formato do CPF é validado no mascaramento, que é a única etapa a lê-lo em claro, e um valor malformado não gera um substituto confiável. O registro vai então para a quarentena com o CPF omitido e sem substituto, e o resto do registro segue mascarado como nos demais casos 🧭.

**Evidência do defeito.** No lugar do valor omitido guarda-se também o HMAC dele, só como evidência de que o campo existia com defeito. A extração calcula o HMAC e o grava só nos rejeitados em S3 (`rejeitados/`), junto do motivo: a camada bruta nunca recebe o HMAC nem o CPF. O passo de qualidade o leva dos rejeitados para a quarentena do Snowflake pela tabela externa, e é lá que o papel separado o elimina. A chave fica no segredo `hmac-chave`, que só o papel de execução da extração lê. O HMAC permite reconhecer que dois registros trouxeram o mesmo valor ruim sem guardar o valor. Ele nunca é identificador substituto, nunca serve de junção e nunca vai para log. Na quarentena é eliminado no fechamento do mês ou no reprocessamento, o que vier primeiro, e não no fluxo diário. A cópia em `rejeitados/` não é tocada por essa eliminação e some pela expiração de 60 dias do bucket. O HMAC fica fora da soma de verificação do mês fechado ([seção 4.5 das guidelines](../engineering-guidelines.md#reprodutibilidade-mes-fechado)). O mês fechado guarda só o campo omitido e o motivo. O teto do HMAC é de 60 dias 🧭: um mês mais D+5 dá cerca de 37 dias (conta do projeto), e o teto cobre isso com folga, desde que o mês feche no prazo: como a eliminação fica no fechamento, um fechamento fora do prazo deixa o HMAC na quarentena além dos 60 dias. Reabre se o calendário do fechamento mudar ([seção 9, ponto 17](./pontos-em-aberto.md#pontos-em-aberto)).

**Reprocessamento.** Depende do tipo de defeito. O registro com defeito de qualidade reprocessa a partir do próprio registro mascarado na quarentena. O registro com campo omitido não se reconstrói, porque o valor original não existe mais no pipeline: refaz-se a extração da source. No bureau, a consulta é paga de novo (K4) 🧭.

**Exclusão por titular.** Como o valor é malformado, a tabela de mapeamento não tem linha para ele, e a exclusão por titular não o alcança 🧭. O HMAC, que é o único vestígio do valor, expira em 60 dias e também não tem linha de mapeamento. Reabre se chegar um pedido de exclusão sobre registro com campo omitido ([seção 9, ponto 19](./pontos-em-aberto.md#pontos-em-aberto)).

A quarentena continua entrando no que se reproduz no mês fechado ([seção 4.5 das guidelines](../engineering-guidelines.md#reprodutibilidade-mes-fechado)). A eliminação por titular a alcança pela mesma tabela de mapeamento. A ordem das etapas é requisito para o design de alto nível (HLD), que a cumpre na [carga diária](../system-design-hld.md#51-carga-diária).

<a name="anonimizacao-como-resultado"></a>
### 4.5 Anonimização como resultado

Mascarar não é anonimizar. A anonimização é o resultado de um processo que exige teste de reidentificação, porque safras ou parceiros pequenos ainda reidentificam por combinação de quase-identificadores. O Instituto Nacional de Padrões e Tecnologia dos Estados Unidos (NIST) descreve técnicas e a governança de desidentificação [15], e o Estudo Preliminar da ANPD afirma que não há técnica de anonimização com eficácia plena (item 61 da p. 18) [12]. A confirmar no PDF. O método é o k-anonimato sobre os quase-identificadores, entre eles o estado do cliente, com um único k mínimo igual a 4 🧭. O k é o número mínimo de registros que partilham a mesma combinação de quase-identificadores, e o teste falha se algum grupo tiver menos de 4. O valor é o do exemplo do NIST SP 800-188 [15], que o usa só como exemplo, sem recomendá-lo, e a publicação foi lida só até o subitem 3.2.3. O teste roda no fim do último prazo aplicável ([seção 5.4](./retencao-e-exclusao.md#54-ciclo-de-vida-do-dado), item 3). Ficam descartados a probabilidade de reidentificação, o estudo de ataque simulado e deixar só a premissa sem método. O k reabre quando a ANPD publicar o guia de anonimização ([seção 9, pontos 11 e 15](./pontos-em-aberto.md#9-pontos-em-aberto-e-sujeitos-a-revisão)).
