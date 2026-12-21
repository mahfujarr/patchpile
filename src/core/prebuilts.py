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

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote, urlsplit

from src.core.config import TEMP_DIR
from src.core.logger import pr, wpr
from src.core.network import NetworkManager

APKSIGNER: Path = Path("bin/apksigner.jar")
_KNOWN_PREFIXES = ("gitlab:", "github:")


class PrebuiltsError(Exception):
    pass


@dataclass(frozen=True)
class BundleRelease:
    source: str
    selector: str
    version: str
    url: str
    page: str
    notes: str

    @property
    def label(self) -> str:
        scheme, location = self.source.split(":", 1)
        if scheme == "codeberg":
            return f"codeberg/{location}"
        return f"json/{urlsplit(location).hostname}"

    @property
    def key(self) -> str:
        return hashlib.sha256(f"{self.source}\n{self.selector}".encode()).hexdigest()[:16]

    @property
    def marker(self) -> str:
        return f"<!-- patchpile:{self.key}:{self.version} -->"


def _https(value: object) -> str:
    if isinstance(value, str) and not re.search(r'[\s<>]', value):
        parsed = urlsplit(value)
        if parsed.scheme == "https" and parsed.hostname and parsed.username is None:
            return value
    raise PrebuiltsError("Expected an absolute HTTPS URL without embedded credentials")


def resolve_bundle(src: str, ver: str, ext: str, net: NetworkManager) -> BundleRelease:
    scheme, location = src.split(":", 1)
    pinned = ver not in ("latest", "dev", "*")
    if scheme == "json" and ext == "mpp":
        raw: object = json.loads(net.get(_https(location)))
        if not isinstance(raw, dict):
            raise PrebuiltsError("Patch manifest must be a JSON object")
        manifest = cast(dict[str, Any], raw)
        version = manifest.get("version")
        url = _https(manifest.get("download_url"))
        page = _https(manifest.get("page_url") or urlsplit(location)._replace(query="", fragment="").geturl())
        notes = str(manifest.get("description") or manifest.get("changelog") or "")
    elif scheme == "codeberg" and re.fullmatch(r"[\w.-]+/[\w.-]+", location):
        api = f"https://codeberg.org/api/v1/repos/{location}/releases"
        release: dict[str, Any]
        if pinned:
            release = json.loads(net.get(f"{api}/tags/{quote(ver, safe='')}"))
        else:
            releases: list[dict[str, Any]] = json.loads(net.get(f"{api}?limit=50"))
            candidates = [r for r in releases if not r.get("draft") and (ver == "dev" or not r.get("prerelease"))]
            if not candidates:
                raise PrebuiltsError(f"No matching Codeberg release for {src}")
            release = max(candidates, key=lambda r: str(r.get("published_at") or r.get("created_at") or ""))
        version = release.get("tag_name")
        asset = _get_target_asset(release.get("assets") or [], ext, src, ver)
        url = _https(asset.get("browser_download_url"))
        page = _https(release.get("html_url") or f"https://codeberg.org/{location}/releases/tag/{version}")
        notes = str(release.get("body") or "")
    else:
        raise PrebuiltsError("Expected codeberg:owner/repo or a json: HTTPS patch manifest")
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}", version):
        raise PrebuiltsError("Missing or invalid release version")
    if pinned and version.removeprefix("v") != ver.removeprefix("v"):
        raise PrebuiltsError(f"Requested {ver}, but the source provides {version}")
    return BundleRelease(src, ver, version, url, page, notes)


def _fetch_bundle(src: str, ver: str, ext: str, net: NetworkManager) -> Path:
    release = resolve_bundle(src, ver, ext, net)
    folder = TEMP_DIR / f"bundle-{release.key}"
    folder.mkdir(parents=True, exist_ok=True)
    tag, prefix = ("CLI", "cli") if ext == "jar" else ("Patches", "patches")
    dest = folder / f"{prefix}-{release.version.removeprefix('v')}.{ext}"
    if not dest.is_file():
        pr(f"Getting {dest.name} from {release.label}")
        net.download(release.url, dest)
    with (folder / "changelog.md").open("a", encoding="utf-8") as log:
        log.write(f"> ⚙️ » {tag}: `{release.label}/{dest.name}`  \n")
        if ext == "mpp":
            log.write(f"[🔗 » Changelog]({release.page}) {release.marker}\n\n")
    return dest

