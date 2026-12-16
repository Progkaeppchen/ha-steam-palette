"""Sensors for Steam Palette."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import tempfile
import logging
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlsplit

import aiohttp
from PIL import Image

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import CONF_SOURCE_ENTITY, DEFAULT_SOURCE_ENTITY, DOMAIN, CONF_LAMPS
from .palette import calculate

_LOGGER = logging.getLogger(__name__)

MAX_ARTWORK_BYTES = 20 * 1024 * 1024
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=25)

# These are official Steam CDN locations. We test each candidate instead of
# assuming that every app has uploaded every library asset.
ASSET_CANDIDATES = (
    ("library_hero", "https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{app_id}/library_hero.jpg"),
    ("library_hero", "https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/library_hero.jpg"),
    ("library_hero", "https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/library_hero.jpg"),
    ("library_capsule", "https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{app_id}/library_600x900_2x.jpg"),
    ("library_capsule", "https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{app_id}/library_600x900.jpg"),
    ("library_capsule", "https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/library_600x900.jpg"),
    ("header", "https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg"),
    ("header", "https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg"),
)


ARTWORK_KINDS = {k for k, _ in ASSET_CANDIDATES} | {"library_header", "background_raw", "capsule", "screenshot"}


def _official_url(url, app_id):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == "https" and parsed.netloc in {
            "shared.akamai.steamstatic.com", "shared.cloudflare.steamstatic.com",
            "cdn.akamai.steamstatic.com", "cdn.cloudflare.steamstatic.com",
        } and (parsed.path.startswith(f"/store_item_assets/steam/apps/{app_id}/")
               or parsed.path.startswith(f"/steam/apps/{app_id}/")))
    except ValueError:
        return False


def _store_candidates(payload, app_id):
    entry = payload.get(str(app_id), {})
    if not entry.get("success"):
        return []
    data = entry.get("data", {})
    candidates = [(kind, data.get(key)) for kind, key in (
        ("background_raw", "background_raw"), ("header", "header_image"),
        ("capsule", "capsule_image"), ("capsule", "capsule_imagev5"))]
    candidates.extend(("screenshot", item.get("path_full")) for item in data.get("screenshots", [])[:8])
    return list(dict.fromkeys((kind, url) for kind, url in candidates if _official_url(url, app_id)))


def _normalize_title(value: str) -> str:
    """Normalize punctuation and whitespace for strict title comparison."""
    value = unicodedata.normalize("NFKC", value).casefold()
    value = value.replace("’", "'").replace("‘", "'")
    return " ".join(value.split()).strip()


async def _read_artwork(response):
    data = bytearray()
    async for chunk in response.content.iter_chunked(65536):
        data.extend(chunk)
        if len(data) > MAX_ARTWORK_BYTES:
            raise ValueError("Artwork exceeds 20 MiB")
    return bytes(data)


def _validate(data):
    if not data or len(data) > MAX_ARTWORK_BYTES:
        raise ValueError("Invalid artwork size")
    with Image.open(io.BytesIO(data)) as im:
        extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(im.format)
        if extension is None or im.width * im.height > 40_000_000:
            raise ValueError("Unsupported artwork format or dimensions")
        im.verify()
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        return extension, im.width, im.height


def _atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def _metadata(path, data, kind, source, cached):
    extension, width, height = _validate(data)
    if path.suffix != "." + extension:
        raise ValueError("Artwork extension mismatch")
    digest = hashlib.sha256(data).hexdigest()[:16]
    return {"artwork_kind": kind, "artwork_url": f"/local/steam_palette/{path.name}?v={digest}",
            "artwork_source_url": source, "artwork_path": str(path),
            "artwork_width": width, "artwork_height": height,
            "artwork_size_bytes": len(data), "artwork_cached": cached}


def _cached_artwork(directory, app_id):
    try:
        meta = json.loads((directory / f"{app_id}.json").read_text())
        kind, source, filename = meta["kind"], meta["source"], meta["filename"]
        if kind not in ARTWORK_KINDS or not _official_url(source, app_id):
            return None
        if filename not in [f"{app_id}_{kind}.{ext}" for ext in ("jpg", "png", "webp")]:
            return None
        path = directory / filename
        if path.stat().st_size > MAX_ARTWORK_BYTES:
            return None
        return _metadata(path, path.read_bytes(), kind, source, True)
    except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError):
        return None


def _save_artwork(directory, app_id, kind, source, data):
    extension, _, _ = _validate(data)
    path = directory / f"{app_id}_{kind}.{extension}"
    result = _metadata(path, data, kind, source, False)
    _atomic_write(path, data)
    _atomic_write(directory / f"{app_id}.json", json.dumps({"kind": kind, "source": source, "filename": path.name}).encode())
    for old in directory.glob(f"{app_id}_*"):
        if old != path and old.suffix in (".jpg", ".png", ".webp") and old.stem.split("_", 1)[1] in ARTWORK_KINDS:
            old.unlink(missing_ok=True)
    return result


# Increment when the color algorithm or preview format changes.
PALETTE_CACHE_VERSION = 1


def _palette_cache(path, app_id, lamps, weight, artwork_url):
    directory = path.parent
    key = hashlib.sha256(json.dumps([PALETTE_CACHE_VERSION, lamps, weight, artwork_url], sort_keys=True).encode()).hexdigest()
    metadata = directory / f"{app_id}_palette.json"
    try:
        record = json.loads(metadata.read_text())
        filename = record["preview"]
        if (record["key"] == key and filename.startswith(f"{app_id}_preview_")
                and Path(filename).name == filename and filename.endswith(".png")
                and (directory / filename).is_file()):
            _validate((directory / filename).read_bytes())
            return record["colors"], record["palette"], filename, True
    except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError):
        pass
    colors, palette, preview = calculate(path, lamps, weight)
    filename = f"{app_id}_preview_{hashlib.sha256(preview).hexdigest()[:16]}.png"
    _atomic_write(directory / filename, preview)
    _atomic_write(metadata, json.dumps({"key": key, "colors": colors, "palette": palette, "preview": filename}).encode())
    for old in directory.glob(f"{app_id}_preview_*.png"):
        if old.name != filename:
            old.unlink(missing_ok=True)
    return colors, palette, filename, False


def _delete_game_files(directory, app_id):
    app_id = str(int(app_id))
    for path in directory.glob(f"{app_id}_*"):
        if path.name == f"{app_id}_palette.json" or (path.suffix in (".jpg", ".png", ".webp") and (path.stem.split("_", 1)[1] in ARTWORK_KINDS or path.name.startswith(f"{app_id}_preview_"))):
            path.unlink(missing_ok=True)
    (directory / f"{app_id}.json").unlink(missing_ok=True)


class SteamPaletteCoordinator(DataUpdateCoordinator[dict]):
    """Track current game, resolve app ID and download official artwork."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, source_entity: str
    ) -> None:
        super().__init__(
            hass, logger=_LOGGER, name="Steam Palette"
        )
        self.entry = entry
        self.source_entity = source_entity
        self.session = async_get_clientsession(hass)
        self._request_lock = asyncio.Lock()
        self.data = self._empty_data()

    @staticmethod
    def _empty_data() -> dict:
        return {
            "game": None,
            "status": "idle",
            "app_id": None,
            "steam_name": None,
            "error": None,
            "candidates": [],
            "artwork_status": "idle",
            "artwork_kind": None,
            "artwork_url": None,
            "artwork_source_url": None,
            "artwork_path": None,
            "artwork_error": None,
            "artwork_width": None,
            "artwork_height": None,
            "artwork_size_bytes": None,
            "artwork_cached": None,
            "artwork_attempts": [],
            "palette_status": "idle", "palette_error": None, "lamp_colors": {}, "global_palette": [], "preview_url": None,
        }

    def _current_game(self) -> str | None:
        state = self.hass.states.get(self.source_entity)
        game = state.state.strip() if state else ""
        if not game or game.lower() in {
            "unknown", "unavailable", "none", "idle", "off"
        }:
            return None
        return game

    def _is_still_current(self, game: str) -> bool:
        return self._current_game() == game

    async def async_process_current_state(self) -> None:
        """Read source state and resolve Steam metadata and artwork."""
        game = self._current_game()
        if game is None:
            self.async_set_updated_data(self._empty_data())
            return

        async with self._request_lock:
            if not self._is_still_current(game):
                return

            if self.data.get("game") == game and self.data.get("palette_status") == "ready":
                return
            self.async_set_updated_data({**self._empty_data(), "game": game, "status": "searching"})
            try:
                profiles = self.hass.data[DOMAIN][self.entry.entry_id]["profiles"]
                exact = [{"id": int(key), "name": value["name"]}
                         for key, value in profiles.data.items()
                         if _normalize_title(value["name"]) == _normalize_title(game)]
                app_items = []
                if len(exact) != 1:
                    search_url = (
                        "https://store.steampowered.com/api/storesearch/"
                        f"?term={quote(game)}&l=english&cc=DE"
                    )
                    async with self.session.get(
                        search_url, timeout=REQUEST_TIMEOUT
                    ) as response:
                        response.raise_for_status()
                        payload = await response.json(content_type=None)

                    items = payload.get("items", [])
                    app_items = [
                        item for item in items
                        if item.get("type") == "app"
                        and isinstance(item.get("id"), int)
                        and isinstance(item.get("name"), str)
                    ]
                    exact = [
                        item for item in app_items
                        if _normalize_title(item["name"]) == _normalize_title(game)
                    ]

                if not self._is_still_current(game):
                    return

                if len(exact) != 1:
                    message = (
                        "Mehrere exakt passende Steam-Treffer"
                        if len(exact) > 1
                        else "Kein exakt passender Steam-Store-Titel gefunden"
                    )
                    self.async_set_updated_data({
                        **self._empty_data(),
                        "game": game,
                        "status": "not_found",
                        "error": message,
                        "candidates": [
                            {"name": item["name"], "app_id": item["id"]}
                            for item in (exact or app_items[:5])
                        ],
                    })
                    return

                match = exact[0]
                app_id = match["id"]
                self.async_set_updated_data({
                    **self._empty_data(),
                    "game": game,
                    "status": "ready",
                    "app_id": app_id,
                    "steam_name": match["name"],
                    "artwork_status": "downloading",
                })

                await self.hass.data[DOMAIN][self.entry.entry_id]["profiles"].ensure(app_id, match["name"], self.entry.options.get(CONF_LAMPS, []))
                await self._async_download_artwork(game, app_id)
                if self._is_still_current(game):
                    await self._async_palette(game, app_id)

            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                if self._is_still_current(game):
                    self.async_set_updated_data({
                        **self._empty_data(),
                        "game": game,
                        "status": "error",
                        "error": str(err),
                        "artwork_status": "error",
                        "artwork_error": "Steam-Suche fehlgeschlagen",
                    })

    async def _async_palette(self, game, app_id):
        if self.data.get("artwork_status") != "ready":
            self.async_set_updated_data({**self.data, "palette_status": "error", "palette_error": "Artwork unavailable"})
            return
        self.async_set_updated_data({**self.data, "palette_status": "calculating"})
        try:
            path = Path(self.data["artwork_path"])
            lamps = self.entry.options.get(CONF_LAMPS, [])
            weight = self.entry.options.get("position_weight", 60)
            colors, palette, filename, cached = await self.hass.async_add_executor_job(
                _palette_cache, path, app_id, lamps, weight, self.data["artwork_url"])
            if self._is_still_current(game):
                brightness = self.hass.data[DOMAIN][self.entry.entry_id]["profiles"].data[str(app_id)]["brightness"]
                for entity, color in colors.items():
                    color["brightness_pct"] = brightness.get(entity, 100)
                self.async_set_updated_data({**self.data, "palette_status": "ready", "palette_cached": cached, "lamp_colors": colors, "global_palette": palette, "preview_url": f"/local/steam_palette/{filename}"})
        except Exception as err:
            _LOGGER.exception("Steam Palette calculation failed")
            if self._is_still_current(game):
                self.async_set_updated_data({**self.data, "palette_status": "error", "palette_error": str(err)})

    async def delete_game(self, app_id):
        async with self._request_lock:
            profiles = self.hass.data[DOMAIN][self.entry.entry_id]["profiles"]
            profile = profiles.data.get(str(app_id))
            if profile and _normalize_title(self._current_game() or "") == _normalize_title(profile["name"]):
                return False
            await self.hass.async_add_executor_job(_delete_game_files, Path(self.hass.config.path("www", "steam_palette")), app_id)
            await profiles.delete(app_id)
            return True

    def apply_brightness(self, app_id, brightness):
        if str(self.data.get("app_id")) == str(app_id) and self.data.get("palette_status") == "ready":
            colors = {e: {**c, "brightness_pct": brightness.get(e, 100)} for e, c in self.data["lamp_colors"].items()}
            self.async_set_updated_data({**self.data, "lamp_colors": colors})

    async def _async_download_artwork(self, game: str, app_id: int) -> None:
        """Try official Steam artwork candidates and cache the first valid image."""
        target_dir = Path(self.hass.config.path("www", "steam_palette"))
        try:
            await self.hass.async_add_executor_job(
                lambda: target_dir.mkdir(parents=True, exist_ok=True)
            )
            cached = await self.hass.async_add_executor_job(_cached_artwork, target_dir, app_id)
        except OSError as err:
            if self._is_still_current(game):
                self.async_set_updated_data({**self.data, "artwork_status": "error", "artwork_error": str(err)})
            return
        if not self._is_still_current(game):
            return
        if cached:
            self.async_set_updated_data({**self.data, **cached, "artwork_status": "ready", "artwork_error": None})
            return

        attempts = []
        candidates = [(k, u.format(app_id=app_id)) for k, u in ASSET_CANDIDATES]
        # Preserve existing library assets; use real store URLs before legacy headers.
        async def store_candidates():
            for retry in range(2):
                if not self._is_still_current(game):
                    return []
                try:
                    async with self.session.get(
                        "https://store.steampowered.com/api/appdetails",
                        params={"appids": str(app_id)}, timeout=REQUEST_TIMEOUT,
                    ) as response:
                        attempts.append({"kind": "store_api", "status": response.status})
                        if response.status == 200:
                            return _store_candidates(await response.json(), app_id)
                        if response.status not in (408, 429, 500, 502, 503, 504):
                            break
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError, AttributeError) as err:
                    attempts.append({"kind": "store_api", "error": str(err)})
                if retry == 0:
                    await asyncio.sleep(1)
            return []

        async def sources():
            for item in candidates:
                if item[0] != "header":
                    yield item
            for item in await store_candidates():
                yield item
            for item in candidates:
                if item[0] == "header":
                    yield item

        async for kind, source_url in sources():
            for retry in range(2):
                if not self._is_still_current(game):
                    return
                attempt = {"kind": kind, "url": source_url}
                attempts.append(attempt)
                try:
                    async with self.session.get(source_url, timeout=REQUEST_TIMEOUT) as response:
                        attempt["status"] = response.status
                        if response.status != 200:
                            if response.status in (408, 429, 500, 502, 503, 504) and retry == 0:
                                await asyncio.sleep(1)
                                continue
                            break
                        if not _official_url(str(response.url), app_id):
                            raise ValueError("Unexpected CDN redirect")
                        if not response.headers.get("Content-Type", "").lower().startswith("image/"):
                            raise ValueError("Not an image")
                        length = response.headers.get("Content-Length")
                        if length and int(length) > MAX_ARTWORK_BYTES:
                            raise ValueError("Artwork too large")
                        data = await _read_artwork(response)
                    if not self._is_still_current(game):
                        return
                    result = await self.hass.async_add_executor_job(
                        _save_artwork, target_dir, app_id, kind, source_url, data)
                    if not self._is_still_current(game):
                        return
                    self.async_set_updated_data({**self.data, **result, "artwork_status": "ready",
                                                 "artwork_error": None, "artwork_attempts": attempts})
                    return
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, Image.DecompressionBombError) as err:
                    attempt["error"] = str(err)
                    if retry == 0 and isinstance(err, (aiohttp.ClientError, asyncio.TimeoutError)):
                        await asyncio.sleep(1)
                        continue
                    break
        if self._is_still_current(game):
            _LOGGER.warning("No artwork for Steam app %s: %s", app_id, attempts)
            self.async_set_updated_data({**self.data, "artwork_status": "not_found",
                "artwork_error": "Kein unterstütztes offizielles Steam-Artwork gefunden",
                "artwork_attempts": attempts})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    """Set up Steam Palette sensors."""
    source_entity = entry.options.get(
        CONF_SOURCE_ENTITY, DEFAULT_SOURCE_ENTITY
    )
    coordinator = SteamPaletteCoordinator(hass, entry, source_entity)
    hass.data[DOMAIN][entry.entry_id]["coordinator"] = coordinator

    async_add_entities([
        SteamPaletteGameSensor(coordinator, entry),
        SteamPaletteStatusSensor(coordinator, entry),
        SteamPaletteArtworkSensor(coordinator, entry),
        SteamPaletteColorsSensor(coordinator, entry),
    ])

    async def _source_changed(event: Event) -> None:
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if old is not None and new is not None and old.state == new.state:
            return
        await coordinator.async_process_current_state()

    entry.async_on_unload(
        async_track_state_change_event(
            hass, [source_entity], _source_changed
        )
    )
    await coordinator.async_process_current_state()


