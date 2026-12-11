from __future__ import annotations

import asyncio
import time
import types
import unittest

from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.niu_cn.api import NiuAuthError, NiuConnectionError, NiuRateLimitError
from custom_components.niu_cn.const import (
    CONF_MONITORED_VARIABLES,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_SCOOTER_ID,
    CONF_TPMS_ENABLED,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    MAX_BACKOFF_FACTOR,
    TOKEN_MAX_AGE,
    clamp_interval,
)
from custom_components.niu_cn.coordinator import NiuDataCoordinator
from tests.niu_stubs import install

install()


def make_entry(options=None):
    data = {
        CONF_USERNAME: "user",
        CONF_PASSWORD: "pwd",
        CONF_SCOOTER_ID: 0,
        "sn_id": "SN1",
    }
    entry = types.SimpleNamespace(
        data=data, options=options or {}, async_on_unload=lambda _callback: None
    )
    entry.add_update_listener = lambda _listener: (lambda: None)
    return entry


def fake_hass():
    async def async_add_executor_job(func, *args):
        return func(*args)

    return types.SimpleNamespace(async_add_executor_job=async_add_executor_job)


def make_coordinator(options=None, interval=DEFAULT_SCAN_INTERVAL):
    entry = make_entry({CONF_SCAN_INTERVAL: interval, **(options or {})})
    return NiuDataCoordinator(fake_hass(), entry)


