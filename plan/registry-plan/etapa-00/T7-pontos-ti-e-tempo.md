# Épico T7: Registrar o resultado dos pontos `ti-` e o tempo da etapa

Etapa: 00. Tarefa: T7. Issue-mãe: nenhuma, etapa fechada antes do formato novo. Data de abertura: 2026-11-09.
Estado: concluído em 2026-12-06.

## Desvios
- Nenhum.

## Issue #103: docs: registrar o resultado dos pontos ti- e o tempo da etapa

Data de abertura: 2026-11-09. Diário escrito na migração do formato antigo: a issue não teve diário na época.

- **Plano aprovado:** não registrado no formato antigo. O escopo da issue era registrar o resultado de cada ponto `ti-` da etapa nos documentos donos, pelo fluxo normal de documentação com `impacto.py`, e o tempo real informado pelo desenvolvedor, na linha "Tempo gasto" do tópico.
- **O que fez:** o [PR 228](https://github.com/ThiagoLimaC/zelo-data-pipeline/pull/228), mergeado em 2026-12-06, registrou o resultado dos pontos nos documentos donos: as ADRs [0005](../../../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [0009](../../../docs/decisions/0009-transformar-com-dbt-core.md#decisão), [0011](../../../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão), [0012](../../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão) e [0017](../../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão), os [pontos em aberto da infraestrutura](../../../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto), os [componentes e o custo](../../../docs/design/infrastructure-design/componentes-e-custo.md#componentes) e os [pontos em aberto da consistência do mês fechado](../../../docs/design/lld/consistencia-mes-fechado.md#pontos-em-aberto). O tempo da etapa entrou na linha "Tempo gasto" da ficha. O resultado de cada ponto fica no documento dono, e os pontos que seguem sem medição ficam marcados lá, sem cópia aqui.
- **O que mudou no plano:** não registrado no formato antigo.
- **Evidência da revisão:** não registrada no formato antigo.
- **Decisões que viraram ADR ou correção:** nenhuma ADR nova; os resultados estão nos documentos donos listados acima.
