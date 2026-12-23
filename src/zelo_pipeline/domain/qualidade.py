"""Regras de qualidade, quarentena e limite de rejeitados (regra 12, seção 2.3 das guidelines).

As regras saem do contrato ODCS: as declaradas em `quality` e as implícitas pela estrutura. O incremental
publica os bons; só o fechamento mensal aborta. Não valida contrato nem mascara.
"""

from __future__ import annotations

import calendar
import logging
import operator
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from functools import reduce
from typing import Any

import polars as pl

from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.contrato import RegraDeclarada, colunas_chave, colunas_pessoais, dominio
from zelo_pipeline.ports.contador_de_rejeitados import LoteGravado, Medicao

log = logging.getLogger("qualidade")

# Métricas do ODCS que o conversor traduz, mais as duas do CPF, que vêm de `dado_pessoal` e não do ODCS.
METRICA_VALOR_INVALIDO = "invalidValues"
METRICA_CHAVE_DUPLICADA = "duplicateValues"
METRICA_FAIXA_DE_LINHAS = "rowCount"
METRICA_CPF_AUSENTE = "cpfAusente"
METRICA_CPF_MALFORMADO = "cpfMalformado"

_ARGUMENTOS_DE_VALOR = ("validValues", "pattern", "minimum", "exclusiveMinimum", "maximum", "exclusiveMaximum")


class Modo(Enum):
    """Efeito do nível de erro: a carga incremental publica, o fechamento mensal aborta."""

    INCREMENTAL = "incremental"
    FECHAMENTO_MENSAL = "fechamento_mensal"


class TipoDeCarga(Enum):
    """Como a source entrega o mês: `foto` repete o mesmo registro em lotes, `delta` entrega cada registro uma vez.

    Pergunta-guia: o mesmo registro pode aparecer em mais de um lote? Sim é `foto`. O padrão é `delta`.
    """

    FOTO = "foto"
    DELTA = "delta"

    @classmethod
    def do_contrato(cls, odcs: dict[str, Any]) -> TipoDeCarga:
        """Lê o `tipo_de_carga` do contrato, ou levanta ValueError se o valor não é `foto` nem `delta`."""
        declarado = contrato.tipo_de_carga(odcs)
        try:
            return cls(declarado)
        except ValueError:
            raise ValueError(f"contrato {contrato.source(odcs)}: tipo_de_carga deve ser foto ou delta") from None


@dataclass(frozen=True)
class Limite:
    """Quanto de rejeição se tolera: contagem, proporção ou as duas. Padrão zero.

    Com as duas, só há excesso quando as duas são excedidas (a proporção sozinha abortaria
    um lote pequeno por causa de um registro ruim).
    """

    contagem: int | None = None
    proporcao: float | None = None

    def __post_init__(self) -> None:
        if self.contagem is None and self.proporcao is None:
            object.__setattr__(self, "contagem", 0)
        if (self.contagem or 0) < 0 or not 0 <= (self.proporcao or 0) <= 1:
            raise ValueError("limite fora do domínio: contagem >= 0 e proporção entre 0 e 1")

    @property
    def tolera_algo(self) -> bool:
        """Diz se o limite aceita algum rejeitado, caso em que a regra exige justificativa."""
        return bool(self.contagem) or bool(self.proporcao)

    def excedido(self, rejeitados: int, total: int) -> bool:
        """Diz se os rejeitados passam do limite declarado."""
        passou_contagem = self.contagem is None or rejeitados > self.contagem
        passou_proporcao = self.proporcao is None or (total > 0 and rejeitados / total > self.proporcao)
        return passou_contagem and passou_proporcao


@dataclass(frozen=True)
class Regra:
    """Regra de qualidade de uma tabela. `violacao` é verdadeira no registro que a viola.

    `metrica`, `coluna` e `argumentos` dizem de onde a regra veio, para o adaptador do Snowflake a traduzir
    para SQL sem olhar o nome. `contrato` é a source dona da regra.
    """

    nome: str
    versao: int
    tabela: str
    violacao: pl.Expr
    limite_aviso: Limite = field(default_factory=Limite)
    limite_erro: Limite = field(default_factory=Limite)
    justificativa: str | None = None
    metrica: str | None = None
    coluna: str | None = None
    argumentos: dict[str, Any] = field(default_factory=dict)
    contrato: str = ""

    def __post_init__(self) -> None:
        tolera = self.limite_aviso.tolera_algo or self.limite_erro.tolera_algo
        for campo in ("contagem", "proporcao"):
            aviso, erro = getattr(self.limite_aviso, campo), getattr(self.limite_erro, campo)
            if aviso is not None and erro is not None and aviso > erro:
                raise ValueError(f"regra {self.nome}: o limite de aviso não pode ser mais frouxo que o de erro")
        if tolera and not self.justificativa:
            raise ValueError(f"regra {self.nome}: tolerância maior que zero exige justificativa")


