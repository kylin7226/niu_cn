"""Minimal Home Assistant test stubs for offline unit tests."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from enum import Enum
import sys
from types import ModuleType
from typing import Any

_INSTALLED = False


def _module(name: str, *, package: bool = False) -> ModuleType:
    module = sys.modules.get(name)
    if module is None:
        module = ModuleType(name)
        if package:
            module.__path__ = []
        sys.modules[name] = module
    if "." in name:
        parent_name, _, child = name.rpartition(".")
        parent = sys.modules[parent_name]
        setattr(parent, child, module)
    return module


def install() -> None:
    global _INSTALLED
    if _INSTALLED:
        return
    _INSTALLED = True

    if importlib.util.find_spec("voluptuous") is None:
        _install_voluptuous()
    if importlib.util.find_spec("httpx") is None:
        _install_httpx()
    if importlib.util.find_spec("homeassistant") is None:
        _install_homeassistant()


def _install_voluptuous() -> None:
    vol = _module("voluptuous")

    class Marker:
        def __init__(self, schema: Any, default: Any = None) -> None:
            self.schema = schema
            self.default = default

        def __call__(self, value: Any) -> Any:
            return self.schema(value) if callable(self.schema) else value

    def required(schema: Any, default: Any = None) -> Marker:
        return Marker(schema, default)

    def optional(schema: Any, default: Any = None) -> Marker:
        return Marker(schema, default)

    class Schema:
        def __init__(self, schema: dict[str, Any]) -> None:
            self.schema = schema

        def __call__(self, data: dict[str, Any]) -> dict[str, Any]:
            return data

    vol.Required = required
    vol.Optional = optional
    vol.Coerce = lambda type_: type_
    vol.Schema = Schema


def _install_httpx() -> None:
    httpx = _module("httpx")

    class TimeoutException(Exception):
        pass

    class HTTPStatusError(Exception):
        pass

    class RequestError(Exception):
        pass

    httpx.TimeoutException = TimeoutException
    httpx.HTTPStatusError = HTTPStatusError
    httpx.RequestError = RequestError


def _install_homeassistant() -> None:
    _module("homeassistant", package=True)
    config_entries = _module("homeassistant.config_entries")
    const = _module("homeassistant.const")
    core = _module("homeassistant.core")
    exceptions = _module("homeassistant.exceptions")
    _module("homeassistant.helpers", package=True)
    _module("homeassistant.components", package=True)
    sensor = _module("homeassistant.components.sensor")
    camera = _module("homeassistant.components.camera")
    device_registry = _module("homeassistant.helpers.device_registry")
    entity_platform = _module("homeassistant.helpers.entity_platform")
    httpx_client = _module("homeassistant.helpers.httpx_client")
    typing = _module("homeassistant.helpers.typing")
    update_coordinator = _module("homeassistant.helpers.update_coordinator")
    config_validation = _module("homeassistant.helpers.config_validation")
    selector = _module("homeassistant.helpers.selector")

    class Platform(str, Enum):
        SENSOR = "sensor"
        CAMERA = "camera"

    const.Platform = Platform
    const.CONF_USERNAME = "username"
    const.CONF_PASSWORD = "password"

    def callback(func):
        return func

    class HomeAssistant:
        async def async_add_executor_job(self, func, *args):
            return func(*args)

    core.callback = callback
    core.HomeAssistant = HomeAssistant
    exceptions.HomeAssistantError = Exception

    class ConfigEntry:
        def __init__(self, data=None, options=None, entry_id="test-entry") -> None:
            self.data = data or {}
            self.options = options or {}
            self.entry_id = entry_id
            self.runtime_data = None

        def add_update_listener(self, listener):
            return lambda: None

    class ConfigFlowResult(dict):
        pass

    class ConfigFlow:
        hass: Any = None
        context: dict[str, Any] = {}

        def __init_subclass__(cls, **kwargs) -> None:
            super().__init_subclass__()

        async def async_set_unique_id(self, unique_id: str) -> str:
            self.unique_id = unique_id
            return unique_id

        def _abort_if_unique_id_configured(self) -> None:
            return None

        def async_show_form(self, **kwargs) -> ConfigFlowResult:
            return ConfigFlowResult({"type": "form", **kwargs})

        def async_create_entry(self, **kwargs) -> ConfigFlowResult:
            return ConfigFlowResult({"type": "create_entry", **kwargs})

        def async_update_reload_and_abort(self, entry, **kwargs) -> ConfigFlowResult:
            for key in ("unique_id", "title", "data", "options"):
                if key in kwargs:
                    setattr(entry, key, kwargs[key])
            return ConfigFlowResult(
                {
                    "type": "abort",
                    "reason": kwargs.get("reason", "reconfigure_successful"),
                }
            )

    class OptionsFlow:
        config_entry: Any = None

        def async_show_form(self, **kwargs) -> ConfigFlowResult:
            return ConfigFlowResult({"type": "form", **kwargs})

        def async_create_entry(self, **kwargs) -> ConfigFlowResult:
            return ConfigFlowResult({"type": "create_entry", **kwargs})

    config_entries.ConfigEntry = ConfigEntry
    config_entries.ConfigFlow = ConfigFlow
    config_entries.ConfigFlowResult = ConfigFlowResult
    config_entries.OptionsFlow = OptionsFlow

    class SelectSelectorMode:
        DROPDOWN = "dropdown"

    class NumberSelectorMode:
        BOX = "box"

    class SelectOptionDict(dict):
        pass

    class SelectSelectorConfig:
        def __init__(self, **kwargs) -> None:
            self.__dict__.update(kwargs)

    class NumberSelectorConfig:
        def __init__(self, **kwargs) -> None:
            self.__dict__.update(kwargs)

    class SelectSelector:
        def __init__(self, config) -> None:
            self.config = config

    class NumberSelector:
        def __init__(self, config) -> None:
            self.config = config

    class BooleanSelector:
        def __call__(self, value):
            return bool(value)

    selector.SelectOptionDict = SelectOptionDict
    selector.SelectSelectorConfig = SelectSelectorConfig
    selector.SelectSelectorMode = SelectSelectorMode
    selector.SelectSelector = SelectSelector
    selector.NumberSelectorConfig = NumberSelectorConfig
    selector.NumberSelectorMode = NumberSelectorMode
    selector.NumberSelector = NumberSelector
    selector.BooleanSelector = BooleanSelector

    config_validation.config_entry_only_config_schema = lambda domain: (lambda config: config)

    class DeviceInfo(dict):
        def __init__(self, **kwargs) -> None:
            super().__init__(**kwargs)

    device_registry.DeviceInfo = DeviceInfo
    entity_platform.AddEntitiesCallback = object
    typing.StateType = Any
    httpx_client.get_async_client = lambda hass, verify_ssl=True: None

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        def __init__(self, hass, logger, name, update_interval=None, config_entry=None) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.config_entry = config_entry
            self.data = None

        async def async_config_entry_first_refresh(self) -> None:
            self.data = await self._async_update_data()

        async def async_refresh(self) -> None:
            self.data = await self._async_update_data()

    class CoordinatorEntity:
        def __init__(self, coordinator) -> None:
            self.coordinator = coordinator

    update_coordinator.UpdateFailed = UpdateFailed
    update_coordinator.DataUpdateCoordinator = DataUpdateCoordinator
    update_coordinator.CoordinatorEntity = CoordinatorEntity

    class SensorDeviceClass:
        BATTERY = "battery"
        TEMPERATURE = "temperature"

    class SensorStateClass:
        MEASUREMENT = "measurement"
        TOTAL = "total"

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str = ""
        translation_key: str | None = None
        name: str | None = None
        device_class: Any = None
        native_unit_of_measurement: str | None = None
        state_class: Any = None
        icon: str | None = None

    class SensorEntity:
        _attr_has_entity_name = False

        def __init__(self) -> None:
            pass

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    sensor.SensorDeviceClass = SensorDeviceClass
    sensor.SensorStateClass = SensorStateClass
    sensor.SensorEntityDescription = SensorEntityDescription
    sensor.SensorEntity = SensorEntity

    class Camera:
        _attr_is_streaming = True

        def __init__(self) -> None:
            pass

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    camera.Camera = Camera
