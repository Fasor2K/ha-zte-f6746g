"""Interruttore della rete ospiti."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RouterConfigEntry
from .entity import RouterEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RouterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea l'interruttore."""
    async_add_entities(
        [
            RouterGuestSwitch(
                entry.runtime_data,
                SwitchEntityDescription(key="guest", translation_key="guest"),
            )
        ]
    )


class RouterGuestSwitch(RouterEntity, SwitchEntity):
    """Rete ospiti: accesa se lo e' almeno una banda."""

    @property
    def is_on(self) -> bool | None:
        """Stato letto dal router."""
        data = self.coordinator.data
        if data.guest_24 is None and data.guest_5 is None:
            return None
        return bool(data.guest_24 or data.guest_5)

    async def _set(self, on: bool) -> None:
        coordinator = self.coordinator
        await coordinator.async_command(lambda: coordinator.client.set_guest(on))
        await coordinator.async_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Accende la rete ospiti."""
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Spegne la rete ospiti."""
        await self._set(False)
