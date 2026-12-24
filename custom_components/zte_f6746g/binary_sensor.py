"""Stato della connessione."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RouterConfigEntry
from .entity import RouterEntity

PARALLEL_UPDATES = 0

# La chiave e' anche il nome del campo di RouterData.
SENSORS = (
    BinarySensorEntityDescription(
        key="internet",
        translation_key="internet",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
    ),
    BinarySensorEntityDescription(
        key="wan_link",
        translation_key="wan_link",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RouterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea i sensori di connessione."""
    async_add_entities(RouterBinarySensor(entry.runtime_data, desc) for desc in SENSORS)


class RouterBinarySensor(RouterEntity, BinarySensorEntity):
    """Un collegamento attivo o no."""

    @property
    def is_on(self) -> bool | None:
        """Vero se collegato."""
        return getattr(self.coordinator.data, self.entity_description.key)
