# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Credits
* Fixes by **Kris/songwufan**: 14.40/14.42 firmware support, offline Payload
  Manager NG handoff through `elfldr`'s `?uri=file://` endpoint, and the
  14.40+ firmware patch for Payload Manager NG v0.7.8. Attribution added to
  the browser titles, page credits/footers and the Payload Manager NG UI.

### Changed
* Synced vendored `BreadJS/elnino` to `8f31ebde` (docs-only: README firmware
  summary now lists 14.42 and 14.40). `amrly02/elnino-autoloader` `main`
  remains at v0.6 (`405de78`), already merged into this fork. No functional
  code changed, so the v0.6.2-fix installer ELF remains current.
* ElNino page title now reads `PS5 14.40 / 14.42 FontRanges native bootstrap`
  instead of upstream's outdated `14.22 / 14.23` (kept in place by the sync tool).
* Synced with `amrly02/elnino-autoloader` v0.6 (`405de78`): `main.js` now detects
  an already-jailbroken console (8084 running) and shows a 3-second handoff
  countdown. Upstream's `elfldr.elf` POST patch was **not** adopted: its binary
  only recognises firmware 14.20-14.23 (it removes ElNino's 14.40-14.42 branch),
  so the fork keeps ElNino's `d4d069d` elfldr and the proven offline
  `?uri=file:///data/elnino/pldmgr.elf` handoff.

### Added
* `tools/sync_elnino_upstream.py` plus `make sync-elnino`, `make sync-elnino-check`
  and `make sync-elnino-status` to mirror `BreadJS/elnino` on demand (any
  branch, tag or commit SHA), preserve the local AppCache patches, record the
  pinned upstream commit in `third_party/elnino/.upstream.json` and update all
  firmware gates automatically.
* `.github/workflows/sync-elnino.yml` for daily upstream checks, manual sync
  dispatch and pull requests with test verification.

### Dependencies
* Updated vendored ElNino to upstream `main`
  ([`3a15add`](https://github.com/BreadJS/elnino/tree/3a15add)), adding firmware
  14.40 and 14.42 support and the updated 14.42 offsets. 14.40 is the latest
  fully measured firmware; upstream currently marks 14.42 calibration as
  uncalibrated (`calibrated: false`).

### Changed
* Automatic post-jailbreak handoff now loads **Payload Manager NG** v0.7.8
  (`corgan2222/ps5-payload-manager`, `pldmgr-ng_v0.7.8.elf`) instead of the
  original Payload Manager v0.6.6. NG is a drop-in fork (same process name,
  port 8084 and data directory) that updates itself. The URL is re-applied by
  `tools/sync_elnino_upstream.py` on every upstream sync.
* Pointer page / installer copy now names Payload Manager NG.
* Unsupported-firmware messaging on the installer and homescreen-pointer pages
  now uses [ElNino](https://github.com/BreadJS/elnino) for firmware 14.00-14.42.
  Wobkot has been fully removed; ElNino is the only exploit chain.

## [v0.9.0] - 2026-12-07

### Dependencies
* Updated Wobkot to [`728f988`](https://github.com/ufm42/wobkot/tree/728f988)
  - Relapse now works fully offline.
* Updated [ps5-unified-autoloader](https://github.com/itsPLK/ps5-unified-autoloader) to v0.1.8
  - includes bundled [Payload Manager](https://github.com/itsPLK/ps5-payload-manager) v0.6.6
* Updated [ps5-elfldr](https://github.com/itsPLK/ps5-elfldr) to v0.28

### Changed
* Dropped the Poops payload; Wobkot Relapse is the only kernel exploit.

## [v0.8.4] - 2026-11-23

### Dependencies
* Updated Wobkot to [`452046e`](https://github.com/ufm42/wobkot/tree/452046e)
  - Added Relapse support for FW 3.00, 3.10, 3.20, 4.00, 4.02, 4.03, 4.50, and 4.51.

This expands supported firmware to **3.00–13.60**.

## [v0.8.3] - 2026-11-21

### Dependencies
* Updated Wobkot to [`8abe4a9`](https://github.com/ufm42/wobkot/tree/8abe4a9)
  - Updated offsets for FW 5.00, 5.02, 5.10, 5.50, 6.00, 6.02, and 6.50.

## [v0.8.2] - 2026-11-20

* Fixed FW 5.xx being rejected by the Wobkot adapter before exploitation.

### Dependencies
* Updated [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader)
  to commit [`073718c`](https://github.com/itsPLK/ps5-webkit-remote-loader/tree/073718c) (v0.3.1).

## [v0.8.1] - 2026-11-20

### Dependencies
* Updated Wobkot to [`38ad28e`](https://github.com/ufm42/wobkot/tree/38ad28e)
  - Added Relapse support for FW 5.00, 5.02, 5.10, and 5.50.
  - Updated offsets for FW 6.00, 6.02, 13.40, and 13.60.

This expands supported firmware to **5.00–13.60**.

## [v0.8.0] - 2026-11-20

* **Migrated to Wobkot**: Now uses [ufm42's Wobkot](https://github.com/ufm42/wobkot)
  base and Relapse implementation as the preferred exploit,
  with Poops used automatically as the fallback where appropriate.
  This expands supported firmware to **6.00–13.60**.

### Dependencies
* Updated [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader)
  to commit `2c87626`.

## [v0.7.1] - 2026-11-08

* **Fixed Poops stability**: A stability fix for Relapse in v0.7.0 was unintentionally affecting Poops, causing slower runs and more kernel panics.
* **Cleaned up Poops logging**: Poops now shows cleaner, less noisy output.

### Dependencies
* Updated [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader) to v0.2.2

## [v0.7.0] - 2026-11-06

Most of this release is changes in [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader), the shared base this project builds on. Main changes:

* **Switched Relapse to [notmaj0r](https://github.com/notmaj0r)'s [Lua implementation](https://github.com/notmaj0r/remote_lua_loader)**: Adapted to run through the remote loader's new Lua runtime (LuaK1t)
* **Fixed freezes/hangs during loading**: Resolved several causes of the loader hanging or freezing mid-load in the shared exploit runner.
* **Modular AppCache loading**: Replaced the monolithic single-file HTML bundle (with payloads inlined as base64) with a modular architecture staged into AppCache, cutting build artifact sizes substantially (`host.py` ~11.9MB → ~3.7MB, installer `.elf` ~3.9MB → ~2.1MB).
* **Automatic exploit selection**: Automatically selects the best exploit based on firmware version and network status:
  - **FW > 12.00 and FW <= 13.60**: Relapse (Poops does not support > 12.00)
  - **FW == 9.05**: Poops (Relapse does not support 9.05)
  - **Active network connection**: Relapse
  - **Offline (FW <= 12.00)**: Poops (works without active network connection)

### Dependencies
* Updated [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader) to v0.2.0
* Updated [ps5-unified-autoloader](https://github.com/itsPLK/ps5-unified-autoloader) to v0.1.7

## [v0.6.2] - 2026-10-28

- Updated [ps5-unified-autoloader](https://github.com/itsPLK/ps5-unified-autoloader) to v0.1.6
  - includes bundled [Payload Manager](https://github.com/itsPLK/ps5-payload-manager) v0.6.3
- Updated [ps5-elfldr](https://github.com/itsPLK/ps5-elfldr) to v0.27
- Updated [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader) to v0.1.2
  - Added Relapse support for FW 11.40 (credit: [@tidewell](https://github.com/tidewell), [@notmaj0r](https://github.com/notmaj0r))
## [v0.6.1] - 2026-10-08

* **9.05, 11.40 & 11.60**: Added missing offsets to fix Poops support.
  *(Note: Relapse remains unsupported on 9.05 and 11.40)*

## [v0.6.0] - 2026-10-07

### Unified Architecture & Upstream Remote Loader Base
* **Single Shared Base**: WebKit Autoloader is now built on top of [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader), unifying the userland exploit runner, ROP primitives, and payload pipeline across both Poops and Relapse.
* **Developer Iteration & Contributions**: Developers looking to experiment with, test, or improve Poops or Relapse can now do so easily in [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader) by loading payloads over the network (port 9027). Any improvements made in that repo can be contributed upstream to directly benefit both projects.

### Dropped umtx2 (FW <= 5.50)
* **Dropped Legacy umtx2 Support**: Support for firmwares 1.00–5.50 via umtx2 has been dropped in this release. That path was not receiving updates and was blocking development and architectural changes.
* **Future Lower Firmware Support**: Support for lower firmwares may be added back in the future if it is added to [ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader). Contributions to bring lower firmware support to the new unified base are welcome!

### Exploit & Stability Improvements
* **Relapse Stability**: Stability and reliability improvements for the Relapse chain.

---
For changelogs of previous releases, see [GitHub Releases](https://github.com/itsPLK/ps5-webkit-autoloader/releases).

