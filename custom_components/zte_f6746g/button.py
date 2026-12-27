"""Pulsante di riavvio."""

from __future__ import annotations

import logging

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RouterConfigEntry
from .entity import RouterEntity

PARALLEL_UPDATES = 1

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RouterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea il pulsante."""
    async_add_entities(
        [
            RouterRebootButton(
                entry.runtime_data,
                ButtonEntityDescription(
                    key="reboot",
                    translation_key="reboot",
                    device_class=ButtonDeviceClass.RESTART,
                    entity_category=EntityCategory.CONFIG,
                ),
            )
        ]
    )


class RouterRebootButton(RouterEntity, ButtonEntity):
    """Riavvia il router."""

    async def async_press(self) -> None:
        """Invia il comando."""
        if not await self.coordinator.async_command(self.coordinator.client.reboot):
            _LOGGER.warning(
                "Il router non ha risposto al riavvio: controlla il sensore Ultimo avvio"
            )
