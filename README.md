# Steam Palette

> **Disclaimer — 100% AI-generated, entirely vibe-coded:** All integration code was created with ChatGPT. The project maintainer supplied the idea, requirements, and practical testing, not manually written code. No personal coding credits are claimed. Review and test the software before relying on it; it is provided as is.

[Deutsch](README.de.md) · [Changelog](CHANGELOG.md)

<img src="custom_components/steam_palette/brand/icon@2x.png" alt="Steam Palette icon" width="128">

Steam Palette turns the official artwork of the Steam game you are playing into ambient light colors for Home Assistant. It combines global color diversity with the positions of individual lights around your screen. Per-game brightness profiles let you tune every light independently.

## Features

- Detect the current game using a Home Assistant sensor that supplies its title; resolve the Steam App ID.
- Prefer Steam library hero artwork, then use alternative official Steam artwork where available.
- Configure any number of lights with X/Y coordinates from 0 to 100%.
- Balance global color families and local image colors; preview the result.
- Store brightness per game and light, defaulting to 100%; 0% means off in the example automation.
- Reuse downloaded images, known App IDs and calculated palettes; delete all saved data for one game together.
- Expose ready/idle/error states and dynamic light data to automations. Optional Layers integration preserves an underlying light layer.

## Installation

Home Assistant 2026.3 or later is the intended minimum (local integration icons); the exact minimum version has not yet been tested. Home Assistant OS works without a separate Docker service. You need internet access for previously unknown games, a sensor reporting the game title, and RGB-capable light entities.

### Manual installation or update

1. Extract the release archive.
2. Copy the entire `custom_components/steam_palette` directory to `/config/custom_components/steam_palette` (replace the old folder when updating).
3. Restart Home Assistant.
4. For a new installation, open **Settings → Devices & services → Add integration**, search for **Steam Palette**, and add it.
5. For an update, keep the existing integration entry and `.storage` intact. Lamp positions, sensors, profiles and cache are retained.

### HACS installation

Add `https://github.com/Progkaeppchen/ha-steam-palette` to **HACS → Custom repositories** with category **Integration**, download Steam Palette, restart Home Assistant and add the integration. If Steam Palette is already listed in HACS, you can find it directly using the search. Official catalog inclusion requires a separate review.

## Configuration

Open the integration's **Configure** dialog:
- Choose the current-game sensor (default: `sensor.steamos_device_current_app`).
- Add lights, select existing light entities, and enter their positions. X=0 is left, X=100 is right; Y=0 is top, Y=100 is bottom.
- Adjust color weighting:

| Position weighting | Behavior |
| --- | --- |
| 100% | Local colors only |
| 80% | Mostly local colors |
| 60% | Balanced; reserve accents (default) |
| 40% | Strong emphasis on distinct color families |
| 20% | Global color diversity takes priority |
| 0% | Maximum global color diversity |

At 60% or below, every eligible color family is reserved if enough lights are available. At higher weights, reservations are gradually reduced. The global palette contains at most six colors; image coverage, hue, brightness and spatial proximity are estimated heuristically. Steam images have different aspect ratios; positions are normalized to the actual selected image.

Example configuration (use your own entities and coordinates):

| Light | X | Y |
| --- | ---: | ---: |
| Top left | 20 | 20 |
| Top right | 80 | 20 |
| Bottom left | 10 | 90 |
| Right middle | 80 | 50 |
| Center | 50 | 50 |

### Brightness and game data

Start a game once. In **Manage game profiles**, select it and edit the per-light brightness, or reset all values to 100%. Editing the active game's brightness updates the color sensor without recalculating the palette. Adding a light gives it a default of 100% in existing profiles. There is no automatic brightness correction.

To remove a game, stop it, choose it under **Manage game profiles**, select **Delete all game data**, then confirm. Its cached artwork, preview, palette and brightness profile are removed. A later launch recreates them. No automatic age-based deletion is performed.

## Sensors and automation

Default entity IDs (adjust examples if your entity registry uses different IDs):

| Entity | Purpose |
| --- | --- |
| `sensor.steam_palette_game` | Game title and resolved App ID |
| `sensor.steam_palette_status` | Game lookup status |
| `sensor.steam_palette_artwork` | Selected artwork, source, dimensions and cache state |
| `sensor.steam_palette_colors` | Color calculation state; `ready` means values are available |

The colors sensor exposes `lamp_colors` (mapping keyed by light entity ID), `global_palette`, `preview_url`, `lamp_count`, `position_weight`, `palette_cached` and error details. Each light has position, RGB, HEX and `brightness_pct` among its attributes. Automation state values are stable English machine-readable values, independent of the UI language.

### Optional: Layers

Install [Layers](https://github.com/lukab-dev/ha-layers) separately. Copy [automation.yaml](automation.yaml) into an automation using the YAML editor. It dynamically loops over the configured lamps when the colors sensor is ready, sets the `steam_palette` layer (priority 50), and removes only that layer on idle/error with a 3-second transition. Brightness 0% uses an off layer. Adjust the priority relative to your own existing layers. If you remove a lamp while a game is running, clear its old layer before removing it or end the game first.

The integration does not operate lights itself and does not require Layers for color generation; you can also build a different automation from the sensor attributes.

### Dashboard

Copy [dashboard.yaml](dashboard.yaml) into a manual dashboard card to show the artwork preview and current light colors, including brightness. If the Markdown preview is not visible, open the URL from `preview_url` directly in a browser connected to Home Assistant and check the sensor state.

## Storage, privacy and limitations

- Brightness profiles are stored locally through Home Assistant Storage, one per integration entry.
- Artwork, lookup metadata, color results and previews are stored in `/config/www/steam_palette/`. Files served via `/local/` may be accessible without authentication. Do not put sensitive data in this directory.
- Previously unknown games require a title lookup and artwork downloads from Steam. The prior game title, App ID and cached files reduce repeated requests; changes to positions, weighting or artwork invalidate the palette cache.
- Games without available official Steam artwork may result in an error; the optional automation clears the overlay. This is artwork-based ambient lighting, not real-time screen capture.
- Steam artwork is downloaded on demand; no third-party game artwork is included in this repository. Steam and game artwork belong to their respective owners. This independent project is not affiliated with Valve, Steam, Home Assistant or Layers.

## License and development

MIT — see [LICENSE](LICENSE). The license covers the project material only to the extent rights are available, not third-party brands or downloaded artwork. The GitHub codeowner identifies the maintainer, not a human code author.

Local regression checks: `python -m pip install Pillow aiohttp PyYAML`, then `python -m unittest discover -s tests -v`. These isolated tests do not replace a live Home Assistant test. See [PUBLISHING.md](PUBLISHING.md) for release instructions.
