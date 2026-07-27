"""Testes das entidades, do ponto de vista de quem lê o estado no HA."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

import aiohttp  # noqa: E402
from conftest import ler_fixture  # noqa: E402
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.iptu_tubarao.const import (  # noqa: E402
    BASE_URL,
    CONF_CPF,
    DOMAIN,
    KEY_CPF,
    KEY_NEXT_DUE,
    KEY_OWNER,
    KEY_STATUS,
    KEY_TOTAL,
    KEY_TOTAL_SEM_DESCONTO,
    KEY_TOTAL_UNICA,
    STATUS_COM_DEBITO,
    STATUS_SEM_DEBITO,
)

CPF = "11144477735"
CPF_MASCARADO = "***.***.777-35"

TODAS_AS_CHAVES = {
    KEY_OWNER,
    KEY_STATUS,
    KEY_TOTAL,
    KEY_TOTAL_UNICA,
    KEY_TOTAL_SEM_DESCONTO,
    KEY_NEXT_DUE,
    KEY_CPF,
}


@pytest.fixture(autouse=True)
def _ambiente(enable_custom_integrations, sessao_mockada):
    """Loader enxergando a integração e HTTP mockado em todos os testes."""


async def _configurar(hass: HomeAssistant, aioclient_mock, pagina: str = "com_debitos"):
    aioclient_mock.get(BASE_URL, text=ler_fixture("pagina_inicial"))
    aioclient_mock.post(BASE_URL, text=ler_fixture(pagina))

    entrada = MockConfigEntry(domain=DOMAIN, unique_id=CPF, data={CONF_CPF: CPF})
    entrada.add_to_hass(hass)
    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    return entrada


def _entity_id(registro: er.EntityRegistry, entrada, chave: str) -> str:
    entity_id = registro.async_get_entity_id(
        "sensor", DOMAIN, f"{entrada.entry_id}_{chave}"
    )
    assert entity_id, f"sensor de '{chave}' não foi criado"
    return entity_id


def _estado(hass: HomeAssistant, registro, entrada, chave: str):
    return hass.states.get(_entity_id(registro, entrada, chave))


# --------------------------------------------------------------------------
# Entidades criadas
# --------------------------------------------------------------------------


async def test_cria_um_sensor_para_cada_chave(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock)

    criadas = {
        entidade.unique_id.removeprefix(f"{entrada.entry_id}_")
        for entidade in er.async_entries_for_config_entry(
            entity_registry, entrada.entry_id
        )
    }
    assert criadas == TODAS_AS_CHAVES


async def test_nenhum_identificador_carrega_o_cpf(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """Nem no unique_id, nem no entity_id: eles vão para os backups."""
    entrada = await _configurar(hass, aioclient_mock)

    for entidade in er.async_entries_for_config_entry(
        entity_registry, entrada.entry_id
    ):
        assert CPF not in entidade.unique_id
        assert CPF not in entidade.entity_id


# --------------------------------------------------------------------------
# Valores com débitos em aberto
# --------------------------------------------------------------------------


async def test_valores_da_pagina_com_debitos(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock)

    assert _estado(hass, entity_registry, entrada, KEY_OWNER).state == "FULANO DE TAL"
    assert _estado(hass, entity_registry, entrada, KEY_STATUS).state == STATUS_COM_DEBITO
    assert _estado(hass, entity_registry, entrada, KEY_TOTAL).state == "300.0"
    assert (
        _estado(hass, entity_registry, entrada, KEY_TOTAL_SEM_DESCONTO).state == "315.0"
    )


async def test_status_chega_traduzido_ao_painel(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """O estado guardado é o valor cru; o painel mostra o texto traduzido.

    Automações e templates continuam comparando com ``com_debito``. O que muda
    é só o que a pessoa lê — antes o painel exibia o próprio ``com_debito``.
    """
    from homeassistant.helpers.translation import async_get_translations

    entrada = await _configurar(hass, aioclient_mock)
    entity_id = _entity_id(entity_registry, entrada, KEY_STATUS)

    assert entity_registry.async_get(entity_id).translation_key == KEY_STATUS
    assert hass.states.get(entity_id).state == STATUS_COM_DEBITO

    traducoes = await async_get_translations(
        hass, "pt-BR", "entity", integrations=[DOMAIN]
    )
    prefixo = f"component.{DOMAIN}.entity.sensor.{KEY_STATUS}.state"
    assert traducoes[f"{prefixo}.{STATUS_COM_DEBITO}"] == "Com débito"
    assert traducoes[f"{prefixo}.{STATUS_SEM_DEBITO}"] == "Sem débito"


async def test_modalidade_inexistente_fica_desconhecida(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """A dívida da fixture é parcelada e não tem cota única.

    ``0.0`` diria ao usuário que dá para quitar tudo à vista de graça; o certo
    é o sensor não ter valor.
    """
    entrada = await _configurar(hass, aioclient_mock)

    assert _estado(hass, entity_registry, entrada, KEY_TOTAL_UNICA).state == STATE_UNKNOWN


async def test_cota_unica_quando_a_divida_tem(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock, "com_debitos_cota_unica")

    assert _estado(hass, entity_registry, entrada, KEY_TOTAL_UNICA).state == "285.0"


async def test_proxima_data_e_uma_data_iso(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """``device_class: date`` publica ISO 8601.

    O ``dd/mm/aaaa`` de antes obrigava as automações a parsear string. A lista
    completa é afirmada aqui; qual delas é a próxima depende da data de hoje e
    está coberto nos testes do parser.
    """
    entrada = await _configurar(hass, aioclient_mock)
    sensor = _estado(hass, entity_registry, entrada, KEY_NEXT_DUE)

    assert sensor.attributes["device_class"] == "date"
    assert sensor.attributes["due_dates"] == ["2026-02-10", "2026-03-10", "2026-04-10"]


async def test_valores_monetarios_declaram_moeda(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """Sem isso o HA não sabe formatar nem agregar os valores."""
    entrada = await _configurar(hass, aioclient_mock)

    for chave in (KEY_TOTAL, KEY_TOTAL_UNICA, KEY_TOTAL_SEM_DESCONTO):
        atributos = _estado(hass, entity_registry, entrada, chave).attributes
        assert atributos["device_class"] == "monetary"
        assert atributos["unit_of_measurement"] == "BRL"


async def test_sensor_de_cpf_mostra_so_a_mascara(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock)

    assert _estado(hass, entity_registry, entrada, KEY_CPF).state == CPF_MASCARADO


async def test_due_dates_so_aparece_no_sensor_de_vencimento(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock)

    assert "due_dates" not in _estado(
        hass, entity_registry, entrada, KEY_TOTAL
    ).attributes


async def test_todos_registram_a_ultima_consulta(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock)

    for chave in TODAS_AS_CHAVES:
        atributos = _estado(hass, entity_registry, entrada, chave).attributes
        assert atributos["last_successful_update"] is not None


# --------------------------------------------------------------------------
# Sem débitos
# --------------------------------------------------------------------------


async def test_sem_debitos_zera_os_valores(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock, "sem_debitos")

    assert _estado(hass, entity_registry, entrada, KEY_STATUS).state == STATUS_SEM_DEBITO
    assert _estado(hass, entity_registry, entrada, KEY_TOTAL).state == "0.0"


# --------------------------------------------------------------------------
# Falha na consulta
# --------------------------------------------------------------------------


async def test_falha_deixa_indisponivel_em_vez_de_zerar(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    """A regressão que motivou a reescrita, vista pelo estado da entidade.

    ``0.0`` com status ``sem_debito`` é indistinguível de estar tudo quitado;
    ``unavailable`` é a única resposta honesta quando a consulta falhou.
    """
    entrada = await _configurar(hass, aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.get(BASE_URL, exc=aiohttp.ClientError())

    coordinator = hass.data[DOMAIN][entrada.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert _estado(hass, entity_registry, entrada, KEY_TOTAL).state == STATE_UNAVAILABLE
    assert _estado(hass, entity_registry, entrada, KEY_STATUS).state == STATE_UNAVAILABLE


async def test_layout_alterado_tambem_deixa_indisponivel(
    hass: HomeAssistant, aioclient_mock, entity_registry: er.EntityRegistry
) -> None:
    entrada = await _configurar(hass, aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.get(BASE_URL, text=ler_fixture("pagina_inicial"))
    aioclient_mock.post(BASE_URL, text="<html><body>layout novo</body></html>")

    coordinator = hass.data[DOMAIN][entrada.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert _estado(hass, entity_registry, entrada, KEY_TOTAL).state == STATE_UNAVAILABLE
