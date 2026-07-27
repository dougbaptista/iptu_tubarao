"""Testes do ciclo de vida da entrada e da migração de identificadores."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

import aiohttp  # noqa: E402
from conftest import ler_fixture  # noqa: E402
from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.iptu_tubarao.const import (  # noqa: E402
    BASE_URL,
    CONF_CPF,
    DOMAIN,
    KEY_NEXT_DUE,
    KEY_OWNER,
    LEGACY_KEYS,
)

CPF = "11144477735"


@pytest.fixture(autouse=True)
def _ambiente(enable_custom_integrations, sessao_mockada):
    """Loader enxergando a integração e HTTP mockado em todos os testes."""


def _consulta_ok(aioclient_mock, pagina: str = "com_debitos") -> None:
    aioclient_mock.get(BASE_URL, text=ler_fixture("pagina_inicial"))
    aioclient_mock.post(BASE_URL, text=ler_fixture(pagina))


def _entrada(hass: HomeAssistant) -> MockConfigEntry:
    entrada = MockConfigEntry(
        domain=DOMAIN, unique_id=CPF, data={CONF_CPF: CPF}, title="IPTU Tubarão"
    )
    entrada.add_to_hass(hass)
    return entrada


async def _configurar(hass: HomeAssistant) -> MockConfigEntry:
    entrada = _entrada(hass)
    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    return entrada


# --------------------------------------------------------------------------
# Setup e unload
# --------------------------------------------------------------------------


async def test_setup_carrega_a_entrada(hass: HomeAssistant, aioclient_mock) -> None:
    _consulta_ok(aioclient_mock)

    entrada = await _configurar(hass)

    assert entrada.state is ConfigEntryState.LOADED
    assert entrada.entry_id in hass.data[DOMAIN]


async def test_unload_descarrega_e_limpa(hass: HomeAssistant, aioclient_mock) -> None:
    _consulta_ok(aioclient_mock)
    entrada = await _configurar(hass)

    assert await hass.config_entries.async_unload(entrada.entry_id)
    await hass.async_block_till_done()

    assert entrada.state is ConfigEntryState.NOT_LOADED
    assert entrada.entry_id not in hass.data.get(DOMAIN, {})


async def test_unload_fecha_a_sessao_http(hass: HomeAssistant, aioclient_mock) -> None:
    """Regressão: a versão anterior nunca fechava o cliente HTTP.

    Cada recarga da integração deixava conexões abertas para trás.
    """
    _consulta_ok(aioclient_mock)
    entrada = await _configurar(hass)
    coordinator = hass.data[DOMAIN][entrada.entry_id]

    await hass.config_entries.async_unload(entrada.entry_id)
    await hass.async_block_till_done()

    assert coordinator._session.closed


async def test_site_fora_do_ar_agenda_nova_tentativa(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Falhar no primeiro refresh não pode deixar a entrada carregada."""
    aioclient_mock.get(BASE_URL, exc=aiohttp.ClientError())

    entrada = await _configurar(hass)

    assert entrada.state is ConfigEntryState.SETUP_RETRY


