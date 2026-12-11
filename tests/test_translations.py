from __future__ import annotations

import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "niu_cn"


def flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from flatten(child, f"{prefix}.{key}" if prefix else key)
    else:
        yield prefix


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class TestTranslations(unittest.TestCase):
    def test_translation_key_sets_match(self) -> None:
        strings = set(flatten(load(COMPONENT / "strings.json")))
        zh = set(flatten(load(COMPONENT / "translations" / "zh-Hans.json")))
        en = set(flatten(load(COMPONENT / "translations" / "en.json")))
        self.assertEqual(strings, zh)
        self.assertEqual(strings, en)

    def test_all_entity_names_present(self) -> None:
        strings = load(COMPONENT / "strings.json")
        names = strings["entity"]["sensor"]
        self.assertEqual(len(names), 34)
        self.assertIn("last_track", strings["entity"]["camera"])
        self.assertIn("scooter", strings["entity"]["device"])

        icons = load(COMPONENT / "icons.json")["entity"]
        self.assertEqual(set(icons["sensor"]), set(names))
        self.assertIn("last_track", icons["camera"])
        for group in icons.values():
            for definition in group.values():
                self.assertIn("default", definition)
                self.assertNotIn("icon", definition)

    def test_no_forbidden_translation_keys(self) -> None:
        keys = "\n".join(flatten(load(COMPONENT / "strings.json")))
        for forbidden in ("region", "proxy", "battery_role", "migration", "upgrade"):
            self.assertNotIn(forbidden, keys)


if __name__ == "__main__":
    unittest.main()