@dataclass(frozen=True)
class AvisoDeLote:
    """Faixa de linhas esperada por lote (`rowCount`): fora dela só há aviso, sem quarentena nem aborto."""

    contrato: str
    tabela: str
    nome: str
    minimo: float
    maximo: float


@dataclass(frozen=True)
class ResultadoRegra:
    """O que uma regra achou no lote e se passou dos limites de aviso e de erro."""

    regra: str
    versao: int
    rejeitados: int
    total: int
    aviso: bool
    erro: bool
    contrato: str = ""
    tabela: str = ""


@dataclass(frozen=True)
class Resultado:
    """Saída da avaliação: registros bons, quarentena (uma linha por regra violada) e o resultado por regra."""

    bons: pl.DataFrame
    quarentena: pl.DataFrame
    por_regra: list[ResultadoRegra]
    duplicatas_exatas: int


@dataclass(frozen=True)
class Contagem:
    """Rejeitados de uma regra de um contrato e o total que ela mediu (bruta mais rejeitados)."""

    contrato: str
    tabela: str
    regra: str
    rejeitados: int
    total: int

    def __post_init__(self) -> None:
        if not 0 <= self.rejeitados <= self.total:
            raise ValueError("contagem fora do domínio: 0 <= rejeitados <= total")


class LimiteExcedido(Exception):
    """O fechamento mensal passou do limite de rejeitados no nível de erro e não fecha."""


class LoteAusente(Exception):
    """O último lote do mês de uma carga em foto não existe, então o mês não fecha."""


class FechamentoImpedido(Exception):
    """Falta lote ou medição para contar o mês; a mensagem cita também as regras que já passaram do limite."""


@dataclass(frozen=True)
class Impedimento:
    """Tabela que não pôde ser contada por inteiro no fechamento, e o motivo."""

    contrato: str
    tabela: str
    motivo: str


def medicao_vale(regras: Sequence[Regra], medicao: Medicao | None, lote: LoteGravado) -> bool:
    """Diz se a medição prova o lote que a partição guarda agora; sem isso, a falta de rejeitado não prova nada.

    Vale a que avaliou todas as regras da tabela na versão atual, contou o mesmo total e não é anterior à última
    gravação do lote.
    """
    return (
        medicao is not None
        and {(r.nome, r.versao) for r in regras} <= medicao.regras
        and medicao.total == lote.total
        and (lote.gravado_em is None or lote.gravado_em <= medicao.medida_em)
    )


def lotes_do_fechamento(tipo: TipoDeCarga, mes: date, particoes: Iterable[date]) -> list[date]:
    """Escolhe os lotes (partições por data) que contam no fechamento do mês de `mes`.

    `foto` conta só o último dia do mês, porque o mesmo registro reaparece em cada lote e o último é o
    estado final; `delta` conta todos os lotes do mês. Partição de outro mês não entra.

    Raises:
        LoteAusente: na `foto`, se não há lote no último dia do mês.
    """
    do_mes = sorted({p for p in particoes if (p.year, p.month) == (mes.year, mes.month)})
    if tipo is TipoDeCarga.DELTA:
        return do_mes
    ultimo = date(mes.year, mes.month, calendar.monthrange(mes.year, mes.month)[1])
    if ultimo not in do_mes:
        raise LoteAusente(f"o último lote do mês {mes:%Y-%m} ({ultimo.isoformat()}) não existe")
    return [ultimo]


def somar_contagens(contagens: Iterable[Contagem]) -> list[Contagem]:
    """Soma as contagens da mesma regra de um contrato, para juntar os lotes de uma carga em `delta`."""
    somadas: dict[tuple[str, str, str], tuple[int, int]] = {}
    for c in contagens:
        rejeitados, total = somadas.get((c.contrato, c.tabela, c.regra), (0, 0))
        somadas[(c.contrato, c.tabela, c.regra)] = (rejeitados + c.rejeitados, total + c.total)
    return [Contagem(contrato_, tabela, regra, rej, tot) for (contrato_, tabela, regra), (rej, tot) in somadas.items()]


