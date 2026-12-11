"""Config flow for the NIU domestic integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .api import NiuAPI, NiuAuthError, NiuConnectionError, NiuRateLimitError
from .const import (
    AVAILABLE_SENSORS,
    CONF_MONITORED_VARIABLES,
    CONF_SCAN_INTERVAL,
    CONF_SCOOTER_ID,
    CONF_TPMS_ENABLED,
    DEFAULT_MONITORED_VARIABLES,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SCOOTER_ID,
    DEFAULT_TPMS_ENABLED,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    SENSOR_NAMES_ZH,
    clamp_interval,
    get_conf,
)

_LOGGER = logging.getLogger(__name__)


def _sensors_selector() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=key, label=SENSOR_NAMES_ZH[key])
                for key in AVAILABLE_SENSORS
            ],
            multiple=True,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _interval_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=MIN_SCAN_INTERVAL,
            max=MAX_SCAN_INTERVAL,
            step=30,
            unit_of_measurement="s",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
            vol.Required(CONF_PASSWORD): str,
            vol.Optional(
                CONF_SCOOTER_ID,
                default=defaults.get(CONF_SCOOTER_ID, DEFAULT_SCOOTER_ID),
            ): vol.Coerce(int),
        }
    )


def _sensors_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_MONITORED_VARIABLES,
                default=defaults.get(CONF_MONITORED_VARIABLES, DEFAULT_MONITORED_VARIABLES),
            ): _sensors_selector(),
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): _interval_selector(),
            vol.Optional(
                CONF_TPMS_ENABLED,
                default=defaults.get(CONF_TPMS_ENABLED, DEFAULT_TPMS_ENABLED),
            ): selector.BooleanSelector(),
        }
    )


def _validate_sensors(selected: list[str]) -> str | None:
    if not selected:
        return "no_sensors_selected"
    if any(key not in AVAILABLE_SENSORS for key in selected):
        return "invalid_sensors"
    return None


def _validate_interval(value: Any) -> bool:
    try:
        return MIN_SCAN_INTERVAL <= int(value) <= MAX_SCAN_INTERVAL
    except (TypeError, ValueError):
        return False


class InvalidAuth(HomeAssistantError):
    """Invalid credentials."""


class CannotConnect(HomeAssistantError):
    """Could not connect to the NIU API."""


class RateLimited(HomeAssistantError):
    """NIU API returned HTTP 429."""


class InvalidScooterID(HomeAssistantError):
    """The selected scooter index does not exist."""


async def validate_input(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, Any]:
    api = NiuAPI(data[CONF_USERNAME], data[CONF_PASSWORD])
    try:
        token = await hass.async_add_executor_job(api.get_token)
        vehicles = await hass.async_add_executor_job(api.get_vehicles_info, token)
        try:
            items = vehicles["data"]["items"]
        except (KeyError, TypeError) as err:
            raise CannotConnect from err
        scooter_id = int(data.get(CONF_SCOOTER_ID, DEFAULT_SCOOTER_ID))
        if scooter_id < 0 or scooter_id >= len(items):
            raise InvalidScooterID
        vehicle = items[scooter_id]
        sn_id = vehicle.get("sn_id")
        if not sn_id:
            raise CannotConnect
        return {
            "title": f"小牛电动车 - {vehicle.get('scooter_name') or sn_id[-4:]}",
            "sn_id": sn_id,
            "scooter_name": vehicle.get("scooter_name"),
            "sku_name": vehicle.get("sku_name"),
            "product_type": vehicle.get("product_type"),
            "vehicle_image_url": api.safe_vehicle_image_url(
                vehicle.get("index_scooter_img")
            ),
            "vehicle_image_url_dark": api.safe_vehicle_image_url(
                vehicle.get("index_scooter_img_dark")
            ),
            "scooter_id": scooter_id,
        }
    except NiuAuthError as err:
        raise InvalidAuth from err
    except NiuRateLimitError as err:
        raise RateLimited from err
    except InvalidScooterID:
        raise
    except NiuConnectionError as err:
        raise CannotConnect from err
    finally:
        await hass.async_add_executor_job(api.close)


class NiuConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a NIU domestic config flow."""

    VERSION = 1
    _input_data: dict[str, Any]

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> NiuOptionsFlowHandler:
        return NiuOptionsFlowHandler(config_entry)

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await validate_input(self.hass, user_input)
                self._input_data = {**user_input, **info}
                return await self.async_step_sensors()
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except RateLimited:
                errors["base"] = "rate_limited"
            except InvalidScooterID:
                errors["base"] = "invalid_scooter_id"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("配置小牛电动车集成时发生意外错误")
                errors["base"] = "unknown"
        return self.async_show_form(
            step_id="user", data_schema=_user_schema(), errors=errors
        )

    async def async_step_sensors(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            selected = user_input.get(CONF_MONITORED_VARIABLES, [])
            interval = user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            if error := _validate_sensors(selected):
                errors["base"] = error
            elif not _validate_interval(interval):
                errors["base"] = "invalid_interval"
            else:
                sn_id = self._input_data["sn_id"]
                await self.async_set_unique_id(sn_id)
                self._abort_if_unique_id_configured()
                data = {
                    CONF_USERNAME: self._input_data[CONF_USERNAME],
                    CONF_PASSWORD: self._input_data[CONF_PASSWORD],
                    CONF_SCOOTER_ID: int(self._input_data.get(CONF_SCOOTER_ID, 0)),
                    CONF_MONITORED_VARIABLES: selected,
                    CONF_SCAN_INTERVAL: clamp_interval(interval),
                    CONF_TPMS_ENABLED: bool(user_input.get(CONF_TPMS_ENABLED, False)),
                    "sn_id": sn_id,
                    "scooter_name": self._input_data.get("scooter_name"),
                    "sku_name": self._input_data.get("sku_name"),
                    "product_type": self._input_data.get("product_type"),
                    "vehicle_image_url": self._input_data.get("vehicle_image_url"),
                    "vehicle_image_url_dark": self._input_data.get("vehicle_image_url_dark"),
                }
                return self.async_create_entry(title=self._input_data["title"], data=data)
        return self.async_show_form(
            step_id="sensors", data_schema=_sensors_schema(), errors=errors
        )

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await validate_input(self.hass, user_input)
                self._input_data = {**entry.data, **user_input, **info}
                return await self.async_step_reconfigure_sensors()
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except RateLimited:
                errors["base"] = "rate_limited"
            except InvalidScooterID:
                errors["base"] = "invalid_scooter_id"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "unknown"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_user_schema(entry.data),
            errors=errors,
        )

    async def async_step_reconfigure_sensors(self, user_input=None) -> ConfigFlowResult:
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        errors: dict[str, str] = {}
        if user_input is not None:
            selected = user_input.get(CONF_MONITORED_VARIABLES, [])
            interval = user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            tpms_enabled = bool(user_input.get(CONF_TPMS_ENABLED, DEFAULT_TPMS_ENABLED))
            if error := _validate_sensors(selected):
                errors["base"] = error
            elif not _validate_interval(interval):
                errors["base"] = "invalid_interval"
            else:
                data = {
                    **entry.data,
                    CONF_USERNAME: self._input_data[CONF_USERNAME],
                    CONF_PASSWORD: self._input_data[CONF_PASSWORD],
                    CONF_SCOOTER_ID: int(self._input_data.get(CONF_SCOOTER_ID, 0)),
                    CONF_MONITORED_VARIABLES: selected,
                    CONF_SCAN_INTERVAL: clamp_interval(interval),
                    CONF_TPMS_ENABLED: tpms_enabled,
                    "sn_id": self._input_data["sn_id"],
                    "scooter_name": self._input_data.get("scooter_name"),
                    "sku_name": self._input_data.get("sku_name"),
                    "product_type": self._input_data.get("product_type"),
                    "vehicle_image_url": self._input_data.get("vehicle_image_url"),
                    "vehicle_image_url_dark": self._input_data.get("vehicle_image_url_dark"),
                }
                options = {
                    CONF_MONITORED_VARIABLES: selected,
                    CONF_SCAN_INTERVAL: clamp_interval(interval),
                    CONF_TPMS_ENABLED: tpms_enabled,
                }
                sn_id = self._input_data["sn_id"]
                await self.async_set_unique_id(sn_id)
                self._abort_if_unique_id_configured()
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=sn_id,
                    data=data,
                    options=options,
                    title=self._input_data["title"],
                    reason="reconfigure_successful",
                )
        return self.async_show_form(
            step_id="reconfigure_sensors",
            data_schema=_sensors_schema(entry.options or entry.data),
            errors=errors,
        )


class NiuOptionsFlowHandler(OptionsFlow):
    """Handle NIU domestic integration options."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._config_entry = config_entry

    @property
    def config_entry(self) -> ConfigEntry:
        return self._config_entry

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            selected = user_input.get(CONF_MONITORED_VARIABLES, [])
            interval = user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            if error := _validate_sensors(selected):
                errors["base"] = error
            elif not _validate_interval(interval):
                errors["base"] = "invalid_interval"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_MONITORED_VARIABLES: selected,
                        CONF_SCAN_INTERVAL: clamp_interval(interval),
                        CONF_TPMS_ENABLED: bool(user_input.get(CONF_TPMS_ENABLED, False)),
                    },
                )
        defaults = {
            CONF_MONITORED_VARIABLES: get_conf(
                self.config_entry, CONF_MONITORED_VARIABLES, DEFAULT_MONITORED_VARIABLES
            ),
            CONF_SCAN_INTERVAL: get_conf(
                self.config_entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
            ),
            CONF_TPMS_ENABLED: get_conf(
                self.config_entry, CONF_TPMS_ENABLED, DEFAULT_TPMS_ENABLED
            ),
        }
        return self.async_show_form(
            step_id="init", data_schema=_sensors_schema(defaults), errors=errors
        )
