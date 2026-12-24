"""Base comune delle entita' del router."""

from __future__ import annotations

from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import RouterCoordinator


class RouterEntity(CoordinatorEntity[RouterCoordinator]):
    """Entita' che appartiene al dispositivo Router."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: RouterCoordinator, description: EntityDescription
    ) -> None:
        """Collega l'entita' al dispositivo."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            connections={(CONNECTION_NETWORK_MAC, entry.unique_id)},
            name="Router",
            manufacturer="ZTE",
            model="ZXHN F6746G",
            sw_version=coordinator.data.firmware,
            hw_version=coordinator.data.hardware,
            configuration_url=f"https://{entry.data[CONF_HOST]}",
        )