def _ver_key(ver: str) -> tuple[tuple[int, ...], int, tuple[int, ...]]:
    m = re.search(r"(\d+(?:\.\d+)*)(?:-([a-zA-Z0-9.]+))?", ver)
    if not m:
        nums = tuple(int(x) for x in re.findall(r"\d+", ver))
        return (nums, 1, ())

    parts = [int(x) for x in m.group(1).split(".")]
    while len(parts) < 3:
        parts.append(0)
    base_nums = tuple(parts)

    suffix = m.group(2)
    if suffix:
        suffix_clean = re.sub(r"\.(mpp|jar|apk|apkm)$", "", suffix)
        if re.search(r"(dev|alpha|beta|rc|pre)", suffix_clean, re.I):
            suffix_nums = tuple(int(x) for x in re.findall(r"\d+", suffix_clean))
            return (base_nums, 0, suffix_nums)
    return (base_nums, 1, ())

ver_key = _ver_key

def _strip_src_prefix(src: str) -> str:
    for prefix in _KNOWN_PREFIXES:
        if src.startswith(prefix):
            return src.removeprefix(prefix)
    raise PrebuiltsError(f"Unknown source scheme in {src!r}, expected one of {_KNOWN_PREFIXES}")

def get_highest_ver(versions: list[str]) -> str:
    clean = [v.strip() for v in versions if v.strip()]
    if not clean:
        raise ValueError("Empty version list")
    return max(clean, key=_ver_key)

def fetch_cli(cli_src: str, cli_ver: str, net: NetworkManager) -> Path:
    if cli_src.startswith("codeberg:"):
        return _fetch_bundle(cli_src, cli_ver, "jar", net)
    if cli_src.startswith(("local:", "file:")):
        path = Path(cli_src.split(":", 1)[1].strip())
        if not path.is_file():
            raise PrebuiltsError(f"Local CLI file not found: {path}")
        return path

    cli_org = _strip_src_prefix(cli_src).split("/")[0]
    cli_dir = TEMP_DIR / cli_org.lower()
    cli_dir.mkdir(parents=True, exist_ok=True)
    jar, changelog = _fetch_single_asset(cli_src, "CLI", cli_ver, "jar", cli_dir, net)
    if changelog:
        with (cli_dir / "changelog.md").open("a", encoding="utf-8") as f:
            f.write(changelog)
    return jar

def fetch_mpp(src: str, ver: str, net: NetworkManager) -> Path:
    if src.startswith(("codeberg:", "json:")):
        return _fetch_bundle(src, ver, "mpp", net)
    if src.startswith(("local:", "file:")):
        path = Path(src.split(":", 1)[1].strip())
        if not path.is_file():
            raise PrebuiltsError(f"Local patch file not found: {path}")
        return path

    org = _strip_src_prefix(src).split("/")[0]
    cl_dir = TEMP_DIR / org.lower()
    cl_dir.mkdir(parents=True, exist_ok=True)
    mpp, changelog = _fetch_single_asset(src, "Patches", ver, "mpp", cl_dir, net)
    if changelog:
        with (cl_dir / "changelog.md").open("a", encoding="utf-8") as f:
            f.write(changelog)
    return mpp

