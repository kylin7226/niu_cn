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
    CONF_TPMS_ENABLED,
    CONF_USERNAME,
    CONF_PASSWORD,
    CYCLING_SORTBY,
    DEFAULT_MONITORED_VARIABLES,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TPMS_ENABLED,
    MAX_BACKOFF_FACTOR,
    SENSOR_TYPE_BATTERY_A,
    SENSOR_TYPE_BATTERY_B,
    SENSOR_TYPE_CYCLING,
    SENSOR_TYPE_DIST,
    SENSOR_TYPE_HEALTH_A,
    SENSOR_TYPE_HEALTH_B,
    SENSOR_TYPE_MOTO,
    SENSOR_TYPE_OVERALL,
    SENSOR_TYPE_POS,
    SENSOR_TYPE_TIRE,
    SENSOR_TYPE_TRACK,
    SENSOR_TYPE_VEHICLE,
    TOKEN_MAX_AGE,
    clamp_interval,
    get_conf,
)

_LOGGER = logging.getLogger(__name__)

VEHICLE_KEYS = {"sku_name", "product_type", "vehicle_image_url"}
BATTERY_KEYS = {
    "battery_charge", "times_charged", "temp_descr", "temperature", "battery_grade",
    "battery_charge_a", "battery_charge_b", "battery_grade_a", "battery_grade_b",
}
HEALTH_KEYS = {
    "battery_fault_count_a", "battery_fault_count_b",
    "battery_health_a", "battery_health_b",
}
CYCLING_KEYS = set(CYCLING_SORTBY)
MOTOR_KEYS = {
    "is_connected", "current_speed", "scooter_connected", "is_charging", "is_locked",
    "time_left", "estimated_mileage", "centre_ctrl_batt", "hdp",
    "is_acc_on", "is_fortification_on", "head_light_status", "is_cushion_lock_on",
    "battery_cang_lock", "alarm_sound_status", "low_power_mode_value",
    "cycling_model", "battery_range", "charging_time", "shaking_value",
    "location_type", "gps_status", "gsm_status", "last_gps_time",
    "last_info_time", "estimated_mileage_ratio", "new_estimated_mileage_ratio",
}
POSITION_KEYS = {"long", "lat"}
DISTANCE_KEYS = {"distance", "riding_time"}
OVERALL_KEYS = {"total_mileage", "bind_days_count"}
TRACK_KEYS = {
    "last_track_start_time", "last_track_end_time", "last_track_distance",
    "last_track_average_speed", "last_track_riding_time", "last_track_thumb",
    "last_track_type", "last_track_date", "last_track_power_consumption",
    "last_track_meet_count", "last_track_track_category", "last_track_mileage",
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

CYCLING_FIELD_MAP = {
    "date": "date",
    "avg_speed": "AvgSpeed",
    "max_speed": "maxSpeed",
    "riding_time": "ridingTime",
}
CYCLING_RECORD_FIELDS = ("everdayMileage", *CYCLING_FIELD_MAP.values())


def as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def format_timestamp(value: Any) -> str | None:
    number = as_float(value)
    if number is None or number <= 0:
        return value if isinstance(value, str) and value else None
    try:
        return datetime.fromtimestamp(number).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, OverflowError, ValueError):
        return None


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
        self.sku_name: str | None = config_entry.data.get("sku_name")
        self.product_type: str | None = config_entry.data.get("product_type")
        self.vehicle_image_url: str | None = config_entry.data.get("vehicle_image_url")
        self.vehicle_image_url_dark: str | None = config_entry.data.get(
            "vehicle_image_url_dark"
        )
        self.token: str | None = None
        self._token_ts = 0.0
        self._base_interval = interval
        self._fail_streak = 0

        self._data_bat: dict | None = None
        self._data_health: dict | None = None
        self._data_moto: dict | None = None
        self._data_overall: dict | None = None
        self._data_track: dict | None = None
        self._data_tire: dict | None = None
        self._data_cycling: dict[int, dict] | None = None

    def _apply_backoff(self) -> None:
        self._fail_streak += 1
        factor = min(2 ** (self._fail_streak - 1), MAX_BACKOFF_FACTOR)
        self.update_interval = timedelta(seconds=self._base_interval * factor)

    def _reset_backoff(self) -> None:
        self._fail_streak = 0
        self.update_interval = timedelta(seconds=self._base_interval)

    def _apply_rate_limit(self, retry_after: int | None) -> None:
        if retry_after is not None:
            self.update_interval = timedelta(seconds=max(0, retry_after))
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
            "vehicle": {
                "sku_name": self.sku_name,
                "product_type": self.product_type,
                "vehicle_image_url": self.vehicle_image_url,
            },
            "battery": self._data_bat,
            "health": self._data_health,
            "motor": self._data_moto,
            "overall": self._data_overall,
            "track": self._data_track,
            "tire": self._data_tire,
            "cycling": self._data_cycling,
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

        sn_id = self.config_entry.data.get("sn_id")
        if not sn_id:
            raise NiuConnectionError("配置缺少 sn_id")
        vehicle = next(
            (
                item
                for item in items
                if isinstance(item, dict) and item.get("sn_id") == sn_id
            ),
            None,
        )
        if vehicle is None:
            raise NiuConnectionError("车辆列表中未找到已配置 SN")
        self.sn = sn_id
        self.scooter_name = vehicle.get("scooter_name") or self.scooter_name
        self.sku_name = vehicle.get("sku_name") or self.sku_name
        self.product_type = vehicle.get("product_type") or self.product_type
        self.vehicle_image_url = (
            self.api.safe_vehicle_image_url(vehicle.get("index_scooter_img"))
            or self.vehicle_image_url
        )
        self.vehicle_image_url_dark = (
            self.api.safe_vehicle_image_url(vehicle.get("index_scooter_img_dark"))
            or self.vehicle_image_url_dark
        )

    async def _fetch_all(self) -> int:
        selected = self._selected_sensors()
        jobs = []
        if selected & BATTERY_KEYS or "is_connected" in selected:
            jobs.append(("battery", self._update_battery))
        if selected & HEALTH_KEYS:
            jobs.append(("health", self._update_health))
        if selected & (MOTOR_KEYS | POSITION_KEYS | DISTANCE_KEYS):
            jobs.append(("motor", self._update_motor))
        if selected & OVERALL_KEYS:
            jobs.append(("overall", self._update_overall))
        if selected & CYCLING_KEYS:
            jobs.append(("cycling", self._update_cycling))
        # The camera platform is always registered and needs the latest track thumbnail.
        jobs.append(("track", self._update_track))
        if self._tpms_enabled() and selected & TIRE_KEYS:
            jobs.append(("tire", self._update_tire))

        track_required = bool(selected & TRACK_KEYS)
        ok = 0
        for name, job in jobs:
            try:
                await job()
                if name != "track" or track_required:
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

    async def _update_health(self) -> None:
        self._data_health = await self.hass.async_add_executor_job(
            self.api.get_battery_health, self.sn, self.token
        )

    async def _update_cycling(self) -> None:
        selected = self._selected_sensors()
        result: dict[int, dict] = {}
        for key, sortby in CYCLING_SORTBY.items():
            if key not in selected:
                continue
            result[sortby] = await self.hass.async_add_executor_job(
                self.api.get_cycling_statistics, self.sn, self.token, sortby
            )
        self._data_cycling = result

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

    def get_vehicle_data(self, field: str):
        return getattr(self, field, None)

    def get_health_data(self, compartment: str, field: str):
        return self.api.get_health_compartment_data(
            self._data_health, compartment, field
        )

    def get_health_attributes(self, compartment: str) -> dict[str, Any] | None:
        try:
            battery = self._data_health["data"]["batteries"][f"compartment{compartment}"]
        except (KeyError, TypeError):
            return None
        if not isinstance(battery, dict):
            return None
        attributes: dict[str, Any] = {}
        records = battery.get("healthRecords")
        if isinstance(records, list) and records and isinstance(records[0], dict):
            record = records[0]
            attributes.update(
                {
                    "charge_count": record.get("chargeCount"),
                    "color": record.get("color"),
                    "time": format_timestamp(record.get("time")),
                    "name": record.get("name"),
                }
            )
        faults = battery.get("faults")
        if isinstance(faults, list):
            attributes["faults"] = faults
        return attributes or None

    def _cycling_record(self, sortby: int) -> dict[str, Any] | None:
        payload = (self._data_cycling or {}).get(sortby)
        try:
            items = payload["data"]["items"]
        except (KeyError, TypeError):
            return None
        if not isinstance(items, list):
            return None
        for item in items:
            if isinstance(item, dict) and any(
                item.get(field) not in (None, "") for field in CYCLING_RECORD_FIELDS
            ):
                return item
        return None

    def get_cycling_data(self, sortby: int, field: str):
        record = self._cycling_record(sortby)
        if not record:
            return None
        if field == "mileage":
            return as_float(record.get("everdayMileage"))
        return record.get(CYCLING_FIELD_MAP.get(field, field))

    def get_cycling_attributes(self, sortby: int) -> dict[str, Any] | None:
        record = self._cycling_record(sortby)
        if not record:
            return None
        return {
            "period": sortby,
            "date": record.get("date"),
            "avg_speed": as_float(record.get("AvgSpeed")),
            "max_speed": as_float(record.get("maxSpeed")),
            "riding_time": record.get("ridingTime"),
        }

    def _track_mileage_records(self) -> list[dict[str, Any]]:
        try:
            records = self._data_track["data"]["track_mileage"]
        except (KeyError, TypeError):
            return []
        return [record for record in records if isinstance(record, dict)] if isinstance(records, list) else []

    def get_track_mileage_data(self):
        records = self._track_mileage_records()
        return as_float(records[0].get("mileage")) if records else None

    def get_track_mileage_attributes(self) -> dict[str, Any] | None:
        records = self._track_mileage_records()
        if not records:
            return None
        return {
            "records": [
                {"date": record.get("date"), "mileage": as_float(record.get("mileage"))}
                for record in records
            ]
        }

    def get_motor_data(self, field: str):
        if not isinstance(self._data_moto, dict):
            return None
        payload = self._data_moto.get("data")
        return payload.get(field) if isinstance(payload, dict) else None

    def get_distance_data(self, field: str):
        if not isinstance(self._data_moto, dict):
            return None
        payload = self._data_moto.get("data")
        if not isinstance(payload, dict):
            return None
        last_track = payload.get("lastTrack")
        return last_track.get(field) if isinstance(last_track, dict) else None

    def get_position_data(self, field: str):
        if not isinstance(self._data_moto, dict):
            return None
        payload = self._data_moto.get("data")
        if not isinstance(payload, dict):
            return None
        # The upstream API spells this key "postion"; keep it intentionally.
        position = payload.get("postion")
        return position.get(field) if isinstance(position, dict) else None

    def get_overall_data(self, field: str):
        if not isinstance(self._data_overall, dict):
            return None
        payload = self._data_overall.get("data")
        return payload.get(field) if isinstance(payload, dict) else None

    def get_track_data(self, field: str):
        if not isinstance(self._data_track, dict):
            return None
        payload = self._data_track.get("data")
        if not isinstance(payload, dict):
            return None
        tracks = payload.get("items")
        if not isinstance(tracks, list) or not tracks:
            return None
        latest = tracks[0]
        if not isinstance(latest, dict):
            return None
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
            SENSOR_TYPE_HEALTH_A: lambda value: self.get_health_data("A", value),
            SENSOR_TYPE_HEALTH_B: lambda value: self.get_health_data("B", value),
            SENSOR_TYPE_VEHICLE: self.get_vehicle_data,
            SENSOR_TYPE_CYCLING: lambda value: self.get_cycling_data(
                CYCLING_SORTBY.get(value, 1), "mileage"
            ),
            SENSOR_TYPE_MOTO: self.get_motor_data,
            SENSOR_TYPE_DIST: self.get_distance_data,
            SENSOR_TYPE_POS: self.get_position_data,
            SENSOR_TYPE_OVERALL: self.get_overall_data,
            SENSOR_TYPE_TRACK: self.get_track_data,
            SENSOR_TYPE_TIRE: self.get_tire_data,
        }
        getter = dispatch.get(sensor_type)
        return getter(field) if getter else None
