#!/usr/bin/env python3
"""Sync the vendored ElNino mirror with upstream BreadJS/elnino.

The autoloader caches ElNino offline, so upstream updates must be mirrored into
third_party/elnino and the autoloader's own firmware gates must follow the
upstream firmware list. This tool does both in one repeatable step.

Usage:
    python3 tools/sync_elnino_upstream.py status
    python3 tools/sync_elnino_upstream.py check [--json]
    python3 tools/sync_elnino_upstream.py sync [--ref main|c326be5|...] [--dry-run]

Local patches (AppCache-safe script URLs) are re-applied on every sync. If an
upstream change makes a patch inapplicable, the sync aborts instead of silently
shipping a mirror that breaks offline caching.
"""

import argparse
import datetime as dt
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = REPO_ROOT / "third_party" / "elnino"
META_FILE = VENDOR_DIR / ".upstream.json"
DEFAULT_REPO = "BreadJS/elnino"
DEFAULT_REF = "main"
DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_CODELOAD_BASE = "https://codeload.github.com"

EXCLUDED_TOP_DIRS = {".git", "payloads"}
EXCLUDED_FILE_PREFIXES = (".git",)
SYNCED_META = ".upstream.json"

# Cache-busting query strings (?v=<timestamp>) make the browser request URLs
# that do not match the AppCache manifest entries, breaking offline launches.
# These patches normalize ElNino's script loads to stable relative URLs.
# Payload Manager NG (drop-in fork of the original Payload Manager: same
# process name, port 8084 and data directory, self-updating). Pinned to a
# release asset that is served uncompressed with a real Content-Length, which
# elfldr's sceHttp fetcher requires.
PAYLOAD_MANAGER_NG_VERSION = "v0.7.8"
PAYLOAD_MANAGER_NG_URL = (
    "https://github.com/corgan2222/ps5-payload-manager/releases/download/"
    + PAYLOAD_MANAGER_NG_VERSION
    + "/pldmgr-ng_"
    + PAYLOAD_MANAGER_NG_VERSION
    + ".elf"
)

# Offline handoff target: the installer stages the firmware-patched Payload
# Manager v0.6.6 ELF (the exact binary the upstream hosted ElNino page loads)
# at /data/elnino/pldmgr.elf. After a successful jailbreak the chain hands off
# to elfldr's ?uri=file:// endpoint so the console needs no network. The
# 2.8 MB Manager fits the WebKit heap left after the chain; the 3.7 MB NG
# binary triggered "not enough memory" spawn failures on 14.40+.
PAYLOAD_MANAGER_HANDOFF_URI = "file:///data/elnino/pldmgr.elf"

LOCAL_PATCHES = {
    "index.html": [
        ("const cacheBust = '?v=' + Date.now();", None),
        ("script.src = src + cacheBust;", "script.src = src;"),
    ],
    "src/main.js": [
        ("const CACHE_TAG = String(Date.now());", "const CACHE_TAG = '';"),
        ("script.src = src.includes('?') ? src : `${src}?v=${CACHE_TAG}`;", "script.src = src;"),
    ],
}

# Regex patches applied after LOCAL_PATCHES: (pattern, replacement, required).
# Required patches fail the sync when upstream no longer matches, so a moved
# autoload target can never silently fall back to the original Payload Manager.
POST_JAILBREAK_JS = """// Offline Payload Manager handoff after a successful jailbreak.
//
// The installer staged the firmware-patched Payload Manager NG at
// /data/elnino/pldmgr.elf. Once the chain finishes, elfldr listens on
// 127.0.0.1:9021 and its ?uri= endpoint reads local files (file:/...), so this
// handoff needs no network at all. (The upstream v0.6 elfldr POST patch drops
// firmware 14.40/14.42 support, so we keep ElNino's elfldr and the file URI.)
const HANDOFF_URI = '%(uri)s';
const ELFLDR_START_DELAY_MS = 500;

function sleep_ms(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function post_jailbreak_handoff() {
  logger.info('Waiting for elfldr, then loading the staged Payload Manager...');
  await sleep_ms(ELFLDR_START_DELAY_MS);
  const dest = 'http://127.0.0.1:9021/?uri=' + encodeURIComponent(HANDOFF_URI);
  logger.info('Payload Manager (offline handoff): ' + dest);
  try {
    window.location.href = dest;
  } catch (error) {
    logger.error('elfldr handoff failed: ' + (error && error.message ? error.message : error));
  }
}
""" % {"uri": PAYLOAD_MANAGER_HANDOFF_URI}

# Files injected into the vendored snapshot after upstream files are patched.
EXTRA_FILES = {
    "src/post-jailbreak.js": POST_JAILBREAK_JS,
}