async def test_falha_no_setup_tambem_fecha_a_sessao(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Sem isto, cada tentativa de setup deixaria mais uma sessão aberta."""
    from unittest.mock import patch

    from custom_components.iptu_tubarao import coordinator as modulo_coordinator

    aioclient_mock.get(BASE_URL, exc=aiohttp.ClientError())
    criados = []
    original = modulo_coordinator.IptuTubaraoCoordinator.__init__

    def registrar(self, *args, **kwargs):
        original(self, *args, **kwargs)
        criados.append(self)

    with patch.object(
        modulo_coordinator.IptuTubaraoCoordinator, "__init__", registrar
    ):
        await _configurar(hass)

    assert criados, "o coordinator nem chegou a ser criado"
    assert all(c._session.closed for c in criados)


async def test_layout_desconhecido_nao_carrega_a_entrada(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """O ponto central da reescrita, visto de fora.

    Antes, uma página irreconhecível virava zeros e a entrada carregava como se
    estivesse tudo certo.
    """
    aioclient_mock.get(BASE_URL, text=ler_fixture("pagina_inicial"))
    aioclient_mock.post(BASE_URL, text="<html><body>manutenção</body></html>")

    entrada = await _configurar(hass)

    assert entrada.state is ConfigEntryState.SETUP_RETRY


async def test_resposta_grande_demais_e_recusada_pelo_cabecalho(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Content-Length acima do limite dispensa até baixar o corpo."""
    from custom_components.iptu_tubarao.const import MAX_RESPONSE_BYTES

    aioclient_mock.get(BASE_URL, text=ler_fixture("pagina_inicial"))
    aioclient_mock.post(
        BASE_URL,
        text=ler_fixture("com_debitos"),
        headers={"Content-Length": str(MAX_RESPONSE_BYTES + 1)},
    )

    entrada = await _configurar(hass)

    assert entrada.state is ConfigEntryState.SETUP_RETRY
    assert "acima do limite" in entrada.reason


async def test_resposta_grande_demais_e_interrompida_durante_o_download(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Sem Content-Length, o limite tem de valer durante a leitura.

    O limite é reduzido no teste em vez de gerar 10 MB de HTML.
    """
    from unittest.mock import patch

    _consulta_ok(aioclient_mock)

    with patch("custom_components.iptu_tubarao.coordinator.MAX_RESPONSE_BYTES", 1024):
        entrada = await _configurar(hass)

    assert entrada.state is ConfigEntryState.SETUP_RETRY
    assert "download interrompido" in entrada.reason


# --------------------------------------------------------------------------
# Migração do título, que expunha o CPF na tela de Integrações
# --------------------------------------------------------------------------


async def _configurar_com_titulo(
    hass: HomeAssistant, titulo: str
) -> MockConfigEntry:
    entrada = MockConfigEntry(
        domain=DOMAIN, unique_id=CPF, data={CONF_CPF: CPF}, title=titulo
    )
    entrada.add_to_hass(hass)
    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    return entrada


async def test_titulo_legado_deixa_de_expor_o_cpf(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """A v1.4.1 criava a entrada como ``IPTU Tubarão (05361470945)``.

    Mascarar só na criação não alcança quem já tinha a integração — e o título
    aparece na tela de Integrações, nos logs e nos backups.
    """
    _consulta_ok(aioclient_mock)

    entrada = await _configurar_com_titulo(hass, f"IPTU Tubarão ({CPF})")

    assert CPF not in entrada.title
    assert entrada.title == "IPTU Tubarão (***.***.777-35)"


async def test_titulo_com_cpf_pontuado_tambem_e_mascarado(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _consulta_ok(aioclient_mock)

    entrada = await _configurar_com_titulo(hass, "IPTU Tubarão (111.444.777-35)")

    assert entrada.title == "IPTU Tubarão (***.***.777-35)"


async def test_migracao_do_titulo_preserva_nome_dado_pelo_usuario(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Só o número muda; renomear a entrada é escolha de quem usa."""
    _consulta_ok(aioclient_mock)

    entrada = await _configurar_com_titulo(hass, f"Casa da praia {CPF}")

    assert entrada.title == "Casa da praia ***.***.777-35"


async def test_titulo_sem_cpf_fica_intacto(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _consulta_ok(aioclient_mock)

    entrada = await _configurar_com_titulo(hass, "Casa da praia")

    assert entrada.title == "Casa da praia"


async def test_migracao_do_titulo_e_idempotente(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _consulta_ok(aioclient_mock)
    entrada = await _configurar_com_titulo(hass, f"IPTU Tubarão ({CPF})")

    await hass.config_entries.async_reload(entrada.entry_id)
    await hass.async_block_till_done()

    assert entrada.title == "IPTU Tubarão (***.***.777-35)"


# --------------------------------------------------------------------------
# Migração dos unique_id que traziam o CPF
# --------------------------------------------------------------------------


def _criar_entidade_legada(
    registro: er.EntityRegistry, entrada: MockConfigEntry, chave: str
) -> str:
    return registro.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{DOMAIN}_{LEGACY_KEYS[chave]}_{CPF}",
        config_entry=entrada,
    ).entity_id


async def test_migracao_troca_os_identificadores_com_cpf(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    _consulta_ok(aioclient_mock)
    entrada = _entrada(hass)
    for chave in LEGACY_KEYS:
        _criar_entidade_legada(entity_registry, entrada, chave)

    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()

    for chave in LEGACY_KEYS:
        assert entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entrada.entry_id}_{chave}"
        )
        assert not entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{DOMAIN}_{LEGACY_KEYS[chave]}_{CPF}"
        )


async def test_migracao_preserva_o_entity_id_e_o_historico(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """Trocar o unique_id não pode renomear a entidade.

    O entity_id é o que aparece em automações, dashboards e no recorder; se
    mudasse, atualizar quebraria a configuração de quem já usava a integração.
    """
    _consulta_ok(aioclient_mock)
    entrada = _entrada(hass)
    antes = _criar_entidade_legada(entity_registry, entrada, KEY_OWNER)

    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()

    assert (
        entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entrada.entry_id}_{KEY_OWNER}"
        )
        == antes
    )


async def test_migracao_e_idempotente(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    _consulta_ok(aioclient_mock)
    entrada = _entrada(hass)
    _criar_entidade_legada(entity_registry, entrada, KEY_OWNER)

    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    esperado = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entrada.entry_id}_{KEY_OWNER}"
    )

    await hass.config_entries.async_reload(entrada.entry_id)
    await hass.async_block_till_done()

    assert (
        entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entrada.entry_id}_{KEY_OWNER}"
        )
        == esperado
    )


async def test_migracao_nao_atropela_entidade_ja_no_formato_novo(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """Com as duas formas presentes, a nova manda.

    Renomear por cima daria um unique_id duplicado e o registro recusaria.
    """
    _consulta_ok(aioclient_mock)
    entrada = _entrada(hass)
    legada = _criar_entidade_legada(entity_registry, entrada, KEY_NEXT_DUE)
    nova = entity_registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entrada.entry_id}_{KEY_NEXT_DUE}",
        config_entry=entrada,
    ).entity_id

    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()

    assert (
        entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entrada.entry_id}_{KEY_NEXT_DUE}"
        )
        == nova
    )
    assert entity_registry.async_get(legada) is not None
