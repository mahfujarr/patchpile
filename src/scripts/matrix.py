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

import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.core.config import AppEntry, load_config
from src.core.logger import IS_GITHUB, abort, epr, wpr
from src.core.network import NetworkManager, ResourceNotFoundError
from src.core.prebuilts import get_highest_ver, resolve_bundle, ver_key

_APK_ASSET_RE = re.compile(r"^([a-z0-9\-]+)-v(.+?)(?:-(?:all|arm64-v8a|armeabi-v7a|x86_64|x86))?\.apk$", re.IGNORECASE)


def _require_ci(script: str) -> None:
    if not IS_GITHUB:
        wpr(f"'{script}' running outside GitHub Actions environment")

def _fetch_latest_release(source: str, net: NetworkManager, version: str = "latest") -> tuple[str, str, str]:
    scheme, clean_src = source.split(":", 1)
    upstream_rel: dict[str, Any]
    if scheme == "gitlab":
        project = clean_src.replace("/", "%2F")
        upstream_rel = json.loads(net.get(f"https://gitlab.com/api/v4/projects/{project}/releases/permalink/latest"))
        changelog_text = str(upstream_rel.get("description") or "")
        upstream_date = str(upstream_rel.get("released_at") or "")
    elif version == "dev":
        try:
            releases_raw = net.get(f"https://api.github.com/repos/{clean_src}/releases?per_page=50", headers=net.gh_headers)
            releases: list[dict[str, Any]] = [r for r in json.loads(releases_raw) if not r.get("draft")]
            if releases:
                releases.sort(
                    key=lambda r: datetime.fromisoformat(r["published_at"]) if r.get("published_at") else (datetime.fromisoformat(r["created_at"]) if r.get("created_at") else datetime.min.replace(tzinfo=UTC)),
                    reverse=True,
                )
                upstream_rel = releases[0]
            else:
                upstream_rel = {}
        except Exception as exc:
            epr(f"Failed to fetch dev releases for '{clean_src}': {exc}")
            upstream_rel = {}
        changelog_text = str(upstream_rel.get("body") or "")
        upstream_date = str(upstream_rel.get("published_at") or "")
    else:
        upstream_rel = json.loads(net.get(f"https://api.github.com/repos/{clean_src}/releases/latest", headers=net.gh_headers))
        changelog_text = str(upstream_rel.get("body") or "")
        upstream_date = str(upstream_rel.get("published_at") or "")
    return changelog_text, upstream_date, str(upstream_rel.get("tag_name") or "")

def _patch_updates(entries: list[AppEntry], net: NetworkManager, our_date: str, published: dict[str, str], upstream_versions: dict[str, str] | None = None) -> tuple[bool, str]:
    # Manifests need no timestamp. Compare the version recorded by the last build.
    sources = dict.fromkeys((src, spec["version"]) for entry in entries for src, spec in entry.patches.items())
    changes: list[str] = []
    for src, version in sources:
        if src.startswith(("codeberg:", "json:")):
            release = resolve_bundle(src, version, "mpp", net)
            if upstream_versions is not None and release.version:
                upstream_versions[src] = release.version
            if published.get(release.key) != release.version:
                changes.append(release.notes)
        elif src.startswith(("github:", "gitlab:")):
            notes, date, tag = _fetch_latest_release(src, net, version)
            if upstream_versions is not None and tag:
                upstream_versions[src] = tag
            if not our_date or (date and datetime.fromisoformat(date) > datetime.fromisoformat(our_date)):
                changes.append(notes)
    return bool(changes), "\n".join(changes) if all(changes) else ""


def _fetch_our_releases(repo: str, net: NetworkManager) -> tuple[dict[str, str], dict[str, dict[str, str]], dict[str, dict[str, str]], dict[str, str]]:
    our_releases_by_brand: dict[str, str] = {}
    built_versions_by_brand: dict[str, dict[str, str]] = {}
    published: dict[str, dict[str, str]] = {}
    published_patches: dict[str, str] = {}
    try:
        our_releases_raw = net.get(f"https://api.github.com/repos/{repo}/releases?per_page=100", headers=net.gh_headers)
        releases: list[dict[str, Any]] = json.loads(our_releases_raw)
        releases = [r for r in releases if not r.get("draft")]
        releases.sort(
            key=lambda r: datetime.fromisoformat(r["published_at"]) if r.get("published_at") else (datetime.fromisoformat(r["created_at"]) if r.get("created_at") else datetime.min.replace(tzinfo=UTC)),
            reverse=True,
        )
        for rel in releases:
            tag = str(rel.get("tag_name") or "")
            brand = (tag.split("-", 1)[1] if "-" in tag else "").lower().replace(" ", "-").replace("de-vanced", "devanced")
            if not brand:
                continue
            pub_date = str(rel.get("published_at") or "")
            if pub_date and (brand not in our_releases_by_brand or datetime.fromisoformat(pub_date) > datetime.fromisoformat(our_releases_by_brand[brand])):
                our_releases_by_brand[brand] = pub_date
            brand_built = built_versions_by_brand.setdefault(brand, {})
            if brand not in published_patches:
                patch_assets = re.findall(r"^>.*?Patches:\s*`([^`]+)`", rel.get("body") or "", re.MULTILINE)
                published_patches[brand] = ", ".join(dict.fromkeys(patch_assets))
            for key, version in re.findall(r"<!-- patchpile:([a-f0-9]{16}):([^\s]+) -->", rel.get("body") or ""):
                published.setdefault(brand, {}).setdefault(key, version)
            for asset in rel.get("assets", []):
                name = str(asset.get("name") or "")
                if m := _APK_ASSET_RE.match(name):
                    base_name, ver = m.group(1).lower().replace("de-vanced", "devanced"), m.group(2)
                    if base_name not in brand_built:
                        brand_built[base_name] = ver
    except Exception as exc:
        epr(f"Failed to fetch our releases: {exc}")
    return our_releases_by_brand, built_versions_by_brand, published, published_patches

