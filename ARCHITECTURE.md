# ElNino Autoloader architecture

This repository installs an offline homescreen app that mirrors a vendored
[ElNino](https://github.com/BreadJS/elnino) snapshot under `/elnino/` for PS5
firmware 14.00-14.42 and caches it whole via AppCache. It does not maintain its
own kernel exploit; ElNino is vendored as-is under `third_party/elnino`, with
only its local elfldr replaced (see below). The native installer shares
`third_party/ps5-webkit-remote-loader`'s installer helpers (AppCache staging,
homescreen shortcut creation, logging, SDK Docker recipe). This repository
provides `include/installer_config.h` for its app name, title ID, assets and
log prefix. Remote-loader has no dependency on this repository.
The installer provides a cache progress bar and automatically caches ElNino
without requiring user intervention.

## Runtime

The cached tree has three parts: the installer page itself, a stable pointer
page used as the homescreen shortcut's target, and the mirrored ElNino site
under `/elnino/`. All of it is pre-cached via HTML5 AppCache (`cache.appcache`)
and requested via standard relative URLs, so nothing needs the network once
installed.

ElNino's own `src/main.js` does the actual jailbreak: it detects firmware,
loads the matching offset/calibration files, runs the WebKit exploit and
native boot chain, and on success optionally hands off to Payload Manager NG
when loaded with `?auto=pldmgr` in the URL (see `post_jailbreak_handoff()` in
`src/post-jailbreak.js`). That query parameter is set only by this project's
own pointer page button, never by ElNino unconditionally. The handoff target is
the pinned Payload Manager NG v0.7.8 release asset
(`corgan2222/ps5-payload-manager`); `tools/sync_elnino_upstream.py` re-applies
that URL after every upstream sync. NG keeps the original Payload Manager's
process name, port (8084) and data directory, and self-updates.

ElNino's bundled `elfldr.elf` is replaced with this project's locally built,
patched `ps5-elfldr` (`third_party/ps5-elfldr`), which additionally accepts a
simple browser POST on port 9021, letting the pointer's handoff load
Payload Manager NG through elfldr without re-running the jailbreak chain.

The installation and dispatch flow is fully automated:

1. The installer page loads. On supported firmware (14.00-14.42), caching
   starts immediately without user intervention.
2. The server withholds `manifest="/cache.appcache"` only when the requesting
   firmware is unsupported, stopping AppCache before it begins. Supported
   firmwares are served with the attribute immediately.
3. The ElNino mirror is downloaded whole into AppCache.
4. Once the cache completes, the page checks the `__complete__` marker and
   calls `/install` to create the homescreen shortcut.
5. On subsequent launches from the homescreen, the pointer page
   (`/app/index.html`) shows a button that opens the cached `/elnino/index.html`
   with `?auto=pldmgr`, starting the jailbreak and then loading Payload
   Manager NG (fetched by elfldr, so the PS5 needs network for the handoff).

The server's only selection logic is deciding per request whether to include
the `manifest="/cache.appcache"` attribute on `/index.html`. It stores no
selection state in memory or C variables; `firmware_supported()` in
`src/http_server.c` is a pure firmware-range check (14.00-14.42).

## Build

- `make all`: build the local patched `elfldr.elf`, stage the installer page,
  stable pointer and the ElNino mirror; generate a compressed C registry and
  AppCache manifest; compile `installer.elf` with the PS5 SDK. The installer
  compiles remote-loader's `installer/common` sources; product-specific main
  loop and HTTP routing stay in this repository. Docker provides the SDK and
  libmicrohttpd from remote-loader's Docker recipe.
- `make dev`: serve the generated cache tree on `localhost:8123`.
- `make clean`: remove generated pages, registry and unversioned artifacts.

Initialize submodules recursively:

```sh
git submodule update --init --recursive
```

`build_release.sh` pins `BUILD_VERSION` once across Docker and HTML/cache
generation, then writes a versioned ELF artifact. GitHub Actions runs the same
script on `workflow_dispatch`.

## Offline installation

The installer serves on `127.0.0.1:18181` only. On supported firmware
(14.00-14.42), caching begins immediately without manual selection prompts.
The page displays AppCache download progress and calls `/install` once caching
completes (`cached`, `noupdate`, or `updateready`). The installer validates the
version marker before creating the homescreen shortcut. Cache errors leave the
installer running and offer a user-confirmed WebKit-data clear; the native
installer then reopens the browser to retry.

