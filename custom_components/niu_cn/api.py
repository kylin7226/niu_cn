"""API client for the NIU domestic integration."""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests

from .const import (
    ACCOUNT_BASE_URL,
    API_BASE_URL,
    APP_ID,
    APP_VERSION,
    BATTERY_HEALTH_API_URI,
    CLIENT_IDENTIFIER,
    CYCLING_STATISTICS_API_URI,
    LANGUAGE,
    LOGIN_URI,
    MOTOINFO_ALL_API_URI,
    MOTOINFO_LIST_API_URI,
    MOTOR_BATTERY_API_URI,
    MOTOR_INDEX_API_URI,
    THUMB_HOSTS,
    TIMEZONE,
    TIRE_STATUS_API_URI,
    TRACK_LIST_API_URI,
    VEHICLE_IMAGE_HOSTS,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_TIMEOUT = (10, 30)
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class NiuError(Exception):
    """Base NIU API error."""


class NiuAuthError(NiuError):
    """Authentication failed or token expired."""


class NiuConnectionError(NiuError):
    """Network or unexpected response error."""


class NiuRateLimitError(NiuConnectionError):
    """The API asked the client to slow down."""

    def __init__(self, retry_after: int | None = None) -> None:
        self.retry_after = retry_after
        message = "NIU API rate limit reached"
        if retry_after is not None:
            message += f"; retry after {retry_after}s"
        super().__init__(message)


class NiuAPI:
    """Requests-based client for the domestic NIU API."""

    def __init__(self, username: str, password: str) -> None:
        self.username = username
        self.password = password
        self._token: str | None = None
        self._session = requests.Session()
        # Direct domestic connection only; do not inherit environment network settings.
        self._session.trust_env = False

    @property
    def account_base_url(self) -> str:
        return ACCOUNT_BASE_URL

    @property
    def api_base_url(self) -> str:
        return API_BASE_URL

    @property
    def _ua_full(self) -> str:
        return (
            f"manager/{APP_VERSION} (android; IN2020 11);"
            f"lang={LANGUAGE};"
            f"clientIdentifier={CLIENT_IDENTIFIER};"
            f"timezone={TIMEZONE};"
            "model=IN2020;deviceName=IN2020;ostype=android"
        )

    @property
    def _ua_short(self) -> str:
        return f"manager/1.0.0 (identifier);clientIdentifier={CLIENT_IDENTIFIER}"

    @staticmethod
    def _parse_retry_after(response: requests.Response) -> int | None:
        value = response.headers.get("Retry-After")
        if value is None:
            return None
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return None

    def _request(
        self,
        method: str,
        url: str,
        *,
        token: str | None = None,
        ua: str | None = None,
        expect_status_field: bool = True,
        **kwargs: Any,
    ) -> dict[str, Any]:
        headers: dict[str, str] = dict(kwargs.pop("headers", {}) or {})
        if token:
            headers["token"] = token
        headers.setdefault("Accept-Language", LANGUAGE)
        if ua:
            headers["user-agent"] = ua
        kwargs.setdefault("allow_redirects", False)
        kwargs.setdefault("stream", True)

        try:
            response = self._session.request(
                method, url, headers=headers, timeout=DEFAULT_TIMEOUT, **kwargs
            )
        except requests.exceptions.RequestException as err:
            raise NiuConnectionError(f"请求失败 ({type(err).__name__})") from err

        try:
            if response.status_code == 429:
                raise NiuRateLimitError(self._parse_retry_after(response))
            if response.status_code in (401, 403):
                raise NiuAuthError(f"鉴权被拒 (HTTP {response.status_code})")
            if response.status_code != 200:
                raise NiuConnectionError(f"HTTP {response.status_code}")

            content = bytearray()
            for chunk in response.iter_content(chunk_size=8192):
                content.extend(chunk)
                if len(content) > MAX_RESPONSE_BYTES:
                    raise NiuConnectionError("响应体过大")

            try:
                data = json.loads(content)
            except ValueError as err:
                raise NiuConnectionError("响应不是合法 JSON") from err
            if not isinstance(data, dict):
                raise NiuConnectionError("响应结构异常")

            if expect_status_field and data.get("status") != 0:
                status = data.get("status")
                message = str(data.get("desc") or data.get("message") or "")
                if "token" in message.lower():
                    raise NiuAuthError(f"token 无效 (status {status})")
                raise NiuConnectionError(f"业务错误 (status {status})")

            return data
        finally:
            response.close()

    def get_token(self) -> str:
        payload = {
            "account": self.username,
            "password": hashlib.md5(self.password.encode("utf-8")).hexdigest(),
            "grant_type": "password",
            "scope": "base",
            "app_id": APP_ID,
        }
        data = self._request(
            "POST", self.account_base_url + LOGIN_URI, data=payload,
            expect_status_field=False,
        )
        try:
            token = data["data"]["token"]["access_token"]
        except (KeyError, TypeError) as err:
            raise NiuAuthError("登录失败或响应结构异常") from err
        if not token:
            raise NiuAuthError("登录未返回 access_token")
        self._token = token
        return token

    def get_vehicles_info(self, token: str) -> dict[str, Any]:
        return self._request(
            "GET",
            self.api_base_url + MOTOINFO_LIST_API_URI,
            token=token,
            ua=self._ua_full,
        )

    def get_battery_info(self, sn: str, token: str) -> dict[str, Any]:
        return self._request(
            "GET",
            self.api_base_url + MOTOR_BATTERY_API_URI,
            token=token,
            ua=self._ua_full,
            params={"sn": sn},
        )

    def get_motor_info(self, sn: str, token: str) -> dict[str, Any]:
        return self._request(
            "GET",
            self.api_base_url + MOTOR_INDEX_API_URI,
            token=token,
            ua=self._ua_full,
            params={"sn": sn},
        )

    def get_overall_info(self, sn: str, token: str) -> dict[str, Any]:
        return self._request(
            "POST",
            self.api_base_url + MOTOINFO_ALL_API_URI,
            token=token,
            ua=self._ua_full,
            headers={"Content-Type": "application/json"},
            json={"sn": sn},
        )

    def get_track_info(self, sn: str, token: str) -> dict[str, Any]:
        return self._request(
            "POST",
            self.api_base_url + TRACK_LIST_API_URI,
            token=token,
            ua=self._ua_short,
            json={"index": "0", "pagesize": 10, "sn": sn},
        )

    def get_tpms_data(self, sn: str, token: str) -> dict[str, Any]:
        return self._request(
            "GET",
            self.api_base_url + TIRE_STATUS_API_URI,
            token=token,
            ua=self._ua_full,
            params={"sn": sn},
        )

    def get_battery_health(self, sn: str, token: str) -> dict[str, Any]:
        return self._request(
            "GET",
            self.api_base_url + BATTERY_HEALTH_API_URI,
            token=token,
            ua=self._ua_full,
            params={"sn": sn},
        )

    def get_cycling_statistics(
        self, sn: str, token: str, sortby: int
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            self.api_base_url + CYCLING_STATISTICS_API_URI,
            token=token,
            ua=self._ua_full,
            params={"sn": sn, "sortby": sortby},
        )

    @staticmethod
    def has_second_battery(battery_data: dict[str, Any] | None) -> bool:
        try:
            return "compartmentB" in battery_data["data"]["batteries"]
        except (KeyError, TypeError):
            return False

    @staticmethod
    def get_battery_compartment_data(
        battery_data: dict[str, Any] | None, compartment: str, field: str
    ) -> Any:
        try:
            battery = battery_data["data"]["batteries"][f"compartment{compartment}"]
        except (KeyError, TypeError):
            return None
        return battery.get(field) if isinstance(battery, dict) else None

    @staticmethod
    def has_health_second_battery(health_data: dict[str, Any] | None) -> bool:
        if not isinstance(health_data, dict):
            return False
        data = health_data.get("data")
        if not isinstance(data, dict):
            return False
        if data.get("isDoubleBattery") is True:
            return True
        batteries = data.get("batteries")
        return isinstance(batteries, dict) and "compartmentB" in batteries

    @staticmethod
    def get_health_compartment_data(
        health_data: dict[str, Any] | None, compartment: str, field: str
    ) -> Any:
        try:
            battery = health_data["data"]["batteries"][f"compartment{compartment}"]
        except (KeyError, TypeError):
            return None
        if not isinstance(battery, dict):
            return None
        if field == "fault_count":
            faults = battery.get("faults")
            return len(faults) if isinstance(faults, list) else None
        if field == "health_result":
            records = battery.get("healthRecords")
            if isinstance(records, list) and records and isinstance(records[0], dict):
                return records[0].get("result")
            return None
        return battery.get(field)

    @staticmethod
    def safe_vehicle_image_url(url: Any) -> str | None:
        if not isinstance(url, str) or not url:
            return None
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in VEHICLE_IMAGE_HOSTS:
            return None
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            return None
        lowered = f"{parsed.netloc}{parsed.path}".lower()
        if "-fk" in lowered or "/overseas" in lowered:
            return None
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))

    @staticmethod
    def rewrite_thumb_url(url: str | None) -> str | None:
        if not url:
            return None
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in THUMB_HOSTS:
            return None
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            return None
        lowered = f"{parsed.netloc}{parsed.path}".lower()
        if "-fk" in lowered or "/track/overseas/thumb/" in parsed.path:
            return None
        if not parsed.path.startswith("/track/thumb/"):
            return None
        return urlunsplit(("https", host, parsed.path, parsed.query, ""))

    def close(self) -> None:
        try:
            self._session.close()
        except Exception:  # pragma: no cover - cleanup must not break unload
            _LOGGER.debug("关闭 NIU session 时出错", exc_info=True)
