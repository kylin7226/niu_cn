from __future__ import annotations

import types
import unittest

from custom_components.niu_cn.camera import LastTrackCamera
from custom_components.niu_cn.const import (
    AVAILABLE_SENSORS,
    CAMERA_UNIQUE_ID_SUFFIX,
    DOMAIN,
)
from custom_components.niu_cn.sensor import NiuSensor, SENSOR_DEFINITIONS


def _coordinator(sn: str = "SN123456") -> types.SimpleNamespace:
    return types.SimpleNamespace(sn=sn, scooter_name="测试车")


class TestFreshIds(unittest.TestCase):
    def test_sensor_definitions_are_complete_and_unique(self) -> None:
        keys = tuple(description.key for description in SENSOR_DEFINITIONS)
        self.assertEqual(len(keys), 68)
        self.assertEqual(len(set(keys)), 68)
        self.assertEqual(set(keys), set(AVAILABLE_SENSORS))
        for description in SENSOR_DEFINITIONS:
            self.assertEqual(description.translation_key, description.key)

    def test_entity_unique_ids_use_sn_and_key(self) -> None:
        coordinator = _coordinator()
        ids = []
        for description in SENSOR_DEFINITIONS:
            entity = NiuSensor(coordinator, description)
            self.assertTrue(entity._attr_has_entity_name)
            self.assertEqual(entity.unique_id, f"SN123456_{description.key}")
            self.assertEqual(
                entity._attr_device_info["identifiers"], {(DOMAIN, "SN123456")}
            )
            ids.append(entity.unique_id)
        self.assertEqual(len(ids), len(set(ids)))

    def test_two_scooters_do_not_collide(self) -> None:
        first = NiuSensor(_coordinator("SN1111"), SENSOR_DEFINITIONS[0]).unique_id
        second = NiuSensor(_coordinator("SN2222"), SENSOR_DEFINITIONS[0]).unique_id
        self.assertNotEqual(first, second)

    def test_units_follow_home_assistant_conventions(self) -> None:
        expected = {
            "battery_charge": "%",
            "is_connected": None,
            "times_charged": None,
            "temp_descr": None,
            "temperature": "°C",
            "battery_grade": "%",
            "current_speed": "km/h",
            "scooter_connected": None,
            "is_charging": None,
            "is_locked": None,
            "time_left": "h",
            "estimated_mileage": "km",
            "centre_ctrl_batt": "%",
            "hdp": None,
            "long": "°",
            "lat": "°",
            "distance": "m",
            "riding_time": "s",
            "total_mileage": "km",
            "bind_days_count": "d",
            "last_track_start_time": None,
            "last_track_end_time": None,
            "last_track_distance": "m",
            "last_track_average_speed": "km/h",
            "last_track_riding_time": None,
            "last_track_thumb": None,
            "battery_charge_a": "%",
            "battery_charge_b": "%",
            "battery_grade_a": "%",
            "battery_grade_b": "%",
            "tire_pressure_front": "kPa",
            "tire_pressure_rear": "kPa",
            "tire_temperature_front": "°C",
            "tire_temperature_rear": "°C",
            "sku_name": None,
            "product_type": None,
            "vehicle_image_url": None,
            "cycling_daily": "km",
            "cycling_weekly": "km",
            "cycling_monthly": "km",
            "is_acc_on": None,
            "is_fortification_on": None,
            "head_light_status": None,
            "is_cushion_lock_on": None,
            "battery_cang_lock": None,
            "alarm_sound_status": None,
            "low_power_mode_value": None,
            "cycling_model": None,
            "battery_range": "km",
            "charging_time": None,
            "shaking_value": None,
            "location_type": None,
            "gps_status": None,
            "gsm_status": None,
            "last_gps_time": None,
            "last_info_time": None,
            "estimated_mileage_ratio": "%",
            "new_estimated_mileage_ratio": "%",
            "battery_fault_count_a": None,
            "battery_fault_count_b": None,
            "battery_health_a": None,
            "battery_health_b": None,
            "last_track_type": None,
            "last_track_date": None,
            "last_track_power_consumption": None,
            "last_track_meet_count": None,
            "last_track_track_category": None,
            "last_track_mileage": "km",
        }
        actual = {
            description.key: description.native_unit_of_measurement
            for description in SENSOR_DEFINITIONS
        }
        self.assertEqual(actual, expected)

    def test_camera_unique_id(self) -> None:
        camera = LastTrackCamera(types.SimpleNamespace(), _coordinator())
        self.assertEqual(camera.unique_id, f"SN123456_{CAMERA_UNIQUE_ID_SUFFIX}")
        self.assertTrue(camera._attr_has_entity_name)


if __name__ == "__main__":
    unittest.main()
