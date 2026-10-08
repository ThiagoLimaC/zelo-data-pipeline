# Glossário do projeto

> **Escopo:** referência de terminologia para os documentos de `docs/`. Quando o texto usa uma forma diferente da adotada aqui, é divergência. Termo novo entra neste arquivo no mesmo PR em que aparece no texto.

## Como ler este glossário

Cada tabela traz a forma adotada (com a capitalização a usar), uma definição curta e, quando existe, o que fica de fora. Em cada documento, a sigla aparece por extenso na primeira ocorrência.

## Termos

| Forma adotada | Definição | Ficam de fora |
| --- | --- | --- |
| Reprodutibilidade de mês fechado | reexecutar um período fechado dá o mesmo resultado, e mudanças posteriores ficam rastreáveis | reprodutibilidade histórica, reprodutível |
| Dado pessoal | dado de pessoa natural sujeito à LGPD | PII |
| User story (US) | fatia de entrega tática, com critério de aceite verificável, indicador e frescor | história, User Stories (com S maiúsculo, fora de nome próprio) |
| Até o dia anterior | frescor em que o dado cobre até o dia anterior à decisão | D-1, dia D |
| Prévia gerencial | versão da rentabilidade publicada em D+1, com as fontes 1, 3, 4 e 5 e com as fontes 7 e 8 estimadas pelo último dado conhecido, marcado como estimado; sai sempre, indicando o que falta | gerencial provisório, fechamento preliminar |
| Mês fechado | versão definitiva da rentabilidade, publicada depois que a Controladoria aprova a conciliação, em até D+5, só com fontes reais | fechamento definitivo, mês encerrado |
| D+n | n-ésimo dia útil depois do fim do mês de referência; D+1 é o 1º dia útil | D+1 calendário, dia útil +n |
| Res. CMN 4.966 | Resolução 4.966 do Conselho Monetário Nacional, na forma curta depois da primeira ocorrência por extenso em cada documento | 4.966 solto, Res. 4.966 |
| PLD-FT | grafia adotada de prevenção à lavagem de dinheiro e ao financiamento do terrorismo | PLD/FT |
| Unidade de consistência | conjunto de tabelas ou partições que precisa fechar junto e é testado em conjunto; há dois tipos: por entidade (por exemplo, um contrato e suas parcelas) e por partição (por exemplo, o mês fechado) | agregado |
| Quarentena | destino rastreável dos registros rejeitados por violação de qualidade; entra no conjunto que se reproduz no mês fechado | fila de rejeitados, lixeira |
| Gate | verificação automática que bloqueia ou avisa; os de código rodam local (pela IA) e na CI, e os de dados rodam na execução | portão, checagem |
| PR empilhado | PR cuja branch base é a branch de outra issue ainda não mergeada | stacked PR |
| Porta | contrato que uma etapa do pipeline exige ou oferece, independente de ferramenta | Port |
| Adaptador | implementação de uma porta com uma ferramenta concreta, escolhida por ADR | Adapter |
| Dado provisório | dado publicado por carga incremental de um mês que ainda não fechou; pode mudar até o fechamento | dado preliminar, dado parcial |
| Fechamento mensal | etapa do pipeline que fecha o mês e aborta se o limite de rejeitados no nível de erro for excedido; não é o fechamento gerencial do negócio | encerramento do mês |
| Contrato de dados | acordo entre produtor e consumidor sobre estrutura, semântica e responsável | interface de dados |
| Teste de dados | asserção sobre o dado produzido, executada a cada carga sobre dado real | teste de qualidade |
| Teste de código | verificação da lógica com entrada controlada, executada na CI | teste de software |
| Nível de aviso, nível de erro | severidade de uma regra de qualidade: o aviso alerta o time, o erro bloqueia o fechamento mensal | warning, error |
| Carga incremental | carga recorrente dentro do mês, cujo dado publicado é provisório até o fechamento mensal | carga delta |
| Fixture | dado sintético fixo, gerado com semente fixa, que alimenta um teste | massa de teste |
| Subagente | agente de IA com contexto novo, usado para revisar sem ter visto a produção do trabalho | revisor automático |
| Identificador substituto | valor aleatório que representa o titular no conjunto reproduzido, sem relação matemática com o dado original | token, pseudônimo, hash do CPF |
| Tabela de mapeamento | tabela de acesso restrito que liga o identificador substituto aos identificadores diretos do titular; apagar a linha impede o caminho de volta | cofre, vault |
| Bloqueio | suspensão do uso do dado retido por obrigação legal, com guarda (LGPD, art. 5, XIII) | congelamento |
| Eliminação | exclusão do dado, qualquer que seja o procedimento (LGPD, art. 5, XIV) | apagamento, deleção |
| Anonimização | perda da possibilidade de associar o dado a um titular com meios técnicos razoáveis (LGPD, art. 5, XI) | mascaramento (é técnica, não resultado) |
| Pseudonimização | perda da associação direta ao titular, que pode voltar com informação adicional; o dado continua pessoal | anonimização reversível |
| Nível de acesso (N0 a N3) | classe de acesso a dado pessoal, convenção interna do projeto | perfil, grau de permissão |
| Acesso excepcional | acesso em claro com justificativa, segundo aprovador, janela curta e trilha | break-glass |
| Payload | conteúdo bruto que uma fonte devolve em uma consulta, antes da validação de contrato e do mascaramento; no pipeline existe só em memória | carga útil, resposta bruta |
| Bypass | permissão para uma conta, como a de administrador, concluir uma ação sem cumprir as regras de proteção da branch (PR, checks e branch atualizada); fica desligada em `main` | exceção para o administrador |
| Campo omitido | campo cujo valor foi retirado do registro enviado à quarentena, que guarda no lugar o motivo da rejeição e, até o fechamento do mês ou o reprocessamento, o HMAC do valor como evidência | campo redigido, campo tarjado |

