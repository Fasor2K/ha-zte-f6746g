"""Configurazione dall'interfaccia."""

from __future__ import annotations

from collections.abc import Mapping
import ipaddress
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import create_client
from .api import RouterAuthError, RouterBusyError, RouterError, RouterLockedError
from .const import (
    CONF_CONSIDER_HOME,
    DEFAULT_CONSIDER_HOME,
    DEFAULT_HOST,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import router_mac

PASSWORD = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
)


def _seconds(minimum: int, maximum: int) -> vol.All:
    return vol.All(
        NumberSelector(
            NumberSelectorConfig(
                min=minimum,
                max=maximum,
                step=10,
                unit_of_measurement="s",
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Coerce(int),
    )


class RouterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Aggiunta del router e aggiornamento delle credenziali."""

    VERSION = 1

    async def _check(self, data: Mapping[str, Any]) -> tuple[str | None, str | None]:
        """Prova l'accesso una volta sola. Restituisce (MAC, errore)."""
        try:
            if not ipaddress.ip_address(data[CONF_HOST]).is_private:
                return None, "invalid_host"
        except ValueError:
            return None, "invalid_host"
        client = create_client(
            self.hass, data[CONF_HOST], data[CONF_USERNAME], data[CONF_PASSWORD]
        )
        try:
            mac = router_mac(await client.fetch(("ethstatus",)))
        except RouterAuthError:
            return None, "invalid_auth"
        except RouterBusyError:
            return None, "router_busy"
        except RouterLockedError:
            return None, "router_locked"
        except RouterError:
            return None, "cannot_connect"
        return mac, None if mac else "unsupported"

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Primo passo."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            mac, error = await self._check(user_input)
            if error is None:
                await self.async_set_unique_id(mac)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Router", data=user_input)
            errors["base"] = error
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): PASSWORD,
            }
        )
        suggested = {k: v for k, v in (user_input or {}).items() if k != CONF_PASSWORD}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Il router ha rifiutato le credenziali."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Chiede le nuove credenziali."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            mac, error = await self._check({**entry.data, **user_input})
            if error is None:
                await self.async_set_unique_id(mac)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_USERNAME, default=entry.data[CONF_USERNAME]
                    ): str,
                    vol.Required(CONF_PASSWORD): PASSWORD,
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> RouterOptionsFlow:
        """Opzioni."""
        return RouterOptionsFlow()


class RouterOptionsFlow(OptionsFlowWithReload):
    """Intervallo di lettura e ritardo di assenza."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Unico passo."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): _seconds(30, 3600),
                    vol.Required(
                        CONF_CONSIDER_HOME,
                        default=options.get(CONF_CONSIDER_HOME, DEFAULT_CONSIDER_HOME),
                    ): _seconds(0, 3600),
                }
            ),
        )
