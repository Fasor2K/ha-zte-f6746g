"""Lettura periodica del router."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import re
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    READ_TAGS,
    RouterAuthError,
    RouterBusyError,
    RouterClient,
    RouterError,
    RouterLockedError,
)
from .const import (
    BUSY_GRACE,
    CONF_CONSIDER_HOME,
    DEFAULT_CONSIDER_HOME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

type RouterConfigEntry = ConfigEntry[RouterCoordinator]

_RATE = re.compile(r"^\s*([\d.]+)\s*([KMG]?)bps\s*$", re.IGNORECASE)
_SIZE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([KMGT])B\s*$", re.IGNORECASE)
_MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")


@dataclass(slots=True)
class Client:
    """Un dispositivo visto dal router."""

    mac: str
    name: str | None
    ip: str | None
    wireless: bool
    last_seen: float


@dataclass(slots=True)
class RouterData:
    """Dati normalizzati di una lettura."""

    cpu: int | None = None
    memory: int | None = None
    boot: datetime | None = None
    wan_link: bool | None = None
    wan_speed: int | None = None
    bytes_received: int | None = None
    bytes_sent: int | None = None
    internet: bool | None = None
    internet_since: datetime | None = None
    external_ip: str | None = None
    download: float | None = None
    upload: float | None = None
    wireless_count: int = 0
    wired_count: int = 0
    wifi_24: bool | None = None
    wifi_24_channel: int | None = None
    wifi_24_width: int | None = None
    wifi_5: bool | None = None
    wifi_5_channel: int | None = None
    wifi_5_width: int | None = None
    guest_24: bool | None = None
    guest_5: bool | None = None
    usb_disk: bool | None = None
    usb_free: float | None = None
    usb_used: float | None = None
    voip_1: bool | None = None
    voip_2: bool | None = None
    firmware: str | None = None
    hardware: str | None = None
    clients: dict[str, Client] = field(default_factory=dict)


def to_int(value: Any) -> int | None:
    """Converte un valore del router in intero."""
    try:
        return int(str(value).strip().rstrip("%"))
    except ValueError:
        return None


def to_kbps(value: Any) -> float | None:
    """Converte valori come '7.8Kbps' in kbit/s."""
    if not (match := _RATE.match(str(value))):
        return None
    try:
        number = float(match[1])
    except ValueError:
        return None
    factor = {"": 0.001, "K": 1, "M": 1000, "G": 1_000_000}[match[2].upper()]
    return round(number * factor, 3)


def to_gib(value: Any) -> float | None:
    """Converte valori come '382.2 GB': il router usa multipli di 1024."""
    if not (match := _SIZE.match(str(value))):
        return None
    power = "KMGT".index(match[2].upper()) - 2
    return round(float(match[1]) * 1024.0**power, 3)


def to_percent(value: Any) -> float | None:
    """Converte una percentuale con decimali."""
    try:
        return float(str(value).strip().rstrip("%"))
    except ValueError:
        return None


def _parse_wifi(data: RouterData, wifi: dict[str, Any]) -> None:
    """Stato delle radio e della rete ospiti. SSID e BSSID non vengono tenuti."""
    for section, prefix in (("mainssid", "wifi"), ("guestssid", "guest")):
        rows = wifi.get(section)
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or row.get("Enable") in (None, ""):
                continue
            band = {"2.4GHz": "24", "5GHz": "5"}.get(str(row.get("Band")))
            if band is None:
                continue
            on = str(row["Enable"]) == "1" and str(row.get("RadioStatus")) == "1"
            setattr(data, f"{prefix}_{band}", on)
            if on and prefix == "wifi":
                width = str(row.get("BandWidthInUsed")).removesuffix("MHz")
                setattr(data, f"wifi_{band}_channel", to_int(row.get("ChannelInUsed")))
                setattr(data, f"wifi_{band}_width", to_int(width))


def _parse_usb(data: RouterData, usb: dict[str, Any]) -> None:
    """Disco USB: lo spazio ha senso solo se e' montato."""
    if not isinstance(rows := usb.get("data"), list):
        return
    data.usb_disk = any(
        isinstance(row, dict) and row.get("ParStatus") == "Mounted" for row in rows
    )
    if data.usb_disk:
        data.usb_free = to_gib(usb.get("freeDiskSpace"))
        data.usb_used = to_percent(usb.get("diskUsagePercent"))


def since(uptime: int | None, previous: datetime | None) -> datetime | None:
    """Ricava l'istante di avvio, ignorando le oscillazioni di pochi secondi."""
    if not uptime:
        return None
    start = dt_util.utcnow().replace(microsecond=0) - timedelta(seconds=uptime)
    if previous and abs((start - previous).total_seconds()) < 120:
        return previous
    return start


def router_mac(raw: dict[str, Any]) -> str | None:
    """MAC del router, usato come identificativo stabile."""
    eth = raw.get("ethstatus")
    mac = format_mac(str(eth.get("MACAddress", ""))) if isinstance(eth, dict) else ""
    return mac if _MAC.match(mac) else None


