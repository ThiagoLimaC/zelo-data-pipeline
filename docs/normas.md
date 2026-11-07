---
Status: Em vigor
Versão: 1.4
Atualizado em: 2026-11-03
---

# Normas citadas pelo projeto

> **Escopo:** reúne as normas que sustentam requisito ou premissa de mais de um documento de `docs/`, com o dispositivo de cada uso e o que o texto oficial diz. Os documentos citam a norma e remetem a esta tabela para o artigo. Este arquivo não interpreta a norma para a empresa fictícia: onde há leitura do projeto, ela vem marcada. Termo novo segue o [glossário](./glossario.md).

## Como ler esta tabela

Cada linha traz o dispositivo, o que ele exige, o uso no projeto e os documentos que o citam. A marca 🔗 indica texto oficial lido, e 🧭 indica leitura do projeto sem fonte direta (mesmo sentido das [engineering guidelines](./design/engineering-guidelines.md)). A data de acesso de cada texto está na seção "Textos consultados".

Quando o projeto exige mais do que a norma, a linha diz isso. Por exemplo, a reprodutibilidade de mês fechado da user story US3 ("exatamente como foi") é exigência do projeto e é mais forte do que o art. 68 da Res. CMN 4.966, que manda manter documentos e dados à disposição do Banco Central do Brasil (BCB), sem pedir reexecução idêntica.

## Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966)

Trata da classificação, da mensuração e da baixa de instrumentos financeiros e da provisão para perdas esperadas associadas ao risco de crédito. Entrou em vigor em 1º/1/2025 para a maior parte dos dispositivos (art. 81). Aplica-se às instituições financeiras e às demais autorizadas a funcionar pelo BCB. Ficam fora administradoras de consórcio, instituições de pagamento, sociedades corretoras e distribuidoras de títulos e valores mobiliários e sociedades corretoras de câmbio (art. 1º, §1º, na redação vigente) 🔗. A sociedade de crédito direto (SCD) não está entre as excluídas, e a aplicação a ela é leitura do texto 🧭.

