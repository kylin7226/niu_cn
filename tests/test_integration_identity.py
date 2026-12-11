from __future__ import annotations

import asyncio
import json
import pathlib
import types
import unittest

from custom_components.niu_cn import async_unload_entry
from custom_components.niu_cn.const import DOMAIN

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "niu_cn"


class TestIntegrationIdentity(unittest.TestCase):
    def test_manifest_is_fresh_plugin(self) -> None:
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], DOMAIN)
        self.assertEqual(manifest["version"], "1.0.0")
        self.assertTrue(manifest["config_flow"])

        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(hacs["name"], "小牛电动车集成")

    def test_no_migration_or_old_domain(self) -> None:
        sources = "\n".join(
            path.read_text(encoding="utf-8") for path in COMPONENT.glob("*.py")
        )
        for forbidden in (
            "async_migrate_entry",
            "async_migrate_entries",
            'DOMAIN = "niu"',
            "PySocks",
            "proxy",
            "region",
            "battery_role",
        ):
            self.assertNotIn(forbidden, sources)
        self.assertFalse((ROOT / "MIGRATION.md").exists())

    def test_sensor_names_come_from_translation_keys(self) -> None:
        source = (COMPONENT / "sensor.py").read_text(encoding="utf-8")
        self.assertNotIn("name=SENSOR_NAMES_ZH", source)
        self.assertNotIn("_attr_name", source)

    def test_readme_describes_only_the_new_project(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("https://github.com/kylin7226/niu_cn", readme)
        self.assertIn("单位约定", readme)
        for forbidden in ("旧 ", "旧`", "迁移", "升级", "全新独立", "不是旧"):
            self.assertNotIn(forbidden, readme)

    def test_unload_closes_api_session(self) -> None:
        closed = []

        class FakeConfigEntries:
            async def async_unload_platforms(self, entry, platforms):
                return True

        entry = types.SimpleNamespace(runtime_data=types.SimpleNamespace(api=types.SimpleNamespace(close=lambda: closed.append(True))))

        async def async_add_executor_job(func, *args):
            return func(*args)

        hass = types.SimpleNamespace(
            config_entries=FakeConfigEntries(),
            async_add_executor_job=async_add_executor_job,
        )

        self.assertTrue(asyncio.run(async_unload_entry(hass, entry)))
        self.assertEqual(closed, [True])


if __name__ == "__main__":
    unittest.main()
