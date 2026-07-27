"""Testes do fluxo de configuração, com o Home Assistant de verdade.

O HTTP é mockado, não o parser: cada caso passa pelo GET, pelo POST e pela
leitura do HTML real capturado do site. É isso que dá confiança de que a
mensagem certa chega à tela — o defeito que motivou a reescrita era justamente
o fluxo dizer "CPF inválido" para um CPF correto com o site fora do ar.
"""

from __future__ import annotations

import pytest

# Sem o Home Assistant instalado sobra a suíte do parser, que não depende dele.
pytest.importorskip("pytest_homeassistant_custom_component")

import aiohttp  # noqa: E402
from conftest import ler_fixture  # noqa: E402
from homeassistant.config_entries import SOURCE_USER  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.iptu_tubarao.const import BASE_URL, CONF_CPF, DOMAIN  # noqa: E402

CPF = "11144477735"
CPF_FORMATADO = "111.444.777-35"
CPF_MASCARADO = "***.***.777-35"


@pytest.fixture(autouse=True)
def _ambiente(enable_custom_integrations, sessao_mockada):
    """Loader enxergando a integração e HTTP mockado em todos os testes."""


@pytest.fixture(autouse=True)
def _sem_setup_real():
    """Impede que criar a entrada dispare o setup completo da integração.

    Aqui o alvo é o fluxo; o setup tem os seus próprios testes.
    """
    from unittest.mock import patch

    with patch(
        "custom_components.iptu_tubarao.async_setup_entry", return_value=True
    ):
        yield


async def _abrir_fluxo(hass: HomeAssistant) -> str:
    resultado = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    assert resultado["type"] is FlowResultType.FORM
    assert resultado["step_id"] == "user"
    assert not resultado["errors"]
    return resultado["flow_id"]


async def _responder(hass: HomeAssistant, cpf: str) -> dict:
    return await hass.config_entries.flow.async_configure(
        await _abrir_fluxo(hass), {CONF_CPF: cpf}
    )


def _consulta_ok(aioclient_mock, pagina: str = "com_debitos") -> None:
    aioclient_mock.get(BASE_URL, text=ler_fixture("pagina_inicial"))
    aioclient_mock.post(BASE_URL, text=ler_fixture(pagina))


# --------------------------------------------------------------------------
# Caminho feliz
# --------------------------------------------------------------------------


async def test_cpf_valido_cria_a_entrada(hass: HomeAssistant, aioclient_mock) -> None:
    _consulta_ok(aioclient_mock)

    resultado = await _responder(hass, CPF)

    assert resultado["type"] is FlowResultType.CREATE_ENTRY
    assert resultado["data"] == {CONF_CPF: CPF}


