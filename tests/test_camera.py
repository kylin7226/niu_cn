from __future__ import annotations

import asyncio
import logging
import pathlib
import types
import unittest
from time import monotonic

from custom_components.niu_cn.api import NiuAPI
from custom_components.niu_cn.camera import (
    LastTrackCamera,
    _content_type_matches,
    _detect_image_content_type,
    _thumbnail_url_candidates,
)


class TestCameraSafety(unittest.TestCase):
    def test_only_domestic_https_candidates(self) -> None:
        url = "https://app-api.niu.com/track/thumb/a.jpg?sig=abc"
        candidates = _thumbnail_url_candidates(url)
        self.assertTrue(candidates)
        self.assertTrue(all(item.startswith("https://") for item in candidates))
        self.assertTrue(all("@" not in item for item in candidates))
        for item in candidates:
            self.assertIn("/track/thumb/", item)
            self.assertNotIn("-fk", item)

        for bad in (
            "http://app-api.niu.com/track/thumb/a.jpg",
            "https://evil.example/track/thumb/a.jpg",
            "https://app-api.niu.com/track/overseas/thumb/a.jpg",
            "https://app-api.niu.com/track/thumb/a-fk.jpg",
            "https://app-api.niu.com/evil/track/thumb/a.jpg",
            "https://app-api.niu.com:8443/track/thumb/a.jpg",
            "https://user:pass@app-api.niu.com/track/thumb/a.jpg",
        ):
            self.assertEqual(_thumbnail_url_candidates(bad), [])

        self.assertIsNone(
            NiuAPI.rewrite_thumb_url(
                "https://app-api.niu.com/track/overseas/thumb/a.jpg?sig=abc"
            )
        )
        self.assertIsNone(
            NiuAPI.rewrite_thumb_url("https://app-api.niu.com/evil/track/thumb/a.jpg")
        )
        self.assertIsNone(
            NiuAPI.rewrite_thumb_url("https://app-api.niu.com:8443/track/thumb/a.jpg")
        )
        self.assertIn(
            "app-api.niu.com",
            NiuAPI.rewrite_thumb_url(url) or "",
        )

    def test_image_signature_and_content_type(self) -> None:
        self.assertEqual(_detect_image_content_type(b"\xff\xd8\xffdata"), "image/jpeg")
        self.assertEqual(
            _detect_image_content_type(b"\x89PNG\r\n\x1a\ndata"), "image/png"
        )
        self.assertIsNone(_detect_image_content_type(b'{"status":500}'))
        self.assertTrue(_content_type_matches("", "image/jpeg"))
        self.assertTrue(_content_type_matches("image/jpeg", "image/jpeg"))
        self.assertTrue(_content_type_matches("application/octet-stream", "image/jpeg"))
        self.assertFalse(_content_type_matches("text/html", "image/jpeg"))

    def test_cached_image_and_failure_cooldown(self) -> None:
        url = "https://app-api.niu.com/track/thumb/a.jpg?sig=abc"
        coordinator = types.SimpleNamespace(
            sn="SN1",
            scooter_name="测试车",
            get_track_data=lambda field: url,
        )
        camera = LastTrackCamera(types.SimpleNamespace(), coordinator)
        camera._last_url = url
        camera._last_image = b"cached"

        self.assertEqual(asyncio.run(camera.async_camera_image()), b"cached")

        camera._failed_url = url
        camera._failure_retry_at = monotonic() + 60
        self.assertEqual(asyncio.run(camera.async_camera_image()), b"cached")

    def test_log_does_not_leak_signature(self) -> None:
        url = "https://app-api.niu.com/track/overseas/thumb/a.jpg?sig=secret-token"
        coordinator = types.SimpleNamespace(
            sn="SN1",
            scooter_name="测试车",
            get_track_data=lambda field: url,
        )
        camera = LastTrackCamera(types.SimpleNamespace(), coordinator)
        logger = logging.getLogger("custom_components.niu_cn.camera")
        records: list[str] = []

        class Handler(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        handler = Handler()
        logger.addHandler(handler)
        try:
            asyncio.run(camera.async_camera_image())
        finally:
            logger.removeHandler(handler)

        self.assertTrue(records)
        joined = " ".join(records)
        self.assertNotIn("secret-token", joined)
        self.assertNotIn("a.jpg", joined)

    def test_redirects_are_not_followed(self) -> None:
        source = (
            pathlib.Path(__file__).resolve().parents[1]
            / "custom_components"
            / "niu_cn"
            / "camera.py"
        ).read_text(encoding="utf-8")
        self.assertIn("follow_redirects=False", source)
        self.assertNotIn("follow_redirects=True", source)
        self.assertIn("trust_env=False", source)


    def test_streaming_limit_and_cancel_propagation(self) -> None:
        source = (
            pathlib.Path(__file__).resolve().parents[1]
            / "custom_components"
            / "niu_cn"
            / "camera.py"
        ).read_text(encoding="utf-8")
        self.assertIn("aiter_bytes", source)
        self.assertIn("MAX_IMAGE_BYTES", source)
        self.assertIn("except asyncio.CancelledError:", source)


if __name__ == "__main__":
    unittest.main()
