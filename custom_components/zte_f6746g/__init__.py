"""Integrazione per il router ZTE F6746G."""

from __future__ import annotations

from aiohttp import CookieJar

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import RouterClient
from .coordinator import RouterConfigEntry, RouterCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.DEVICE_TRACKER,
    Platform.SENSOR,
    Platform.SWITCH,
]


def create_client(
    hass: HomeAssistant, host: str, username: str, password: str
) -> RouterClient:
    """Crea un client con una sessione dedicata.

    Il certificato del router e' autofirmato e quindi non verificabile; i cookie
    di un indirizzo IP richiedono un contenitore "unsafe".
    """
    session = async_create_clientsession(
        hass, verify_ssl=False, cookie_jar=CookieJar(unsafe=True)
    )
    return RouterClient(session, host, username, password)


async def async_setup_entry(hass: HomeAssistant, entry: RouterConfigEntry) -> bool:
    """Avvia l'integrazione."""
    client = create_client(
        hass,
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    coordinator = RouterCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RouterConfigEntry) -> bool:
    """Ferma l'integrazione."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