LOCAL_REGEX_PATCHES = {
    "index.html": [
        (
            r"<title>ElNino[^<]*</title>",
            "<title>ElNino — PS5 14.40 / 14.42 FontRanges native bootstrap</title>",
            False,
        ),
    ],
    "src/main.js": [
        (
            r"  // Chain is done and elfldr is up[\s\S]*?logger\.error\(`pldmgr autoload: \$\{\(e && e\.message\) \|\| e\}`\);\r?\n  \}\r?\n",
            "  // Chain is done and elfldr is listening on 127.0.0.1:9021. Hand off to\r\n"
            "  // the staged pldmgr offline through elfldr's ?uri=file:// endpoint.\r\n"
            "  await load_script('src/post-jailbreak.js');\r\n"
            "  await post_jailbreak_handoff();\r\n",
            True,
        ),
    ],
}

# Files whose firmware ranges / lists are kept in lockstep with upstream.
FENCE_FILES = [
    "Makefile",
    "src/http_server.c",
    "frontend/installer-page/index.html",
    "frontend/pointer/index.html",
    "tools/test_installer.js",
    "README.md",
    "ARCHITECTURE.md",
    "previews/installer-preview.html",
    "previews/elnino-preview.html",
    "previews/launcher-preview.html",
    "redesign/launcher-page-preview.html",
    "redesign/elnino-page-preview.html",
    "redesign/launcher-page.html",
    "redesign/installer-page.html",
]


class SyncError(RuntimeError):
    pass


def http_get(url, token=None, timeout=30):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "elnino-autoloader-sync"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or attempt == 2:
                raise SyncError("HTTP {} for {}".format(exc.code, url)) from exc
            last_error = exc
        except urllib.error.URLError as exc:
            last_error = exc
            if attempt == 2:
                raise SyncError("cannot reach {}: {}".format(url, exc.reason)) from exc
        time.sleep(0.5 * (attempt + 1))
    raise SyncError("cannot reach {}: {}".format(url, last_error))


def upstream_commit(repo, ref, api_base, token):
    url = "{}/repos/{}/commits/{}".format(api_base.rstrip("/"), repo, ref)
    data = json.loads(http_get(url, token=token).decode("utf-8"))
    commit = data.get("commit", {})
    return {
        "sha": data.get("sha", ""),
        "committed_at": commit.get("committer", {}).get("date") or commit.get("author", {}).get("date", ""),
        "message": (commit.get("message") or "").splitlines()[0] if commit.get("message") else "",
    }


def download_tree(repo, sha, codeload_base, token):
    url = "{}/{}/tar.gz/{}".format(codeload_base.rstrip("/"), repo, sha)
    return http_get(url, token=token, timeout=120)


def extract_tree(archive_bytes):
    """Return {relative_path: bytes} for the top-level tree of a GitHub tarball."""
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as tar:
        for member in tar.getmembers():
            if not (member.isfile() or member.isdir()):
                continue
            parts = Path(member.name).parts
            if len(parts) < 2:
                continue
            rel = Path(*parts[1:])
            rel_str = rel.as_posix()
            if any(part in EXCLUDED_TOP_DIRS for part in rel.parts[:1]):
                continue
            if any(part.startswith(EXCLUDED_FILE_PREFIXES) for part in rel.parts):
                continue
            if rel_str == SYNCED_META:
                continue
            if member.isfile():
                extracted = tar.extractfile(member)
                files[rel_str] = extracted.read() if extracted else b""
    return files


def parse_supported_firmwares(files):
    src = files.get("src/firmware/supported.js")
    if src is None:
        raise SyncError("upstream has no src/firmware/supported.js")
    text = src.decode("utf-8")
    match = re.search(r"SUPPORTED_FIRMWARES\s*=\s*\[([^\]]*)\]", text)
    if not match:
        raise SyncError("cannot parse SUPPORTED_FIRMWARES from upstream supported.js")
    fws = re.findall(r"'(\d+\.\d+)'|\"(\d+\.\d+)\"", match.group(1))
    versions = sorted({a or b for a, b in fws})
    if not versions:
        raise SyncError("upstream SUPPORTED_FIRMWARES is empty")
    for fw in versions:
        major, minor = fw.split(".")
        if not (major.isdigit() and minor.isdigit() and len(minor) == 2):
            raise SyncError("unexpected firmware version format: " + fw)
    return versions


