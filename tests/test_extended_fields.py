from __future__ import annotations

import asyncio
import types
import unittest

from custom_components.niu_cn.api import NiuAPI
from custom_components.niu_cn.const import CONF_MONITORED_VARIABLES
from custom_components.niu_cn.sensor import NiuSensor, SENSOR_DEFINITIONS
from tests.niu_stubs import install
from tests.test_coordinator import make_coordinator

install()


def description(key: str):
    return next(item for item in SENSOR_DEFINITIONS if item.key == key)


class TestExtendedFields(unittest.TestCase):
    def test_vehicle_image_url_is_validated(self) -> None:
        api = NiuAPI("user", "pwd")
        self.assertEqual(
            api.safe_vehicle_image_url("https://img.niucache.com/tsp/a.png"),
            "https://img.niucache.com/tsp/a.png",
        )
        self.assertIsNone(api.safe_vehicle_image_url("http://img.niucache.com/a.png"))
        self.assertIsNone(api.safe_vehicle_image_url("https://example.com/a.png"))
        self.assertIsNone(
            api.safe_vehicle_image_url("https://img.niucache.com/track/overseas/a.png")
        )
        api.close()

    def test_health_helpers(self) -> None:
        api = NiuAPI("user", "pwd")
        health = {
            "data": {
                "isDoubleBattery": False,
                "batteries": {
                    "compartmentA": {
                        "faults": [],
                        "healthRecords": [
                            {
                                "result": "优秀",
                                "chargeCount": "12",
                                "color": "green",
                                "time": 1700000000,
                                "name": "健康",
                            }
                        ],
                    }
                },
            }
        }
        self.assertEqual(api.get_health_compartment_data(health, "A", "fault_count"), 0)
        self.assertEqual(
            api.get_health_compartment_data(health, "A", "health_result"), "优秀"
        )
        self.assertFalse(api.has_health_second_battery(health))
        self.assertTrue(
            api.has_health_second_battery({"data": {"isDoubleBattery": True}})
        )
        api.close()

    def test_string_numeric_fields_are_converted(self) -> None:
        coordinator = make_coordinator()
        coordinator._data_bat = {
            "data": {
                "batteries": {
                    "compartmentA": {"chargedTimes": "17", "gradeBattery": "98.3"},
                    "compartmentB": {"gradeBattery": "75.5"},
                }
            }
        }
        coordinator._data_moto = {"data": {"leftTime": "4.5"}}
        expected = {
            "times_charged": 17.0,
            "battery_grade": 98.3,
            "battery_grade_a": 98.3,
            "battery_grade_b": 75.5,
            "time_left": 4.5,
        }
        for key, value in expected.items():
            entity = NiuSensor(coordinator, description(key))
            self.assertEqual(entity.native_value, value)
            self.assertIsInstance(entity.native_value, float)

    def test_cycling_and_health_requests_use_expected_paths(self) -> None:
        api = NiuAPI("user", "pwd")
        calls = []

        def fake_request(method, url, **kwargs):
            calls.append((method, url, kwargs))
            return {"status": 0}

        api._request = fake_request
        api.get_cycling_statistics("SN1", "token", 2)
        api.get_battery_health("SN1", "token")

        self.assertEqual(calls[0][0], "GET")
        self.assertTrue(calls[0][1].endswith("/v3/motor_data/cycling_statistics"))
        self.assertEqual(calls[0][2]["params"], {"sn": "SN1", "sortby": 2})
        self.assertTrue(calls[1][1].endswith("/v3/motor_data/battery_info/health"))
        self.assertEqual(calls[1][2]["params"], {"sn": "SN1"})
        api.close()

    def test_vehicle_metadata_refreshed_from_vehicle_list(self) -> None:
        coordinator = make_coordinator()
        coordinator.api.get_token = lambda: "token"
        coordinator.api.get_vehicles_info = lambda token: {
            "data": {
                "items": [
                    {
                        "sn_id": "SN1",
                        "sku_name": "MT 动力版 活力橙",
                        "product_type": "native",
                        "index_scooter_img": "https://img.niucache.com/a.png",
                        "index_scooter_img_dark": "https://img.niucache.com/b.png",
                    }
                ]
            }
        }
        asyncio.run(coordinator._ensure_session())
        self.assertEqual(coordinator.sku_name, "MT 动力版 活力橙")
        self.assertEqual(coordinator.product_type, "native")
        self.assertEqual(coordinator.vehicle_image_url, "https://img.niucache.com/a.png")
        self.assertEqual(
            coordinator.vehicle_image_url_dark, "https://img.niucache.com/b.png"
        )

    def test_cycling_update_queries_selected_periods(self) -> None:
        coordinator = make_coordinator(
            {
                CONF_MONITORED_VARIABLES: [
                    "cycling_daily", "cycling_weekly", "cycling_monthly",
                ]
            }
        )
        calls = []

        def fake(sn, token, sortby):
            calls.append(sortby)
            return {"data": {"items": [{"date": "20261210", "everdayMileage": "1"}]}}

        coordinator.api.get_cycling_statistics = fake
        asyncio.run(coordinator._update_cycling())
        self.assertEqual(calls, [1, 2, 3])
        self.assertEqual(set(coordinator._data_cycling), {1, 2, 3})

    def test_cycling_update_queries_only_selected_period(self) -> None:
        coordinator = make_coordinator({CONF_MONITORED_VARIABLES: ["cycling_daily"]})
        calls = []

        def fake(sn, token, sortby):
            calls.append(sortby)
            return {"data": {"items": []}}

        coordinator.api.get_cycling_statistics = fake
        asyncio.run(coordinator._update_cycling())
        self.assertEqual(calls, [1])
        self.assertEqual(set(coordinator._data_cycling), {1})

    def test_cycling_null_row_is_filtered(self) -> None:
        coordinator = make_coordinator()
        coordinator._data_cycling = {
            1: {
                "data": {
                    "items": [
                        {
                            "AvgSpeed": "18.5",
                            "date": "20261210",
                            "everdayMileage": "12.5",
                            "maxSpeed": "35.0",
                            "ridingTime": "40:00",
                        },
                        {
                            "AvgSpeed": None,
                            "date": None,
                            "everdayMileage": None,
                            "maxSpeed": None,
                            "ridingTime": None,
                        },
                    ]
                }
            }
        }
        self.assertEqual(coordinator.get_cycling_data(1, "mileage"), 12.5)
        entity = NiuSensor(coordinator, description("cycling_daily"))
        attributes = entity.extra_state_attributes or {}
        self.assertEqual(attributes["date"], "20261210")
        self.assertEqual(attributes["avg_speed"], 18.5)
        self.assertEqual(attributes["max_speed"], 35.0)

    def test_track_mileage_records_and_attributes(self) -> None:
        coordinator = make_coordinator()
        coordinator._data_track = {
            "data": {
                "track_mileage": [
                    {"date": "20261210", "mileage": "3.2"},
                    {"date": "20261209", "mileage": "5.1"},
                ]
            }
        }
        self.assertEqual(coordinator.get_track_mileage_data(), 3.2)
        entity = NiuSensor(coordinator, description("last_track_mileage"))
        attributes = entity.extra_state_attributes or {}
        self.assertEqual(len(attributes["records"]), 2)
        self.assertEqual(attributes["records"][1]["mileage"], 5.1)

    def test_health_entity_attributes(self) -> None:
        coordinator = make_coordinator()
        coordinator._data_health = {
            "data": {
                "batteries": {
                    "compartmentA": {
                        "faults": ["fault"],
                        "healthRecords": [
                            {
                                "result": "优秀",
                                "chargeCount": "12",
                                "color": "green",
                                "time": 1700000000,
                                "name": "健康",
                            }
                        ],
                    }
                }
            }
        }
        self.assertEqual(coordinator.get_health_data("A", "fault_count"), 1)
        entity = NiuSensor(coordinator, description("battery_health_a"))
        attributes = entity.extra_state_attributes or {}
        self.assertEqual(attributes["charge_count"], "12")
        self.assertEqual(attributes["faults"], ["fault"])


    def test_track_items_structure(self) -> None:
        coordinator = make_coordinator()
        coordinator._data_track = {
            "data": {
                "items": [
                    {
                        "startTime": 1700000000000,
                        "distance": 123,
                        "track_thumb": "https://app-api.niu.com/track/thumb/a.jpg",
                    }
                ],
                "track_mileage": [],
            }
        }
        self.assertEqual(coordinator.get_track_data("distance"), 123)
        self.assertIsNotNone(coordinator.get_track_data("startTime"))
        self.assertIn("/track/thumb/", coordinator.get_track_data("track_thumb"))

    def test_null_compartment_returns_none(self) -> None:
        api = NiuAPI("user", "pwd")
        self.assertIsNone(
            api.get_battery_compartment_data(
                {"data": {"batteries": {"compartmentB": None}}}, "B", "batteryCharging"
            )
        )
        self.assertIsNone(
            api.get_health_compartment_data(
                {"data": {"batteries": {"compartmentB": None}}}, "B", "fault_count"
            )
        )
        self.assertFalse(api.has_health_second_battery({"data": None}))
        api.close()


if __name__ == "__main__":
    unittest.main()
