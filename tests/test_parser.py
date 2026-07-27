"""Testes da leitura da página da prefeitura.

O foco está na distinção entre as três situações que a versão anterior da
integração colapsava numa só: CPF inexistente, CPF sem débitos e página que
não pôde ser lida. Confundi-las devolvia ``R$ 0,00`` — indistinguível de
"está tudo pago" — e uma mudança no site passaria despercebida.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from conftest import parser

Debitos = parser.Debitos

# CPFs sinteticamente válidos, de uso corrente em testes. Não pertencem a
# ninguém: satisfazem apenas os dígitos verificadores.
CPF_VALIDO = "11144477735"
CPF_VALIDO_2 = "52998224725"


# --------------------------------------------------------------------------
# parse_response: os quatro desfechos possíveis
# --------------------------------------------------------------------------


def test_pagina_com_debitos_le_todos_os_valores(html):
    resultado = parser.parse_response(html("com_debitos"))

    assert resultado.owner == "FULANO DE TAL"
    assert resultado.has_debts is True
    assert resultado.total == pytest.approx(300.00)
    assert resultado.total_sem_desconto == pytest.approx(315.00)
    assert resultado.due_dates == [
        date(2026, 2, 10),
        date(2026, 3, 10),
        date(2026, 4, 10),
    ]


def test_divida_parcelada_nao_inventa_cota_unica(html):
    """Parcelamento de coleta de lixo não tem cota única.

    A página simplesmente não traz o rótulo. Responder ``0.0`` afirmaria que
    dá para quitar tudo de graça à vista; o certo é não ter resposta.
    """
    resultado = parser.parse_response(html("com_debitos"))

    assert resultado.total_unica is None


def test_pagina_com_cota_unica(html):
    resultado = parser.parse_response(html("com_debitos_cota_unica"))

    assert resultado.total_unica == pytest.approx(285.00)
    # A linha da cota única vem depois da de totais: não pode roubar a leitura
    # do total geral, que é o último valor com borda superior.
    assert resultado.total_sem_desconto == pytest.approx(315.00)


def test_inputs_escondidos_do_boleto_nao_viram_valores(html):
    """Cada parcela carrega um formulário com datas e valores em ``<input>``.

    O parser lê ``<div>`` e ``<td>``; se passasse a olhar ``value``, a data de
    correção do boleto entraria como vencimento e os totais mudariam.
    """
    bruto = html("com_debitos")
    assert 'name="dt_corrige" value="27/01/2026"' in bruto, "fixture perdeu o input"

    resultado = parser.parse_response(bruto)

    assert date(2026, 1, 27) not in resultado.due_dates
    assert len(resultado.due_dates) == 3


def test_pagina_sem_debitos_identifica_contribuinte_e_zera_valores(html):
    """Sem débito, zero é a resposta certa — e não uma ausência de resposta."""
    resultado = parser.parse_response(html("sem_debitos"))

    assert resultado.owner == "FULANO DE TAL"
    assert resultado.has_debts is False
    assert resultado.total == 0.0
    assert resultado.total_unica == 0.0
    assert resultado.total_sem_desconto == 0.0
    assert resultado.due_dates == []


def test_cpf_nao_cadastrado_levanta_erro_especifico(html):
    with pytest.raises(parser.CpfNotFoundError):
        parser.parse_response(html("cpf_invalido"))


def test_pagina_inicial_sem_contribuinte_e_layout_ilegivel(html):
    """A página do formulário, sem consulta feita, não identifica ninguém."""
    with pytest.raises(parser.UnparseableResponseError):
        parser.parse_response(html("pagina_inicial"))


# --------------------------------------------------------------------------
# O caso crítico: contribuinte identificado, mas nenhum valor legível
# --------------------------------------------------------------------------

_SPAN_NOME = (
    '<span class="mr-2 d-none d-lg-inline text-gray-600 small">FULANO DE TAL</span>'
)


def test_contribuinte_identificado_sem_valores_falha_em_vez_de_zerar():
    """Se o layout mudar, é obrigatório falhar.

    Devolver ``Debitos(total=0.0)`` aqui seria idêntico, na interface, a estar
    tudo quitado — o usuário perderia o vencimento sem nenhum sinal de erro.
    """
    pagina = f"<html><body>{_SPAN_NOME}<p>Layout novo, nada reconhecível.</p></body></html>"

    with pytest.raises(parser.UnparseableResponseError):
        parser.parse_response(pagina)


@pytest.mark.parametrize(
    ("descricao", "corpo"),
    [
        ("só VALORES TOTAIS", "<table><tr><td>VALORES TOTAIS:</td><td>10,00</td></tr></table>"),
        ("só VALOR TOTAL ÚNICA", "<table><tr><td>VALOR TOTAL ÚNICA:</td><td>9,50</td></tr></table>"),
        (
            "só o total com borda superior",
            '<div style="border-top:#999999 1px solid;">10,00</div>',
        ),
    ],
)
def test_um_unico_valor_legivel_ja_e_suficiente(descricao, corpo):
    """Um valor lido basta: a página é reconhecível, ainda que parcialmente."""
    resultado = parser.parse_response(f"<html><body>{_SPAN_NOME}{corpo}</body></html>")

    assert resultado.has_debts is True
    assert (
        resultado.total or resultado.total_unica or resultado.total_sem_desconto
    ), descricao


def test_sem_contribuinte_e_sem_mensagem_conhecida_falha():
    with pytest.raises(parser.UnparseableResponseError):
        parser.parse_response("<html><body>manutenção programada</body></html>")


# --------------------------------------------------------------------------
# next_due
# --------------------------------------------------------------------------


def _debitos(*dias: int) -> Debitos:
    hoje = date.today()
    return Debitos(
        owner="FULANO",
        has_debts=True,
        due_dates=[hoje + timedelta(days=d) for d in dias],
    )


def test_next_due_inclui_parcela_que_vence_hoje():
    """Regressão: a versão anterior comparava com ``datetime.today()``.

    Como um ``datetime`` de hoje carrega a hora atual, ele é maior que a
    meia-noite da data de vencimento — a parcela sumia justamente no dia em
    que o aviso importa.
    """
    assert _debitos(0, 30).next_due == date.today()


def test_next_due_escolhe_o_vencimento_futuro_mais_proximo():
    assert _debitos(60, 5, 30).next_due == date.today() + timedelta(days=5)


def test_next_due_ignora_vencimentos_passados():
    assert _debitos(-30, -1, 7).next_due == date.today() + timedelta(days=7)


def test_next_due_e_none_quando_tudo_ja_venceu():
    assert _debitos(-10, -1).next_due is None


def test_next_due_e_none_sem_datas():
    assert Debitos(owner="FULANO", has_debts=False).next_due is None


# --------------------------------------------------------------------------
# Utilitários
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("1.234,56", 1234.56),
        ("R$ 1.234,56", 1234.56),
        ("412,19", 412.19),
        ("1.180,00", 1180.0),
        ("10", 10.0),
        ("1.234.567,89", 1234567.89),
        ("", None),
        ("   ", None),
        ("sem valor", None),
    ],
)
def test_parse_money(entrada, esperado):
    resultado = parser.parse_money(entrada)
    if esperado is None:
        assert resultado is None
    else:
        assert resultado == pytest.approx(esperado)


@pytest.mark.parametrize("cpf", [CPF_VALIDO, CPF_VALIDO_2, "111.444.777-35"])
def test_is_valid_cpf_aceita_cpf_bem_formado(cpf):
    assert parser.is_valid_cpf(cpf) is True


@pytest.mark.parametrize(
    "cpf",
    [
        "11144477734",  # dígito verificador errado
        "11111111111",  # todos iguais
        "00000000000",
        "1114447773",  # curto
        "111444777351",  # longo
        "",
        "abcdefghijk",
    ],
)
def test_is_valid_cpf_rejeita_cpf_malformado(cpf):
    assert parser.is_valid_cpf(cpf) is False


def test_mask_cpf_nao_expoe_os_primeiros_digitos():
    mascarado = parser.mask_cpf(CPF_VALIDO)

    assert mascarado == "***.***.777-35"
    assert CPF_VALIDO[:6] not in mascarado


def test_mask_cpf_aceita_cpf_formatado():
    assert parser.mask_cpf("111.444.777-35") == "***.***.777-35"


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Não foram localizados débitos", "NAO FORAM LOCALIZADOS DEBITOS"),
        ("  espaços   colapsados  ", "ESPACOS COLAPSADOS"),
        ("VALOR TOTAL ÚNICA:", "VALOR TOTAL UNICA:"),
        ("linha\ncom\tquebras", "LINHA COM QUEBRAS"),
    ],
)
def test_normalize(entrada, esperado):
    assert parser.normalize(entrada) == esperado


def test_parse_cpf_digits_remove_pontuacao():
    assert parser.parse_cpf_digits("111.444.777-35") == CPF_VALIDO
