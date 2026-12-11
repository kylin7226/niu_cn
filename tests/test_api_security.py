from __future__ import annotations

import json
import unittest

import requests

from custom_components.niu_cn.api import (
    MAX_RESPONSE_BYTES,
    NiuAPI,
    NiuAuthError,
    NiuConnectionError,
)
from tests.niu_stubs import install

install()


class FakeResponse:
    def __init__(self, status_code=200, payload=None, chunks=None, headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        if chunks is not None:
            self._chunks = chunks
        else:
            self._chunks = [json.dumps(payload or {}).encode("utf-8")]
        self.closed = False

    def iter_content(self, chunk_size=8192):
        yield from self._chunks

    def close(self):
        self.closed = True


class TestApiSecurity(unittest.TestCase):
    def test_redirects_are_disabled(self) -> None:
        api = NiuAPI("user", "pwd")
        calls = []

        def fake_request(method, url, **kwargs):
            calls.append(kwargs)
            return FakeResponse(
                status_code=302, headers={"Location": "https://evil.example/"}
            )

        api._session.request = fake_request
        with self.assertRaises(NiuConnectionError):
            api._request("GET", "https://app-api.niu.com/x", token="token")
        self.assertFalse(calls[0]["allow_redirects"])
        api.close()

    def test_business_error_does_not_echo_server_message(self) -> None:
        api = NiuAPI("user", "pwd")
        response = FakeResponse(
            payload={"status": 1, "desc": "account user secret abc"}
        )
        api._session.request = lambda *args, **kwargs: response
        with self.assertRaises(NiuConnectionError) as ctx:
            api._request("GET", "https://app-api.niu.com/x", token="token")
        self.assertNotIn("user", str(ctx.exception))
        self.assertNotIn("abc", str(ctx.exception))
        self.assertTrue(response.closed)
        api.close()

    def test_token_error_does_not_echo_server_message(self) -> None:
        api = NiuAPI("user", "pwd")
        api._session.request = lambda *args, **kwargs: FakeResponse(
            payload={"status": 1, "desc": "token abc invalid"}
        )
        with self.assertRaises(NiuAuthError) as ctx:
            api._request("GET", "https://app-api.niu.com/x", token="token")
        self.assertNotIn("abc", str(ctx.exception))
        api.close()

    def test_request_exception_does_not_leak_url(self) -> None:
        api = NiuAPI("user", "pwd")

        def fake_request(*args, **kwargs):
            raise requests.exceptions.ConnectionError(
                "https://app-api.niu.com/x?token=abc"
            )

        api._session.request = fake_request
        with self.assertRaises(NiuConnectionError) as ctx:
            api._request("GET", "https://app-api.niu.com/x", token="token")
        self.assertNotIn("abc", str(ctx.exception))
        self.assertNotIn("https://", str(ctx.exception))
        api.close()

    def test_response_size_is_limited_while_streaming(self) -> None:
        api = NiuAPI("user", "pwd")
        response = FakeResponse(chunks=[b"a" * (MAX_RESPONSE_BYTES + 1)])
        api._session.request = lambda *args, **kwargs: response
        with self.assertRaises(NiuConnectionError) as ctx:
            api._request("GET", "https://app-api.niu.com/x", token="token")
        self.assertIn("响应体过大", str(ctx.exception))
        self.assertTrue(response.closed)
        api.close()

    def test_vehicle_list_checks_business_status(self) -> None:
        api = NiuAPI("user", "pwd")
        api._session.request = lambda *args, **kwargs: FakeResponse(
            payload={"status": 1, "desc": "secret"}
        )
        with self.assertRaises(NiuConnectionError):
            api.get_vehicles_info("token")
        api.close()


if __name__ == "__main__":
    unittest.main()
