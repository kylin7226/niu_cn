"""Constants for the NIU domestic integration."""

from __future__ import annotations

from typing import Any

DOMAIN = "niu_cn"

CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_SCOOTER_ID = "scooter_id"
CONF_MONITORED_VARIABLES = "monitored_variables"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_TPMS_ENABLED = "tpms_enabled"

DEFAULT_SCOOTER_ID = 0
DEFAULT_MONITORED_VARIABLES = ["battery_charge"]
DEFAULT_SCAN_INTERVAL = 300
DEFAULT_TPMS_ENABLED = False

MIN_SCAN_INTERVAL = 60
MAX_SCAN_INTERVAL = 3600
MAX_BACKOFF_FACTOR = 8
TOKEN_MAX_AGE = 12 * 3600

ACCOUNT_BASE_URL = "https://account.niu.com"
API_BASE_URL = "https://app-api.niu.com"
LOGIN_URI = "/v3/api/oauth2/token"
MOTOR_BATTERY_API_URI = "/v3/motor_data/battery_info"
BATTERY_HEALTH_API_URI = "/v3/motor_data/battery_info/health"
MOTOR_INDEX_API_URI = "/v5/scooter/motor_data/index_info"
MOTOINFO_LIST_API_URI = "/v5/scooter/list"
MOTOINFO_ALL_API_URI = "/motoinfo/overallTally"
TRACK_LIST_API_URI = "/v5/track/list/v2"
TIRE_STATUS_API_URI = "/v5/tire_gauge/status"
CYCLING_STATISTICS_API_URI = "/v3/motor_data/cycling_statistics"

APP_ID = "niu_ktdrr960"
APP_VERSION = "4.10.4"
CLIENT_IDENTIFIER = "Domestic"
LANGUAGE = "zh-CN"
TIMEZONE = "Asia/Shanghai"

THUMB_HOSTS = ("app-api.niu.com", "app-api.niucache.com")
VEHICLE_IMAGE_HOSTS = ("img.niucache.com", "app-api.niu.com", "app-api.niucache.com")
CAMERA_UNIQUE_ID_SUFFIX = "last_track_camera"

SENSOR_TYPE_BATTERY_A = "battery_a"
SENSOR_TYPE_BATTERY_B = "battery_b"
SENSOR_TYPE_HEALTH_A = "health_a"
SENSOR_TYPE_HEALTH_B = "health_b"
SENSOR_TYPE_VEHICLE = "vehicle"
SENSOR_TYPE_CYCLING = "cycling"
SENSOR_TYPE_MOTO = "motor"
SENSOR_TYPE_DIST = "distance"
SENSOR_TYPE_OVERALL = "overall"
SENSOR_TYPE_POS = "position"
SENSOR_TYPE_TRACK = "track"
SENSOR_TYPE_TIRE = "tire"

SENSOR_NAMES_ZH: dict[str, str] = {
    "battery_charge": "电池电量",
    "is_connected": "电池连接状态",
    "times_charged": "充电次数",
    "temp_descr": "温度描述",
    "temperature": "电池温度",
    "battery_grade": "电池等级",
    "current_speed": "当前速度",
    "scooter_connected": "车辆连接状态",
    "is_charging": "充电状态",
    "is_locked": "锁定状态",
    "time_left": "剩余时间",
    "estimated_mileage": "预估里程",
    "centre_ctrl_batt": "中控电池电量",
    "hdp": "GPS 精度因子",
    "long": "经度",
    "lat": "纬度",
    "distance": "本次骑行距离",
    "riding_time": "本次骑行时间",
    "total_mileage": "总里程",
    "bind_days_count": "使用天数",
    "last_track_start_time": "最后行程开始时间",
    "last_track_end_time": "最后行程结束时间",
    "last_track_distance": "最后行程距离",
    "last_track_average_speed": "最后行程平均速度",
    "last_track_riding_time": "最后行程骑行时间",
    "last_track_thumb": "最后行程缩略图",
    "battery_charge_a": "电池仓 A 电量",
    "battery_charge_b": "电池仓 B 电量",
    "battery_grade_a": "电池仓 A 等级",
    "battery_grade_b": "电池仓 B 等级",
    "tire_pressure_front": "前轮胎压",
    "tire_pressure_rear": "后轮胎压",
    "tire_temperature_front": "前胎温度",
    "tire_temperature_rear": "后胎温度",
    "sku_name": "车型名称",
    "product_type": "产品类型",
    "vehicle_image_url": "车辆图片地址",
    "cycling_daily": "今日骑行里程",
    "cycling_weekly": "本周骑行里程",
    "cycling_monthly": "本月骑行里程",
    "is_acc_on": "ACC 通电状态",
    "is_fortification_on": "设防状态",
    "head_light_status": "大灯状态",
    "is_cushion_lock_on": "坐垫锁状态",
    "battery_cang_lock": "电池仓锁状态",
    "alarm_sound_status": "报警音状态",
    "low_power_mode_value": "低电量模式",
    "cycling_model": "骑行模式",
    "battery_range": "续航里程",
    "charging_time": "充电时间",
    "shaking_value": "震动值",
    "location_type": "定位类型",
    "gps_status": "GPS 状态",
    "gsm_status": "GSM 状态",
    "last_gps_time": "最后 GPS 时间",
    "last_info_time": "最后信息时间",
    "estimated_mileage_ratio": "预估里程比例",
    "new_estimated_mileage_ratio": "新预估里程比例",
    "battery_fault_count_a": "电池仓 A 故障数",
    "battery_fault_count_b": "电池仓 B 故障数",
    "battery_health_a": "电池仓 A 健康结果",
    "battery_health_b": "电池仓 B 健康结果",
    "last_track_type": "最后行程类型",
    "last_track_date": "最后行程日期",
    "last_track_power_consumption": "最后行程耗电量",
    "last_track_meet_count": "最后行程相遇次数",
    "last_track_track_category": "最后行程分类",
    "last_track_mileage": "最后阶段里程",
}

AVAILABLE_SENSORS = tuple(SENSOR_NAMES_ZH)

CYCLING_SORTBY = {
    "cycling_daily": 1,
    "cycling_weekly": 2,
    "cycling_monthly": 3,
}


def get_conf(config_entry: Any, key: str, default: Any = None) -> Any:
    """Read a config value with options taking precedence over initial data."""
    if getattr(config_entry, "options", None) and key in config_entry.options:
        return config_entry.options[key]
    return getattr(config_entry, "data", {}).get(key, default)


def clamp_interval(value: Any) -> int:
    """Clamp a scan interval to the supported range."""
    try:
        interval = int(value)
    except (TypeError, ValueError):
        return DEFAULT_SCAN_INTERVAL
    return max(MIN_SCAN_INTERVAL, min(MAX_SCAN_INTERVAL, interval))
