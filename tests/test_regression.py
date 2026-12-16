"""Offline regression checks for the unchanged runtime helpers.

Home Assistant is not installed here. Load the real pure helper functions from
sensor.py without the HA-dependent coordinator/entities, and use an in-memory
Store for the real Profiles class. Live integration tests remain necessary.
"""
import ast
import copy
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw
import yaml

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "custom_components/steam_palette"


def load_palette():
    spec = importlib.util.spec_from_file_location("steam_palette_test_palette", COMP / "palette.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_sensor_helpers():
    tree = ast.parse((COMP / "sensor.py").read_text())
    body = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            break
        if isinstance(node, ast.ImportFrom) and (node.level or node.module.startswith("homeassistant")):
            continue
        body.append(node)
    namespace = {"__name__": "steam_palette_test_sensor_helpers", "calculate": load_palette().calculate}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(COMP / "sensor.py"), "exec"), namespace)
    return namespace


class MemoryStore:
    def __init__(self, hass, version, key):
        self.hass = hass
        self.key = key

    async def async_load(self):
        return copy.deepcopy(self.hass.get(self.key))

    async def async_save(self, data):
        self.hass[self.key] = copy.deepcopy(data)


def load_profiles():
    tree = ast.parse((COMP / "profiles.py").read_text())
    body = [node for node in tree.body
            if not (isinstance(node, ast.ImportFrom) and node.module == "homeassistant.helpers.storage")]
    namespace = {"Store": MemoryStore}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(COMP / "profiles.py"), "exec"), namespace)
    return namespace["Profiles"]


LAMPS = [{"entity_id": f"light.test_{i}", "x": x, "y": y}
         for i, (x, y) in enumerate([(10, 10), (90, 10), (10, 90), (90, 90), (50, 50)])]
APP = 1817070
SOURCE = f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{APP}/library_hero.jpg"


def synthetic_artwork():
    image = Image.new("RGB", (240, 100), "#ad1010")
    ImageDraw.Draw(image).rectangle((104, 0, 121, 13), fill="#1636ba")
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=96)
    return buf.getvalue()


class PaletteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.helpers = load_sensor_helpers()
        self.path = self.directory / f"{APP}_library_hero.jpg"
        self.path.write_bytes(synthetic_artwork())

    def test_accent_color_reserved(self):
        calculate = load_palette().calculate
        colors, palette, preview = calculate(self.path, LAMPS, 40)
        self.assertEqual(len(colors), len(LAMPS))
        self.assertIn("blue", {color["color_family"] for color in palette})
        self.assertIn("blue", {color["color_family"] for color in colors.values()})
        self.assertIn("red", {color["color_family"] for color in colors.values()})
        Image.open(io.BytesIO(preview)).verify()

    def test_local_only(self):
        colors, _, _ = load_palette().calculate(self.path, LAMPS, 100)
        self.assertTrue(all(c["rgb_color"] == c["local_rgb"] for c in colors.values()))
        self.assertTrue(all(not c["reserved_family"] for c in colors.values()))

    def test_artwork_validation_and_cache(self):
        data = synthetic_artwork()
        saved = self.helpers["_save_artwork"](self.directory, APP, "library_hero", SOURCE, data)
        self.assertFalse(saved["artwork_cached"])
        self.assertEqual((saved["artwork_width"], saved["artwork_height"]), (240, 100))
        self.assertTrue(self.helpers["_cached_artwork"](self.directory, APP)["artwork_cached"])
        self.path.write_bytes(data[:len(data)//3])
        self.assertIsNone(self.helpers["_cached_artwork"](self.directory, APP))
        with self.assertRaises((OSError, ValueError)):
            self.helpers["_validate"](data[:len(data)//3])

    def test_palette_cache_hit_and_invalidation(self):
        cache = self.helpers["_palette_cache"]
        url = "/local/steam_palette/test.jpg?v=a"
        colors, palette, preview, cached = cache(self.path, APP, LAMPS, 40, url)
        self.assertFalse(cached)
        with patch.dict(self.helpers, {"calculate": lambda *_: self.fail("cache recalculated")}):
            self.assertEqual(cache(self.path, APP, LAMPS, 40, url), (colors, palette, preview, True))
        self.assertFalse(cache(self.path, APP, LAMPS, 60, url)[3])
        moved = copy.deepcopy(LAMPS)
        moved[0]["x"] = 20
        self.assertFalse(cache(self.path, APP, moved, 60, url)[3])
        self.assertFalse(cache(self.path, APP, moved, 60, url + "b")[3])
        self.assertTrue(cache(self.path, APP, moved, 60, url + "b")[3])

    def test_delete_is_scoped(self):
        filenames = [f"{APP}.json", f"{APP}_palette.json", f"{APP}_preview_abc.png",
                     f"{APP}_header.jpg", f"{APP+1}_header.jpg", f"{APP}_unrelated.txt"]
        for filename in filenames:
            (self.directory / filename).write_text("test")
        self.helpers["_delete_game_files"](self.directory, APP)
        self.assertEqual({p.name for p in self.directory.iterdir()}, set(filenames[-2:]))

    def test_title_and_official_sources(self):
        self.assertEqual(self.helpers["_normalize_title"](" Marvel’s   Spider-Man "), "marvel's spider-man")
        verify = self.helpers["_official_url"]
        self.assertTrue(verify(SOURCE, APP))
        self.assertFalse(verify(SOURCE, APP + 1))
        self.assertFalse(verify(SOURCE.replace("https:", "http:"), APP))
        self.assertFalse(verify(SOURCE.replace("steamstatic.com", "example.com"), APP))


class ProfileTests(unittest.IsolatedAsyncioTestCase):
    async def test_persistence_brightness_defaults_and_delete(self):
        profiles = load_profiles()
        storage = {}
        entry = SimpleNamespace(entry_id="test")
        p = profiles(storage, entry)
        await p.load()
        self.assertEqual(await p.ensure(APP, "Test", LAMPS), {l["entity_id"]: 100 for l in LAMPS})
        values = {l["entity_id"]: v for l, v in zip(LAMPS, [0, 35, 100, -1, 150])}
        updated = await p.update(APP, values, LAMPS)
        self.assertEqual(list(updated.values()), [0, 35, 100, 0, 100])
        new_lamp = {"entity_id": "light.new", "x": 20, "y": 30}
        await p.sync([*LAMPS, new_lamp])
        other = profiles(storage, entry)
        await other.load()
        self.assertEqual(other.data[str(APP)]["brightness"]["light.new"], 100)
        self.assertEqual(other.data[str(APP)]["brightness"]["light.test_1"], 35)
        await other.ensure(APP+1, "Other", LAMPS)
        await other.delete(APP)
        final = profiles(storage, entry)
        await final.load()
        self.assertNotIn(str(APP), final.data)
        self.assertIn(str(APP+1), final.data)


class MetadataTests(unittest.TestCase):
    def test_version_and_translations(self):
        manifest = json.loads((COMP / "manifest.json").read_text())
        self.assertEqual(manifest["domain"], "steam_palette")
        self.assertEqual(manifest["version"], "1.0.0")
        self.assertEqual(json.loads((ROOT / "hacs.json").read_text())["name"], manifest["name"])
        self.assertTrue(manifest["codeowners"])
        de, en = [json.loads((COMP / "translations" / f"{lang}.json").read_text()) for lang in ("de", "en")]
        self.assertEqual(en, json.loads((COMP / "strings.json").read_text()))

        def keys(data):
            if isinstance(data, dict):
                return {k: keys(v) for k, v in data.items()}
            return None
        self.assertEqual(keys(de), keys(en))

    def test_icon_dimensions_and_transparency(self):
        for name, size in [("icon.png", 256), ("icon@2x.png", 512)]:
            with Image.open(COMP / "brand" / name) as im:
                self.assertEqual(im.size, (size, size))
                self.assertEqual(im.mode, "RGBA")
                self.assertEqual(im.getpixel((0, 0))[3], 0)
                self.assertEqual(im.getpixel((size//2, size//2))[3], 255)

    def test_yaml_examples(self):
        automation = yaml.safe_load((ROOT / "automation.yaml").read_text())
        self.assertEqual(automation["mode"], "restart")
        self.assertIn("layers.clear", (ROOT / "automation.yaml").read_text())
        self.assertEqual(yaml.safe_load((ROOT / "dashboard.yaml").read_text())["type"], "markdown")


if __name__ == "__main__":
    unittest.main()
