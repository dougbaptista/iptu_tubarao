"""Sensores da integração IPTU Tubarão."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    BASE_URL,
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
from .coordinator import IptuTubaraoCoordinator
from .parser import Debitos


@dataclass(frozen=True, kw_only=True)
class IptuSensorDescription(SensorEntityDescription):
    """Descreve um sensor e como extrair seu valor."""

    valor: Callable[[Debitos, IptuTubaraoCoordinator], object]


def _dinheiro(campo: str) -> Callable[[Debitos, IptuTubaraoCoordinator], float]:
    return lambda dados, _: getattr(dados, campo)


SENSORES: tuple[IptuSensorDescription, ...] = (
    IptuSensorDescription(
        key=KEY_OWNER,
        name="Nome do Proprietário",
        icon="mdi:account-badge",
        valor=lambda dados, _: dados.owner,
    ),
    IptuSensorDescription(
        key=KEY_STATUS,
        name="Status de Débitos",
        icon="mdi:alert",
        device_class=SensorDeviceClass.ENUM,
        options=[STATUS_COM_DEBITO, STATUS_SEM_DEBITO],
        # Sem translation_key, um sensor de enumeração mostra o próprio valor:
        # o painel exibia "sem_debito" em vez de "Sem débito".
        translation_key=KEY_STATUS,
        valor=lambda dados, _: (
            STATUS_COM_DEBITO if dados.has_debts else STATUS_SEM_DEBITO
        ),
    ),
    IptuSensorDescription(
        key=KEY_TOTAL,
        name="Valores Totais (Sem Juros)",
        icon="mdi:currency-brl",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="BRL",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        valor=_dinheiro("total"),
    ),
    IptuSensorDescription(
        key=KEY_TOTAL_UNICA,
        name="Valor Taxa Única",
        icon="mdi:currency-brl",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="BRL",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        valor=_dinheiro("total_unica"),
    ),
    IptuSensorDescription(
        key=KEY_TOTAL_SEM_DESCONTO,
        name="Valor Total Sem Desconto",
        icon="mdi:currency-brl",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="BRL",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        valor=_dinheiro("total_sem_desconto"),
    ),
    IptuSensorDescription(
        key=KEY_NEXT_DUE,
        name="Próxima Data de Vencimento",
        icon="mdi:calendar",
        # device_class DATE devolve um objeto date: dá para usar em templates
        # e automações sem parsear string, ao contrário do "dd/mm/aaaa" antigo.
        device_class=SensorDeviceClass.DATE,
        valor=lambda dados, _: dados.next_due,
    ),
    IptuSensorDescription(
        key=KEY_CPF,
        name="CPF Formatado",
        icon="mdi:account",
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda _, coordinator: coordinator.cpf_mascarado,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Cria os sensores a partir do coordinator já inicializado."""
    coordinator: IptuTubaraoCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(IptuSensor(coordinator, desc) for desc in SENSORES)


class IptuSensor(CoordinatorEntity[IptuTubaraoCoordinator], SensorEntity):
    """Sensor genérico definido por uma descrição."""

    entity_description: IptuSensorDescription

    def __init__(
        self,
        coordinator: IptuTubaraoCoordinator,
        description: IptuSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        # unique_id derivado do entry_id: o CPF não fica mais gravado no
        # registro de entidades nem nos backups.
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=f"IPTU Tubarão ({coordinator.cpf_mascarado})",
            manufacturer="Prefeitura de Tubarão",
            model="Consulta de IPTU e outros débitos",
            configuration_url=BASE_URL,
        )

    @property
    def native_value(self) -> object:
        """Valor conforme a descrição do sensor."""
        dados = self.coordinator.data
        if dados is None:
            return None
        return self.entity_description.valor(dados, self.coordinator)

    @property
    def extra_state_attributes(self) -> dict:
        """Contexto comum a todos os sensores."""
        dados = self.coordinator.data
        ultima = self.coordinator.last_successful_update
        atributos: dict[str, object] = {
            "last_successful_update": ultima.isoformat() if ultima else None,
        }
        if dados is not None and self.entity_description.key == KEY_NEXT_DUE:
            atributos["due_dates"] = [d.isoformat() for d in dados.due_dates]
        return atributos