class TestCoordinator(unittest.TestCase):
    def test_interval_clamp(self) -> None:
        self.assertEqual(clamp_interval(10), 60)
        self.assertEqual(clamp_interval(5000), 3600)
        self.assertEqual(clamp_interval("bad"), 300)

    def test_backoff_doubles_and_resets(self) -> None:
        coordinator = make_coordinator()
        for expected in (300, 600, 1200, 2400, 2400):
            coordinator._apply_backoff()
            self.assertEqual(coordinator.update_interval.total_seconds(), expected)
        self.assertEqual(coordinator._fail_streak, 5)
        coordinator._reset_backoff()
        self.assertEqual(coordinator.update_interval.total_seconds(), 300)
        self.assertEqual(coordinator._fail_streak, 0)

    def test_rate_limit_retry_after_overrides_backoff(self) -> None:
        coordinator = make_coordinator()

        async def ensure():
            return None

        async def fetch():
            raise NiuRateLimitError(120)

        coordinator._ensure_session = ensure
        coordinator._fetch_all = fetch
        with self.assertRaises(UpdateFailed):
            asyncio.run(coordinator._async_update_data())
        self.assertEqual(coordinator.update_interval.total_seconds(), 120)

    def test_all_failures_raise_and_clear_token(self) -> None:
        coordinator = make_coordinator()
        coordinator.token = "token"
        coordinator.sn = "SN1"

        async def ensure():
            return None

        async def fetch():
            return 0

        coordinator._ensure_session = ensure
        coordinator._fetch_all = fetch
        with self.assertRaises(UpdateFailed):
            asyncio.run(coordinator._async_update_data())
        self.assertIsNone(coordinator.token)
        self.assertIsNone(coordinator.sn)

    def test_single_failure_keeps_previous_data(self) -> None:
        coordinator = make_coordinator(
            {CONF_MONITORED_VARIABLES: ["battery_charge", "current_speed"]}
        )
        sentinel = {"data": {"batteries": {"compartmentA": {"batteryCharging": 77}}}}
        coordinator._data_bat = sentinel

        async def fail_battery():
            raise NiuConnectionError("down")

        async def noop():
            return None

        coordinator._update_battery = fail_battery
        coordinator._update_motor = noop
        coordinator._update_track = noop
        ok = asyncio.run(coordinator._fetch_all())
        self.assertEqual(ok, 1)
        self.assertIs(coordinator._data_bat, sentinel)

    def test_auth_failure_invalidates_session(self) -> None:
        coordinator = make_coordinator()
        coordinator.token = "token"
        coordinator.sn = "SN1"

        async def fail():
            raise NiuAuthError("bad")

        coordinator._ensure_session = fail
        with self.assertRaises(UpdateFailed):
            asyncio.run(coordinator._async_update_data())
        self.assertIsNone(coordinator.token)
        self.assertIsNone(coordinator.sn)

    def test_token_expires_after_twelve_hours(self) -> None:
        coordinator = make_coordinator()
        coordinator.token = "old"
        coordinator.sn = "SN1"
        coordinator._token_ts = time.time() - TOKEN_MAX_AGE - 10
        coordinator.api.get_token = lambda: "new"
        coordinator.api.get_vehicles_info = lambda token: {
            "data": {"items": [{"sn_id": "SN1", "scooter_name": "车"}]}
        }
        asyncio.run(coordinator._ensure_session())
        self.assertEqual(coordinator.token, "new")
        self.assertEqual(coordinator.sn, "SN1")

    def test_request_groups(self) -> None:
        coordinator = make_coordinator(
            {
                CONF_MONITORED_VARIABLES: [
                    "battery_charge", "current_speed", "total_mileage",
                    "battery_health_a", "cycling_daily",
                ]
            }
        )
        called = []

        async def record(name):
            called.append(name)

        coordinator._update_battery = lambda: record("battery")
        coordinator._update_health = lambda: record("health")
        coordinator._update_motor = lambda: record("motor")
        coordinator._update_overall = lambda: record("overall")
        coordinator._update_cycling = lambda: record("cycling")
        coordinator._update_track = lambda: record("track")
        coordinator._update_tire = lambda: record("tire")

        asyncio.run(coordinator._fetch_all())
        self.assertIn("battery", called)
        self.assertIn("health", called)
        self.assertIn("motor", called)
        self.assertIn("overall", called)
        self.assertIn("cycling", called)
        self.assertIn("track", called)
        self.assertNotIn("tire", called)

        called.clear()
        coordinator.config_entry.options[CONF_TPMS_ENABLED] = True
        coordinator.config_entry.options[CONF_MONITORED_VARIABLES] = [
            "battery_charge", "current_speed", "total_mileage",
            "battery_health_a", "cycling_daily", "tire_pressure_front",
        ]
        asyncio.run(coordinator._fetch_all())
        self.assertIn("tire", called)


    def test_session_matches_saved_sn_not_index(self) -> None:
        coordinator = make_coordinator()
        coordinator.config_entry.data["sn_id"] = "SN_OLD"
        coordinator.api.get_token = lambda: "token"
        coordinator.api.get_vehicles_info = lambda token: {
            "data": {"items": [{"sn_id": "SN_NEW"}, {"sn_id": "SN_OLD", "scooter_name": "旧车"}]}
        }
        asyncio.run(coordinator._ensure_session())
        self.assertEqual(coordinator.sn, "SN_OLD")
        self.assertEqual(coordinator.scooter_name, "旧车")

    def test_session_missing_sn_raises(self) -> None:
        coordinator = make_coordinator()
        coordinator.config_entry.data["sn_id"] = "SN_MISSING"
        coordinator.api.get_token = lambda: "token"
        coordinator.api.get_vehicles_info = lambda token: {
            "data": {"items": [{"sn_id": "SN1"}]}
        }
        with self.assertRaises(NiuConnectionError):
            asyncio.run(coordinator._ensure_session())

    def test_is_connected_requests_battery_for_bms_attributes(self) -> None:
        coordinator = make_coordinator({CONF_MONITORED_VARIABLES: ["is_connected"]})
        called = []

        async def record(name):
            called.append(name)

        coordinator._update_battery = lambda: record("battery")
        coordinator._update_motor = lambda: record("motor")
        coordinator._update_track = lambda: record("track")
        asyncio.run(coordinator._fetch_all())
        self.assertIn("battery", called)

    def test_track_success_does_not_mask_selected_failure(self) -> None:
        coordinator = make_coordinator({CONF_MONITORED_VARIABLES: ["battery_charge"]})

        async def fail():
            raise NiuConnectionError("down")

        async def ok():
            return None

        coordinator._update_battery = fail
        coordinator._update_track = ok
        self.assertEqual(asyncio.run(coordinator._fetch_all()), 0)

    def test_retry_after_respects_server_value(self) -> None:
        coordinator = make_coordinator()
        coordinator._apply_rate_limit(7200)
        self.assertEqual(coordinator.update_interval.total_seconds(), 7200)
        coordinator._apply_rate_limit(30)
        self.assertEqual(coordinator.update_interval.total_seconds(), 30)

    def test_null_payloads_return_none(self) -> None:
        coordinator = make_coordinator()
        coordinator._data_moto = {"data": None}
        coordinator._data_overall = {"data": None}
        coordinator._data_track = {"data": None}
        self.assertIsNone(coordinator.get_motor_data("nowSpeed"))
        self.assertIsNone(coordinator.get_overall_data("totalMileage"))
        self.assertIsNone(coordinator.get_track_data("distance"))


if __name__ == "__main__":
    unittest.main()