class SteamPaletteBaseSensor(SensorEntity):
    """Base class for Steam Palette sensors."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SteamPaletteCoordinator, entry: ConfigEntry
    ) -> None:
        self.coordinator = coordinator
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Steam Palette",
            manufacturer="Steam Palette",
            model="Steam artwork color processor",
        )

    @property
    def available(self) -> bool:
        return True

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data
        return {
            "source_entity": self.coordinator.source_entity,
            "game": data.get("game"),
            "app_id": data.get("app_id"),
            "steam_name": data.get("steam_name"),
            "status": data.get("status"),
            "error": data.get("error"),
            "candidates": data.get("candidates", []),
            "artwork_status": data.get("artwork_status"),
            "artwork_kind": data.get("artwork_kind"),
            "artwork_url": data.get("artwork_url"),
            "artwork_source_url": data.get("artwork_source_url"),
            "artwork_error": data.get("artwork_error"),
        }

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.async_add_listener(self.async_write_ha_state)
        )


class SteamPaletteGameSensor(SteamPaletteBaseSensor):
    """Expose the current detected game and Steam app ID."""

    _attr_name = "Game"
    _attr_icon = "mdi:gamepad-variant"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_game"

    @property
    def native_value(self) -> str:
        return self.coordinator.data.get("game") or "Kein Spiel"


class SteamPaletteStatusSensor(SteamPaletteBaseSensor):
    """Expose Steam search status."""

    _attr_name = "Status"
    _attr_icon = "mdi:cloud-search"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_status"

    @property
    def native_value(self) -> str:
        return self.coordinator.data.get("status", "idle")


class SteamPaletteArtworkSensor(SteamPaletteBaseSensor):
    """Expose downloaded official Steam artwork."""

    _attr_name = "Artwork"
    _attr_icon = "mdi:image"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_artwork"

    @property
    def native_value(self) -> str:
        return self.coordinator.data.get("artwork_status", "idle")

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data
        return {
            "game": data.get("game"),
            "app_id": data.get("app_id"),
            "artwork_kind": data.get("artwork_kind"),
            "artwork_url": data.get("artwork_url"),
            "artwork_source_url": data.get("artwork_source_url"),
            "artwork_path": data.get("artwork_path"),
            "artwork_width": data.get("artwork_width"),
            "artwork_height": data.get("artwork_height"),
            "artwork_size_bytes": data.get("artwork_size_bytes"),
            "artwork_cached": data.get("artwork_cached"),
            "artwork_attempts": data.get("artwork_attempts", []),
            "error": data.get("artwork_error"),
        }


class SteamPaletteColorsSensor(SteamPaletteBaseSensor):
    _attr_name = "Colors"
    _attr_icon = "mdi:palette"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_colors"

    @property
    def native_value(self):
        return self.coordinator.data.get("palette_status", "idle")

    @property
    def extra_state_attributes(self):
        d = self.coordinator.data
        return {"game": d.get("game"), "app_id": d.get("app_id"), "lamp_colors": d.get("lamp_colors", {}), "global_palette": d.get("global_palette", []), "preview_url": d.get("preview_url"), "lamp_count": len(d.get("lamp_colors", {})), "color_families": sorted({c["color_family"] for c in d.get("global_palette", []) if "color_family" in c}), "assigned_families": sorted({c["color_family"] for c in d.get("lamp_colors", {}).values() if "color_family" in c}), "palette_cached": d.get("palette_cached"), "position_weight": self.coordinator.entry.options.get("position_weight", 60), "error": d.get("palette_error")}
