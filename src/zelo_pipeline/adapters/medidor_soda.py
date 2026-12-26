"""Adaptador da porta `MedidorDeQualidade` com o Soda Core v4 sobre o Snowflake (ADR 0012).

Gera o contrato do Soda do ODCS, roda o `failed_rows` por regra e devolve só nome e resultado.
O Soda Core não guarda os registros reprovados: a quarentena é da porta `Quarentena`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from typing import Any

import yaml
from soda_core.common.yaml import ContractYamlSource, DataSourceYamlSource
from soda_core.contracts.contract_verification import ContractVerificationSession

from zelo_pipeline.adapters.checks_soda import (
    ESQUEMA_BRUTA,
    contrato_soda,
    prefixo_da_source,
    qualificada,
    regras_sql,
    relacao,
)
from zelo_pipeline.domain.qualidade import avisos_de_lote
from zelo_pipeline.ports.medidor_de_qualidade import MedidorDeQualidade, ResultadoCheck

log = logging.getLogger("medidor_soda")

NOME_FONTE = "zelo"


class MedicaoFalhou(Exception):
    """O Soda não conseguiu medir (erro de contrato, de conexão ou de consulta), e não achou reprovado."""


def fonte_snowflake_yaml(
    conta: str, usuario: str, chave_pem: str, passphrase: str, banco: str, warehouse: str, papel: str
) -> str:
    """Monta o YAML da fonte de dados do Soda com o par de chaves do usuário de serviço (ADR 0009)."""
    return yaml.safe_dump(
        {
            "name": NOME_FONTE,
            "type": "snowflake",
            "connection": {
                "account": conta,
                "user": usuario,
                "private_key": chave_pem,
                "private_key_passphrase": passphrase,
                "database": banco,
                "warehouse": warehouse,
                "role": papel,
            },
        },
        sort_keys=False,
    )


class MedidorSoda(MedidorDeQualidade):
    """Mede as regras de uma tabela na partição, lendo a tabela externa da camada bruta."""

    def __init__(
        self,
        odcs: dict[str, Any],
        fonte_yaml: str,
        banco: str,
        executar: Callable[..., Any] = ContractVerificationSession.execute,
    ) -> None:
        self._odcs = odcs
        self._fonte_yaml = fonte_yaml
        self._banco = banco
        self._executar = executar

    def medir(self, tabela: str, data_processamento: date) -> list[ResultadoCheck]:
        """Roda o contrato do Soda da tabela; um resultado por regra medida."""
        prefixo = prefixo_da_source(self._odcs)
        bruta = qualificada(self._banco, ESQUEMA_BRUTA, tabela, prefixo)
        regras = regras_sql(self._odcs, tabela, bruta, data_processamento)
        dataset = f"{NOME_FONTE}/{self._banco}/{ESQUEMA_BRUTA}/{relacao(tabela, prefixo)}"
        contrato = contrato_soda(self._odcs, tabela, regras, dataset, data_processamento)
        sessao = self._executar(
            contract_yaml_sources=[ContractYamlSource.from_str(contrato)],
            data_source_yaml_sources=[DataSourceYamlSource.from_str(self._fonte_yaml)],
        )
        if sessao.has_errors:
            # Só o tamanho do relato: a mensagem do Soda pode trazer a conexão ou a consulta.
            raise MedicaoFalhou(f"o Soda não mediu a tabela {tabela}: {len(sessao.get_errors())} erro(s)")
        resultados = [r for v in sessao.contract_verification_results for r in v.check_results]
        # Check não avaliado ou excluído não prova que a regra passou: aborta em vez de calar.
        if nao_medidos := [r for r in resultados if not (r.is_passed or r.is_failed or r.is_warned)]:
            raise MedicaoFalhou(f"o Soda não avaliou {len(nao_medidos)} regra(s) da tabela {tabela}")
        # A faixa de linhas só avisa: vai para o log e fica fora do resultado, que decide a quarentena.
        faixas = {a.nome for a in avisos_de_lote(self._odcs) if a.tabela == tabela}
        medidas = []
        for r in resultados:
            nome = r.check.qualifier or r.check.name
            if nome not in faixas:
                medidas.append(ResultadoCheck(nome, r.is_failed or r.is_warned))
            elif r.is_failed or r.is_warned:
                log.warning(
                    "qualidade tabela=%s data=%s faixa_de_linhas=%s fora_da_faixa", tabela, data_processamento, nome
                )
        return medidas