def _get_target_asset(assets: list[dict[str, Any]], ext: str, src: str, ver: str) -> dict[str, Any]:
    suffix = f".{ext}"
    matches: list[dict[str, Any]] = []
    non_dev: list[dict[str, Any]] = []
    for a in assets:
        name = a.get("name", "")
        if not name.endswith(suffix):
            continue
        matches.append(a)
        if "-dev" not in name:
            non_dev.append(a)

    target = non_dev if (len(matches) > 1 and non_dev) else matches
    if not target:
        raise PrebuiltsError(f"No asset (.{ext}) found for {src} @ {ver}")

    if len(target) > 1:
        wpr(f"More than 1 asset found for {src} @ {ver}, falling back to the first one")
    return target[0]

def _build_changelog(tag: str, org: str, name: str, tag_name: str, gitlab: bool, clean_src: str) -> str:
    changelog = f"> ⚙️ » {tag}: `{org}/{name}`  \n"
    if tag == "Patches" and tag_name:
        if gitlab:
            changelog += f"[🔗 » Changelog](https://gitlab.com/{clean_src}/-/releases/{tag_name})\n\n"
        else:
            changelog += f"[🔗 » Changelog](https://github.com/{clean_src}/releases/tag/{tag_name})\n\n"
    return changelog

def _fetch_single_asset(src: str, tag: str, ver: str, ext: str, cl_dir: Path, net: NetworkManager) -> tuple[Path, str]:
    gitlab = src.startswith("gitlab:")
    clean_src = _strip_src_prefix(src)
    org = clean_src.split("/")[0]
    if gitlab:
        project = clean_src.replace("/", "%2F")
        base_url = f"https://gitlab.com/api/v4/projects/{project}/releases"
    else:
        base_url = f"https://api.github.com/repos/{clean_src}/releases"

    release = None
    if ver == "dev":
        releases = json.loads(net.get(base_url) if gitlab else net.get(base_url, headers=net.gh_headers))
        ver = get_highest_ver([r["tag_name"] for r in releases if r.get("tag_name")])
    elif ver == "latest":
        latest_url = f"{base_url}/permalink/latest" if gitlab else f"{base_url}/latest"
        release = json.loads(net.get(latest_url) if gitlab else net.get(latest_url, headers=net.gh_headers))
        ver = release.get("tag_name", "")

    if file := _find_cached(cl_dir, ver, ext):
        tag_name = _tag_from_filename(file)
        return file, _build_changelog(tag, org, file.name, tag_name, gitlab, clean_src)

    if release is None:
        release_url = f"{base_url}/{ver}" if gitlab else f"{base_url}/tags/{ver}"
        release = json.loads(net.get(release_url) if gitlab else net.get(release_url, headers=net.gh_headers))

    raw_assets = release.get("assets", {}).get("links", []) if gitlab else release.get("assets", [])
    asset = _get_target_asset(raw_assets, ext, src, ver)
    file = cl_dir / asset["name"]
    for old_file in cl_dir.glob(f"*.{ext}"):
        if old_file.is_file() and not old_file.name.startswith("tmp."):
            old_file.unlink(missing_ok=True)

    asset_url = (asset.get("direct_asset_url") or asset["url"]) if gitlab else asset["url"]
    pr(f"Getting '{asset['name']}' from '{asset_url}'")
    if gitlab:
        net.download(asset_url, file)
    else:
        net.download(asset_url, file, headers=net.gh_headers | {"Accept": "application/octet-stream"})

    tag_name = release.get("tag_name", "")
    return file, _build_changelog(tag, org, asset["name"], tag_name, gitlab, clean_src)

def _find_cached(dir_path: Path, name_ver: str, ext: str) -> Path | None:
    pattern = f"*.{ext}" if name_ver == "*" else f"*{name_ver.lstrip('v')}*.{ext}"
    candidates: list[Path] = []
    for f in dir_path.glob(pattern):
        if not f.is_file() or f.name.startswith("tmp."):
            continue
        candidates.append(f)
    return max(candidates, key=lambda f: _ver_key(f.name), default=None)

def _tag_from_filename(file: Path) -> str:
    m = re.search(r"-(\d[\w.]*)(?:-[^.]+)?\.\w+$", file.name)
    if m:
        return f"v{m.group(1)}"
    return ""
