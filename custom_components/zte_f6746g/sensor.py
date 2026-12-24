"""Sensori del router."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfDataRate,
    UnitOfFrequency,
    UnitOfInformation,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RouterConfigEntry, RouterData
from .entity import RouterEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RouterSensorDescription(SensorEntityDescription):
    """Sensore con la funzione che ne legge il valore."""

    value_fn: Callable[[RouterData], str | int | float | datetime | None]


def _rate(key: str, value_fn) -> RouterSensorDescription:
    return RouterSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.KILOBITS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=2,
        value_fn=value_fn,
    )


def _total(key: str, value_fn) -> RouterSensorDescription:
    return RouterSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=1,
        value_fn=value_fn,
    )


def _percent(key: str, value_fn) -> RouterSensorDescription:
    return RouterSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=value_fn,
    )


def _count(key: str, value_fn) -> RouterSensorDescription:
    return RouterSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=value_fn,
    )


def _time(key: str, value_fn) -> RouterSensorDescription:
    return RouterSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=value_fn,
    )


def _channel(key: str, value_fn) -> RouterSensorDescription:
    return RouterSensorDescription(
        key=key,
        translation_key=key,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=value_fn,
    )


def _width(key: str, value_fn) -> RouterSensorDescription:
    return RouterSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.MEGAHERTZ,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=value_fn,
    )


SENSORS = (
    _rate("download", lambda d: d.download),
    _rate("upload", lambda d: d.upload),
    _total("bytes_received", lambda d: d.bytes_received),
    _total("bytes_sent", lambda d: d.bytes_sent),
    _count("clients", lambda d: d.wireless_count + d.wired_count),
    _count("clients_wireless", lambda d: d.wireless_count),
    _count("clients_wired", lambda d: d.wired_count),
    _percent("cpu", lambda d: d.cpu),
    _percent("memory", lambda d: d.memory),
    _time("boot", lambda d: d.boot),
    _time("internet_since", lambda d: d.internet_since),
    RouterSensorDescription(
        key="external_ip",
        translation_key="external_ip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.external_ip,
    ),
    RouterSensorDescription(
        key="wan_speed",
        translation_key="wan_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.wan_speed,
    ),
    _channel("wifi_24_channel", lambda d: d.wifi_24_channel),
    _channel("wifi_5_channel", lambda d: d.wifi_5_channel),
    _width("wifi_24_width", lambda d: d.wifi_24_width),
    _width("wifi_5_width", lambda d: d.wifi_5_width),
    RouterSensorDescription(
        key="usb_free",
        translation_key="usb_free",
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=1,
        value_fn=lambda d: d.usb_free,
    ),
    _percent("usb_used", lambda d: d.usb_used),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RouterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea i sensori."""
    async_add_entities(RouterSensor(entry.runtime_data, desc) for desc in SENSORS)


class RouterSensor(RouterEntity, SensorEntity):
    """Un valore letto dal router."""

    entity_description: RouterSensorDescription

    @property
    def native_value(self) -> str | int | float | datetime | None:
        """Valore attuale."""
        return self.entity_description.value_fn(self.coordinator.data)