def parse(raw: dict[str, Any], previous: RouterData | None) -> RouterData:
    """Normalizza le risposte del router."""
    old = previous or RouterData()

    def section(tag: str) -> dict[str, Any]:
        return raw[tag] if isinstance(raw.get(tag), dict) else {}

    info, eth, net = section("sysinfo"), section("ethstatus"), section("home_internet")
    voip, env = section("voipmodal"), section("startenv")
    ip = str(net.get("IPAddress") or "")
    ip = ip if ip not in ("", "0.0.0.0") else None
    uptime = to_int(net.get("UpTime"))
    data = RouterData(
        cpu=to_int(info.get("CPUUsage")),
        memory=to_int(info.get("MemoryUsage")),
        boot=since(to_int(info.get("UpTime")), old.boot),
        wan_link=eth["Status"] == "Up" if eth.get("Status") else None,
        wan_speed=to_int(eth.get("LinkSpeed")),
        bytes_received=to_int(eth.get("BytesReceived")),
        bytes_sent=to_int(eth.get("BytesSent")),
        internet=bool(ip and uptime) if net else None,
        internet_since=since(uptime, old.internet_since),
        external_ip=ip,
        download=to_kbps(net.get("ethrxrate")),
        upload=to_kbps(net.get("ethtxrate")),
        clients=dict(old.clients),
        # 200 = linea registrata. I numeri di telefono non vengono tenuti.
        voip_1=str(voip["line1Status"]) == "200" if "line1Status" in voip else None,
        voip_2=str(voip["line2Status"]) == "200" if "line2Status" in voip else None,
        firmware=env.get("SoftwareVer") or old.firmware,
        hardware=env.get("HardwareVer") or old.hardware,
    )
    _parse_wifi(data, section("networkmap_router"))
    _parse_usb(data, section("usb_status"))
    now = time.monotonic()
    for tag, wireless in (
        ("networkmap_wiredclients", False),
        ("networkmap_wirelessclients", True),
    ):
        rows = raw.get(tag)
        macs = set()
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            mac = format_mac(str(row.get("MACAddress") or ""))
            if not _MAC.match(mac):
                continue
            macs.add(mac)
            known = old.clients.get(mac)
            data.clients[mac] = Client(
                mac=mac,
                name=row.get("AliasName")
                or row.get("HostName")
                or (known.name if known else None),
                ip=row.get("IPAddress") or None,
                wireless=wireless,
                last_seen=now,
            )
        if wireless:
            data.wireless_count = len(macs)
        else:
            data.wired_count = len(macs)
    return data


class RouterCoordinator(DataUpdateCoordinator[RouterData]):
    """Legge il router a intervalli regolari."""

    config_entry: RouterConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: RouterConfigEntry, client: RouterClient
    ) -> None:
        """Prepara la lettura periodica."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = client
        self.consider_home: int = entry.options.get(
            CONF_CONSIDER_HOME, DEFAULT_CONSIDER_HOME
        )
        self._last_success = 0.0
        self._locked_until = 0.0
        self._auth_failed = False
        self._session_lock = asyncio.Lock()

    async def _run[T](self, call: Callable[[], Awaitable[T]]) -> T:
        """Una sessione alla volta, e nessun login dopo un rifiuto o un blocco."""
        async with self._session_lock:
            now = time.monotonic()
            if self._auth_failed:
                raise RouterAuthError("credenziali gia' rifiutate")
            if now < self._locked_until:
                raise RouterLockedError(int(self._locked_until - now) + 1)
            try:
                return await call()
            except RouterAuthError:
                # Vale fino al ricaricamento, che avviene con le nuove credenziali.
                self._auth_failed = True
                raise
            except RouterLockedError as err:
                self._locked_until = now + err.seconds + 30
                raise

    async def async_command[T](self, call: Callable[[], Awaitable[T]]) -> T:
        """Esegue un comando e ne mostra l'eventuale errore all'utente."""
        placeholders = None
        try:
            return await self._run(call)
        except RouterError as err:
            if isinstance(err, RouterAuthError):
                self.config_entry.async_start_reauth(self.hass)
                key = "invalid_auth"
            elif isinstance(err, RouterBusyError):
                key = "router_busy"
            elif isinstance(err, RouterLockedError):
                key = "router_locked"
            else:
                key = "command_failed"
                placeholders = {"error": str(err)}
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=key,
                translation_placeholders=placeholders,
            ) from err

    async def _async_update_data(self) -> RouterData:
        now = time.monotonic()
        try:
            # La versione serve solo a creare il dispositivo: basta la prima lettura.
            tags = READ_TAGS if self.data else (*READ_TAGS, "startenv")
            raw = await self._run(lambda: self.client.fetch(tags))
        except RouterAuthError as err:
            # Ferma le letture: altri tentativi bloccherebbero il router.
            raise ConfigEntryAuthFailed(str(err)) from err
        except RouterBusyError as err:
            if self.data and now - self._last_success < BUSY_GRACE:
                _LOGGER.debug("Pagina web del router in uso: tengo gli ultimi dati")
                return self.data
            raise UpdateFailed(str(err)) from err
        except RouterError as err:
            raise UpdateFailed(str(err)) from err
        # Le assenze si contano dalla lettura precedente riuscita, cosi' una
        # pausa delle letture non fa sembrare tutti fuori casa.
        self._last_success = now
        return parse(raw, self.data)

    def is_home(self, mac: str) -> bool:
        """Vero se il dispositivo e' in elenco o lo era da poco."""
        client = self.data.clients.get(mac)
        return bool(
            client and self._last_success - client.last_seen <= self.consider_home
        )
