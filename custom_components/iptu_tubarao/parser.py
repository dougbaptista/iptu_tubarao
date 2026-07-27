"""Lógica pura de leitura da página da prefeitura.

Não importa nada do Home Assistant: tudo aqui é síncrono e testável com o HTML
gravado em ``tests/fixtures``.

O ponto central deste módulo é distinguir **três** situações que a versão
anterior tratava como uma só:

* o CPF não foi localizado no sistema;
* o CPF existe e não há débitos;
* o CPF existe, há débitos, mas a página não pôde ser interpretada.

Antes, qualquer falha de leitura virava ``R$ 0,00`` e "sem débito" — visualmente
idêntico a estar tudo quitado. Uma mudança no site da prefeitura passaria
despercebida indefinidamente.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime

from bs4 import BeautifulSoup

_LOGGER = logging.getLogger(__name__)

SEL_OWNER = "span.mr-2.d-none.d-lg-inline.text-gray-600.small"

RE_SEM_DEBITOS = re.compile(r"NAO FORAM LOCALIZADOS DEBITOS")
RE_ACESSO_INVALIDO = re.compile(r"INFORMACOES DE ACESSO ESTAO INVALIDAS")
RE_DATA = re.compile(r"^\d{2}/\d{2}/\d{4}$")

LABEL_TOTAL = "VALORES TOTAIS"
LABEL_TOTAL_UNICA = "VALOR TOTAL UNICA"

_ESPACOS = re.compile(r"\s+")


class IptuError(Exception):
    """Erro base da integração."""


class SiteUnavailableError(IptuError):
    """O site da prefeitura não respondeu como esperado."""


class CpfNotFoundError(IptuError):
    """O CPF não foi localizado no sistema da prefeitura."""


class UnparseableResponseError(IptuError):
    """Há débitos, mas o layout da página mudou e não pôde ser lido."""


@dataclass
class Debitos:
    """Resultado da consulta."""

    owner: str
    has_debts: bool
    # ``0.0`` só quando não há débito nenhum, onde zero é a resposta correta.
    # Havendo débito, um rótulo ausente na página vira ``None``: a dívida pode
    # simplesmente não ter aquela modalidade — parcelamento de coleta de lixo
    # não tem cota única, por exemplo — e dizer "R$ 0,00" seria afirmar que ela
    # sai de graça.
    total: float | None = 0.0
    total_unica: float | None = 0.0
    total_sem_desconto: float | None = 0.0
    due_dates: list[date] = field(default_factory=list)

    @property
    def next_due(self) -> date | None:
        """Vencimento mais próximo que ainda não passou.

        Compara datas, não instantes: com ``datetime.today()`` uma parcela que
        vence hoje era descartada, justamente no dia em que o aviso importa.
        """
        hoje = date.today()
        futuras = [d for d in self.due_dates if d >= hoje]
        return min(futuras) if futuras else None


def normalize(texto: str) -> str:
    """Maiúsculas, sem acento e com espaços colapsados, para comparação."""
    sem_acento = (
        unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode("ascii")
    )
    return _ESPACOS.sub(" ", sem_acento).upper().strip()


def parse_money(texto: str) -> float | None:
    """Converte ``1.234,56`` em ``1234.56``."""
    limpo = re.sub(r"[^\d,.-]", "", texto or "")
    if not limpo:
        return None
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return None


def parse_cpf_digits(valor: str) -> str:
    """Deixa só os dígitos do CPF."""
    return re.sub(r"\D", "", valor or "")


def is_valid_cpf(cpf: str) -> bool:
    """Valida o CPF pelos dígitos verificadores.

    Roda localmente: erra menos e é instantâneo, ao contrário de perguntar ao
    site — que confundia indisponibilidade de rede com CPF inválido.
    """
    digitos = parse_cpf_digits(cpf)
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False

    for tamanho in (9, 10):
        soma = sum(
            int(digitos[i]) * (tamanho + 1 - i) for i in range(tamanho)
        )
        resto = (soma * 10) % 11
        if resto == 10:
            resto = 0
        if resto != int(digitos[tamanho]):
            return False
    return True


def mask_cpf(cpf: str) -> str:
    """``05361470945`` -> ``***.***.709-45``.

    Os sensores e o título da entrada passam a exibir a forma mascarada: o CPF
    completo não precisa circular pelo registro de entidades, pelo histórico do
    recorder nem pelos backups.
    """
    digitos = parse_cpf_digits(cpf).zfill(11)
    return f"***.***.{digitos[6:9]}-{digitos[9:]}"


def _valor_por_rotulo(soup: BeautifulSoup, rotulo: str) -> float | None:
    """Acha a célula cujo texto é o rótulo e lê o valor da célula seguinte."""
    alvo = normalize(rotulo).rstrip(":")
    for celula in soup.find_all("td"):
        if normalize(celula.get_text()).rstrip(":") == alvo:
            vizinha = celula.find_next("td")
            if vizinha is not None:
                return parse_money(vizinha.get_text())
    return None


def _datas_de_vencimento(soup: BeautifulSoup) -> list[date]:
    """Coleta as datas no formato dd/mm/aaaa presentes na página."""
    encontradas: set[date] = set()
    for div in soup.find_all("div"):
        texto = div.get_text(strip=True)
        if RE_DATA.match(texto):
            try:
                encontradas.add(datetime.strptime(texto, "%d/%m/%Y").date())
            except ValueError:
                continue
    return sorted(encontradas)


def _total_sem_desconto(soup: BeautifulSoup) -> float | None:
    """Último valor da coluna de totais, abaixo da linha divisória.

    O layout marca esse total com uma borda superior. A versão anterior casava
    a string exata do ``style``; aqui basta conter ``border-top``, o que
    sobrevive a mudanças de cor e espaçamento.
    """
    candidatos: list[float] = []
    for div in soup.find_all("div", style=True):
        if "border-top" not in div["style"].lower():
            continue
        valor = parse_money(div.get_text(strip=True))
        if valor is not None:
            candidatos.append(valor)
    return candidatos[-1] if candidatos else None


def parse_response(html: str) -> Debitos:
    """Interpreta a resposta da consulta.

    Levanta ``CpfNotFoundError`` se o acesso não foi aceito e
    ``UnparseableResponseError`` se há débitos mas nada pôde ser lido.
    """
    soup = BeautifulSoup(html, "html.parser")
    texto = normalize(soup.get_text())

    elemento_nome = soup.select_one(SEL_OWNER)
    owner = elemento_nome.get_text(strip=True) if elemento_nome else ""

    if not owner:
        if RE_ACESSO_INVALIDO.search(texto):
            raise CpfNotFoundError(
                "CPF não localizado no sistema da Prefeitura de Tubarão."
            )
        raise UnparseableResponseError(
            "Não foi possível identificar o contribuinte na resposta. "
            "O site da prefeitura provavelmente mudou de layout."
        )

    if RE_SEM_DEBITOS.search(texto):
        return Debitos(owner=owner, has_debts=False)

    total = _valor_por_rotulo(soup, LABEL_TOTAL)
    total_unica = _valor_por_rotulo(soup, LABEL_TOTAL_UNICA)
    sem_desconto = _total_sem_desconto(soup)
    datas = _datas_de_vencimento(soup)

    # Contribuinte identificado, sem a frase de "nenhum débito" e sem nenhum
    # valor legível: o layout mudou. Falhar aqui é essencial — devolver zeros
    # seria indistinguível de estar tudo quitado.
    if total is None and total_unica is None and sem_desconto is None:
        raise UnparseableResponseError(
            "Há débitos na conta, mas nenhum valor pôde ser lido da página. "
            "O layout do site da prefeitura provavelmente mudou."
        )

    if total is None:
        _LOGGER.warning("Rótulo '%s' não encontrado na página", LABEL_TOTAL)
    if not datas:
        _LOGGER.warning("Nenhuma data de vencimento encontrada na página")

    return Debitos(
        owner=owner,
        has_debts=True,
        total=total,
        total_unica=total_unica,
        total_sem_desconto=sem_desconto,
        due_dates=datas,
    )
