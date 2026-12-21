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

import os
import shlex
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, cast

TEMP_DIR: Path = Path("temp")
BUILD_DIR: Path = Path("build")
CONFIG_PATH: Path = Path("config.toml")
SOURCES: tuple[str, ...] = ("apkmirror", "uptodown", "github")
VALID_ARCHES: frozenset[str] = frozenset({"both", "all", "arm64-v8a", "armeabi-v7a", "x86_64", "x86"})


@dataclass(slots=True, frozen=True)
class Config:
    parallel_jobs: int
    cli_version: str
    cli_source: str
    brand: str
    strict_sigcheck: bool
    track_apk: bool
    download_parts: int = 4

class PatchSpec(TypedDict):
    version: str
    include: list[str]
    exclude: list[str]

@dataclass(slots=True, frozen=True)
class AppEntry:
    table: str
    app_name: str
    brand: str
    arch: str
    dpi: str
    version: str
    dl_urls: dict[str, str]
    patcher_args: list[str]
    patches: dict[str, PatchSpec]
    exclusive_patches: bool
    cli_source: str
    cli_version: str
    skip_sigcheck: bool
    enabled: bool
    changelog_keywords: list[str]
    track_apk: bool
    group: str = ""

def load_toml(path: Path) -> dict[str, object]:
    with path.open("rb") as fp:
        return tomllib.load(fp)

def _parse_bool(d: dict[str, object], key: str, default: bool) -> bool:
    value = d.get(key, default)
    if isinstance(value, bool):
        return value

    raise ValueError(f"'{key}' must be a boolean (true/false without quotes), got {type(value).__name__}")

def parse_config(data: dict[str, object]) -> Config:
    parts = data.get("download-parts", 4)
    if type(parts) is not int or not 1 <= parts <= 16:
        raise ValueError("'download-parts' must be an integer from 1 to 16")
    return Config(
        download_parts=parts,
        parallel_jobs=int(str(data.get("parallel-jobs", os.process_cpu_count() or 1))),
        brand=str(data.get("brand", "Morphe")),
        cli_version=str(data.get("cli-version", "latest")),
        cli_source=str(data.get("cli-source", "github:MorpheApp/morphe-desktop")),
        strict_sigcheck=_parse_bool(data, "strict-sigcheck", True),
        track_apk=_parse_bool(data, "track-apk", False),
    )

def load_config(path: Path = CONFIG_PATH) -> tuple[Config, list[AppEntry]]:
    root = load_toml(path)
    config = parse_config(root)
    entries: list[AppEntry] = []
    origins: dict[str, Path] = {}
    defaults = {k: v for k, v in root.items() if not isinstance(v, dict)}
    for file in sorted((path.parent / "configs").glob("*/config.toml")):
        group = load_toml(file)
        for key in ("parallel-jobs", "download-parts", "strict-sigcheck"):
            if key in group:
                raise ValueError(f"{file}: '{key}' belongs in {path}")
        for name, app in group.items():
            if name == "patches" or not isinstance(app, dict):
                continue
            if name in origins:
                raise ValueError(f"Duplicate target '{name}' in {origins[name]} and {file}")
            origins[name] = file
            # Merge before parsing so omitted fields inherit and explicit false values win.
            override = root.get(name)
            if isinstance(override, dict):
                cast(dict[str, object], app).update(cast(dict[str, object], override))
                del root[name]
        entries.extend(parse_app_entries(defaults | group, config, group=file.parent.name))
    # Unmatched root tables are standalone apps.
    return config, parse_app_entries(root, config) + entries


def parse_app_entries(data: dict[str, object], main: Config, *, group: str = "") -> list[AppEntry]:
    entries: list[AppEntry] = []
    enabled = _parse_bool(data, "enabled", True)
    defaults = {key: data[key] for key in ("brand", "arch", "dpi", "cli-source", "cli-version", "track-apk") if key in data}
    if group:
        for key in ("version", "patches"):
            if key in data:
                defaults[key] = data[key]
    for table_name, t in data.items():
        if not isinstance(t, dict) or (group and table_name == "patches"):
            continue
        t = defaults | cast(dict[str, object], t)

        if (arch := str(t.get("arch", "all"))) not in VALID_ARCHES:
            raise ValueError(f"Wrong arch '{arch}' for '{table_name}'")

        dl_urls: dict[str, str] = {}
        for src in SOURCES:
            url = t.get(f"{src}-dlurl")
            if isinstance(url, str):
                dl_urls[src] = url.rstrip("/").removesuffix("download").rstrip("/")

        raw_patches = t.get("patches", {})
        if not isinstance(raw_patches, dict):
            raise ValueError(f"'patches' for '{table_name}' must be a TOML table")
        raw_patches_d = cast(dict[str, object], raw_patches)

        patches: dict[str, PatchSpec] = {}
        for k, v in raw_patches_d.items():
            if isinstance(v, list):
                patches[str(k)] = PatchSpec(version="latest", include=[str(p) for p in cast(list[object], v)], exclude=[])
            elif isinstance(v, dict):
                v_d = cast(dict[str, object], v)
                patches[str(k)] = PatchSpec(version=str(v_d.get("version", "latest")), include=[str(p) for p in cast(list[object], v_d.get("include", []))], exclude=[str(p) for p in cast(list[object], v_d.get("exclude", []))])

        raw_keywords = t.get("changelog-keywords")
        if raw_keywords is not None and not isinstance(raw_keywords, list):
            raise ValueError(f"'changelog-keywords' must be a list for '{table_name}'")

        keywords: list[str] = []
        for k in cast(list[object], raw_keywords or []):
            s = str(k).strip()
            if s:
                keywords.append(s.lower())

        entries.append(AppEntry(
            table=table_name,
            group=group,
            app_name=str(t.get("app-name", table_name.replace("-", " "))),
            brand=str(t.get("brand", main.brand)),
            arch=arch,
            dpi=str(t.get("dpi", "")),
            version=str(t.get("version", "auto")),
            dl_urls=dl_urls,
            patcher_args=shlex.split(str(t.get("patcher-args", ""))),
            patches=patches,
            exclusive_patches=_parse_bool(t, "exclusive-patches", False),
            cli_source=str(t.get("cli-source", main.cli_source)),
            cli_version=str(t.get("cli-version", main.cli_version)),
            skip_sigcheck=_parse_bool(t, "skip-sigcheck", False),
            enabled=_parse_bool(t, "enabled", True) and enabled,
            changelog_keywords=keywords,
            track_apk=_parse_bool(t, "track-apk", main.track_apk),
        ))
    return entries
