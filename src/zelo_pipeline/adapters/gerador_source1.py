"""Gerador de semente fixa da source 1 (réplica Postgres, bancos de crédito e de pagamentos).

`estado_em(semente, data)` é puro e devolve as tabelas na forma do dicionário, sem `banco`, com o contato e o
estado por extenso que a borda trata. A entidade nasce da semente e a data só decide a situação (regra 1).
"""

from __future__ import annotations

import calendar
import random
from datetime import date, datetime, time, timedelta
from typing import Any

import polars as pl

from zelo_pipeline.ports.leitor_de_lote import LeitorDeLote

INICIO = date(2026, 1, 1)
BANCO_CREDITO = "credito"
BANCO_PAGAMENTOS = "pagamentos"
BANCO_DA_TABELA = {"contratos": BANCO_CREDITO, "parcelas": BANCO_CREDITO, "pagamentos": BANCO_PAGAMENTOS}
PARCELAS_POR_CONTRATO = 3
CONTRATOS_POR_DIA = 2
CONTRATOS_PADRAO = 360  # seis safras, de janeiro a junho de 2026
DIAS_DE_RENEGOCIACAO = 45
ADIAMENTO_DA_RENEGOCIACAO = 60
ENCARGOS_DO_ATRASO = 1.02
CONDICOES_RENEGOCIADAS = "prazo das parcelas a vencer estendido em 60 dias"
DIAS_PARA_BAIXA = 90
DIAS_PARA_ESTORNO = 10
DIAS_PARA_BAIXA_DUPLICADA = 3

# Quantos registros carregam cada defeito plantado. Valem com os contratos do padrão e com ao menos dois
# pagamentos no mês (os de pagamento exigem data posterior a 2026-03); posição que o lote não alcança é ignorada.
CONTAGEM_DE_DEFEITOS = {
    "cpf_ausente": 2,
    "cpf_malformado": 2,
    "status_fora_do_dominio": 2,
    "estado_ausente": 1,
    "estado_desconhecido": 1,
    "valor_devido_fora_da_faixa": 2,
    "valor_pago_fora_da_faixa": 2,
}
# Posição, na ordem do identificador, do registro que carrega cada defeito.
_POSICOES_CONTRATOS = {
    "cpf_ausente": (2, 3),
    "cpf_malformado": (4, 5),
    "status_fora_do_dominio": (6, 7),
    "estado_ausente": (8,),
    "estado_desconhecido": (9,),
}
_CPFS_MALFORMADOS = ("11111111111", "123")
_STATUS_FORA_DO_DOMINIO = "cancelado"
_ESTADO_DESCONHECIDO = "Atlântida"

# Cidade, estado por extenso e os 5 primeiros dígitos de um CEP dessa cidade, por UF, escolhidos à mão.
LOCAL_POR_UF = {
    "SP": ("São Paulo", "São Paulo", "01310"),
    "RJ": ("Rio de Janeiro", "Rio de Janeiro", "22070"),
    "MG": ("Belo Horizonte", "Minas Gerais", "30110"),
    "BA": ("Salvador", "Bahia", "40020"),
    "PE": ("Recife", "Pernambuco", "50030"),
    "CE": ("Fortaleza", "Ceará", "60115"),
    "DF": ("Brasília", "Distrito Federal", "70040"),
    "GO": ("Goiânia", "Goiás", "74000"),
    "PR": ("Curitiba", "Paraná", "80010"),
    "RS": ("Porto Alegre", "Rio Grande do Sul", "90010"),
}

STATUS = ("ativo", "em_atraso", "quitado", "renegociado", "baixado")
_PRODUTOS = ("pessoal", "consignado", "veiculo")
_MEIOS = ("pix", "boleto", "debito_em_conta")

_ESQUEMAS = {
    "contratos": {
        "id_contrato": pl.String,
        "cpf_cliente": pl.String,
        "status": pl.String,
        "produto": pl.String,
        "id_parceiro": pl.String,
        "condicoes_renegociadas": pl.String,
        "data_origem": pl.Date,
        "valor_principal": pl.Float64,
        "quantidade_parcelas": pl.Int64,
        "taxa_juros_mensal": pl.Float64,
        "saldo_devedor": pl.Float64,
        "valor_atualizado": pl.Float64,
        "receita_juros_mes": pl.Float64,
        "updated_at": pl.Datetime,
        "telefone": pl.String,
        "email": pl.String,
        "endereco": pl.String,
        "cidade": pl.String,
        "cep": pl.String,
        "estado": pl.String,
        "renda_mensal": pl.Float64,
    },
    "parcelas": {
        "id_parcela": pl.String,
        "id_contrato": pl.String,
        "numero_parcela": pl.Int64,
        "situacao": pl.String,
        "data_vencimento": pl.Date,
        "valor_devido": pl.Float64,
        "updated_at": pl.Datetime,
    },
    "pagamentos": {
        "id_pagamento": pl.String,
        "id_parcela": pl.String,
        "valor_pago": pl.Float64,
        "data_pagamento": pl.Date,
        "situacao": pl.String,
        "meio_pagamento": pl.String,
        "updated_at": pl.Datetime,
    },
}


