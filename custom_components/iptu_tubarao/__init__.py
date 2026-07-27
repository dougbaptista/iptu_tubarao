"""Integração IPTU Tubarão."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_CPF, DOMAIN, LEGACY_KEYS, PLATFORMS
from .coordinator import IptuTubaraoCoordinator
from .parser import mask_cpf

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Configura uma entrada da integração."""
    _async_migrate_unique_ids(hass, entry)
    _async_migrate_title(hass, entry)

    coordinator = IptuTubaraoCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await coordinator.async_close()
        raise

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Descarrega uma entrada da integração."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: IptuTubaraoCoordinator | None = hass.data.get(DOMAIN, {}).pop(
            entry.entry_id, None
        )
        if coordinator is not None:
            # A versão anterior criava um httpx.AsyncClient e nunca o fechava.
            await coordinator.async_close()
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Recarrega quando as opções mudam."""
    await hass.config_entries.async_reload(entry.entry_id)


def _async_migrate_title(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Mascara o CPF que ficou no título das entradas criadas até a v1.4.1.

    Aquela versão criava a entrada como ``IPTU Tubarão (05361470945)``. Trocar
    o título só na criação, como a v2.0.0 fez, não alcança quem já tinha a
    integração instalada — e o título é o lugar mais visível de todos: aparece
    na tela de Integrações, nos logs e nos backups.

    Substitui apenas o número dentro do título, em vez de reescrevê-lo por
    inteiro, para não apagar um nome que a pessoa tenha dado à entrada.
    Idempotente: depois da primeira passagem o CPF não está mais lá.
    """
    cpf = entry.data.get(CONF_CPF, "")
    if not cpf:
        return

    formatado = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    novo = entry.title.replace(cpf, mask_cpf(cpf)).replace(formatado, mask_cpf(cpf))
    if novo == entry.title:
        return

    hass.config_entries.async_update_entry(entry, title=novo)
    _LOGGER.info("Título da entrada atualizado para não expor o CPF.")


def _async_migrate_unique_ids(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Migra os unique_ids que continham o CPF em claro.

    Formato antigo: ``iptu_tubarao_<chave>_<cpf>``. Além de expor um dado
    pessoal no registro de entidades e nos backups, quebrava se o usuário
    trocasse o CPF configurado. Idempotente.
    """
    registry = er.async_get(hass)
    cpf = entry.data.get(CONF_CPF, "")
    if not cpf:
        return

    migradas = 0
    for chave, sufixo_legado in LEGACY_KEYS.items():
        novo = f"{entry.entry_id}_{chave}"
        if registry.async_get_entity_id("sensor", DOMAIN, novo):
            continue

        antigo = f"{DOMAIN}_{sufixo_legado}_{cpf}"
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, antigo)
        if entity_id is None:
            continue

        registry.async_update_entity(entity_id, new_unique_id=novo)
        migradas += 1

    if migradas:
        _LOGGER.info(
            "Migradas %d entidades para identificadores sem CPF.", migradas
        )
