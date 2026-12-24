# ElNino eymenhuda's Fork Autoloader

An offline homescreen autoloader for PS5 firmware **14.00 - 14.42**, combining:

- **[ElNino](https://github.com/BreadJS/elnino)** (eymenhuda's fork) as the WebKit + kernel exploit chain, and
- **[ps5-webkit-autoloader](https://github.com/itsPLK/ps5-webkit-autoloader)** installer/AppCache framework.

The ElNino page is embedded in the installer ELF, cached by the PS5 browser (AppCache), and added to the homescreen as **ElNino eymenhuda's Fork**. Launching it runs the whole ElNino jailbreak from local cache, with no PC, DNS or web server.

## Install

1. Download `elnino-autoloader-installer.elf` from the [elnino-v1.0.0 release](https://github.com/eymenhuda/elnino-autoloader/releases/tag/elnino-v1.0.0).
2. Send it to the PS5 with elfldr / Payload Manager (while already jailbroken).
3. The browser opens and caches the ElNino page; the **ElNino Autoloader** app is installed and the installer exits.
4. Reboot once, then launch **ElNino eymenhuda's Fork** from the homescreen.

## Payloads

After the ElNino chain finishes and elfldr is listening on `127.0.0.1:9021`, the page hands off to the bundled **ps5-unified-autoloader** ELF, which:

- looks for `ps5_autoloader/autoload.txt` on a USB drive (`/mnt/usb0`-`/mnt/usb7`) or in `/data`, and loads the listed payloads (same format as the upstream projects; `@sync` and `!<ms>` supported), or
- starts the embedded **Payload Manager** when no `autoload.txt` is found.

The ElNino chain itself is fully offline. The handoff ELF is fetched by elfldr from `raw.githubusercontent.com/eymenhuda/elnino-autoloader/main/payloads/autoload.elf`, so internet is needed for that last step (GitHub Pages gzips ELFs, which elfldr cannot read; raw.githubusercontent.com serves it uncompressed).

Diagnostics (append to the library URL if needed): `?noautoload=1` stops after the jailbreak, `?autoloaddelay=<ms>` changes the 3 s wait, `?autoload=<url>` overrides the payload ELF URL.

## Build

GitHub Actions (`.github/workflows/build.yml`) builds `installer.elf` with the PS5 payload SDK Docker image on every push to `main` and uploads it to the `elnino-v1.0.0` release. No local Docker is required.

## Credits

- **BreadJS, Ascend, GK1899** - ElNino
- **itsPLK** - ps5-webkit-autoloader, ps5-unified-autoloader, ps5-elfldr
- **ufm42, soniciso1, john-tornblom** and contributors - upstream WebKit/Relapse/SDK work
- **eymenhuda** - ElNino fork and this autoloader integration

## License

GPL-3.0 (inherited from ps5-webkit-autoloader).
