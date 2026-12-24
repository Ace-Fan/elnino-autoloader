#!/usr/bin/env python3
"""Offline checks for tools/sync_elnino_upstream.py helpers.

Run with: python3 tools/test_sync_upstream.py
"""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "sync_elnino_upstream", ROOT / "tools" / "sync_elnino_upstream.py"
)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class SupportedFirmwareTests(unittest.TestCase):
    def test_parses_supported_list(self):
        files = {
            "src/firmware/supported.js": (
                b"const SUPPORTED_FIRMWARES = ['14.00', '14.10', '14.22', '14.40', '14.42'];\n"
            )
        }
        fws = sync.parse_supported_firmwares(files)
        self.assertEqual(fws, ["14.00", "14.10", "14.22", "14.40", "14.42"])

    def test_missing_file_raises(self):
        with self.assertRaises(sync.SyncError):
            sync.parse_supported_firmwares({})

    def test_missing_list_raises(self):
        with self.assertRaises(sync.SyncError):
            sync.parse_supported_firmwares({"src/firmware/supported.js": b"const X = [];"})

    def test_rejects_malformed_version(self):
        with self.assertRaises(sync.SyncError):
            sync.parse_supported_firmwares(
                {"src/firmware/supported.js": b"const SUPPORTED_FIRMWARES = ['14.4'];"}
            )


UPSTREAM_AUTOLOAD = (
    "  // Chain is done and elfldr is up on 127.0.0.1:9021. Auto-load the Payload\r\n"
    "  // Manager the same way the working button does: a TOP-LEVEL NAVIGATION to\r\n"
    "  try {\r\n"
    "    const pmUrl = 'https://raw.githubusercontent.com/BreadJS/elnino/main/payloads/pldmgr_v0.6.6.elf';\r\n"
    "    const dest = 'http://127.0.0.1:9021/?uri=' + encodeURIComponent(pmUrl);\r\n"
    "    logger.info('=== Jailbreak complete — loading PS5 Payload Manager v0.6.6 now… ===');\r\n"
    "    setTimeout(() => { try { window.location.href = dest; } catch (e) {} }, 3000);\r\n"
    "  } catch (e) {\r\n"
    "    logger.error(`pldmgr autoload: ${(e && e.message) || e}`);\r\n"
    "  }\r\n"
)


class LocalPatchTests(unittest.TestCase):
    def test_strips_cache_busting_query_strings(self):
        files = {
            "index.html": (
                b"const cacheBust = '?v=' + Date.now();\n"
                b"script.src = src + cacheBust;\n"
            ),
            "src/main.js": (
                b"const CACHE_TAG = String(Date.now());\n"
                b"script.src = src.includes('?') ? src : `${src}?v=${CACHE_TAG}`;\n"
                + UPSTREAM_AUTOLOAD.encode()
            ),
        }
        sync.apply_local_patches(files)
        self.assertEqual(files["index.html"].decode(), "script.src = src;\n")
        main_js = files["src/main.js"].decode()
        self.assertTrue(main_js.startswith("const CACHE_TAG = '';\nscript.src = src;\n"))
        self.assertIn("await load_script('src/post-jailbreak.js');", main_js)
        self.assertIn("await post_jailbreak_handoff();", main_js)
        self.assertNotIn("pldmgr_v0.6.6.elf", main_js)
        self.assertNotIn("window.location.href", main_js)
        handoff = files["src/post-jailbreak.js"].decode()
        self.assertIn("const HANDOFF_URI = '" + sync.PAYLOAD_MANAGER_HANDOFF_URI + "';", handoff)
        self.assertIn("?uri=", handoff)

    def test_updates_page_title_to_supported_firmware(self):
        files = {
            "index.html": (
                "<title>ElNino — PS5 14.22 / 14.23 FontRanges native bootstrap</title>\n"
                "script.src = src;\n"
            ).encode("utf-8"),
            "src/main.js": (
                b"const CACHE_TAG = '';\nscript.src = src;\n" + UPSTREAM_AUTOLOAD.encode()
            ),
        }
        sync.apply_local_patches(files)
        html = files["index.html"].decode()
        self.assertIn(
            "<title>ElNino — PS5 14.40 / 14.42 FontRanges native bootstrap</title>", html
        )
        self.assertNotIn("14.22 / 14.23", html)

    def test_handles_real_upstream_indentation(self):
        files = {
            "index.html": (
                b"        const cacheBust = '?v=' + Date.now();\n"
                b"        function load(src) {\n"
                b"          script.src = src + cacheBust;\n"
                b"        }\n"
            ),
            "src/main.js": (
                b"const CACHE_TAG = String(Date.now());\n"
                b"    script.src = src.includes('?') ? src : `${src}?v=${CACHE_TAG}`;\n"
                + UPSTREAM_AUTOLOAD.encode()
            ),
        }
        sync.apply_local_patches(files)
        self.assertEqual(
            files["index.html"].decode(),
            "        function load(src) {\n          script.src = src;\n        }\n",
        )
        main_js = files["src/main.js"].decode()
        self.assertTrue(main_js.startswith("const CACHE_TAG = '';\n    script.src = src;\n"))
        self.assertIn("await post_jailbreak_handoff();", main_js)

    def test_patch_is_idempotent(self):
        files = {
            "index.html": b"script.src = src;\n",
            "src/main.js": (
                b"const CACHE_TAG = '';\n    script.src = src;\n"
                + UPSTREAM_AUTOLOAD.encode()
            ),
        }
        sync.apply_local_patches(files)
        sync.apply_local_patches(files)
        self.assertIn(b"script.src = src;", files["index.html"])
        main_js = files["src/main.js"].decode()
        self.assertEqual(main_js.count("post_jailbreak_handoff()"), 1)
        self.assertEqual(main_js.count("post-jailbreak.js"), 1)

    def test_missing_autoload_target_aborts(self):
        files = {
            "index.html": b"script.src = src;\n",
            "src/main.js": b"const CACHE_TAG = '';\n    script.src = src;\n",
        }
        with self.assertRaises(sync.SyncError):
            sync.apply_local_patches(files)

    def test_unexpected_upstream_change_aborts(self):
        files = {
            "index.html": b"script.src = buildUrl(src, Date.now());\n",
            "src/main.js": b"const CACHE_TAG = String(Date.now());",
        }
        with self.assertRaises(sync.SyncError):
            sync.apply_local_patches(files)

    def test_missing_patched_file_aborts(self):
        with self.assertRaises(sync.SyncError):
            sync.apply_local_patches({"index.html": b"script.src = src;"})


class FirmwareFenceTests(unittest.TestCase):
    def test_next_unsupported_version(self):
        self.assertEqual(sync.next_unsupported_fw("14.42"), "14.50")
        self.assertEqual(sync.next_unsupported_fw("14.40"), "14.50")
        self.assertEqual(sync.next_unsupported_fw("14.50"), "14.60")
        self.assertEqual(sync.next_unsupported_fw("14.23"), "14.30")
        self.assertEqual(sync.next_unsupported_fw("14.90"), "15.00")

    def test_literal(self):
        self.assertEqual(
            sync.firmware_list_literal(["14.00", "14.40"]), "['14.00', '14.40']"
        )


if __name__ == "__main__":
    unittest.main()