def apply_local_patches(files):
    for rel, replacements in LOCAL_PATCHES.items():
        if rel not in files:
            raise SyncError("upstream is missing patched file: " + rel)
        text = files[rel].decode("utf-8")
        for old, new in replacements:
            if new is None:
                if old in text:
                    # Drop the whole statement line, including its indentation.
                    text = re.sub(r"[ \t]*" + re.escape(old) + r"[ \t]*\n", "", text, count=1)
            elif old in text:
                text = text.replace(old, new, 1)
            elif new not in text:
                raise SyncError(
                    "local AppCache patch no longer applies to " + rel
                    + ": expected " + old.strip()[:80]
                )
            # Upstream already ships the normalized form when new is present.
        for pattern, replacement, required in LOCAL_REGEX_PATCHES.get(rel, []):
            text, count = re.subn(pattern, lambda _m, r=replacement: r, text, count=1)
            if required and count == 0 and replacement not in text:
                raise SyncError(
                    "local autoload patch no longer applies to " + rel
                    + ": pattern " + pattern[:80]
                )
        files[rel] = text.encode("utf-8")
    for rel, content in sorted(EXTRA_FILES.items()):
        files[rel] = content.encode("utf-8")


def current_fence_range():
    match = re.search(
        r"return fw >= (\d+\.\d+)f && fw <= (\d+\.\d+)f;",
        (REPO_ROOT / "src/http_server.c").read_text(encoding="utf-8"),
    )
    if not match:
        raise SyncError("cannot read current firmware range from src/http_server.c")
    return match.group(1), match.group(2)


def next_unsupported_fw(max_fw):
    """Next firmware line above the highest supported one (decimal XX labels)."""
    major, minor = max_fw.split(".")
    next_tens = int(minor) // 10 + 1
    if next_tens >= 10:
        return "{}.00".format(int(major) + 1)
    return "{}.{}0".format(int(major), next_tens)


def firmware_list_literal(fws):
    return "[" + ", ".join("'" + fw + "'" for fw in fws) + "]"


def update_firmware_fences(old_min, old_max, new_min, new_max, fws):
    """Update every controlled firmware gate to match the upstream list."""
    if (old_min, old_max) == (new_min, new_max):
        return []
    next_bad = next_unsupported_fw(new_max)
    previous_bad = next_unsupported_fw(old_max)
    fw_list_re = re.compile(r"\['14\.\d{2}'(?:, '14\.\d{2}')+\]")
    literal = firmware_list_literal(fws)
    changed = []
    for rel in FENCE_FILES:
        path = REPO_ROOT / rel
        if not path.is_file():
            continue
        original = path.read_text(encoding="utf-8")
        text = original
        # Numeric gates (C and HTML/JS).
        text = text.replace(
            "fw >= {}f && fw <= {}f".format(old_min, old_max),
            "fw >= {}f && fw <= {}f".format(new_min, new_max),
        )
        text = text.replace(
            "fwNum >= {} && fwNum <= {}".format(old_min, old_max),
            "fwNum >= {} && fwNum <= {}".format(new_min, new_max),
        )
        # Catch variant expressions such as parseFloat(match[1]) >= ... <= ...
        text = re.sub(
            r"(>= " + re.escape(old_min) + r" && [^\n]*?<= )" + re.escape(old_max),
            r"\g<1>" + new_max,
            text,
        )
        text = text.replace(
            "{} through {}".format(old_min, old_max),
            "{} through {}".format(new_min, new_max),
        )
        # Display strings.
        for sep in ("-", " - ", "&ndash;"):
            text = text.replace(old_min + sep + old_max, new_min + sep + new_max)
        # Explicit firmware arrays (tests and redesign preview).
        if rel in ("tools/test_installer.js", "redesign/installer-page.html"):
            text = fw_list_re.sub(literal, text)
        # Unsupported boundary used in tests.
        if rel == "tools/test_installer.js":
            text = text.replace("'{}'".format(previous_bad), "'{}'".format(next_bad))
        if text != original:
            path.write_text(text, encoding="utf-8")
            changed.append(rel)
    return changed


