from __future__ import annotations

import asyncio
import types
import unittest
from unittest.mock import patch

from custom_components.niu_cn import config_flow
from custom_components.niu_cn.config_flow import NiuConfigFlow, NiuOptionsFlowHandler
from custom_components.niu_cn.const import (
    CONF_MONITORED_VARIABLES,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_SCOOTER_ID,
    CONF_TPMS_ENABLED,
    CONF_USERNAME,
    get_conf,
)
from tests.niu_stubs import install

install()


async def _valid_input(hass, data):
    return {
        "title": "小牛电动车 - 测试车",
        "sn_id": "SN0001",
        "scooter_name": "测试车",
        "sku_name": "MT 动力版 活力橙",
        "product_type": "native",
        "vehicle_image_url": "https://img.niucache.com/tsp/test.png",
        "vehicle_image_url_dark": None,
        "scooter_id": data.get(CONF_SCOOTER_ID, 0),
    }


def _default(marker):
    value = marker.default
    return value() if callable(value) else value


class TestConfigFlow(unittest.TestCase):
    def test_flow_version_and_no_migration(self) -> None:
        self.assertEqual(NiuConfigFlow.VERSION, 1)
        self.assertFalse(hasattr(NiuConfigFlow, "async_migrate_entry"))

    def test_unique_id_is_sn_and_tpms_defaults_off(self) -> None:
        flow = NiuConfigFlow()
        flow.hass = types.SimpleNamespace()
        flow.context = {}

        async def set_unique_id(unique_id):
            flow.context["unique_id"] = unique_id

        with (
            patch.object(flow, "async_set_unique_id", new=set_unique_id),
            patch.object(flow, "_abort_if_unique_id_configured", return_value=None),
            patch.object(config_flow, "validate_input", new=_valid_input),
        ):
            first = asyncio.run(
                flow.async_step_user({"username": "user", "password": "pwd", "scooter_id": 0})
            )
            self.assertEqual(first["step_id"], "sensors")
            result = asyncio.run(
                flow.async_step_sensors(
                    {CONF_MONITORED_VARIABLES: ["battery_charge"], CONF_SCAN_INTERVAL: 300}
                )
            )

        self.assertEqual(flow.context["unique_id"], "SN0001")
        self.assertEqual(result["type"], "create_entry")
        self.assertFalse(result["data"][CONF_TPMS_ENABLED])
        self.assertEqual(result["data"]["sku_name"], "MT 动力版 活力橙")
        self.assertEqual(result["data"]["product_type"], "native")
        self.assertEqual(
            result["data"]["vehicle_image_url"],
            "https://img.niucache.com/tsp/test.png",
        )

    def test_invalid_scooter_id_error(self) -> None:
        async def invalid(hass, data):
            raise config_flow.InvalidScooterID

        flow = NiuConfigFlow()
        flow.hass = types.SimpleNamespace()
        flow.context = {}
        with patch.object(config_flow, "validate_input", new=invalid):
            result = asyncio.run(
                flow.async_step_user({"username": "user", "password": "pwd", "scooter_id": 9})
            )
        self.assertEqual(result["errors"]["base"], "invalid_scooter_id")

    def test_reconfigure_updates_options_and_title(self) -> None:
        entry = types.SimpleNamespace(
            entry_id="entry-1",
            unique_id="SN_OLD",
            data={
                CONF_USERNAME: "user",
                CONF_PASSWORD: "pwd",
                CONF_SCOOTER_ID: 0,
                CONF_MONITORED_VARIABLES: ["current_speed"],
                CONF_SCAN_INTERVAL: 300,
                CONF_TPMS_ENABLED: False,
            },
            options={
                CONF_MONITORED_VARIABLES: ["current_speed"],
                CONF_SCAN_INTERVAL: 300,
                CONF_TPMS_ENABLED: False,
            },
        )
        seen: dict[str, object] = {}

        async def validate(hass, data):
            seen.update(data)
            return await _valid_input(hass, data)

        def update_entry(entry, **kwargs):
            for key in ("unique_id", "title", "data", "options"):
                if key in kwargs and kwargs[key] is not None:
                    setattr(entry, key, kwargs[key])
            return True

        flow = NiuConfigFlow()
        flow.hass = types.SimpleNamespace(
            config_entries=types.SimpleNamespace(
                async_get_entry=lambda _: entry,
                async_update_entry=update_entry,
                async_schedule_reload=lambda _entry_id: None,
                async_entry_for_domain_unique_id=lambda *_args: None,
                flow=types.SimpleNamespace(
                    async_progress_by_handler=lambda *_args, **_kwargs: [],
                    async_abort=lambda _flow_id: None,
                ),
            )
        )
        flow.context = {"entry_id": entry.entry_id}

        with patch.object(config_flow, "validate_input", new=validate):
            form = asyncio.run(
                flow.async_step_reconfigure(
                    {
                        CONF_USERNAME: "user",
                        CONF_PASSWORD: "pwd",
                        CONF_SCOOTER_ID: 1,
                    }
                )
            )
            result = asyncio.run(
                flow.async_step_reconfigure_sensors(
                    {
                        CONF_MONITORED_VARIABLES: ["battery_charge"],
                        CONF_SCAN_INTERVAL: 600,
                        CONF_TPMS_ENABLED: True,
                    }
                )
            )

        self.assertEqual(form["step_id"], "reconfigure_sensors")
        self.assertEqual(seen[CONF_SCOOTER_ID], 1)
        self.assertEqual(result["type"], "abort")
        self.assertEqual(result["reason"], "reconfigure_successful")
        self.assertEqual(
            entry.options,
            {
                CONF_MONITORED_VARIABLES: ["battery_charge"],
                CONF_SCAN_INTERVAL: 600,
                CONF_TPMS_ENABLED: True,
            },
        )
        self.assertEqual(entry.data[CONF_SCOOTER_ID], 1)
        self.assertEqual(entry.data["sn_id"], "SN0001")
        self.assertEqual(entry.unique_id, "SN0001")
        self.assertEqual(entry.title, "小牛电动车 - 测试车")

    def test_options_override_and_defaults(self) -> None:
        entry = types.SimpleNamespace(
            data={CONF_SCAN_INTERVAL: 300, CONF_TPMS_ENABLED: False},
            options={CONF_SCAN_INTERVAL: 600},
        )
        self.assertEqual(get_conf(entry, CONF_SCAN_INTERVAL), 600)
        self.assertFalse(get_conf(entry, CONF_TPMS_ENABLED, False))

        handler = NiuOptionsFlowHandler(entry)
        result = asyncio.run(handler.async_step_init())
        defaults = {
            key.schema: _default(key) for key in result["data_schema"].schema
        }
        self.assertEqual(defaults[CONF_SCAN_INTERVAL], 600)
        self.assertFalse(defaults[CONF_TPMS_ENABLED])


if __name__ == "__main__":
    unittest.main()