async def test_titulo_da_entrada_nao_expoe_o_cpf(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """O título aparece na lista de integrações e nos logs."""
    _consulta_ok(aioclient_mock)

    resultado = await _responder(hass, CPF)

    assert resultado["title"] == f"IPTU Tubarão ({CPF_MASCARADO})"
    assert CPF[:6] not in resultado["title"]


async def test_cpf_pontuado_e_normalizado_para_digitos(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _consulta_ok(aioclient_mock)

    resultado = await _responder(hass, CPF_FORMATADO)

    assert resultado["type"] is FlowResultType.CREATE_ENTRY
    assert resultado["data"][CONF_CPF] == CPF


async def test_cpf_sem_debitos_tambem_e_aceito(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Estar em dia não é motivo para recusar a configuração."""
    _consulta_ok(aioclient_mock, "sem_debitos")

    resultado = await _responder(hass, CPF)

    assert resultado["type"] is FlowResultType.CREATE_ENTRY


async def test_o_cpf_vai_no_formulario_da_consulta(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Sem o CPF no POST a prefeitura devolveria a página de qualquer um."""
    _consulta_ok(aioclient_mock)

    await _responder(hass, CPF_FORMATADO)

    _, _, dados, _ = aioclient_mock.mock_calls[-1]
    assert dados == {"documento": CPF, "inscricao": "", "st_menu": "1"}


# --------------------------------------------------------------------------
# Erros, cada um com a sua mensagem
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cpf",
    ["12345678900", "11111111111", "123", "", "abcdefghijk"],
)
async def test_cpf_invalido_nem_chega_a_consultar(
    hass: HomeAssistant, aioclient_mock, cpf: str
) -> None:
    """Os dígitos verificadores são conferidos localmente.

    Antes, um CPF digitado errado só era recusado depois de uma ida ao site —
    e a recusa era a mesma de uma falha de rede.
    """
    resultado = await _responder(hass, cpf)

    assert resultado["type"] is FlowResultType.FORM
    assert resultado["errors"] == {"base": "invalid_cpf"}
    assert aioclient_mock.call_count == 0


async def test_cpf_nao_cadastrado(hass: HomeAssistant, aioclient_mock) -> None:
    _consulta_ok(aioclient_mock, "cpf_invalido")

    resultado = await _responder(hass, CPF)

    assert resultado["type"] is FlowResultType.FORM
    assert resultado["errors"] == {"base": "cpf_not_found"}


async def test_site_fora_do_ar_nao_vira_cpf_invalido(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """A regressão central deste fluxo.

    Um erro de rede acusava CPF inválido, mandando o usuário conferir um
    número que estava certo enquanto o problema era do outro lado.
    """
    aioclient_mock.get(BASE_URL, exc=aiohttp.ClientError("conexão recusada"))

    resultado = await _responder(hass, CPF)

    assert resultado["errors"] == {"base": "cannot_connect"}


async def test_timeout_tambem_e_falha_de_conexao(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(BASE_URL, exc=TimeoutError())

    resultado = await _responder(hass, CPF)

    assert resultado["errors"] == {"base": "cannot_connect"}


async def test_http_500_e_falha_de_conexao(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(BASE_URL, status=500)

    resultado = await _responder(hass, CPF)

    assert resultado["errors"] == {"base": "cannot_connect"}


async def test_layout_desconhecido_tem_mensagem_propria(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(BASE_URL, text=ler_fixture("pagina_inicial"))
    aioclient_mock.post(BASE_URL, text="<html><body>site em manutenção</body></html>")

    resultado = await _responder(hass, CPF)

    assert resultado["errors"] == {"base": "unexpected_layout"}


async def test_falha_inesperada_vira_unknown(
    hass: HomeAssistant, aioclient_mock
) -> None:
    from unittest.mock import patch

    with patch(
        "custom_components.iptu_tubarao.config_flow.async_consultar",
        side_effect=ValueError("boom"),
    ):
        resultado = await _responder(hass, CPF)

    assert resultado["errors"] == {"base": "unknown"}


async def test_erro_permite_nova_tentativa(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Depois do erro o formulário volta, com o campo de CPF intacto."""
    aioclient_mock.get(BASE_URL, exc=aiohttp.ClientError())

    resultado = await _responder(hass, CPF)

    assert resultado["type"] is FlowResultType.FORM
    assert resultado["step_id"] == "user"
    assert CONF_CPF in resultado["data_schema"].schema


# --------------------------------------------------------------------------
# Duplicidade
# --------------------------------------------------------------------------


async def test_cpf_ja_configurado_aborta(
    hass: HomeAssistant, aioclient_mock
) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=CPF, data={CONF_CPF: CPF}).add_to_hass(
        hass
    )
    _consulta_ok(aioclient_mock)

    resultado = await _responder(hass, CPF)

    assert resultado["type"] is FlowResultType.ABORT
    assert resultado["reason"] == "already_configured"


async def test_duplicidade_e_detectada_antes_de_consultar(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Não faz sentido incomodar o site da prefeitura para recusar depois."""
    MockConfigEntry(domain=DOMAIN, unique_id=CPF, data={CONF_CPF: CPF}).add_to_hass(
        hass
    )
    _consulta_ok(aioclient_mock)

    await _responder(hass, CPF_FORMATADO)

    assert aioclient_mock.call_count == 0
