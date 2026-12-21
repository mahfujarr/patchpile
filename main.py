# ---------------------------------------------------------
# Copyright (C) 2026 krvstek (Original Author)
# Copyright (C) 2026 The uni-apks Contributors (Modifications)
# 
# DO NOT REMOVE OR ALTER THIS COPYRIGHT HEADER.
# This file is part of uni-apks.
# Canonical source: https://github.com/krvstek/uni-apks
#
# Licensed under the GNU GPLv3. You may modify this file,
# but you MUST keep this original copyright notice intact
# and prominently state any changes made.
# See the AUTHORS file in the root directory for details.
# ---------------------------------------------------------

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
from copy import replace
from pathlib import Path

from src.core.builder import run_build
from src.core.config import BUILD_DIR, CONFIG_PATH, TEMP_DIR, VALID_ARCHES, AppEntry, Config, load_config
from src.core.logger import abort, epr, mark_interrupted, pr
from src.core.network import NetworkManager

_shutting_down = False


def _load_dotenv(path: Path = Path(".env")) -> None:
    if not path.is_file():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, _, value = line.partition("=")
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip('"\'')

def _require_java(min_version: int = 21) -> None:
    if not shutil.which("java"):
        abort(f"Java not found. Please install Java {min_version} or higher")

    result = subprocess.run(["java", "-version"], capture_output=True, text=True)
    combined = (result.stderr or "") + (result.stdout or "")
    match = re.search(r'version "(\d+)', combined)
    if not match:
        abort("Could not determine Java version")

    version = int(match.group(1))
    if version < min_version:
        abort(f"Java {version} found, but Java {min_version}+ is required")

def _select_entries(entries: list[AppEntry], targets: list[str], brands: list[str], arch: str | None, dpi: str | None, listing: bool) -> list[AppEntry]:
    wanted_brands = {brand.casefold() for brand in brands}
    missing = wanted_brands - {name.casefold() for e in entries for name in (e.brand, e.group) if name}
    if missing:
        abort(f"Unknown brand(s): {', '.join(sorted(missing))}. Run --list to see available brands.")
    if wanted_brands:
        entries = [e for e in entries if e.brand.casefold() in wanted_brands or e.group.casefold() in wanted_brands]
    if targets:
        by_name = {e.table: e for e in entries}
        missing = set(targets) - by_name.keys()
        if missing:
            abort(f"Unknown target(s) for this selection: {', '.join(sorted(missing))}. Run --list to see available targets.")
        entries = [by_name[name] for name in dict.fromkeys(targets)]
        if not listing and (disabled := [e.table for e in entries if not e.enabled]):
            abort(f"Disabled target(s): {', '.join(disabled)}")
    if not listing:
        entries = [e for e in entries if e.enabled]
        if not entries:
            abort("No enabled apps match this selection")
    return [replace(e, arch=arch or e.arch, dpi=dpi or e.dpi) for e in entries]

def _list_entries(entries: list[AppEntry]) -> None:
    rows = [("Target", "Group", "Brand", "Version", "Arch", "DPI", "Status")]
    rows.extend((e.table, e.group or "-", e.brand, e.version, e.arch, e.dpi or "default", "enabled" if e.enabled else "disabled") for e in entries)
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    for row in rows:
        print("  ".join(value.ljust(width) for value, width in zip(row, widths, strict=True)).rstrip())

def _build(entries: list[AppEntry], main_cfg: Config) -> int:
    _require_java()
    pr(f"Loaded config '{CONFIG_PATH}'")
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    for cl in TEMP_DIR.glob("*/changelog.md"):
        cl.write_text("", encoding="utf-8")

    Path("build.md").write_text("", encoding="utf-8")
    with NetworkManager(download_parts=main_cfg.download_parts) as net:
        success = run_build(entries, main_cfg, net)
    return 0 if success else 1

def _clear() -> int:
    cleaned = False
    for directory in (TEMP_DIR, BUILD_DIR):
        if directory.exists():
            shutil.rmtree(directory)
            cleaned = True

    if (build_md := Path("build.md")).exists():
        build_md.unlink()
        cleaned = True

    pr("Cleaned successfully" if cleaned else "Already clean")
    return 0

def _sigint_handler(sig: int, frame: object) -> None:
    global _shutting_down
    if _shutting_down:
        return

    _shutting_down = True
    mark_interrupted()
    epr("Interrupted by user")
    for tmp in TEMP_DIR.rglob("tmp*"):
        if tmp.is_file():
            tmp.unlink(missing_ok=True)
        elif tmp.is_dir():
            shutil.rmtree(tmp, ignore_errors=True)
    for ks in TEMP_DIR.glob("*.keystore"):
        ks.unlink(missing_ok=True)
    os._exit(130)

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build selected apps or all enabled apps.", allow_abbrev=False)
    parser.add_argument("app", nargs="?", help="single target name, or clear")
    parser.add_argument("architecture", nargs="?", choices=sorted(VALID_ARCHES), metavar="arch")
    parser.add_argument("--target", nargs="+", action="extend", default=[], metavar="APP", help="one or more config table names")
    parser.add_argument("--brand", nargs="+", action="extend", default=[], metavar="BRAND", help="select release brands or configuration groups")
    parser.add_argument("--arch", choices=sorted(VALID_ARCHES), help="override architecture for all selected apps")
    parser.add_argument("--dpi", help="APKMirror density preferences, e.g. nodpi,480dpi,all")
    parser.add_argument("--list", action="store_true", help="show matching apps and settings without building")
    parser.add_argument("--clear", action="store_true", help="remove build/, temp/ and build.md")
    args = parser.parse_args(argv)
    if args.clear or args.app == "clear":
        if args.target or args.brand or args.list or args.arch or args.dpi is not None or args.architecture or (args.clear and args.app):
            parser.error("clear must be used alone")
        sys.exit(_clear())
    if args.app and args.target:
        parser.error("use either a positional app or --target")
    if args.architecture and args.arch:
        parser.error("specify the architecture only once")
    if args.dpi is not None and not all(item.strip() for item in args.dpi.split(",")):
        parser.error("--dpi requires a nonempty density or comma-separated list")
    _load_dotenv()
    try:
        config, entries = load_config()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    entries = _select_entries(entries, [args.app] if args.app else args.target,
                              args.brand, args.arch or args.architecture, args.dpi, args.list)
    if args.list:
        _list_entries(entries)
        return
    signal.signal(signal.SIGINT, _sigint_handler)
    sys.exit(_build(entries, config))

if __name__ == "__main__":
    main()