def is_newer_version(new_ver: str, old_ver: str | None) -> bool:
    if not old_ver:
        return True
    if new_ver == old_ver:
        return False
    k_new = ver_key(new_ver)
    k_old = ver_key(old_ver)
    if k_new != k_old:
        return k_new > k_old
    full_new = tuple(int(x) for x in re.findall(r"\d+", new_ver))
    full_old = tuple(int(x) for x in re.findall(r"\d+", old_ver))
    return full_new > full_old

def _fetch_latest_source_version(entry: AppEntry, net: NetworkManager, scrapers: dict[str, Any]) -> tuple[str | None, str | None]:
    from src.scrapers.apkmirror import APKMirrorScraper
    from src.scrapers.github import GitHubScraper
    from src.scrapers.uptodown import UptodownScraper

    for src, url in entry.dl_urls.items():
        if src not in scrapers:
            if src == "apkmirror":
                scrapers[src] = APKMirrorScraper(net)
            elif src == "uptodown":
                scrapers[src] = UptodownScraper(net)
            elif src == "github":
                scrapers[src] = GitHubScraper(net)
            else:
                continue
        try:
            metadata = scrapers[src].cached_metadata(url)
            if metadata.versions:
                return get_highest_ver(metadata.versions), src
        except Exception as exc:
            epr(f"Failed to fetch source version for '{entry.table}' from '{src}': {exc}")
    return None, None

def _load_entries() -> list[AppEntry]:
    return load_config()[1]

def get_matrix(source: str) -> None:
    source_lower = source.lower().replace(" ", "-").replace("de-vanced", "devanced")
    filter_changelog = os.getenv("FILTER_CHANGELOG", "false").lower() == "true"
    patches_source = ""
    is_prerelease = False
    staged: list[AppEntry] = []
    for entry in _load_entries():
        if not entry.enabled or entry.brand.lower().replace(" ", "-").replace("de-vanced", "devanced") != source_lower:
            continue
        if not patches_source:
            patches_source = next(iter(entry.patches), "")
        if any(spec["version"] == "dev" for spec in entry.patches.values()):
            is_prerelease = True
        staged.append(entry)

    changelog_text = ""
    patches_updated = True
    built_versions_by_brand: dict[str, dict[str, str]] = {}
    scrapers: dict[str, Any] = {}

    if filter_changelog:
        with NetworkManager() as net:
            repo = os.getenv("GITHUB_REPOSITORY")
            if repo and patches_source:
                our_releases_by_brand, built_versions_by_brand, published, _ = _fetch_our_releases(repo, net)
                our_date = our_releases_by_brand.get(source_lower, "")
                try:
                    patches_updated, changelog_text = _patch_updates(staged, net, our_date, published.get(source_lower, {}))
                except Exception as exc:
                    epr(f"Failed to fetch changelog for '{patches_source}': {exc}")

            changelog_lower = changelog_text.lower()
            brand_built = built_versions_by_brand.get(source_lower, {})
            include: list[dict[str, str]] = []

            for entry in staged:
                base_name = f"{entry.app_name.lower().replace(' ', '-')}-{source_lower}"
                built_ver = brand_built.get(base_name)
                has_new_apk = False
                if entry.track_apk and entry.dl_urls and entry.version != "auto":
                    source_ver, _ = _fetch_latest_source_version(entry, net, scrapers)
                    if source_ver and is_newer_version(source_ver, built_ver):
                        has_new_apk = True

                if patches_updated:
                    if entry.changelog_keywords and changelog_text and not any(kw in changelog_lower for kw in entry.changelog_keywords) and not has_new_apk:
                        continue
                else:
                    if not entry.track_apk or not has_new_apk:
                        continue

                if entry.arch == "both":
                    include.extend([{"id": entry.table, "arch": "arm64-v8a"}, {"id": entry.table, "arch": "armeabi-v7a"}])
                else:
                    include.append({"id": entry.table})
    else:
        include = []
        for entry in staged:
            if entry.arch == "both":
                include.extend([{"id": entry.table, "arch": "arm64-v8a"}, {"id": entry.table, "arch": "armeabi-v7a"}])
            else:
                include.append({"id": entry.table})

    if not include:
        abort(f"No apps found for patch source '{source}'")
    print(json.dumps({"include": include, "prerelease": is_prerelease}, ensure_ascii=False))