| Dispositivo | O que o texto diz | Uso no projeto | Onde é citada |
| --- | --- | --- | --- |
| Art. 40 | A perda esperada considera a probabilidade de o instrumento ser caracterizado como ativo com problema de recuperação de crédito e a expectativa de recuperação. O §1º pede critérios consistentes e passíveis de verificação. PD, LGD e EAD (probabilidade de inadimplência, perda em caso de inadimplência e exposição no momento da inadimplência) não aparecem no texto: são o jargão de mercado para esses componentes 🔗 | O pipeline entrega a carteira consolidada e não calcula o modelo de perda esperada | [PRD, propósito e escopo](./intention/prd.md#1-propósito-e-escopo-do-produto); [contexto de negócio, seção 4](./intention/business-context.md#4-a-dor) |
| Art. 50 | Instituições dos Segmentos 4 e 5 (S4 e S5) usam metodologia simplificada de apuração da provisão. O §1º faculta ao S4, com autorização prévia do BCB, usar a metodologia completa 🔗 | A SCD do porte deste contexto tende ao S5 e à metodologia simplificada 🧭. O projeto não pressupõe qual metodologia a empresa adota | [contexto de negócio, seção 4](./intention/business-context.md#4-a-dor) e [seção 13](./intention/business-context.md#13-fontes) |
| Art. 68, I | Guarda, por no mínimo 5 anos (ou mais, por determinação legal ou regulamentar), dos documentos que evidenciam os critérios de modelo de negócio, classificação, mensuração e registro contábil 🔗 | Retenção da trilha de critérios | [security design, seção 5.2](./design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado); [PRD, requisitos não funcionais](./intention/prd.md#4-requisitos-não-funcionais) |
| Art. 68, II | Informações e documentos de estágios, valor contábil, grupos homogêneos de risco, baixa e renegociação, e a metodologia e os resultados dos testes de aderência dos modelos de perda esperada (alínea f). O inciso não traz número de anos 🔗 | Retenção da metodologia | [security design, seção 5.2](./design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado); [PRD, requisitos não funcionais](./intention/prd.md#4-requisitos-não-funcionais) |
| Art. 68, III | Dados históricos, produzidos a partir da vigência, de no mínimo os últimos 5 anos: avaliação de risco do instrumento, provisão inicial e suas alterações (com metodologia e principais dados) e recuperações 🔗 | Histórico da provisão à disposição do BCB. Sustenta a [US3](./intention/user-stories.md) | [user stories](./intention/user-stories.md), US3; [security design, seção 5.2](./design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado) |
| Art. 81 | Vigência em 1º/1/2025 para os demais dispositivos 🔗 | Data a partir da qual a trilha é exigida | [contexto de negócio, seção 13](./intention/business-context.md#13-fontes) |

O projeto não implementa o modelo de provisão. O art. 68 só entra como requisito de guarda e de rastreabilidade do que o pipeline produz.

## Resolução CMN 5.050 (Res. CMN 5.050)

Dispõe sobre a organização e o funcionamento da SCD e da sociedade de empréstimo entre pessoas. Está em vigor desde 1º/1/2023 (art. 35) e revogou a Resolução 4.792, de 26/3/2020 (art. 34, II), e os arts. 1º a 26 e 47 e 48 da Resolução 4.656/2018 (art. 34, I). A 4.792 aparece no projeto só como história. A redação vigente do art. 7 e do art. 8 vem da Resolução CMN 5.159/2024 (a partir de 1º/8/2024) 🔗. Esta linha está aqui porque a 5.050 substituiu a 4.792 que o contexto de negócio citava antes.

| Dispositivo | O que o texto diz | Uso no projeto | Onde é citada |
| --- | --- | --- | --- |
| Art. 7º, caput | A SCD realiza operações de empréstimo, de financiamento e de aquisição de direitos creditórios exclusivamente por plataforma eletrônica, com recursos de capital próprio ou de repasses e empréstimos do Banco Nacional de Desenvolvimento Econômico e Social (BNDES) 🔗 | Descreve a origem dos recursos da SCD fictícia | [contexto de negócio, seção 2](./intention/business-context.md#2-empresa-fictícia) e [seção 13](./intention/business-context.md#13-fontes) |
| Art. 7º, §1º, V | A SCD pode prestar, além das operações do caput, o serviço de emissão de instrumento de pagamento pós-pago 🔗 | Estágio 2: a SCD emitir cartão sem parceiro emissor é permitido pelo texto; a escolha entre licença própria e parceiro segue em aberto | [contexto de negócio, seção 10](./intention/business-context.md#trajetoria-crescimento) |
| Art. 8º, caput e §1º | A SCD financia suas operações exclusivamente por venda ou cessão dos créditos, dos instrumentos representativos ou de certificados de cédulas de crédito bancário. Os financiadores só podem ser instituições financeiras, fundos de investimento cujas cotas sejam destinadas exclusivamente a investidores qualificados e companhias securitizadoras que distribuam os ativos exclusivamente a investidores qualificados 🔗 | Descreve a cessão de crédito do estágio 1 | [contexto de negócio, seção 2](./intention/business-context.md#2-empresa-fictícia) e [seção 13](./intention/business-context.md#13-fontes) |

## Circular BCB nº 3.978/2020

Trata da prevenção à lavagem de dinheiro e ao financiamento do terrorismo (PLD-FT) para as instituições autorizadas a funcionar pelo BCB.

| Dispositivo | O que o texto diz | Uso no projeto | Onde é citada |
| --- | --- | --- | --- |
| Art. 67 | Prazo de 10 anos: para as informações de conhecimento do cliente (KYC), a partir do 1º dia do ano seguinte ao término do relacionamento (inciso I); para o conhecimento de funcionários, parceiros e terceirizados, a partir do encerramento da relação contratual (inciso II); para os registros de operação, de pagamento e de recebimento (arts. 28 a 37), a partir do 1º dia do ano seguinte ao da operação (inciso III); e para o dossiê do art. 43, §2 (inciso IV) 🔗 | Os 10 anos cobrem o KYC e também os registros de operação, e não são prazo de guarda do contrato de crédito em si | [contexto de negócio, seção 12](./intention/business-context.md#restricoes-negocio-inegociaveis) e [seção 13](./intention/business-context.md#13-fontes); [security design, seção 5.2](./design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado); [glossário](./glossario.md) |

## Resolução CMN 4.893 (Res. CMN 4.893)

Dispõe sobre a política de segurança cibernética e sobre os requisitos para a contratação de serviços de processamento e armazenamento de dados e de computação em nuvem, e vale para as instituições autorizadas a funcionar pelo BCB. A SCD não está entre as excluídas ([security design, seção 1.4](./design/security-design/README.md#14-premissas)). A Res. CMN 5.274/2025 alterou a 4.893, que segue em vigor 🔗.

| Dispositivo | O que o texto diz | Uso no projeto | Onde é citada |
| --- | --- | --- | --- |
| Art. 3º, §7º, I a III | Os mecanismos de rastreabilidade incluem trilhas de auditoria do processamento fim a fim, com geração de logs, definição do tempo de retenção conforme o tipo de processamento e retenção segura das trilhas. Não fixa número de anos para log 🔗 | Sustenta a retenção do log operacional | [security design, seção 8.3](./design/security-design/acesso-segredos-e-logs.md#retencao-de-log) |
| Arts. 15 a 17 | Art. 15: a contratação de serviço relevante de processamento, armazenamento e nuvem é comunicada ao BCB até dez dias após a contratação (e após alteração contratual), com a empresa contratada, os serviços e, no caso de contratação no exterior, os países e as regiões. Art. 16: para serviço prestado no exterior, exige convênio de troca de informação entre o BCB e as autoridades dos países, definição prévia dos países e regiões e alternativa de continuidade; sem convênio, pede autorização do BCB com no mínimo sessenta dias de antecedência. Art. 17: lista as cláusulas obrigatórias do contrato, entre elas países e regiões, segregação de dados, saída do contrato e acesso do BCB 🔗 | Base da regra de que dado e processamento ficam no Brasil por padrão, e de que o exterior só entra por ADR com trilha regulatória | [ADR 0004](./decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) |
| Arts. 1º, 20 e 23 | Lidos no texto oficial do BCB durante o security design 🔗 | Escopo da norma e dispositivos citados no security design | [security design, seção 8.3](./design/security-design/acesso-segredos-e-logs.md#retencao-de-log) |

Esta tabela não interpreta a norma para a empresa fictícia. A leitura dos arts. 15 a 17 não é parecer jurídico, e se o serviço contratado é "relevante" é decisão de Compliance, não do texto.

## Resolução CD/ANPD nº 19/2024

Regulamenta a transferência internacional de dados pessoais prevista no art. 33 da LGPD. Lida no texto do portal da ANPD (versão que não substitui a publicação do Diário Oficial da União, DOU, de 23/08/2024) 🔗.

| Dispositivo | O que o texto diz | Uso no projeto | Onde é citada |
| --- | --- | --- | --- |
| Anexo I, arts. 1º, 3º, IV, 5º e 7º | Regulamenta o art. 33 da LGPD. Transferência internacional é transmitir, compartilhar ou disponibilizar acesso a dado pessoal a agente de tratamento em país estrangeiro, e se caracteriza quando o exportador transfere ao importador. A lei brasileira se aplica quando o tratamento ocorre no território nacional, visa indivíduos localizados nele ou o dado foi coletado nele 🔗 | Parte da trilha regulatória exigida para uma exceção de residência por ADR, se houver dado pessoal | [ADR 0004](./decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) |

## Código Tributário Nacional (CTN)

| Dispositivo | O que o texto diz | Uso no projeto | Onde é citada |
| --- | --- | --- | --- |
| Arts. 173, 174 e 195, parágrafo único | Os livros e documentos são conservados até que ocorra a prescrição dos créditos tributários a que se referem. Cada prazo (decadência no art. 173, prescrição no art. 174) é de 5 anos 🔗 | A guarda contábil e fiscal não tem número fixo: vai até a prescrição. Os 5 anos de cada prazo são referência, e não teto 🧭 | [contexto de negócio, seção 12](./intention/business-context.md#restricoes-negocio-inegociaveis) e [seção 13](./intention/business-context.md#13-fontes); [security design, seção 5.2](./design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado); [glossário](./glossario.md) |
| Art. 174 (Lei Complementar nº 236/2026) | A Lei Complementar nº 236/2026 alterou só o art. 174, com novas hipóteses de interrupção da prescrição 🔗 | É o motivo de a prescrição poder se estender além de 5 anos. Nenhum outro artigo do CTN citado aqui foi alterado por ela | [security design, seção 5.2](./design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado) |

## Lei Geral de Proteção de Dados (LGPD)

| Dispositivo | O que o texto diz | Uso no projeto | Onde é citada |
| --- | --- | --- | --- |
| Art. 5º, XI | Anonimização: utilização de meios técnicos razoáveis e disponíveis no momento do tratamento, por meio dos quais um dado perde a possibilidade de associação, direta ou indireta, a um indivíduo 🔗 | Define o termo [Anonimização](./glossario.md) | [glossário](./glossario.md); o termo é usado no [security design, seção 4.5](./design/security-design/classificacao-e-mascaramento.md#anonimizacao-como-resultado) |
| Art. 5º, XIII | Bloqueio: suspensão temporária de qualquer operação de tratamento, mediante guarda do dado pessoal ou do banco de dados 🔗 | Define o termo [Bloqueio](./glossario.md) | [glossário](./glossario.md); o termo é usado no [security design, seção 6.2](./design/security-design/retencao-e-exclusao.md#62-fluxo) |
| Art. 13, §4º | Pseudonimização: tratamento por meio do qual um dado perde a possibilidade de associação, direta ou indireta, a um indivíduo, senão pelo uso de informação adicional mantida separadamente pelo controlador, em ambiente controlado e seguro 🔗 | Define o termo [Pseudonimização](./glossario.md) | [glossário](./glossario.md); o termo é usado no [security design, seção 4.1](./design/security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento) |
| Arts. 15 e 16, I | O dado é eliminado ao fim do tratamento, e o art. 16, I permite conservá-lo para cumprir obrigação legal ou regulatória 🔗 | Sustenta a retenção por obrigação legal e o bloqueio | [contexto de negócio, seção 12](./intention/business-context.md#restricoes-negocio-inegociaveis) e [seção 13](./intention/business-context.md#13-fontes); [security design, seção 6.1](./design/security-design/retencao-e-exclusao.md#61-enquadramento-do-pedido) |
| Art. 33 | Trata da transferência internacional de dados pessoais. Citado aqui pelo número, sem leitura do texto oficial na avaliação das ADRs 0004 a 0012 🧭 | Trilha regulatória de uma exceção de residência por ADR | [ADR 0004](./decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) |

## Textos consultados

| Norma | Texto | Acesso |
| --- | --- | --- |
| Res. CMN 4.966 | Portal do BCB, versão vigente atualizada em 29/8/2025 | 2026-10-02 e 2026-10-08 |
| Res. CMN 5.050 | Portal do BCB, versão vigente atualizada em 6/11/2025 | 2026-10-09 |
| Res. CMN 4.893 | Arts. 1º, 3º, 20 e 23 no texto oficial do BCB ([security design, seção 8.3](./design/security-design/acesso-segredos-e-logs.md#retencao-de-log)); arts. 15 a 17 no portal do BCB, versão vigente atualizada em 19/12/2025 | ver security design; arts. 15 a 17 em 2026-11-03 |
| Res. CD/ANPD 19/2024 | Portal da ANPD, texto modificado em 16/09/2026 | 2026-11-03 |
| Circular BCB 3.978 | Texto consolidado do BCB, referência [4] do [security design](./design/security-design/referencias.md#10-referências) | ver security design |
| CTN e LGPD | Textos do Planalto, referências do [security design](./design/security-design/referencias.md#10-referências) | ver security design |