The cache layout is:

```text
/index.html                  installer/cache entry
/logo.svg                    installer logo asset
/cache.appcache              generated manifest
/app/index.html              stable homescreen pointer
/app/<version>/__complete__  version marker, last in CACHE
/elnino/index.html           locally mirrored ElNino entry page
/elnino/...                  ElNino scripts, firmware data, logo
/elnino/elfldr.elf           local patched elfldr, replacing ElNino's own copy
```

The pointer page shows a button that opens `/elnino/index.html?auto=pldmgr`
once the cache is confirmed complete. The installer serves the ElNino mirror
from the same origin because AppCache cannot directly cache the cross-origin
`https://breadjs.github.io/elnino/` URL. Partial cache downloads cannot start
the app. The HTTP server serves the mirrored files verbatim; it withholds the
installer's manifest attribute only when the requesting firmware is
unsupported, stopping AppCache before it begins.

`SIMULATE=1|2` and `tools/build_cache_corruption_test_elfs.sh` are available
for hardware testing of failed-cache repair.

## Upstream sync

`third_party/elnino` is a vendored snapshot of `BreadJS/elnino`, not a git
submodule, because AppCache needs the exact files served by the installer and
the mirror carries two local patches. `third_party/elnino/.upstream.json`
records the upstream repo, ref, commit SHA, commit date, firmware list and sync
time.

`tools/sync_elnino_upstream.py` (exposed as `make sync-elnino`,
`make sync-elnino-check`, `make sync-elnino-status`) refreshes the mirror from a
GitHub tarball for any branch, tag or commit SHA:

1. Read `src/firmware/supported.js` from the upstream snapshot to get the
   authoritative firmware list.
2. Re-apply the local AppCache patches that strip `?v=<timestamp>` query
   strings from `index.html` and `src/main.js`; failing to match aborts the
   sync rather than shipping an offline-broken mirror.
3. Replace `third_party/elnino` atomically (with rollback on failure) and write
   `.upstream.json`.
4. Update the firmware floor/ceiling and supported/unsupported test lists in
   the controlled fence files (`src/http_server.c`, installer and pointer
   pages, `tools/test_installer.js`, Makefile, docs and previews) when the
   upstream range changes.

The vendored copy follows upstream `main` (currently `aa34343`, firmware
14.00-14.42); upstream marks 14.42 as a probe placeholder while 14.40 is the
latest fully measured firmware. Running `make sync-elnino` follows main whenever
upstream adds firmware, extending the gates to any new version automatically
(pin a specific ref with `ELNINO_UPSTREAM_REF` only when a deliberate pin is
wanted). `.github/workflows/sync-elnino.yml` runs the check daily and on manual
dispatch, syncs and runs `node tools/test_installer.js` and
`python3 tools/test_sync_upstream.py`, then opens a PR. Setting the repository
variable `ELNINO_UPSTREAM_REF` pins scheduled runs to a chosen ref.

## Verification

`make test-native` runs remote-loader's common native helper tests on Linux
(or inside the SDK container). PS5 services are stubbed and all `/user`
filesystem operations are redirected into a temporary tree. The tests cover
installation and updates with two app configurations, embedded resources,
service errors, notifications, browser launch, foreground-user cleanup,
long-log truncation and raw DEFLATE. Native ELF compilation still uses the PS5
SDK.

`make test` runs `tools/test_installer.js`, which checks the installer's cache
events, the marker gate, immediate automatic caching on supported firmware,
that unsupported firmware (including firmware outside ElNino's 14.00-14.42
range) is gated and rejected, error handling, repair confirmation, the
pointer's launcher button, and that ElNino's own `main.js` gates the Payload
Manager NG handoff on an explicit `?auto=pldmgr` request rather than running it
unconditionally. `tools/test_sync_upstream.py` also asserts the handoff URL
stays pinned to Payload Manager NG across upstream syncs. `SIMULATE=1|2` builds and
`tools/build_cache_corruption_test_elfs.sh` cover failed-cache repair.

None of this can establish exploit reliability; that needs a PS5 hardware run.
