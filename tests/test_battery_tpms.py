from __future__ import annotations

import asyncio
import types
import unittest

from custom_components.niu_cn.api import NiuAPI
from custom_components.niu_cn.const import (
    CONF_MONITORED_VARIABLES,
    CONF_TPMS_ENABLED,
)
from custom_components.niu_cn.coordinator import NiuDataCoordinator, TIRE_FIELD_ALIASES
from custom_components.niu_cn.sensor import (
    NiuSensor,
    SENSOR_DEFINITIONS,
    async_setup_entry,
    gcj02_to_wgs84,
    normalize_pressure,
    normalize_temperature,
)
from tests.test_coordinator import make_coordinator


class TestBatteryAndTire(unittest.TestCase):
    def test_compartment_a_and_b(self) -> None:
        battery = {
            "data": {
                "batteries": {
                    "compartmentA": {"batteryCharging": 80, "gradeBattery": 91},
                    "compartmentB": {"batteryCharging": 42, "gradeBattery": 73},
                }
            }
        }
        self.assertTrue(NiuAPI.has_second_battery(battery))
        self.assertEqual(
            NiuAPI.get_battery_compartment_data(battery, "A", "batteryCharging"), 80
        )
        self.assertEqual(
            NiuAPI.get_battery_compartment_data(battery, "B", "batteryCharging"), 42
        )

    def test_connected_attributes_include_battery_b_and_track_time(self) -> None:
        coordinator = make_coordinator()
        coordinator._data_bat = {
            "data": {
                "batteries": {
                    "compartmentA": {"bmsId": "BMS-A"},
                    "compartmentB": {"bmsId": "BMS-B"},
                }
            }
        }
        coordinator._data_moto = {
            "data": {
                "gsm": 18,
                "gps": 12,
                "lastTrack": {"time": 1700000000},
            }
        }
        description = next(
            item for item in SENSOR_DEFINITIONS if item.key == "is_connected"
        )
        entity = NiuSensor(coordinator, description)
        attributes = entity.extra_state_attributes or {}
        self.assertEqual(attributes["bms_id"], "BMS-A")
        self.assertEqual(attributes["bms_id_b"], "BMS-B")
        self.assertEqual(attributes["gsm"], 18)
        self.assertEqual(attributes["gps"], 12)
        self.assertEqual(attributes["time"], 1700000000)

    def test_single_battery_has_no_compartment_b(self) -> None:
        battery = {"data": {"batteries": {"compartmentA": {"batteryCharging": 80}}}}
        self.assertFalse(NiuAPI.has_second_battery(battery))
        self.assertIsNone(
            NiuAPI.get_battery_compartment_data(battery, "B", "batteryCharging")
        )

    def test_tire_field_aliases(self) -> None:
        coordinator: NiuDataCoordinator = make_coordinator(
            {"tpms_enabled": True}
        )
        coordinator._data_tire = {
            "data": {
                "pressureFront": 2.4,
                "rearPressure": 35,
                "front_temperature": 25,
                "tireTemperatureRear": 26,
            }
        }
        self.assertEqual(coordinator.get_tire_data("pressure_front"), 2.4)
        self.assertEqual(coordinator.get_tire_data("pressure_rear"), 35)
        self.assertEqual(coordinator.get_tire_data("temperature_front"), 25)
        self.assertEqual(coordinator.get_tire_data("temperature_rear"), 26)
        self.assertTrue(all(TIRE_FIELD_ALIASES.values()))

    def test_pressure_and_temperature_units(self) -> None:
        self.assertEqual(normalize_pressure(2.4), 240.0)
        self.assertEqual(normalize_pressure(35), 241.32)
        self.assertEqual(normalize_pressure(250), 250.0)
        self.assertIsNone(normalize_pressure("bad"))
        self.assertEqual(normalize_temperature("26.5"), 26.5)
        self.assertIsNone(normalize_temperature(None))

    def test_gcj02_to_wgs84_and_zero_coordinate(self) -> None:
        self.assertEqual(gcj02_to_wgs84(0, 0), (0, 0))
        lng, lat = gcj02_to_wgs84(116.397, 39.908)
        self.assertLess(abs(lng - 116.391), 0.01)
        self.assertLess(abs(lat - 39.905), 0.01)

    def test_tpms_entities_are_opt_in(self) -> None:
        coordinator = types.SimpleNamespace(sn="SN1", scooter_name="测试车")
        entry = types.SimpleNamespace(
            data={},
            options={
                CONF_MONITORED_VARIABLES: ["battery_charge", "tire_pressure_front"],
                CONF_TPMS_ENABLED: False,
            },
            runtime_data=coordinator,
        )
        added = []
        asyncio.run(async_setup_entry(None, entry, added.extend))
        self.assertEqual(
            {entity.entity_description.key for entity in added}, {"battery_charge"}
        )

        added.clear()
        entry.options[CONF_TPMS_ENABLED] = True
        asyncio.run(async_setup_entry(None, entry, added.extend))
        self.assertEqual(
            {entity.entity_description.key for entity in added},
            {"battery_charge", "tire_pressure_front"},
        )


if __name__ == "__main__":
    unittest.main()