def _numero(valor: Any, onde: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        raise ValueError(f"{onde}: o argumento deve ser um número")
    return valor


def _violacao_de_valor(coluna: str, argumentos: dict[str, Any]) -> pl.Expr:
    """Monta a expressão do valor inválido: basta um argumento violado (ou lógico)."""
    c = pl.col(coluna)
    termos = []
    if "validValues" in argumentos:
        valores = argumentos["validValues"]
        # Lista de inteiros e decimais não vira série do Polars sem unificar o tipo.
        if any(isinstance(v, float) for v in valores):
            valores = [float(v) for v in valores]
        termos.append(~c.is_in(valores))
    if "pattern" in argumentos:
        # No Snowflake o REGEXP_LIKE exige o valor inteiro; aqui a âncora dá o mesmo efeito.
        termos.append(~c.str.contains(f"^(?:{argumentos['pattern']})$"))
    if "minimum" in argumentos:
        termos.append(c < argumentos["minimum"])
    if "exclusiveMinimum" in argumentos:
        termos.append(c <= argumentos["exclusiveMinimum"])
    if "maximum" in argumentos:
        termos.append(c > argumentos["maximum"])
    if "exclusiveMaximum" in argumentos:
        termos.append(c >= argumentos["exclusiveMaximum"])
    return reduce(operator.or_, termos)


def _conferir_operador_zero(d: RegraDeclarada, onde: str) -> None:
    if d.operadores != {"mustBe": 0}:
        raise ValueError(f"{onde}: a métrica {d.metrica} só aceita o operador mustBe: 0")


def _conferir_valor_invalido(d: RegraDeclarada, onde: str) -> str:
    """Confere a regra de valor inválido e devolve a coluna dela."""
    if d.coluna is None:
        raise ValueError(f"{onde}: {d.metrica} é regra de coluna")
    if not d.argumentos:
        raise ValueError(f"{onde}: {d.metrica} sem argumento")
    if desconhecidos := sorted(set(d.argumentos) - set(_ARGUMENTOS_DE_VALOR)):
        raise ValueError(f"{onde}: argumento sem tradução: {', '.join(desconhecidos)}")
    if "validValues" in d.argumentos:
        valores = d.argumentos["validValues"]
        if not isinstance(valores, list) or not valores:
            raise ValueError(f"{onde}: validValues deve ser uma lista não vazia")
        if not all(isinstance(v, str) for v in valores):
            for v in valores:
                _numero(v, f"{onde}: validValues")
    if "pattern" in d.argumentos and not isinstance(d.argumentos["pattern"], str):
        raise ValueError(f"{onde}: pattern deve ser um texto")
    for nome in ("minimum", "exclusiveMinimum", "maximum", "exclusiveMaximum"):
        if nome in d.argumentos:
            _numero(d.argumentos[nome], f"{onde}: {nome}")
    _conferir_operador_zero(d, onde)
    return d.coluna


def _conferir_chave_duplicada(d: RegraDeclarada, onde: str, colunas_da_tabela: list[str]) -> None:
    propriedades = d.argumentos.get("properties")
    if not isinstance(propriedades, list) or not propriedades:
        raise ValueError(f"{onde}: {d.metrica} exige arguments.properties")
    if ausentes := [p for p in propriedades if p not in colunas_da_tabela]:
        raise ValueError(f"{onde}: coluna que o contrato não declara: {', '.join(map(str, ausentes))}")
    if d.coluna is not None:
        raise ValueError(f"{onde}: {d.metrica} só vale no esquema da tabela")
    _conferir_operador_zero(d, onde)


def _aviso(d: RegraDeclarada, contrato_: str) -> AvisoDeLote:
    onde = f"regra {d.nome}"
    faixa = d.operadores.get("mustBeBetween")
    if (
        d.coluna is not None
        or list(d.operadores) != ["mustBeBetween"]
        or not isinstance(faixa, list)
        or len(faixa) != 2
    ):
        raise ValueError(f"{onde}: rowCount é do esquema e exige só mustBeBetween com dois números")
    minimo, maximo = (_numero(v, onde) for v in faixa)
    return AvisoDeLote(contrato_, d.tabela, d.nome, minimo, maximo)


def avisos_de_lote(odcs: dict[str, Any]) -> list[AvisoDeLote]:
    """Lista as faixas de linhas por lote que o contrato declara em `rowCount`."""
    nome = contrato.source(odcs)
    return [
        _aviso(d, nome)
        for t in odcs["schema"]
        for d in contrato.regras_declaradas(odcs, t["name"])
        if d.metrica == METRICA_FAIXA_DE_LINHAS
    ]


def _limite(dados: dict[str, Any], regra: str) -> Limite:
    contagem, proporcao = dados.get("contagem"), dados.get("proporcao")
    if contagem is not None and (isinstance(contagem, bool) or not isinstance(contagem, int)):
        raise ValueError(f"regra {regra}: a contagem do limite deve ser um inteiro")
    if proporcao is not None:
        _numero(proporcao, f"regra {regra}: a proporção do limite")
    if desconhecidos := sorted(set(dados) - {"contagem", "proporcao"}):
        raise ValueError(f"regra {regra}: campo de limite desconhecido: {', '.join(desconhecidos)}")
    return Limite(dados.get("contagem"), dados.get("proporcao"))


def _regra_declarada(d: RegraDeclarada, odcs: dict[str, Any]) -> Regra:
    """Converte uma regra de `quality` em `Regra`. Métrica sem tradução aborta o carregamento."""
    onde = f"regra {d.nome}"
    if d.metrica == METRICA_VALOR_INVALIDO:
        violacao = _violacao_de_valor(_conferir_valor_invalido(d, onde), d.argumentos)
    elif d.metrica == METRICA_CHAVE_DUPLICADA:
        _conferir_chave_duplicada(d, onde, contrato.colunas(odcs, d.tabela))
        violacao = pl.struct(d.argumentos["properties"]).is_duplicated()
    else:
        raise ValueError(f"{onde}: métrica {d.metrica} sem tradução")
    return Regra(
        d.nome,
        d.versao,
        d.tabela,
        violacao,
        _limite(d.limite_aviso, d.nome),
        _limite(d.limite_erro, d.nome),
        d.justificativa,
        d.metrica,
        d.coluna,
        d.argumentos,
        contrato.source(odcs),
    )


def _regras_de_dominio(odcs: dict[str, Any], tabela: str) -> list[Regra]:
    """Uma regra por coluna que declara `dominio`: o valor fora da lista é rejeitado."""
    regras = []
    for coluna in contrato.colunas(odcs, tabela):
        valores = dominio(odcs, tabela, coluna)
        if valores is not None:
            regras.append(
                Regra(
                    f"{coluna}_no_dominio",
                    1,
                    tabela,
                    ~pl.col(coluna).is_in(valores),
                    metrica=METRICA_VALOR_INVALIDO,
                    coluna=coluna,
                    argumentos={"validValues": valores},
                    contrato=contrato.source(odcs),
                )
            )
    return regras


def _regra_de_chave(odcs: dict[str, Any], tabela: str) -> Regra:
    """A chave primária que aparece com conteúdo diferente: a duplicata exata se deduplica antes."""
    chave = colunas_chave(odcs, tabela)
    return Regra(
        "chave_duplicada_conflitante",
        1,
        tabela,
        pl.struct(chave).is_duplicated(),
        metrica=METRICA_CHAVE_DUPLICADA,
        argumentos={"properties": chave},
        contrato=contrato.source(odcs),
    )


def _regras_de_cpf(odcs: dict[str, Any], tabela: str) -> list[Regra]:
    """CPF ausente e CPF malformado, lidos do `cpf_motivo` que o mascaramento grava."""
    if not (pessoais := colunas_pessoais(odcs, tabela)):
        return []
    return [
        Regra(
            nome,
            1,
            tabela,
            pl.col("cpf_motivo") == motivo,
            metrica=metrica,
            coluna=pessoais[0],
            contrato=contrato.source(odcs),
        )
        for nome, motivo, metrica in (
            ("cpf_presente", "ausente", METRICA_CPF_AUSENTE),
            ("cpf_formato_valido", "malformado", METRICA_CPF_MALFORMADO),
        )
    ]


def _regras_implicitas(odcs: dict[str, Any], tabela: str, com_chave: bool) -> list[Regra]:
    """Regras que a estrutura do contrato dá: domínio, chave conflitante e CPF (versão 1, limite zero)."""
    chave = [_regra_de_chave(odcs, tabela)] if com_chave else []
    return _regras_de_dominio(odcs, tabela) + chave + _regras_de_cpf(odcs, tabela)


def regras_do_contrato(odcs: dict[str, Any]) -> list[Regra]:
    """Monta as regras de cada tabela: as declaradas em `quality` e as implícitas pela estrutura.

    A chave conflitante implícita sai da chave primária, e só não existe se a tabela declara a sua com
    `duplicateValues`. A faixa de linhas (`rowCount`) não é regra de registro: sai em `avisos_de_lote`.

    Raises:
        ValueError: métrica ou argumento sem tradução, regra mal formada ou nome de regra repetido na tabela.
    """
    fonte = contrato.source(odcs)
    regras: list[Regra] = []
    for tabela in odcs["schema"]:
        nome = tabela["name"]
        declaradas = contrato.regras_declaradas(odcs, nome)
        avisos = [_aviso(d, fonte) for d in declaradas if d.metrica == METRICA_FAIXA_DE_LINHAS]
        da_tabela = [_regra_declarada(d, odcs) for d in declaradas if d.metrica != METRICA_FAIXA_DE_LINHAS]
        com_chave = not any(r.metrica == METRICA_CHAVE_DUPLICADA for r in da_tabela)
        da_tabela += _regras_implicitas(odcs, nome, com_chave)
        nomes = [r.nome for r in da_tabela] + [a.nome for a in avisos]
        if repetidos := sorted({n for n in nomes if nomes.count(n) > 1}):
            raise ValueError(f"tabela {nome}: nome de regra repetido: {', '.join(repetidos)}")
        regras += da_tabela
    return regras


def _avaliar_regra(lote: pl.DataFrame, regra: Regra, tabela: str) -> tuple[pl.Series, ResultadoRegra]:
    violados = lote.select(regra.violacao.fill_null(False).alias("v"))["v"]
    rejeitados, total = int(violados.sum()), lote.height
    resultado = ResultadoRegra(
        regra.nome,
        regra.versao,
        rejeitados,
        total,
        regra.limite_aviso.excedido(rejeitados, total),
        regra.limite_erro.excedido(rejeitados, total),
        regra.contrato,
        tabela,
    )
    return violados, resultado


def _registrar(regra: Regra, r: ResultadoRegra, parcial: bool = False) -> None:
    nivel = logging.ERROR if r.erro else logging.WARNING if r.aviso else logging.INFO
    log.log(
        nivel,
        "qualidade contrato=%s tabela=%s regra=%s versao=%d rejeitados=%d total=%d limite_aviso=%s limite_erro=%s%s",
        r.contrato,
        r.tabela,
        r.regra,
        r.versao,
        r.rejeitados,
        r.total,
        regra.limite_aviso,
        regra.limite_erro,
        " contagem parcial" if parcial else "",
    )


def avaliar(lote: pl.DataFrame, tabela: str, regras: list[Regra], modo: Modo, pessoais: tuple[str, ...]) -> Resultado:
    """Aplica as regras da tabela ao lote mascarado e decide pelo limite de rejeitados.

    Raises:
        LimiteExcedido: só no fechamento mensal, se uma regra passar do limite de erro.
        ValueError: se o lote ainda tem coluna pessoal em claro (pulou o mascaramento).
        `pessoais` lista as colunas pessoais do contrato e é obrigatório, para não falhar aberto.
    """
    if presentes := [c for c in pessoais if c in lote.columns]:
        raise ValueError(f"lote não mascarado: {len(presentes)} coluna(s) pessoal(is) em claro")
    deduplicado = lote.unique(maintain_order=True)
    duplicatas = lote.height - deduplicado.height
    log.info("qualidade tabela=%s duplicatas_exatas=%d", tabela, duplicatas)

    aplicaveis = [r for r in regras if r.tabela == tabela]
    quarentena = deduplicado.clear().with_columns(
        pl.lit(None, dtype=pl.String).alias("regra"), pl.lit(None, dtype=pl.Int64).alias("versao_regra")
    )
    rejeitado = pl.Series([False] * deduplicado.height, dtype=pl.Boolean)
    resultados = []
    for regra in aplicaveis:
        violados, resultado = _avaliar_regra(deduplicado, regra, tabela)
        _registrar(regra, resultado)
        resultados.append(resultado)
        rejeitado = rejeitado | violados
        achados = deduplicado.filter(violados).with_columns(
            pl.lit(regra.nome).alias("regra"), pl.lit(regra.versao, dtype=pl.Int64).alias("versao_regra")
        )
        quarentena = pl.concat([quarentena, achados])

    estourou = [r for r in resultados if r.erro]
    if modo is Modo.FECHAMENTO_MENSAL and estourou:
        detalhe = "; ".join(f"{r.regra} (rejeitados={r.rejeitados}, total={r.total})" for r in estourou)
        raise LimiteExcedido(f"fechamento mensal aborta na tabela {tabela}: {detalhe}")
    # O HMAC é evidência só da quarentena (regra 6): não segue para os registros bons.
    bons = deduplicado.filter(~rejeitado).drop("cpf_hmac", strict=False)
    return Resultado(bons, quarentena, resultados, duplicatas)


def _conferir_contagens(
    contagens: Sequence[Contagem], por_regra: dict[tuple[str, str, str], Regra], impedidas: set[tuple[str, str]]
) -> dict[tuple[str, str, str], Contagem]:
    medidas: dict[tuple[str, str, str], Contagem] = {}
    for c in contagens:
        chave = (c.contrato, c.tabela, c.regra)
        if chave not in por_regra:
            raise ValueError(f"contagem de regra desconhecida: {'.'.join(chave)}")
        if chave in medidas:
            raise ValueError(f"contagem repetida da regra {'.'.join(chave)}")
        medidas[chave] = c
    # Só a tabela impedida pode ficar sem contagem: nas demais, não medir não prova que está limpa.
    if faltam := [".".join(k) for k in por_regra if k not in medidas and k[:2] not in impedidas]:
        raise ValueError(f"regras sem contagem: {', '.join(faltam)}")
    return medidas


def _detalhar(estouradas: Sequence[ResultadoRegra], impedidas: set[tuple[str, str]]) -> str:
    return "; ".join(
        f"{r.contrato}.{r.tabela}.{r.regra} (rejeitados={r.rejeitados}, total={r.total}"
        f"{', contagem parcial' if (r.contrato, r.tabela) in impedidas else ''})"
        for r in estouradas
    )


def aplicar_limite(
    contagens: Sequence[Contagem], regras: Sequence[Regra], modo: Modo, impedimentos: Sequence[Impedimento] = ()
) -> list[ResultadoRegra]:
    """Decide o limite de rejeitados sobre as contagens de todas as regras de todos os contratos.

    No fechamento mensal aborta ao fim, listando todos os impedimentos e todas as regras que passaram do limite
    de erro, de todos os contratos. Só a tabela impedida dispensa contagem; o que dela foi contado é avaliado e
    marcado como parcial. Nas demais, regra sem contagem aborta em vez de passar. É lógica pura.

    Raises:
        FechamentoImpedido: há impedimento; cita também as regras estouradas.
        LimiteExcedido: só no fechamento mensal, sem impedimento, se alguma regra passar do limite de erro.
        ValueError: contagem de regra desconhecida ou repetida, regra sem contagem ou impedimento no incremental.
    """
    if impedimentos and modo is not Modo.FECHAMENTO_MENSAL:
        raise ValueError("impedimento só existe no fechamento mensal")
    por_regra = {(r.contrato, r.tabela, r.nome): r for r in regras}
    impedidas = {(i.contrato, i.tabela) for i in impedimentos}
    medidas = _conferir_contagens(contagens, por_regra, impedidas)

    resultados = []
    for chave, regra in por_regra.items():
        if (c := medidas.get(chave)) is None:
            continue
        resultado = ResultadoRegra(
            regra.nome,
            regra.versao,
            c.rejeitados,
            c.total,
            regra.limite_aviso.excedido(c.rejeitados, c.total),
            regra.limite_erro.excedido(c.rejeitados, c.total),
            regra.contrato,
            regra.tabela,
        )
        _registrar(regra, resultado, parcial=chave[:2] in impedidas)
        resultados.append(resultado)

    estouradas = [r for r in resultados if r.erro]
    if impedimentos:
        falhas = [f"{i.contrato}.{i.tabela}: {i.motivo}" for i in impedimentos]
        if estouradas:
            falhas.append(f"regras acima do limite: {_detalhar(estouradas, impedidas)}")
        raise FechamentoImpedido(f"fechamento mensal aborta: {'; '.join(falhas)}")
    if modo is Modo.FECHAMENTO_MENSAL and estouradas:
        raise LimiteExcedido(f"fechamento mensal aborta: {_detalhar(estouradas, impedidas)}")
    return resultados
