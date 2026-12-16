# Changelog

## 1.0.0 — First stable release
- Candidate 0.9.0 passed the maintainer’s Home Assistant acceptance tests.
- Finalize public-facing documentation and release metadata for Steam Palette.
- Runtime logic, entity IDs, profiles, cache, automations and icons remain unchanged from 0.9.0.
- Official HACS/Hassfest validation and catalog review are separate from local tests.

## 0.9.0 — HACS preparation (pre-release)
- Complete English and German configuration dialogs, including explicit menu labels.
- Original multicolor integration icon (256 and 512 px), bundled in the local brand folder.
- HACS manifest, repository layout, validation workflows and regression checks.
- Bilingual installation and configuration instructions, unchanged example automation and dashboard.
- No changes to color calculations, caching, profiles, sensor IDs or Layers automation.
- GitHub repository metadata and MIT license prepared; publication and external validation are pending.

## 0.6.0
- Persistent palette cache keyed by artwork, lamp configuration, weighting and algorithm version.
- Resolve previously encountered games from saved profiles.
- Combined deletion of artwork, preview, palette and brightness profile; stop the game first.

## 0.5.2
- Per-game brightness profiles with a default of 100% for new games and lights.
- Live brightness updates and explicit menu labels.
- Three-second Layers transitions on apply and clear.

## 0.4.3
- Steam Store metadata fallback for official artwork with hashed CDN URLs.

## 0.4.2
- Diversity-aware assignment of color families and spatial color matching.
