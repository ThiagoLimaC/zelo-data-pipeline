---
Status: Em vigor
Versão: 1.10
Atualizado em: 2026-11-15
---

# Security design doc: dado pessoal e LGPD

> **Escopo:** define como o pipeline v1 classifica, mascara, retém, exclui e controla o acesso a dado pessoal, e como trata segredos e logs. Não escolhe ferramenta (isso está nas ADRs (Architecture Decision Records) [0004 a 0012](../../decisions/)), não implementa o modelo de provisão e não é parecer jurídico. A terminologia segue o [glossário](../../glossario.md).
>
> **Convenção:** 🔗 marca afirmação com fonte lida ([seção 10](./referencias.md#10-referências)). 🧭 marca posição do projeto ou inferência sem fonte direta, sujeita a revisão. "A confirmar" marca fonte que não foi conferida no texto oficial. `[n]` remete à referência correspondente na [seção 10](./referencias.md#10-referências).

## Índice dos arquivos

| Arquivo | Seções | Conteúdo |
|---|---|---|
| [`README.md`](./README.md) | 1 e 2 | Cabeçalho, escopo, convenção, índice dos arquivos e as seções 1 (escopo e premissas) e 2 (princípios). |
| [`classificacao-e-mascaramento.md`](./classificacao-e-mascaramento.md) | 3 e 4 | A classificação de dados e o mascaramento. |
| [`retencao-e-exclusao.md`](./retencao-e-exclusao.md) | 5 e 6 | A política de retenção e o direito de exclusão. |
| [`acesso-segredos-e-logs.md`](./acesso-segredos-e-logs.md) | 7 e 8 | O acesso por papel e os segredos, credenciais e logs. |
| [`pontos-em-aberto.md`](./pontos-em-aberto.md) | 9 | Os pontos em aberto e sujeitos a revisão. É o dono único deles. |
| [`referencias.md`](./referencias.md) | 10 | As referências numeradas `[n]` citadas pelo documento. |

## 1. Escopo e premissas

### 1.1 Objetivo

Compliance e o encarregado de proteção de dados (DPO) exigem dado pessoal identificado, mascarado e com retenção definida ([US8](../../intention/user-stories.md)). O [contexto de negócio](../../intention/business-context.md#restricoes-negocio-inegociaveis) impõe ainda a minimização do dado de bureau ([restrição 2 da seção 12](../../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). Este documento fixa a política antes de qualquer desenho de armazenamento, porque a tensão entre o pedido de exclusão do titular e a guarda regulatória não se resolve depois.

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

- **Ferramenta, formato e adaptador.** Cada etapa é descrita pelo contrato que cumpre. A ferramenta é decisão de ADR (ingestão: [0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md); segredos: [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md); motor de consulta e consumo por nível: [0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md); contrato e observabilidade: [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).
- **O modelo de provisão.** O v1 não calcula a probabilidade de inadimplência (PD), a perda em caso de inadimplência (LGD) nem a exposição no momento da inadimplência (EAD).
- **Os papéis de controlador e operador dos terceiros** (parceiros, bureau, assessoria e fundo). O papel de cada um é o que o contrato definir, e o design não o assume antes do contrato ([seção 9, ponto 7](./pontos-em-aberto.md#pontos-em-aberto)).
- **A validação jurídica.** As bases legais e os prazos aqui são propostas a validar com Compliance e o DPO.

### 1.4 Premissas

1. A Zelo Crédito é tratada como agente de tratamento comum 🧭. Ela tem cerca de 1,5 mi de contratos ativos (P1 do contexto de negócio) e decide crédito com score. Por isso não se assume o benefício de agente de pequeno porte da Resolução CD/ANPD nº 2/2022 [11]. A Resolução afasta o benefício de quem faz tratamento de alto risco (art. 3, I), e o art. 4 inclui entre os critérios específicos a decisão tomada unicamente por tratamento automatizado que define perfil de crédito, quando combinada com larga escala ou efeito significativo sobre o titular [11] 🔗. A premissa fica a confirmar com Compliance.
2. As normas que sustentam a política são a LGPD [1], a Circular BCB nº 3.978/2020 [4] e a Resolução 4.966 do Conselho Monetário Nacional (Res. CMN 4.966) [6]. A sociedade de crédito direto (SCD) entra na Circular pelo critério genérico "instituições autorizadas a funcionar pelo Banco Central do Brasil" (art. 1) [4]. Conferido no texto consolidado, a SCD não é citada pelo nome em nenhum artigo da Circular, e a aplicação a ela é leitura do projeto 🧭. A Res. CMN 5.037 cita a SCD expressamente (art. 4, XX) [9] 🔗. As Res. CMN 4.966 e 4.893 valem para as "instituições autorizadas a funcionar pelo Banco Central do Brasil", e a SCD não está entre as excluídas por elas (4.966, art. 1, §1, I; 4.893, art. 1, parágrafo único) [6][21] 🔗.
3. A empresa é fictícia (contexto de negócio, seção 2). As normas citadas são reais, e o texto trata a Zelo como se estivesse sujeita a elas.

## 2. Princípios

1. **Minimização.** Durante a vida do contrato, guarda-se o mínimo de dado pessoal necessário. Encerrada essa vida, retém-se só o que uma obrigação legal ou regulatória exige. A premissa vem da [seção 12 do contexto de negócio](../../intention/business-context.md#restricoes-negocio-inegociaveis) e do princípio da necessidade (LGPD, art. 6, III) [1].
2. **Mascarar na borda de entrada**, depois da validação de contrato e antes da validação de qualidade, inclusive para o que vai à quarentena ([regra 6 das engineering guidelines](../engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda)). O payload bruto existe só em memória até o mascaramento, em todas as sources ([seção 4.3](./classificacao-e-mascaramento.md#43-bureau), para o bureau). A exceção é o arquivo cru das sources 5, 7 e 8, que fica em repouso no bucket de entrada até a expiração ([ponto 25](./pontos-em-aberto.md#pontos-em-aberto)).
3. **Segregar o identificador direto.** O conjunto que se reproduz no mês fechado guarda só o identificador substituto. Os identificadores diretos ficam numa tabela de mapeamento de acesso restrito.
4. **Reprodutibilidade de mês fechado sem dado pessoal em claro.** O mês fechado reproduz com valores e identificador substituto, não com nome ou CPF.
5. **Acesso mínimo por papel.** Dado pessoal em claro só por acesso excepcional, com trilha.
6. **Retenção por classe de dado**, cada uma com a norma que a sustenta. Nenhum prazo é adotado sem fonte ou sem marca 🧭.
