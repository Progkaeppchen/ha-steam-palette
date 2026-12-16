"""Persistent per-game brightness profiles."""
from copy import deepcopy
import asyncio
from homeassistant.helpers.storage import Store

class Profiles:
    def __init__(self, hass, entry):
        self.store = Store(hass, 1, f"steam_palette.profiles.{entry.entry_id}")
        self.lock = asyncio.Lock()
        self.data = {}

    async def load(self):
        self.data = await self.store.async_load() or {}

    async def _commit(self, data):
        if data != self.data:
            await self.store.async_save(data)
            self.data = data

    @staticmethod
    def _sync(data, lamps):
        ids = [lamp["entity_id"] for lamp in lamps]
        for profile in data.values():
            old = profile["brightness"]
            profile["brightness"] = {e: old.get(e, 100) for e in ids}

    async def sync(self, lamps):
        async with self.lock:
            data = deepcopy(self.data)
            self._sync(data, lamps)
            await self._commit(data)

    async def ensure(self, app_id, name, lamps):
        async with self.lock:
            data = deepcopy(self.data)
            profile = data.setdefault(str(app_id), {"name": name, "brightness": {}})
            profile["name"] = name
            self._sync(data, lamps)
            await self._commit(data)
            return dict(profile["brightness"])

    async def update(self, app_id, values, lamps):
        async with self.lock:
            data = deepcopy(self.data)
            profile = data[str(app_id)]
            profile["brightness"] = {e: max(0, min(100, int(v))) for e, v in values.items()}
            self._sync(data, lamps)
            await self._commit(data)
            return dict(profile["brightness"])

    async def delete(self, app_id):
        async with self.lock:
            data = deepcopy(self.data)
            data.pop(str(app_id), None)
            await self._commit(data)
