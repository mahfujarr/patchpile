import argparse
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

CHANGELOG_URL = re.compile(
    r"https://github\.com/([^/\s]+/[^/\s]+)/releases/tag/([^\s)]+)"
)

RELEASE_FIELDS = ("tag_name", "name", "body", "html_url", "draft", "published_at", "created_at")
ASSET_FIELDS = ("name", "browser_download_url", "size", "updated_at")
UPSTREAM_FIELDS = ("tag_name", "body", "html_url")


def select_fields(record: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    return {field: record[field] for field in fields if field in record}


def compact_release(release: dict[str, Any]) -> dict[str, Any]:
    item = select_fields(release, RELEASE_FIELDS)
    assets = cast(list[dict[str, Any]], release.get("assets") or [])
    item["assets"] = [
        select_fields(asset, ASSET_FIELDS)
        for asset in assets
        if str(asset.get("name") or "").lower().endswith(".apk")
    ]
    return item


def compact_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    upstream_records: list[dict[str, Any]] = []
    upstream_ids: dict[tuple[str, ...], int] = {}
    repos: dict[str, list[dict[str, Any]]] = {}
    source_repos = cast(dict[str, list[dict[str, Any]]], manifest["repos"])
    for repo, releases in source_repos.items():
        items: list[dict[str, Any]] = []
        for release in releases:
            item = compact_release(release)
            if upstream := cast(dict[str, Any] | None, release.get("upstream_release")):
                key = tuple(str(upstream.get(field) or "") for field in UPSTREAM_FIELDS)
                if key not in upstream_ids:
                    upstream_ids[key] = len(upstream_records)
                    upstream_records.append(dict(zip(UPSTREAM_FIELDS, key, strict=True)))
                item["upstream_id"] = upstream_ids[key]
            items.append(item)
        repos[repo] = items

    ytindir = manifest.get("ytindir")
    return {
        **manifest,
        "repos": repos,
        "upstream_releases": upstream_records,
        "ytindir": compact_release(cast(dict[str, Any], ytindir)) if isinstance(ytindir, dict) else ytindir,
    }


def fetch_json(url: str, token: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "patchpile-manifest",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    with urlopen(request) as response:
        return json.load(response)


_upstream_cache: dict[tuple[str, str], dict[str, str] | None] = {}


def upstream_release(release: dict[str, Any], token: str) -> dict[str, str] | None:
    body = str(release.get("body") or "")
    match = CHANGELOG_URL.search(body)
    if not match:
        return None

    repo, tag = match.groups()
    key = (repo, tag)
    if key in _upstream_cache:
        return _upstream_cache[key]

    url = f"https://api.github.com/repos/{repo}/releases/tags/{quote(tag, safe='')}"
    try:
        data: Any = fetch_json(url, token)
    except HTTPError:
        _upstream_cache[key] = None
        return None
    if not isinstance(data, dict):
        _upstream_cache[key] = None
        return None

    data_dict = cast(dict[str, Any], data)
    res = {
        "tag_name": str(data_dict.get("tag_name") or tag),
        "body": str(data_dict.get("body") or ""),
        "html_url": str(data_dict.get("html_url") or match.group(0)),
    }
    _upstream_cache[key] = res
    return res


def enrich_releases(releases: Any, token: str) -> list[dict[str, Any]]:
    if not isinstance(releases, list):
        return []
    enriched: list[dict[str, Any]] = []
    for release in cast(list[object], releases):
        if not isinstance(release, dict):
            continue
        item = dict(cast(dict[str, Any], release))
        upstream = upstream_release(item, token)
        if upstream:
            item["upstream_release"] = upstream
        enriched.append(item)
    return enriched


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN") or ""
    releases: Any = fetch_json(
        f"https://api.github.com/repos/{args.repo}/releases?per_page=100",
        token,
    )
    workflow: Any = fetch_json(
        f"https://api.github.com/repos/{args.repo}/actions/workflows/ci.yml/runs?per_page=5",
        token,
    )
    ytindir: Any = fetch_json(
        "https://api.github.com/repos/RAMiK4/ytindir/releases/latest",
        token,
    )

    workflow_dict = cast(dict[str, Any], workflow) if isinstance(workflow, dict) else {}
    workflow_runs_raw = workflow_dict.get("workflow_runs", [])
    workflow_runs = cast(list[Any], workflow_runs_raw) if isinstance(workflow_runs_raw, list) else []
    last_sync = next(
        (
            timestamp
            for run in workflow_runs
            if isinstance(run, dict)
            and isinstance(timestamp := cast(dict[str, Any], run).get("run_started_at"), str)
            and timestamp
        ),
        None,
    )
    manifest: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "repos": {args.repo: enrich_releases(releases, token)},
        "actions": {"last_sync": last_sync},
        "ytindir": ytindir,
    }
    args.output.write_text(
        json.dumps(compact_manifest(manifest), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
