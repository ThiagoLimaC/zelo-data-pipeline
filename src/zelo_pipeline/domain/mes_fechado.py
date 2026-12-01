"""Regra do mês fechado (ADR 0011): período, prefixo, conferência de contagem e de retenção, metadados.

Lógica pura: não fala com o Snowflake nem com o S3. A reexecução e a soma de hash são da T6.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

VERSAO = "v1"
MOTIVO = "publicação inicial"
ANOS_DE_RETENCAO = 5
MODO_DE_RETENCAO = "GOVERNANCE"

_NIVEL = re.compile(r"^[a-z][a-z0-9_]*$")


class ContagemDivergente(Exception):
    """A contagem por arquivo do `COPY INTO` não bate com a da tabela: o unload é apagado e o mês não fecha."""


class MesNaoTerminado(Exception):
    """A data não é o último dia de um mês já terminado: fechar agora gravaria um mês parcial como `v1`."""


class HmacNaoEliminado(Exception):
    """Sobrou HMAC na quarentena do mês: a cópia não sai com ele."""


class VersaoJaExiste(Exception):
    """O prefixo da versão já tem objetos. Versão nova só nasce de correção, nunca de sobrescrita."""


class RetencaoNaoConferida(Exception):
    """Um objeto da cópia está sem a retenção pedida: a versão não é publicada."""


@dataclass(frozen=True)
class Periodo:
    """Mês de referência, de `inicio` (inclusive) até `fim` (exclusivo)."""

    mes: str
    inicio: date
    fim: date


@dataclass(frozen=True)
class ArquivoDescarregado:
    """Um arquivo do unload, com a contagem de linhas que o `DETAILED_OUTPUT` devolveu."""

    nome: str
    linhas: int

    def __post_init__(self) -> None:
        """Recusa contagem negativa."""
        if self.linhas < 0:
            raise ValueError("linhas do arquivo não pode ser negativo")


@dataclass(frozen=True)
class Retencao:
    """Retenção de um objeto, como o S3 a devolve."""

    modo: str
    ate: datetime


def periodo_do_mes(data: date) -> Periodo:
    """Devolve o mês de `data`, que é o mês de referência do fechamento."""
    inicio = data.replace(day=1)
    fim = date(inicio.year + 1, 1, 1) if inicio.month == 12 else date(inicio.year, inicio.month + 1, 1)
    return Periodo(mes=f"{inicio.year:04d}-{inicio.month:02d}", inicio=inicio, fim=fim)


def dias_do_mes(periodo: Periodo) -> int:
    """Conta os dias do mês de referência."""
    return (periodo.fim - periodo.inicio).days


def exigir_mes_terminado(data: date, hoje: date) -> None:
    """Aborta se `data` não é o último dia do mês ou se esse dia ainda não chegou.

    A `v1` nasce uma vez e fica travada por 5 anos: fechar no meio do mês a deixaria parcial.
    Isso garante que o mês acabou, e não que cada dia foi carregado (ver `dias_cobertos`).

    Raises:
        MesNaoTerminado: se a data não é o último dia do mês, ou ainda não passou.
    """
    periodo = periodo_do_mes(data)
    ultimo = periodo.fim - timedelta(days=1)
    if data != ultimo:
        raise MesNaoTerminado(f"a data {data} não é o último dia do mês {periodo.mes} ({ultimo})")
    if hoje <= ultimo:
        raise MesNaoTerminado(f"o mês {periodo.mes} só termina depois de {ultimo}")


def prefixo(nivel: str, mes: str, versao: str = VERSAO) -> str:
    """Devolve o prefixo do nível no bucket: `<nivel>/mes=AAAA-MM/<versao>/`."""
    if not _NIVEL.match(nivel):
        raise ValueError("nível fora do formato")
    return f"{nivel}/mes={mes}/{versao}/"


def conferir_contagem(nivel: str, arquivos: list[ArquivoDescarregado], linhas_da_tabela: int) -> int:
    """Confere a soma das linhas dos arquivos com a contagem da tabela; devolve a contagem ou aborta.

    Raises:
        ContagemDivergente: se as duas contagens diferem. A mensagem traz só números.
    """
    descarregadas = sum(a.linhas for a in arquivos)
    if descarregadas != linhas_da_tabela:
        raise ContagemDivergente(f"nível {nivel}: unload com {descarregadas} linhas, tabela com {linhas_da_tabela}")
    return descarregadas


def exigir_hmac_eliminado(restantes: int) -> None:
    """Aborta se a quarentena do mês ainda tem HMAC: a ordem do fechamento é eliminar e só então copiar."""
    if restantes:
        raise HmacNaoEliminado(f"{restantes} registros da quarentena ainda têm HMAC")


def retencao_ate(agora: datetime, anos: int = ANOS_DE_RETENCAO, dias: int | None = None) -> datetime:
    """Devolve o fim da retenção: `dias` depois de `agora` ou, sem dias, `anos` depois.

    Em anos, 29 de fevereiro cai no dia 28.

    Trunca ao segundo, porque o S3 devolve a data sem fração e a conferência compara com ela.

    Raises:
        ValueError: se `dias` não é positivo.
    """
    agora = agora.replace(microsecond=0)
    if dias is not None:
        if dias <= 0:
            raise ValueError("dias da retenção deve ser positivo")
        return agora + timedelta(days=dias)
    try:
        return agora.replace(year=agora.year + anos)
    except ValueError:
        return agora.replace(year=agora.year + anos, day=28)


def conferir_retencao(chave: str, retencao: Retencao | None, ate_minimo: datetime) -> None:
    """Confere o modo e o prazo da retenção de um objeto, ou levanta `RetencaoNaoConferida`."""
    if retencao is None:
        raise RetencaoNaoConferida(f"objeto {chave}: sem retenção")
    if retencao.modo != MODO_DE_RETENCAO:
        raise RetencaoNaoConferida(f"objeto {chave}: modo {retencao.modo}, esperado {MODO_DE_RETENCAO}")
    if retencao.ate < ate_minimo:
        raise RetencaoNaoConferida(f"objeto {chave}: retenção até {retencao.ate.isoformat()}, menor que o pedido")


def metadados(
    periodo: Periodo,
    linhas_por_nivel: dict[str, int],
    commit: str,
    imagem: str,
    publicado_em: datetime,
    ate: datetime,
    dias_cobertos: int,
) -> dict[str, object]:
    """Monta o `metadados.json` da versão. Só tem contagens e identificadores, nunca dado pessoal.

    Chamar só depois de conferir a retenção de todos os objetos: o campo `retencao_conferida`
    afirma isso. `dias_cobertos` diz quantos dias do mês têm partição, para um mês incompleto ficar
    visível no registro imutável. Sem o registro da aprovação, que fica fora da T5.
    """
    return {
        "mes_de_referencia": periodo.mes,
        "versao": VERSAO,
        "motivo": MOTIVO,
        "commit": commit,
        "imagem": imagem,
        "linhas_por_nivel": linhas_por_nivel,
        "dias_cobertos": dias_cobertos,
        "dias_do_mes": dias_do_mes(periodo),
        "publicado_em": publicado_em.isoformat(),
        "retencao_ate": ate.isoformat(),
        "retencao_conferida": True,
    }
