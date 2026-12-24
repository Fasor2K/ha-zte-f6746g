"""Presenza dei dispositivi collegati al router."""

from __future__ import annotations

from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import RouterConfigEntry, RouterCoordinator

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RouterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea un tracker per ogni dispositivo, anche per quelli che arrivano dopo."""
    coordinator = entry.runtime_data
    # Dispositivi gia' noti ma assenti: dopo un riavvio devono risultare fuori casa.
    known: dict[str, str | None] = {
        reg.unique_id: reg.original_name
        for reg in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if reg.domain == "device_tracker"
    }
    async_add_entities(
        RouterTracker(coordinator, mac, name) for mac, name in known.items()
    )

    @callback
    def add_new() -> None:
        new = [mac for mac in coordinator.data.clients if mac not in known]
        for mac in new:
            known[mac] = None
        if new:
            async_add_entities(RouterTracker(coordinator, mac, None) for mac in new)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


class RouterTracker(CoordinatorEntity[RouterCoordinator], ScannerEntity):
    """Un dispositivo della rete. Disattivato finche' l'utente non lo sceglie."""

    # Nessun dispositivo collegato: non tocca i dispositivi di altre integrazioni.
    _attr_device_info = DeviceInfo()

    def __init__(
        self, coordinator: RouterCoordinator, mac: str, name: str | None
    ) -> None:
        """Identifica il dispositivo con il suo MAC."""
        super().__init__(coordinator)
        client = coordinator.data.clients.get(mac)
        self._attr_mac_address = mac
        self._attr_name = (
            (client.name if client else None) or name or f"Device {mac[-8:]}"
        )

    @property
    def is_connected(self) -> bool:
        """Vero se collegato o visto da poco."""
        return self.coordinator.is_home(self._attr_mac_address)

    @property
    def ip_address(self) -> str | None:
        """Ultimo IP noto."""
        client = self.coordinator.data.clients.get(self._attr_mac_address)
        return client.ip if client else None

    @property
    def hostname(self) -> str | None:
        """Nome comunicato dal dispositivo."""
        client = self.coordinator.data.clients.get(self._attr_mac_address)
        return client.name if client else None

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Tipo di collegamento."""
        client = self.coordinator.data.clients.get(self._attr_mac_address)
        return (
            {"connection_type": "wireless" if client.wireless else "wired"}
            if client
            else {}
        )