## Siglas de mercado e regulação

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| SCD | sociedade de crédito direto | tipo de instituição da empresa fictícia (Zelo Crédito) |
| CMN | Conselho Monetário Nacional | emite as resoluções citadas, como a Res. CMN 4.966 |
| BC ou BCB | Banco Central do Brasil | regulador; BCB aparece em nomes de normas, como a Circular BCB nº 3.978/2020 |
| LGPD | Lei Geral de Proteção de Dados | base da minimização e do mascaramento de dado pessoal |
| CFO | Chief Financial Officer, diretor financeiro | patrocinador do projeto |
| DPO | Data Protection Officer, encarregado de proteção de dados | stakeholder de Compliance |
| PD | probabilidade de inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| LGD | perda em caso de inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| EAD | exposição no momento da inadimplência | componente do modelo de provisão, fora do escopo do v1 |
| KYC | conheça seu cliente | registros com retenção de 10 anos |
| PLD-FT | prevenção à lavagem de dinheiro e ao financiamento do terrorismo | Circular BCB nº 3.978/2020 |
| CTN | Código Tributário Nacional | regra geral de 5 anos para documentos contábeis e fiscais |
| SCR | Sistema de Informações de Crédito do Banco Central | consulta gratuita para a instituição financeira que o alimenta |
| CLT | Consolidação das Leis do Trabalho | encargos no custo carregado de pessoal |
| CRM | gestão de relacionamento com o cliente | fonte 6, no backlog |
| ANPD | Autoridade Nacional de Proteção de Dados | guia de agentes de pequeno porte, não lido |
| S4 e S5 | Segmentos 4 e 5 da regulação prudencial | enquadramento da SCD no contexto de negócio |
| ENISA | Agência da União Europeia para a Cibersegurança | fonte sobre pseudonimização |
| ICO | Information Commissioner's Office, regulador de proteção de dados do Reino Unido | fonte sobre eliminação em backup |
| NIST | Instituto Nacional de Padrões e Tecnologia dos Estados Unidos | fonte sobre desidentificação e controle de acesso |

## Siglas de engenharia

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| ETL | extração, transformação e carga | princípios de pipeline nas engineering guidelines |
| TDD | test-driven development, desenvolvimento guiado por testes | condicionado a contrato e regra de negócio estáveis |
| CI | integração contínua | roda os gates no PR e bloqueia o merge |
| CI/CD | integração contínua e entrega contínua | nome do pilar nas engineering guidelines |
| SQL | linguagem de consulta estruturada | exemplo de lógica que só roda no motor de dados |
| IA | inteligência artificial | agente que escreve e revisa código sob as engineering guidelines |
| PR | pull request, pedido de integração de uma branch em outra | unidade de revisão e de squash em `main` |
| POC | prova de conceito | decide-se por escrito descartar ou promover |
| E/S | entrada e saída | leitura e escrita ficam nas bordas da etapa |
| DORA | DevOps Research and Assessment, programa de pesquisa sobre entrega de software | fonte sobre lotes pequenos |
| HMAC | hash com chave | descartado como identificador substituto. Usado só como evidência de campo omitido na quarentena |
| RBAC | controle de acesso por papel | modelo de acesso adotado no security design doc |
| ABAC | controle de acesso por atributos | modelo descartado no security design doc |
| OWASP | Open Worldwide Application Security Project | fonte sobre segredos e logs |

## Siglas de documentação

| Sigla | Significado | Uso no projeto |
| --- | --- | --- |
| PRD | Product Requirements Document | `docs/intention/prd.md` |
| HLD | High-Level Design | documento de arquitetura que vem depois do PRD |
| TRD | Technical Requirements Document | especificação técnica de implementação, se fizer sentido |
| ADR | Architecture Decision Record | registro de decisão em `docs/decisions/` |

## Notações do projeto

| Notação | Significado | Onde está definida |
| --- | --- | --- |
| K1 a K8 | indicadores (K vem de indicador) | contexto de negócio, seção 5 |
| US1 a US11 | user stories do v1 | `docs/intention/user-stories.md`, seção 2 |
| B1 a B3 | user stories do backlog | `docs/intention/user-stories.md`, seção 3 |
| CAP1 a CAP6 | capacidades de negócio do PRD, que agrupam user stories | PRD, seção 3 |
| P1 a P26 | premissas numeradas (🧮) | contexto de negócio, seção 3 |
| A1, A2 | pontos em aberto | contexto de negócio, seção 15 |
| Fonte 1 a 9 | universo de fontes de dados, seis delas no v1 | contexto de negócio, seção 7.1 |
| v1 | primeira versão do pipeline, estágio 0 da trajetória | contexto de negócio, seção 10 |
| Estágios 0, 1 e 2 | trajetória de crescimento do negócio | contexto de negócio, seção 10 |
| N0 a N3 | níveis de acesso a dado pessoal | `docs/design/security-design.md`, seção 7.1 |

## Marcas de origem

| Marca | Significado |
| --- | --- |
| 🔗 | pesquisado, com fonte verificável |
| 🧭 | projetado, inferência sem fonte direta |
| 🧮 | premissa, número inventado com derivação explícita |
| ❌ | sem fonte pública, permanece estimativa própria |
