# Épico T1: Fonte simulada e contrato da source 1

Etapa: 01. Tarefa: T1. Issue-mãe: [#297](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/297). Data de abertura: 2026-12-17.
Estado: em andamento. PR A (domínio e contrato) implementado e com o gate local verde, sem commit; PR B (semeio) e PR C (infra e roteiro) por abrir.

## Desvios
- 2026-12-17: o estado deixa de ser derivado do CEP por tabela de faixas. A source passa a entregar `cidade`, `cep` e `estado`, e a borda só converte `estado` em UF. Motivo: a tabela oficial de faixas por UF não é acessível (CAPTCHA no site dos Correios) e as páginas de terceiros divergem em 8 UFs, e o desenvolvedor não quer o pipeline dependente de CEP nem de API. Fica para a issue filha `update_docs`: dicionário da source 1 (colunas `cidade` e `estado`), seção 4.1 do contrato por source e a premissa do estado derivado do CEP, ficha de carga, security design (cidade como família de endereço descartada) e `dim_cliente`.

## Issue #297: feat: T1 fonte simulada e contrato da source 1

- **Plano aprovado:** plano aceito em plan mode em 2026-12-17 (Effort High, 12 decisões), com 3 PRs empilhados e só o último com deploy; o desenho completo está no handoff de design (pasta não rastreada `issue-297/`, fora do `git add`).
  - A: domínio e contrato (contrato ODCS, `domain/borda.py`, `adapters/gerador_source1.py`, três arquivos de teste e este diário), sem nuvem.
  - B: semeador Postgres, tarefa, `pyproject` e `uv.lock`, Dockerfile e testes (`postgres_real` com `testcontainers`).
  - C: raiz Terraform `source1-replica`, SG `extracao`, segredos e `ops/ambiente.sh`.
- **O que fez:** PR A em `feat/297-source1-dominio-e-contrato`, 7 arquivos (limite de 10), sem tocar `docs/`, hooks, skills, `ci.yml` nem `pyproject.toml`.
  - Contrato ODCS da source 1, versão 1.0.0, três tabelas, `banco` na chave posição 1 (a extração a acrescenta), `estado` opcional (UF convertida do estado da source), `cpf_cliente` como único dado pessoal. O `zelo_sintetico.odcs.yaml` fica como está.
  - `aplicar_borda` na ordem banco, estado, `validar_lote`, mascaramento; `converter_para_uf` do estado que a source entrega, por sigla ou nome sem acento nem caixa (estado ausente ou desconhecido dá nulo, só a contagem em log). `cidade` e `cep` saem como colunas não declaradas.
  - `estado_em(semente, data)` puro, por (banco, tabela), na forma do dicionário: cada entidade nasce da semente e do identificador, e a data decide contratos nascidos, parcelas pagas, renegociação no dia 45 (contratos de índice final 3), estorno 10 dias depois do pagamento e baixa duplicada 3 dias depois (outro `id_pagamento`, mesma parcela, valor e data). Pagamentos só do mês corrente e do anterior; parcelas só em aberto.
  - Defeitos plantados com contagem fixa (`CONTAGEM_DE_DEFEITOS`): CPF ausente (2) e malformado (2), `status` fora do domínio (2), estado ausente (1) e desconhecido (1), `valor_devido` (2) e `valor_pago` (2) fora da faixa. Violação de contrato e duplicata de chave ficam nas fixtures.
  - Testes: `test_borda.py` (conversão das 27 UFs por sigla e por nome, ordem, canários de CPF, telefone, e-mail, endereço, cidade, CEP e renda em coluna, log e exceção), `test_contrato_source1.py` (tabela da seção 4.1 à mão, aborto com todas as violações) e `test_gerador_source1.py` (determinismo, estado por data com casos calculados à mão, perfil conferível, passagem pela borda).
- **O que mudou no plano:** as decisões 7 e 8 mudaram por fato novo do desenvolvedor (ver Desvios). Detalhes que o handoff deixou: a renegociação reescreve só as parcelas que vencem depois do dia 45 (ficam `renegociada` e vencem 60 dias depois); a mudança de 2026-12-17 (estado vem da source) substituiu a tabela de faixas de CEP.
- **Evidência da revisão:** duas revisões por subagente em contexto novo, com a checklist de 15 critérios da seção 4.7.
  - Primeira, sobre a versão que derivava o estado do CEP: sem achado de severidade alta; dois de média (mutações na tabela de CEP sobreviviam e a faixa 78900 a 78999 era nula) e vários de baixa, todos tratados. A tabela de CEP saiu depois, por decisão do desenvolvedor.
  - Segunda, sobre a versão atual (estado vem da source e a borda converte em UF): sem achado de média ou alta; dois de baixa tratados (docstrings de módulo acima de três linhas e a palavra "estado" no lugar de "situação" numa docstring). Mutações julgadas pelo código (retirar strip, acento ou caixa, trocar sigla, inverter a ordem da borda, logar o estado cru) caem em testes. Checklist: itens 1 a 14 sim, com ressalvas de gosto nos itens 5, 7, 8 e 10; item 15 sem teste de propriedade, porque o projeto não tem biblioteca para isso, e determinismo e unicidade de chave rodam com cinco sementes.
- **Decisões que viraram ADR ou correção:** nenhuma. A atualização de `docs/` vai na issue filha `update_docs`, depois do PR C.
