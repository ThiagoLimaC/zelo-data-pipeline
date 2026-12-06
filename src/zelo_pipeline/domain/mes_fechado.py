"""Regra do mês fechado (ADR 0011): período, prefixo, conferência de contagem, de retenção e de reprodução, metadados.

Lógica pura: não fala com o Snowflake nem com o S3. A soma de hash é calculada pelo adaptador; aqui só se compara.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

VERSAO = "v1"
MOTIVO = "publicação inicial"
ANOS_DE_RETENCAO = 5
MODO_DE_RETENCAO = "GOVERNANCE"

# Colunas que o critério de "igual" ignora na soma de hash. O dicionário das sources do domínio sintético
# declara "nenhuma"; uma source real com `updated_at` entraria aqui.
COLUNAS_FORA_DO_IGUAL: tuple[str, ...] = ()

_NIVEL = re.compile(r"^[a-z][a-z0-9_]*$")


class ContagemDivergente(Exception):
    """A contagem por arquivo do `COPY INTO` não bate com a da tabela: o unload é apagado e o mês não fecha."""


class MesNaoTerminado(Exception):
    """A data não é o último dia de um mês já terminado: fechar agora gravaria um mês parcial como `v1`."""


class HmacNaoEliminado(Exception):
    """Sobrou HMAC na quarentena do mês: a cópia não sai com ele."""


class ReproducaoDivergente(Exception):
    """A reexecução do mês não reproduz a cópia (contagem ou soma de hash): o mês não fecha."""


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


@dataclass(frozen=True)
class Assinatura:
    """O que se compara entre a cópia e a reexecução de um nível: a contagem de linhas e a soma de hash."""

    linhas: int
    soma_de_hash: int

    def __post_init__(self) -> None:
        """Recusa contagem ou soma negativa: o hash lido como inteiro sem sinal nunca dá valor negativo."""
        if self.linhas < 0 or self.soma_de_hash < 0:
            raise ValueError("linhas e soma de hash não podem ser negativas")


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


def soma_em_texto(soma: int) -> str:
    """Escreve a soma de hash em texto decimal, o formato do `metadados.json`."""
    return str(soma)


def soma_do_texto(texto: str) -> int:
    """Lê a soma de hash do `metadados.json`; recusa o que não é inteiro sem sinal, sem pôr o valor na mensagem."""
    if not texto.isascii() or not texto.isdigit():
        raise ValueError("soma de hash fora do formato: esperado texto decimal sem sinal")
    return int(texto)


def conferir_reproducao(nivel: str, antes: Assinatura, depois: Assinatura) -> Assinatura:
    """Compara a assinatura da cópia (`antes`) com a da reexecução (`depois`); devolve a segunda ou aborta.

    Raises:
        ReproducaoDivergente: se a contagem ou a soma de hash diferem. A mensagem traz só o nível e números.
    """
    diferencas = []
    if antes.linhas != depois.linhas:
        diferencas.append(f"contagem {antes.linhas} antes e {depois.linhas} depois")
    if antes.soma_de_hash != depois.soma_de_hash:
        diferencas.append(f"soma de hash {antes.soma_de_hash} antes e {depois.soma_de_hash} depois")
    if diferencas:
        raise ReproducaoDivergente(f"nível {nivel}: {', '.join(diferencas)}")
    return depois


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
    somas_de_hash: dict[str, str] | None = None,
) -> dict[str, object]:
    """Monta o `metadados.json` da versão. Só tem contagens e identificadores, nunca dado pessoal.

    Chamar só depois de conferir a retenção de todos os objetos: o campo `retencao_conferida`
    afirma isso. `dias_cobertos` diz quantos dias do mês têm partição, para um mês incompleto ficar
    visível no registro imutável. `somas_de_hash` é a soma por nível que a reexecução reproduziu, em texto decimal
    (`soma_em_texto`), para um leitor que usa double não perder precisão; sem ela o campo não entra.
    """
    dados: dict[str, object] = {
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
    if somas_de_hash is not None:
        dados["somas_de_hash"] = somas_de_hash
    return dados
