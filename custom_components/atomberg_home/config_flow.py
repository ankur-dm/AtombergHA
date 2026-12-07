"""Config flow for Atomberg Home."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AtombergApi, AtombergAuthError, AtombergError, AtombergQuotaError
from .const import (
    CONF_ANALYTICS_INTERVAL,
    CONF_API_KEY,
    CONF_LOCAL_UDP,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DEFAULT_ANALYTICS_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
    MIN_SCAN_INTERVAL_MIN,
    SUPPORTED_TYPES,
)
from .coordinator import STORED_TOKEN, STORED_TOKEN_AT

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): str,
        vol.Required(CONF_REFRESH_TOKEN): str,
    }
)


class AtombergConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(
        self, data: dict[str, Any]
    ) -> tuple[dict[str, str], dict[str, Any]]:
        """Uses 2 API calls: access token + device list."""
        errors: dict[str, str] = {}
        extra: dict[str, Any] = {}
        api = AtombergApi(
            async_get_clientsession(self.hass),
            data[CONF_API_KEY].strip(),
            data[CONF_REFRESH_TOKEN].strip(),
        )
        try:
            devices = await api.async_get_devices()
        except AtombergAuthError:
            errors["base"] = "invalid_auth"
        except AtombergQuotaError:
            errors["base"] = "quota"
        except AtombergError:
            errors["base"] = "cannot_connect"
        else:
            if not any(d.get("device_type") in SUPPORTED_TYPES for d in devices):
                errors["base"] = "no_devices"
            if api.token:
                extra = {
                    STORED_TOKEN: api.token.token,
                    STORED_TOKEN_AT: api.token.fetched_at.isoformat(),
                }
        return errors, extra

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            # Unique per API key (hashed; never store the key as an id).
            uid = hashlib.sha256(user_input[CONF_API_KEY].strip().encode()).hexdigest()[
                :16
            ]
            await self.async_set_unique_id(uid)
            self._abort_if_unique_id_configured()
            errors, extra = await self._validate(user_input)
            if not errors:
                return self.async_create_entry(
                    title="Atomberg Home",
                    data={
                        CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                        CONF_REFRESH_TOKEN: user_input[CONF_REFRESH_TOKEN].strip(),
                        **extra,
                    },
                )
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, extra = await self._validate(user_input)
            if not errors:
                entry = self._get_reauth_entry()
                return self.async_update_reload_and_abort(
                    entry,
                    data={
                        CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                        CONF_REFRESH_TOKEN: user_input[CONF_REFRESH_TOKEN].strip(),
                        **extra,
                    },
                )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> AtombergOptionsFlow:
        return AtombergOptionsFlow()


class AtombergOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        opts = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN),
                    ): vol.All(
                        vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL_MIN, max=720)
                    ),
                    vol.Required(
                        CONF_ANALYTICS_INTERVAL,
                        default=opts.get(
                            CONF_ANALYTICS_INTERVAL, DEFAULT_ANALYTICS_INTERVAL_HOURS
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=24)),
                    vol.Required(
                        CONF_LOCAL_UDP, default=opts.get(CONF_LOCAL_UDP, True)
                    ): bool,
                }
            ),
        )