def _rng(semente: int, *partes: str) -> random.Random:
    """Sorteio próprio de uma entidade: depende só da semente e do identificador, nunca da data."""
    return random.Random(":".join([str(semente), *partes]))


def _cpf(rng: random.Random) -> str:
    """Gera um CPF fictício com dígitos verificadores válidos."""
    digitos = [rng.randint(0, 9) for _ in range(9)]
    for tamanho in (9, 10):
        soma = sum(d * peso for d, peso in zip(digitos, range(tamanho + 1, 1, -1)))
        digitos.append((soma * 10 % 11) % 10)
    return "".join(map(str, digitos))


def _origem(i: int) -> date:
    return INICIO + timedelta(days=i // CONTRATOS_POR_DIA)


def _momento(dia: date | None) -> datetime | None:
    return datetime.combine(dia, time(3)) if dia else None


def _parcelas_do_contrato(
    semente: int, id_contrato: str, origem: date, principal: float, renegocia_em: date | None
) -> list[dict[str, Any]]:
    """Sorteia o destino de cada parcela; o que acontece até a data fica para `_situacao_da_parcela`."""
    parcelas = []
    for n in range(1, PARCELAS_POR_CONTRATO + 1):
        id_parcela = f"{id_contrato}-P{n}"
        sorteio = _rng(semente, "parcela", id_parcela)
        vencimento = origem + timedelta(days=30 * n)
        renegociada = renegocia_em is not None and vencimento > renegocia_em
        paga = not renegociada and sorteio.random() < 0.8
        parcelas.append(
            {
                "id_parcela": id_parcela,
                "numero": n,
                "vencimento": vencimento,
                "valor": round(principal / PARCELAS_POR_CONTRATO, 2),
                "renegociada": renegociada,
                "data_pagamento": vencimento + timedelta(days=sorteio.randint(0, 5)) if paga else None,
                "estorna": sorteio.random() < 0.15,
                "duplica": sorteio.random() < 0.10,
                "meio": sorteio.choice(_MEIOS),
            }
        )
    return parcelas


def _situacao_da_parcela(p: dict[str, Any], renegocia_em: date | None, data: date) -> str:
    """Situação da parcela na data: paga, renegociada, vencida ou aberta."""
    pagamento = p["data_pagamento"]
    if pagamento is not None and pagamento <= data and not _estornado(p, data):
        return "paga"
    if p["renegociada"] and renegocia_em is not None and renegocia_em <= data:
        return "renegociada"
    return "vencida" if p["vencimento"] < data else "aberta"


def _estornado(p: dict[str, Any], data: date) -> bool:
    return bool(
        p["estorna"] and p["data_pagamento"] and data >= p["data_pagamento"] + timedelta(days=DIAS_PARA_ESTORNO)
    )


def _status(situacoes: list[str], parcelas: list[dict[str, Any]], data: date) -> str:
    """Status do contrato a partir das parcelas, em ordem de precedência."""
    if all(s == "paga" for s in situacoes):
        return "quitado"
    if "renegociada" in situacoes:
        return "renegociado"
    vencidas = [p["vencimento"] for p, s in zip(parcelas, situacoes) if s == "vencida"]
    if vencidas and min(vencidas) + timedelta(days=DIAS_PARA_BAIXA) <= data:
        return "baixado"
    return "em_atraso" if vencidas else "ativo"


def _saldo(parcelas: list[dict[str, Any]], situacoes: list[str]) -> float:
    return round(sum(p["valor"] for p, s in zip(parcelas, situacoes) if s != "paga"), 2)


def _receita_do_mes(
    parcelas: list[dict[str, Any]], renegocia_em: date | None, origem: date, taxa: float, data: date
) -> float:
    """Acumula, do começo do mês (ou da concessão) até a data, um dia de juro sobre o saldo de cada dia.

    Cada dia usa o saldo conhecido naquele dia: o estorno não reescreve os dias anteriores, e a receita não cai
    dentro do mês. Arredonda só no fim, para o erro de centavos não se somar dia a dia.
    """
    primeiro = max(origem, data.replace(day=1))
    dias_do_mes = calendar.monthrange(data.year, data.month)[1]
    acumulado = 0.0
    for n in range((data - primeiro).days + 1):
        dia = primeiro + timedelta(days=n)
        situacoes = [_situacao_da_parcela(p, renegocia_em, dia) for p in parcelas]
        acumulado += _saldo(parcelas, situacoes) * taxa / 100 / dias_do_mes
    return round(acumulado, 2)


def _plantar(linhas: list[dict[str, Any]], posicoes: tuple[int, ...], coluna: str, valor: Any) -> None:
    """Põe o defeito nas posições pedidas; posição que o lote não alcança é ignorada."""
    for posicao in posicoes:
        if posicao < len(linhas):
            linhas[posicao][coluna] = valor(linhas[posicao]) if callable(valor) else valor


def _linha_do_contrato(
    sorteio: random.Random,
    i: int,
    principal: float,
    parcelas: list[dict[str, Any]],
    situacoes: list[str],
    renegocia_em: date | None,
    data: date,
) -> dict[str, Any]:
    """Monta a linha de `contratos` com a situação derivada das parcelas na data."""
    origem = _origem(i)
    taxa = round(sorteio.uniform(1.5, 4.5), 2)
    cidade, estado, cep_base = LOCAL_POR_UF[sorteio.choice(sorted(LOCAL_POR_UF))]
    status = _status(situacoes, parcelas, data)
    saldo = _saldo(parcelas, situacoes)
    return {
        "id_contrato": f"C{i:04d}",
        "cpf_cliente": _cpf(sorteio),
        "status": status,
        "produto": sorteio.choice(_PRODUTOS),
        "id_parceiro": None if sorteio.random() < 0.4 else f"P{sorteio.randint(1, 5):02d}",
        "condicoes_renegociadas": CONDICOES_RENEGOCIADAS if "renegociada" in situacoes else None,
        "data_origem": origem,
        "valor_principal": principal,
        "quantidade_parcelas": PARCELAS_POR_CONTRATO,
        "taxa_juros_mensal": taxa,
        "saldo_devedor": saldo,
        "valor_atualizado": round(saldo * ENCARGOS_DO_ATRASO, 2) if status in ("em_atraso", "baixado") else None,
        "receita_juros_mes": _receita_do_mes(parcelas, renegocia_em, origem, taxa, data),
        "updated_at": None if i % 5 == 0 else _momento(origem),
        "telefone": f"119{sorteio.randint(10_000_000, 99_999_999)}",
        "email": f"cliente{i}@exemplo.test",
        "endereco": f"Rua Fictícia {sorteio.randint(1, 999)}, {i}",
        "cidade": cidade,
        "cep": cep_base + f"{sorteio.randint(0, 999):03d}",
        "estado": estado,
        "renda_mensal": float(sorteio.randrange(1_500, 15_000, 100)),
    }


def _linhas_da_parcela(
    p: dict[str, Any], situacao: str, i: int, data: date, janela: date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Monta a linha de `parcelas` (só em aberto) e as de `pagamentos` (com a baixa duplicada) da parcela."""
    parcelas: list[dict[str, Any]] = []
    pagamentos: list[dict[str, Any]] = []
    if situacao != "paga":
        vence = (
            p["vencimento"] + timedelta(days=ADIAMENTO_DA_RENEGOCIACAO)
            if situacao == "renegociada"
            else p["vencimento"]
        )
        parcelas.append(
            {
                "id_parcela": p["id_parcela"],
                "id_contrato": f"C{i:04d}",
                "numero_parcela": p["numero"],
                "situacao": situacao,
                "data_vencimento": vence,
                "valor_devido": p["valor"],
                "updated_at": None if p["numero"] == 1 and i % 4 == 0 else _momento(_origem(i)),
            }
        )
    pagou = p["data_pagamento"]
    if pagou is None or pagou > data or pagou < janela:
        return parcelas, pagamentos
    estornado = _estornado(p, data)
    base = {"id_parcela": p["id_parcela"], "valor_pago": p["valor"], "data_pagamento": pagou}
    base |= {"meio_pagamento": p["meio"], "updated_at": _momento(pagou)}
    situacao_pagamento = "estornado" if estornado else "confirmado"
    pagamentos.append({"id_pagamento": f"PG-{p['id_parcela']}", **base, "situacao": situacao_pagamento})
    if p["duplica"] and not estornado and data >= pagou + timedelta(days=DIAS_PARA_BAIXA_DUPLICADA):
        pagamentos.append({"id_pagamento": f"PG-{p['id_parcela']}-DUP", **base, "situacao": "confirmado"})
    return parcelas, pagamentos


def estado_em(
    semente: int, data: date, contratos: int = CONTRATOS_PADRAO, com_defeitos: bool = True
) -> dict[tuple[str, str], pl.DataFrame]:
    """Devolve o estado da source 1 na data, por (banco, tabela), na forma do dicionário."""
    linhas_c: list[dict[str, Any]] = []
    linhas_p: list[dict[str, Any]] = []
    linhas_g: list[dict[str, Any]] = []
    janela = (data.replace(day=1) - timedelta(days=1)).replace(day=1)
    for i in range(contratos):
        origem = _origem(i)
        if origem > data:
            continue
        id_contrato = f"C{i:04d}"
        sorteio = _rng(semente, "contrato", id_contrato)
        principal = float(sorteio.randrange(1_000, 20_000, 100))
        renegocia_em = origem + timedelta(days=DIAS_DE_RENEGOCIACAO) if i % 10 == 3 else None
        parcelas = _parcelas_do_contrato(semente, id_contrato, origem, principal, renegocia_em)
        situacoes = [_situacao_da_parcela(p, renegocia_em, data) for p in parcelas]
        linhas_c.append(_linha_do_contrato(sorteio, i, principal, parcelas, situacoes, renegocia_em, data))
        for p, situacao in zip(parcelas, situacoes):
            da_parcela, do_pagamento = _linhas_da_parcela(p, situacao, i, data, janela)
            linhas_p += da_parcela
            linhas_g += do_pagamento
    if com_defeitos:
        _plantar_defeitos(linhas_c, linhas_p, linhas_g)
    return {
        (BANCO_CREDITO, "contratos"): pl.DataFrame(linhas_c, schema=_ESQUEMAS["contratos"]),
        (BANCO_CREDITO, "parcelas"): pl.DataFrame(linhas_p, schema=_ESQUEMAS["parcelas"]),
        (BANCO_PAGAMENTOS, "pagamentos"): pl.DataFrame(linhas_g, schema=_ESQUEMAS["pagamentos"]),
    }


def _plantar_defeitos(
    contratos: list[dict[str, Any]], parcelas: list[dict[str, Any]], pagamentos: list[dict[str, Any]]
) -> None:
    """Planta os defeitos de qualidade nas posições fixas de cada tabela."""
    _plantar(contratos, _POSICOES_CONTRATOS["cpf_ausente"], "cpf_cliente", None)
    for posicao, cpf in zip(_POSICOES_CONTRATOS["cpf_malformado"], _CPFS_MALFORMADOS):
        _plantar(contratos, (posicao,), "cpf_cliente", cpf)
    _plantar(contratos, _POSICOES_CONTRATOS["status_fora_do_dominio"], "status", _STATUS_FORA_DO_DOMINIO)
    _plantar(contratos, _POSICOES_CONTRATOS["estado_ausente"], "estado", None)
    _plantar(contratos, _POSICOES_CONTRATOS["estado_desconhecido"], "estado", _ESTADO_DESCONHECIDO)
    _plantar(parcelas, (0, 1), "valor_devido", lambda linha: -linha["valor_devido"])
    _plantar(pagamentos, (0,), "valor_pago", 0.0)
    _plantar(pagamentos, (1,), "valor_pago", lambda linha: -linha["valor_pago"])


class GeradorSource1(LeitorDeLote):
    """Adaptador em memória da porta `LeitorDeLote` para a source 1, com semente fixa."""

    def __init__(self, semente: int, contratos: int = CONTRATOS_PADRAO, com_defeitos: bool = True) -> None:
        self._semente = semente
        self._contratos = contratos
        self._com_defeitos = com_defeitos

    def ler(self, tabela: str, data: date) -> pl.DataFrame:
        """Devolve o lote de `tabela` na data de processamento."""
        if tabela not in BANCO_DA_TABELA:
            raise ValueError(f"tabela {tabela} não existe na source 1")
        estado = estado_em(self._semente, data, self._contratos, self._com_defeitos)
        return estado[(BANCO_DA_TABELA[tabela], tabela)]