def check_builds_needed(force_all: bool = False) -> None:
    seen: dict[str, str] = {}
    entries_by_brand: dict[str, list[AppEntry]] = {}
    entries = _load_entries()
    for entry in entries:
        if not entry.enabled:
            continue
        brand = entry.brand.lower().replace(" ", "-").replace("de-vanced", "devanced")
        entries_by_brand.setdefault(brand, []).append(entry)
        if brand not in seen:
            seen[brand] = next(iter(entry.patches), "")

    if not seen:
        print(json.dumps([]))
        return

    if force_all:
        print(json.dumps(list(seen.keys())))
        return

    repo = os.getenv("GITHUB_REPOSITORY")
    if not repo:
        abort("GITHUB_REPOSITORY environment variable is not set")

    with NetworkManager() as net:
        our_releases_by_brand, built_versions_by_brand, published, published_patches = _fetch_our_releases(repo, net)
        scrapers: dict[str, Any] = {}
        brands_to_build: list[str] = []

        rows: list[tuple[str, ...]] = []
        upstream_by_brand: dict[str, dict[str, str]] = {}

        def report(app: AppEntry, decision: str, found: str | None = None, source: str | None = None) -> None:
            brand = app.brand.lower().replace(" ", "-").replace("de-vanced", "devanced")
            base_name = f"{app.app_name.lower().replace(' ', '-')}-{brand}"
            built = built_versions_by_brand.get(brand, {}).get(base_name)
            upstream = upstream_by_brand.get(brand, {})
            versions = ", ".join(upstream[src] for src in app.patches if src in upstream)
            rows.append((
                brand, app.app_name, built or "-", found or "-", source or "-",
                published_patches.get(brand) or "-", versions or "-", decision,
            ))

        for brand, patches_source in seen.items():
            our_date = our_releases_by_brand.get(brand, "")
            try:
                patches_updated, changelog_text = _patch_updates(
                    entries_by_brand[brand], net, our_date, published.get(brand, {}),
                    upstream_by_brand.setdefault(brand, {}),
                )
            except ResourceNotFoundError:
                epr(f"No upstream release found for '{patches_source}', skipping brand '{brand}'")
                for app in entries_by_brand[brand]:
                    report(app, "Skipped / No upstream patch release")
                continue
            except Exception as exc:
                epr(f"Failed to fetch upstream release for '{patches_source}': {exc}")
                brands_to_build.append(brand)
                for app in entries_by_brand[brand]:
                    report(app, "Patch source queued after patch lookup failed")
                continue

            if patches_updated:
                changelog_lower = changelog_text.lower()
                has_apps = False
                for app in entries_by_brand.get(brand, []):
                    if not changelog_text or not app.changelog_keywords or any(kw in changelog_lower for kw in app.changelog_keywords):
                        has_apps = True
                        break
                if has_apps:
                    brands_to_build.append(brand)
                    for app in entries_by_brand[brand]:
                        report(app, "Patch source queued for patch update")
                    continue

            # Check if any app with track_apk has a newer version on source
            brand_built = built_versions_by_brand.get(brand, {})
            apk_update_found = False
            for app in entries_by_brand.get(brand, []):
                if apk_update_found:
                    report(app, "APK check skipped because another app triggered this source")
                    continue
                if not app.track_apk or not app.dl_urls or app.version == "auto":
                    report(app, "No qualifying patch update / APK check skipped")
                    continue
                base_name = f"{app.app_name.lower().replace(' ', '-')}-{brand}"
                built_ver = brand_built.get(base_name)
                source_ver, source = _fetch_latest_source_version(app, net, scrapers)
                if not source_ver:
                    report(app, "No version returned by configured APK sources")
                elif is_newer_version(source_ver, built_ver):
                    report(app, "APK update triggered this patch source", source_ver, source)
                    apk_update_found = True
                else:
                    report(app, "No APK update", source_ver, source)

            if apk_update_found:
                brands_to_build.append(brand)

    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        lines = [
            "## Version checks",
            "",
            "| Patch source | App | Published APK | Found APK | APK source | Published patch assets | Upstream patch versions | Version check result |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for row in rows:
            cells = (value.replace("|", "&#124;").replace("\n", " ").replace("\r", " ") for value in row)
            lines.append("| " + " | ".join(cells) + " |")
        with Path(summary).open("a", encoding="utf8") as output:
            print("\n".join(lines), file=output)

    print(json.dumps(brands_to_build))

def main() -> None:
    _require_ci("matrix.py")
    match sys.argv[1:]:
        case ["get-matrix"]:
            check_builds_needed()
        case ["get-matrix-force"]:
            check_builds_needed(force_all=True)
        case ["get-matrix", source]:
            get_matrix(source)
        case _:
            abort("Usage: matrix.py get-matrix [source] | get-matrix-force")

if __name__ == "__main__":
    main()
