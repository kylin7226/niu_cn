"""Last-track camera for the NIU domestic integration."""

from __future__ import annotations

import asyncio
import json
import logging
from time import monotonic
from urllib.parse import urlsplit, urlunsplit

import httpx

from homeassistant.components.camera import Camera
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CAMERA_UNIQUE_ID_SUFFIX, THUMB_HOSTS
from .coordinator import NiuDataCoordinator
from .entity import NiuEntity

_LOGGER = logging.getLogger(__name__)
GET_IMAGE_TIMEOUT = 5
GET_IMAGE_TOTAL_TIMEOUT = 8
IMAGE_FAILURE_RETRY_INTERVAL = 60
MAX_IMAGE_BYTES = 2 * 1024 * 1024


def _detect_image_content_type(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    if content.startswith(b"BM"):
        return "image/bmp"
    stripped = content.lstrip()
    if stripped.startswith(b"<svg") or (
        stripped.startswith(b"<?xml") and b"<svg" in stripped[:512]
    ):
        return "image/svg+xml"
    return None


def _is_domestic_thumb_path(path: str) -> bool:
    return path.startswith("/track/thumb/") and "/track/overseas/thumb/" not in path


def _thumbnail_url_candidates(url: str) -> list[str]:
    """Return only HTTPS candidates on the domestic host allow-list."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in THUMB_HOSTS:
        return []
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        return []
    if "-fk" in (parsed.netloc + parsed.path + parsed.query).lower():
        return []
    if not _is_domestic_thumb_path(parsed.path):
        return []
    path = parsed.path
    hosts = [parsed.hostname]
    hosts.extend(host for host in THUMB_HOSTS if host not in hosts)
    return list(
        dict.fromkeys(
            urlunsplit(("https", host, path, parsed.query, "")) for host in hosts
        )
    )


def _safe_host(path: str) -> str:
    parsed = urlsplit(path)
    return parsed.hostname or "relative"


def _content_type_matches(content_type: str, detected: str) -> bool:
    return not content_type or content_type == detected or content_type == "application/octet-stream"


def _invalid_image_description(content: bytes) -> str:
    try:
        payload = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return f"unrecognized {len(content)}-byte response"
    if not isinstance(payload, dict):
        return "JSON response"
    status = payload.get("status")
    return f"NIU status {status}" if status is not None else "JSON response"


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([LastTrackCamera(hass, coordinator)])


class LastTrackCamera(NiuEntity, Camera):
    """Still camera showing the latest NIU track thumbnail."""

    _attr_translation_key = "last_track"
    _attr_is_streaming = False

    def __init__(self, hass: HomeAssistant, coordinator: NiuDataCoordinator) -> None:
        NiuEntity.__init__(self, coordinator)
        Camera.__init__(self)
        self.hass = hass
        self._attr_unique_id = f"{coordinator.sn or 'unknown'}_{CAMERA_UNIQUE_ID_SUFFIX}"
        self._last_url: str | None = None
        self._last_image: bytes | None = None
        self._failed_url: str | None = None
        self._failure_retry_at = 0.0

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        url = self.coordinator.get_track_data("track_thumb")
        if not url:
            return self._last_image
        if url == self._last_url and self._last_image is not None:
            return self._last_image
        if url == self._failed_url and monotonic() < self._failure_retry_at:
            return self._last_image

        candidates = _thumbnail_url_candidates(url)
        if not candidates:
            _LOGGER.warning("拒绝非国内 HTTPS 缩略图地址 (host: %s)", _safe_host(url))
            self._failed_url = url
            self._failure_retry_at = monotonic() + IMAGE_FAILURE_RETRY_INTERVAL
            return self._last_image

        async with httpx.AsyncClient(
            trust_env=False, verify=True, follow_redirects=False
        ) as client:
            try:
                async with asyncio.timeout(GET_IMAGE_TOTAL_TIMEOUT):
                    for candidate in candidates:
                        host = _safe_host(candidate)
                        too_large = False
                        content = b""
                        try:
                            async with client.stream(
                                "GET",
                                candidate,
                                timeout=GET_IMAGE_TIMEOUT,
                                follow_redirects=False,
                            ) as response:
                                response.raise_for_status()
                                chunks: list[bytes] = []
                                size = 0
                                async for chunk in response.aiter_bytes():
                                    size += len(chunk)
                                    if size > MAX_IMAGE_BYTES:
                                        too_large = True
                                        break
                                    chunks.append(chunk)
                                if not too_large:
                                    content = b"".join(chunks)
                                content_type = (
                                    response.headers.get("content-type", "")
                                    .partition(";")[0]
                                    .strip()
                                    .lower()
                                )
                        except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.RequestError):
                            _LOGGER.debug("获取缩略图候选失败 (host: %s)", host)
                            continue

                        if too_large:
                            _LOGGER.warning("缩略图响应体过大 (host: %s)", host)
                            continue
                        detected = _detect_image_content_type(content)
                        if detected is None:
                            _LOGGER.warning(
                                "缩略图数据无效 (host: %s, %s)",
                                host,
                                _invalid_image_description(content),
                            )
                            continue
                        if content_type and not _content_type_matches(content_type, detected):
                            _LOGGER.warning(
                                "缩略图 content-type 与签名不一致 (host: %s)", host
                            )
                            continue
                        self.content_type = detected
                        self._last_image = content
                        self._last_url = url
                        self._failed_url = None
                        return self._last_image
            except TimeoutError:
                _LOGGER.debug("获取 NIU 缩略图超时")
            except asyncio.CancelledError:
                raise

        self._failed_url = url
        self._failure_retry_at = monotonic() + IMAGE_FAILURE_RETRY_INTERVAL
        return self._last_image