def load_meta():
    if not META_FILE.is_file():
        return None
    try:
        return json.loads(META_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_vendor(files, meta):
    if not VENDOR_DIR.is_dir():
        raise SyncError("missing vendored directory: " + str(VENDOR_DIR))
    backup = Path(tempfile.mkdtemp(prefix="elnino-vendor-backup-"))
    try:
        shutil.copytree(VENDOR_DIR, backup / "elnino")
        # Remove everything except the directory itself, then restore from staging.
        for child in list(VENDOR_DIR.iterdir()):
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
        for rel, data in sorted(files.items()):
            dest = VENDOR_DIR / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        (VENDOR_DIR / SYNCED_META).write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    except Exception:
        shutil.rmtree(VENDOR_DIR)
        shutil.copytree(backup / "elnino", VENDOR_DIR)
        raise
    finally:
        shutil.rmtree(backup, ignore_errors=True)


def cmd_status(args):
    meta = load_meta()
    if not meta:
        print("No upstream metadata at {}".format(META_FILE))
        return 1
    print("Upstream:      {}".format(meta.get("repo")))
    print("Ref:           {}".format(meta.get("ref")))
    print("Commit:        {}".format(meta.get("sha")))
    print("Committed:     {}".format(meta.get("committed_at")))
    print("Synced:        {}".format(meta.get("synced_at")))
    print("Firmwares:     {}".format(", ".join(meta.get("firmwares", []))))
    if meta.get("commit_message"):
        print("Upstream note: {}".format(meta["commit_message"]))
    return 0


def cmd_check(args):
    meta = load_meta()
    commit = upstream_commit(args.repo, args.ref, args.api_base, args.token)
    current = meta.get("sha") if meta else None
    status = "up-to-date" if current == commit["sha"] else "update-available"
    result = {
        "status": status,
        "repo": args.repo,
        "ref": args.ref,
        "latest_sha": commit["sha"],
        "local_sha": current,
        "committed_at": commit["committed_at"],
        "message": commit["message"],
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print("Upstream {}:{} @ {}".format(args.repo, args.ref, commit["sha"][:12]))
        print("Local vendored: {}".format(current[:12] if current else "none"))
        print("Status:         {}".format(status))
        if commit["message"]:
            print("Latest commit:  {}".format(commit["message"]))
    return 0


def cmd_sync(args):
    old_min, old_max = current_fence_range()
    commit = upstream_commit(args.repo, args.ref, args.api_base, args.token)
    archive = download_tree(args.repo, commit["sha"], args.codeload_base, args.token)
    files = extract_tree(archive)
    fws = parse_supported_firmwares(files)
    apply_local_patches(files)
    new_min, new_max = fws[0], fws[-1]
    meta = {
        "repo": args.repo,
        "ref": args.ref,
        "sha": commit["sha"],
        "committed_at": commit["committed_at"],
        "commit_message": commit["message"],
        "synced_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "firmwares": fws,
        "supported_range": "{}-{}".format(new_min, new_max),
        "local_patches": sorted(set(LOCAL_PATCHES) | set(EXTRA_FILES)),
    }
    if args.dry_run:
        print("Would sync {}@{} ({} files)".format(args.repo, commit["sha"][:12], len(files)))
        print("Firmwares: {} (current gates {}-{})".format(", ".join(fws), old_min, old_max))
        if not args.no_update_firmware_range and (old_min, old_max) != (new_min, new_max):
            print("Would update firmware fences from {}-{} to {}-{}".format(old_min, old_max, new_min, new_max))
        return 0
    write_vendor(files, meta)
    fence_changes = []
    if not args.no_update_firmware_range:
        fence_changes = update_firmware_fences(old_min, old_max, new_min, new_max, fws)
    print("Synced {}@{} -> {}".format(args.repo, commit["sha"][:12], VENDOR_DIR))
    print("Firmwares: {}".format(", ".join(fws)))
    print("Local AppCache patches applied: {}".format(", ".join(sorted(LOCAL_PATCHES))))
    if fence_changes:
        print("Updated firmware gates ({}): {}".format(len(fence_changes), ", ".join(fence_changes)))
    else:
        print("Firmware gates already match {}-{}".format(new_min, new_max))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.environ.get("ELNINO_UPSTREAM_REPO", DEFAULT_REPO))
    parser.add_argument("--api-base", default=os.environ.get("GITHUB_API_BASE", DEFAULT_API_BASE))
    parser.add_argument("--codeload-base", default=os.environ.get("GITHUB_CODELOAD_BASE", DEFAULT_CODELOAD_BASE))
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="show the pinned upstream snapshot")

    check = sub.add_parser("check", help="compare the pinned snapshot with upstream")
    check.add_argument("--ref", default=DEFAULT_REF)
    check.add_argument("--json", action="store_true")
    check.set_defaults(func=cmd_check)

    sync = sub.add_parser("sync", help="mirror upstream into third_party/elnino")
    sync.add_argument("--ref", default=DEFAULT_REF, help="branch, tag or commit SHA (default: main)")
    sync.add_argument("--dry-run", action="store_true")
    sync.add_argument("--no-update-firmware-range", action="store_true")
    sync.set_defaults(func=cmd_sync)

    args = parser.parse_args()
    try:
        if args.command == "status":
            return cmd_status(args)
        return args.func(args)
    except SyncError as exc:
        print("sync error: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
