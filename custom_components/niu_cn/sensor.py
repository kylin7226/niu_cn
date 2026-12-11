"""Sensor platform for the NIU domestic integration."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from .const import (
    CONF_MONITORED_VARIABLES,
    CONF_TPMS_ENABLED,
    DEFAULT_MONITORED_VARIABLES,
    DEFAULT_TPMS_ENABLED,
    SENSOR_TYPE_BATTERY_A,
    SENSOR_TYPE_BATTERY_B,
    SENSOR_TYPE_DIST,
    SENSOR_TYPE_MOTO,
    SENSOR_TYPE_OVERALL,
    SENSOR_TYPE_POS,
    SENSOR_TYPE_TIRE,
    SENSOR_TYPE_TRACK,
    SENSOR_NAMES_ZH,
    get_conf,
)
from .coordinator import NiuDataCoordinator
from .entity import NiuEntity

_PI = 3.1415926535897932384626
_EE = 0.00669342162296594323
_A = 6378245.0


def transformlat(lng: float, lat: float) -> float:
    ret = -100.0 + 2.0 * lng + 3.0 * lat + 0.2 * lat * lat + 0.1 * lng * lat
    ret += 0.2 * math.sqrt(abs(lng))
    ret += (20.0 * math.sin(6.0 * lng * _PI) + 20.0 * math.sin(2.0 * lng * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lat * _PI) + 40.0 * math.sin(lat / 3.0 * _PI)) * 2.0 / 3.0
    ret += (160.0 * math.sin(lat / 12.0 * _PI) + 320 * math.sin(lat * _PI / 30.0)) * 2.0 / 3.0
    return ret


def transformlng(lng: float, lat: float) -> float:
    ret = 300.0 + lng + 2.0 * lat + 0.1 * lng * lng + 0.1 * lng * lat
    ret += 0.1 * math.sqrt(abs(lng))
    ret += (20.0 * math.sin(6.0 * lng * _PI) + 20.0 * math.sin(2.0 * lng * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lng * _PI) + 40.0 * math.sin(lng / 3.0 * _PI)) * 2.0 / 3.0
    ret += (150.0 * math.sin(lng / 12.0 * _PI) + 300.0 * math.sin(lng / 30.0 * _PI)) * 2.0 / 3.0
    return ret


def out_of_china(lng: float, lat: float) -> bool:
    return not (73.66 < lng < 135.05 and 3.86 < lat < 53.55)


def gcj02_to_wgs84(lng: float, lat: float) -> tuple[float, float]:
    if out_of_china(lng, lat):
        return lng, lat
    dlat = transformlat(lng - 105.0, lat - 35.0)
    dlng = transformlng(lng - 105.0, lat - 35.0)
    radlat = lat / 180.0 * _PI
    magic = 1 - _EE * math.sin(radlat) ** 2
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((_A * (1 - _EE)) / (magic * sqrtmagic) * _PI)
    dlng = (dlng * 180.0) / (_A / sqrtmagic * math.cos(radlat) * _PI)
    return lng * 2 - (lng + dlng), lat * 2 - (lat + dlat)


def normalize_pressure(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number > 50:
        return round(number, 2)
    if number > 10:
        return round(number * 6.89476, 2)
    return round(number * 100, 2)


def normalize_temperature(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _coordinate_value(coordinator: NiuDataCoordinator, field: str) -> StateType:
    lng = coordinator.get_position_data("lng")
    lat = coordinator.get_position_data("lat")
    try:
        lng_number, lat_number = float(lng), float(lat)
    except (TypeError, ValueError):
        return None
    if not lng_number or not lat_number:
        return None
    wgs_lng, wgs_lat = gcj02_to_wgs84(lng_number, lat_number)
    return wgs_lng if field == "lng" else wgs_lat


def _tire_value(field: str, normalizer: Callable[[Any], StateType]) -> Callable[[NiuDataCoordinator], StateType]:
    def value_fn(coordinator: NiuDataCoordinator) -> StateType:
        return normalizer(coordinator.get_tire_data(field))
    return value_fn


@dataclass(frozen=True, kw_only=True)
class NiuSensorDescription(SensorEntityDescription):
    sensor_type: str
    field: str
    value_fn: Callable[[NiuDataCoordinator], StateType] | None = None


def _desc(
    key: str,
    *,
    field: str,
    sensor_type: str,
    unit: str | None = None,
    device_class: SensorDeviceClass | None = None,
    state_class: SensorStateClass | None = None,
    icon: str | None = None,
    value_fn: Callable[[NiuDataCoordinator], StateType] | None = None,
) -> NiuSensorDescription:
    return NiuSensorDescription(
        key=key,
        translation_key=key,
        field=field,
        sensor_type=sensor_type,
        native_unit_of_measurement=unit,
        device_class=device_class,
        state_class=state_class,
        icon=icon,
        value_fn=value_fn,
    )


SENSOR_DEFINITIONS: tuple[NiuSensorDescription, ...] = (
    _desc("battery_charge", field="batteryCharging", sensor_type=SENSOR_TYPE_BATTERY_A, unit="%", device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT, icon="mdi:battery-charging-50"),
    _desc("is_connected", field="isConnected", sensor_type=SENSOR_TYPE_MOTO, icon="mdi:connection"),
    _desc("times_charged", field="chargedTimes", sensor_type=SENSOR_TYPE_BATTERY_A, state_class=SensorStateClass.TOTAL, icon="mdi:battery-charging-wireless"),
    _desc("temp_descr", field="temperatureDesc", sensor_type=SENSOR_TYPE_BATTERY_A, icon="mdi:thermometer-alert"),
    _desc("temperature", field="temperature", sensor_type=SENSOR_TYPE_BATTERY_A, unit="°C", device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT, icon="mdi:thermometer"),
    _desc("battery_grade", field="gradeBattery", sensor_type=SENSOR_TYPE_BATTERY_A, unit="%", device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT, icon="mdi:car-battery"),
    _desc("current_speed", field="nowSpeed", sensor_type=SENSOR_TYPE_MOTO, unit="km/h", state_class=SensorStateClass.MEASUREMENT, icon="mdi:speedometer"),
    _desc("scooter_connected", field="isConnected", sensor_type=SENSOR_TYPE_MOTO, icon="mdi:motorbike-electric"),
    _desc("is_charging", field="isCharging", sensor_type=SENSOR_TYPE_MOTO, icon="mdi:battery-charging"),
    _desc("is_locked", field="lockStatus", sensor_type=SENSOR_TYPE_MOTO, icon="mdi:lock"),
    _desc("time_left", field="leftTime", sensor_type=SENSOR_TYPE_MOTO, unit="h", state_class=SensorStateClass.MEASUREMENT, icon="mdi:av-timer"),
    _desc("estimated_mileage", field="estimatedMileage", sensor_type=SENSOR_TYPE_MOTO, unit="km", state_class=SensorStateClass.MEASUREMENT, icon="mdi:map-marker-distance"),
    _desc("centre_ctrl_batt", field="centreCtrlBattery", sensor_type=SENSOR_TYPE_MOTO, unit="%", device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT, icon="mdi:car-cruise-control"),
    _desc("hdp", field="hdop", sensor_type=SENSOR_TYPE_MOTO, state_class=SensorStateClass.MEASUREMENT, icon="mdi:map-marker"),
    _desc("long", field="lng", sensor_type=SENSOR_TYPE_POS, unit="°", state_class=SensorStateClass.MEASUREMENT, icon="mdi:map-marker", value_fn=lambda c: _coordinate_value(c, "lng")),
    _desc("lat", field="lat", sensor_type=SENSOR_TYPE_POS, unit="°", state_class=SensorStateClass.MEASUREMENT, icon="mdi:map-marker", value_fn=lambda c: _coordinate_value(c, "lat")),
    _desc("distance", field="distance", sensor_type=SENSOR_TYPE_DIST, unit="m", state_class=SensorStateClass.MEASUREMENT, icon="mdi:map-marker-distance"),
    _desc("riding_time", field="ridingTime", sensor_type=SENSOR_TYPE_DIST, unit="s", state_class=SensorStateClass.MEASUREMENT, icon="mdi:map-clock"),
    _desc("total_mileage", field="totalMileage", sensor_type=SENSOR_TYPE_OVERALL, unit="km", state_class=SensorStateClass.TOTAL, icon="mdi:map-marker-distance"),
    _desc("bind_days_count", field="bindDaysCount", sensor_type=SENSOR_TYPE_OVERALL, unit="d", state_class=SensorStateClass.TOTAL, icon="mdi:calendar-today"),
    _desc("last_track_start_time", field="startTime", sensor_type=SENSOR_TYPE_TRACK, icon="mdi:clock-start"),
    _desc("last_track_end_time", field="endTime", sensor_type=SENSOR_TYPE_TRACK, icon="mdi:clock-end"),
    _desc("last_track_distance", field="distance", sensor_type=SENSOR_TYPE_TRACK, unit="m", state_class=SensorStateClass.MEASUREMENT, icon="mdi:map-marker-distance"),
    _desc("last_track_average_speed", field="avespeed", sensor_type=SENSOR_TYPE_TRACK, unit="km/h", state_class=SensorStateClass.MEASUREMENT, icon="mdi:speedometer"),
    _desc("last_track_riding_time", field="ridingtime", sensor_type=SENSOR_TYPE_TRACK, icon="mdi:timelapse"),
    _desc("last_track_thumb", field="track_thumb", sensor_type=SENSOR_TYPE_TRACK, icon="mdi:map"),
    _desc("battery_charge_a", field="batteryCharging", sensor_type=SENSOR_TYPE_BATTERY_A, unit="%", device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT, icon="mdi:battery-charging-50"),
    _desc("battery_charge_b", field="batteryCharging", sensor_type=SENSOR_TYPE_BATTERY_B, unit="%", device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT, icon="mdi:battery-charging-50"),
    _desc("battery_grade_a", field="gradeBattery", sensor_type=SENSOR_TYPE_BATTERY_A, unit="%", device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT, icon="mdi:car-battery"),
    _desc("battery_grade_b", field="gradeBattery", sensor_type=SENSOR_TYPE_BATTERY_B, unit="%", device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT, icon="mdi:car-battery"),
    _desc("tire_pressure_front", field="pressure_front", sensor_type=SENSOR_TYPE_TIRE, unit="kPa", state_class=SensorStateClass.MEASUREMENT, icon="mdi:tire", value_fn=_tire_value("pressure_front", normalize_pressure)),
    _desc("tire_pressure_rear", field="pressure_rear", sensor_type=SENSOR_TYPE_TIRE, unit="kPa", state_class=SensorStateClass.MEASUREMENT, icon="mdi:tire", value_fn=_tire_value("pressure_rear", normalize_pressure)),
    _desc("tire_temperature_front", field="temperature_front", sensor_type=SENSOR_TYPE_TIRE, unit="°C", device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT, icon="mdi:thermometer", value_fn=_tire_value("temperature_front", normalize_temperature)),
    _desc("tire_temperature_rear", field="temperature_rear", sensor_type=SENSOR_TYPE_TIRE, unit="°C", device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT, icon="mdi:thermometer", value_fn=_tire_value("temperature_rear", normalize_temperature)),
)

_DESCRIPTIONS = {description.key: description for description in SENSOR_DEFINITIONS}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = config_entry.runtime_data
    selected = get_conf(
        config_entry, CONF_MONITORED_VARIABLES, DEFAULT_MONITORED_VARIABLES
    ) or []
    tpms_enabled = bool(get_conf(config_entry, CONF_TPMS_ENABLED, DEFAULT_TPMS_ENABLED))
    entities = []
    for key in selected:
        description = _DESCRIPTIONS.get(key)
        if description is None:
            continue
        if not tpms_enabled and description.sensor_type == SENSOR_TYPE_TIRE:
            continue
        entities.append(NiuSensor(coordinator, description))
    async_add_entities(entities)


class NiuSensor(NiuEntity, SensorEntity):
    """NIU sensor entity."""

    entity_description: NiuSensorDescription

    def __init__(self, coordinator: NiuDataCoordinator, description: NiuSensorDescription) -> None:
        NiuEntity.__init__(self, coordinator)
        SensorEntity.__init__(self)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.sn or 'unknown'}_{description.key}"

    @property
    def native_value(self) -> StateType:
        value_fn = self.entity_description.value_fn
        if value_fn is not None:
            return value_fn(self.coordinator)
        return self.coordinator.get_data_by_type(
            self.entity_description.sensor_type, self.entity_description.field
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key != "is_connected":
            return None
        lng = self.coordinator.get_position_data("lng")
        lat = self.coordinator.get_position_data("lat")
        attributes: dict[str, Any] = {}
        try:
            if lng and lat:
                wgs_lng, wgs_lat = gcj02_to_wgs84(float(lng), float(lat))
                attributes["latitude"] = wgs_lat
                attributes["longitude"] = wgs_lng
        except (TypeError, ValueError):
            pass
        attributes.update(
            {
                "bms_id": self.coordinator.get_battery_data("bmsId"),
                "bms_id_b": self.coordinator.get_battery_data("bmsId", "B"),
                "gsm": self.coordinator.get_motor_data("gsm"),
                "gps": self.coordinator.get_motor_data("gps"),
                "time": self.coordinator.get_distance_data("time"),
            }
        )
        return attributes
