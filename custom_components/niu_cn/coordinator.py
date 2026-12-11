"""Data coordinator for the NIU domestic integration."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import time
from time import gmtime, strftime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NiuAPI, NiuAuthError, NiuConnectionError, NiuRateLimitError
from .const import (
    CONF_MONITORED_VARIABLES,
    CONF_SCAN_INTERVAL,
    CONF_SCOOTER_ID,
    CONF_TPMS_ENABLED,
    CONF_USERNAME,
    CONF_PASSWORD,
    DEFAULT_MONITORED_VARIABLES,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SCOOTER_ID,
    DEFAULT_TPMS_ENABLED,
    MAX_BACKOFF_FACTOR,
    SENSOR_TYPE_BATTERY_A,
    SENSOR_TYPE_BATTERY_B,
    SENSOR_TYPE_DIST,
    SENSOR_TYPE_MOTO,
    SENSOR_TYPE_OVERALL,
    SENSOR_TYPE_POS,
    SENSOR_TYPE_TIRE,
    SENSOR_TYPE_TRACK,
    TOKEN_MAX_AGE,
    clamp_interval,
    get_conf,
)

_LOGGER = logging.getLogger(__name__)

BATTERY_KEYS = {
    "battery_charge", "times_charged", "temp_descr", "temperature", "battery_grade",
    "battery_charge_a", "battery_charge_b", "battery_grade_a", "battery_grade_b",
}
MOTOR_KEYS = {
    "is_connected", "current_speed", "scooter_connected", "is_charging", "is_locked",
    "time_left", "estimated_mileage", "centre_ctrl_batt", "hdp",
}
POSITION_KEYS = {"long", "lat"}
DISTANCE_KEYS = {"distance", "riding_time"}
OVERALL_KEYS = {"total_mileage", "bind_days_count"}
TRACK_KEYS = {
    "last_track_start_time", "last_track_end_time", "last_track_distance",
    "last_track_average_speed", "last_track_riding_time", "last_track_thumb",
}
TIRE_KEYS = {
    "tire_pressure_front", "tire_pressure_rear",
    "tire_temperature_front", "tire_temperature_rear",
}

TIRE_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "pressure_front": ("pressureFront", "frontPressure", "tirePressureFront", "front_pressure"),
    "pressure_rear": ("pressureRear", "rearPressure", "tirePressureRear", "rear_pressure"),
    "temperature_front": ("temperatureFront", "frontTemperature", "tireTemperatureFront", "front_temperature"),
    "temperature_rear": ("temperatureRear", "rearTemperature", "tireTemperatureRear", "rear_temperature"),
}


class NiuDataCoordinator(DataUpdateCoordinator):
    """Coordinate polling and cached data for one NIU scooter."""

    def __init__(self, hass, config_entry) -> None:
        self.config_entry = config_entry
        interval = clamp_interval(
            get_conf(config_entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name="NIU 国内服",
            update_interval=timedelta(seconds=interval),
        )

        self.api = NiuAPI(
            config_entry.data[CONF_USERNAME], config_entry.data[CONF_PASSWORD]
        )
        self.sn: str | None = None
        self.scooter_name: str | None = config_entry.data.get("scooter_name")
        self.token: str | None = None
        self._token_ts = 0.0
        self._base_interval = interval
        self._fail_streak = 0

        self._data_bat: dict | None = None
        self._data_moto: dict | None = None
        self._data_overall: dict | None = None
        self._data_track: dict | None = None
        self._data_tire: dict | None = None

    def _apply_backoff(self) -> None:
        self._fail_streak += 1
        factor = min(2 ** (self._fail_streak - 1), MAX_BACKOFF_FACTOR)
        self.update_interval = timedelta(seconds=self._base_interval * factor)

    def _reset_backoff(self) -> None:
        self._fail_streak = 0
        self.update_interval = timedelta(seconds=self._base_interval)

    def _apply_rate_limit(self, retry_after: int | None) -> None:
        if retry_after:
            self.update_interval = timedelta(seconds=clamp_interval(retry_after))
            self._fail_streak = 0

    def _invalidate_token(self) -> None:
        self.token = None
        self.sn = None
        self._token_ts = 0.0

    def _selected_sensors(self) -> set[str]:
        selected = get_conf(
            self.config_entry, CONF_MONITORED_VARIABLES, DEFAULT_MONITORED_VARIABLES
        ) or []
        return set(selected)

    def _tpms_enabled(self) -> bool:
        return bool(get_conf(self.config_entry, CONF_TPMS_ENABLED, DEFAULT_TPMS_ENABLED))

    async def _async_update_data(self):
        try:
            await self._ensure_session()
            ok_count = await self._fetch_all()
        except NiuAuthError as err:
            self._invalidate_token()
            self._apply_backoff()
            raise UpdateFailed(f"NIU 认证失败: {err}") from err
        except NiuRateLimitError as err:
            self._apply_rate_limit(err.retry_after)
            if err.retry_after is None:
                self._apply_backoff()
            raise UpdateFailed(str(err)) from err
        except NiuConnectionError as err:
            self._apply_backoff()
            raise UpdateFailed(f"连接 NIU API 失败: {err}") from err

        if ok_count == 0:
            self._invalidate_token()
            self._apply_backoff()
            raise UpdateFailed("NIU 所有数据接口均获取失败")

        self._reset_backoff()
        return {
            "battery": self._data_bat,
            "motor": self._data_moto,
            "overall": self._data_overall,
            "track": self._data_track,
            "tire": self._data_tire,
        }

    async def _ensure_session(self) -> None:
        expired = (
            self.token is None
            or self.sn is None
            or (time.time() - self._token_ts) > TOKEN_MAX_AGE
        )
        if not expired:
            return

        self.token = await self.hass.async_add_executor_job(self.api.get_token)
        self._token_ts = time.time()
        vehicles = await self.hass.async_add_executor_job(
            self.api.get_vehicles_info, self.token
        )
        try:
            items = vehicles["data"]["items"]
        except (KeyError, TypeError) as err:
            raise NiuConnectionError("车辆列表响应结构异常") from err

        scooter_id = int(self.config_entry.data.get(CONF_SCOOTER_ID, DEFAULT_SCOOTER_ID))
        if scooter_id < 0 or scooter_id >= len(items):
            raise NiuConnectionError(f"滑板车 ID {scooter_id} 超出范围")
        vehicle = items[scooter_id]
        self.sn = vehicle.get("sn_id")
        self.scooter_name = vehicle.get("scooter_name") or self.scooter_name
        if not self.sn:
            raise NiuConnectionError("车辆列表缺少 sn_id")

    async def _fetch_all(self) -> int:
        selected = self._selected_sensors()
        jobs = []
        if selected & BATTERY_KEYS:
            jobs.append(("battery", self._update_battery))
        if selected & (MOTOR_KEYS | POSITION_KEYS | DISTANCE_KEYS):
            jobs.append(("motor", self._update_motor))
        if selected & OVERALL_KEYS:
            jobs.append(("overall", self._update_overall))
        # The camera platform is always registered and needs the latest track thumbnail.
        jobs.append(("track", self._update_track))
        if self._tpms_enabled():
            jobs.append(("tire", self._update_tire))

        ok = 0
        for name, job in jobs:
            try:
                await job()
                ok += 1
            except (NiuAuthError, NiuRateLimitError):
                raise
            except (NiuConnectionError, KeyError, TypeError, ValueError) as err:
                _LOGGER.debug("NIU %s 接口获取失败: %s", name, err)
        return ok

    async def _update_battery(self) -> None:
        self._data_bat = await self.hass.async_add_executor_job(
            self.api.get_battery_info, self.sn, self.token
        )

    async def _update_motor(self) -> None:
        self._data_moto = await self.hass.async_add_executor_job(
            self.api.get_motor_info, self.sn, self.token
        )

    async def _update_overall(self) -> None:
        self._data_overall = await self.hass.async_add_executor_job(
            self.api.get_overall_info, self.sn, self.token
        )

    async def _update_track(self) -> None:
        self._data_track = await self.hass.async_add_executor_job(
            self.api.get_track_info, self.sn, self.token
        )

    async def _update_tire(self) -> None:
        self._data_tire = await self.hass.async_add_executor_job(
            self.api.get_tpms_data, self.sn, self.token
        )

    def get_battery_data(self, field: str, compartment: str = "A"):
        return self.api.get_battery_compartment_data(self._data_bat, compartment, field)

    def get_motor_data(self, field: str):
        if not self._data_moto or "data" not in self._data_moto:
            return None
        return self._data_moto["data"].get(field)

    def get_distance_data(self, field: str):
        if not self._data_moto or "data" not in self._data_moto:
            return None
        last_track = self._data_moto["data"].get("lastTrack")
        return last_track.get(field) if isinstance(last_track, dict) else None

    def get_position_data(self, field: str):
        if not self._data_moto or "data" not in self._data_moto:
            return None
        # The upstream API spells this key "postion"; keep it intentionally.
        position = self._data_moto["data"].get("postion")
        return position.get(field) if isinstance(position, dict) else None

    def get_overall_data(self, field: str):
        if not self._data_overall or "data" not in self._data_overall:
            return None
        return self._data_overall["data"].get(field)

    def get_track_data(self, field: str):
        if not self._data_track or "data" not in self._data_track:
            return None
        tracks = self._data_track["data"]
        if not tracks:
            return None
        latest = tracks[0]
        try:
            if field in ("startTime", "endTime"):
                return datetime.fromtimestamp(latest[field] / 1000).strftime("%Y-%m-%d %H:%M:%S")
            if field == "ridingtime":
                return strftime("%H:%M:%S", gmtime(latest[field]))
            if field == "track_thumb":
                return self.api.rewrite_thumb_url(latest.get(field))
        except (KeyError, TypeError, ValueError, OSError):
            return None
        return latest.get(field)

    def get_tire_data(self, field: str):
        if not self._data_tire:
            return None
        payload = self._data_tire.get("data", self._data_tire)
        if not isinstance(payload, dict):
            return None
        lowered = {str(key).lower(): value for key, value in payload.items()}
        for alias in TIRE_FIELD_ALIASES.get(field, ()):
            if alias.lower() in lowered:
                return lowered[alias.lower()]
        return lowered.get(field.lower())

    def get_data_by_type(self, sensor_type: str, field: str, compartment: str = "A"):
        dispatch = {
            SENSOR_TYPE_BATTERY_A: lambda value: self.get_battery_data(value, "A"),
            SENSOR_TYPE_BATTERY_B: lambda value: self.get_battery_data(value, "B"),
            SENSOR_TYPE_MOTO: self.get_motor_data,
            SENSOR_TYPE_DIST: self.get_distance_data,
            SENSOR_TYPE_POS: self.get_position_data,
            SENSOR_TYPE_OVERALL: self.get_overall_data,
            SENSOR_TYPE_TRACK: self.get_track_data,
            SENSOR_TYPE_TIRE: self.get_tire_data,
        }
        getter = dispatch.get(sensor_type)
        return getter(field) if getter else None
