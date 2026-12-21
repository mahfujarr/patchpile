# [nvbangg/builder-for-morphe](https://github.com/nvbangg/builder-for-morphe)

Here you will find a step-by-step technical guide on how to set up your environment, run the patching script, customize the build configuration, and contribute to the project's development.

## 🔄 Sync Upstream

The [Sync upstream workflow](../../actions/workflows/sync.yml) keeps your fork up to date with the upstream repository to pull in bug fixes and new features while still preserving your own configuration. It merges new commits automatically or opens a Pull Request if there are unresolvable conflicts.

**[Optional]** You can customize the sync behavior by adding the following variables and secrets to your repository:

| Name | Type | Description | Default |
| :---: | :---: | :---: | :---: |
| `IGNORE_SYNC_FILES` | [Variable](../../settings/variables/actions) | Space-separated list of file paths to preserve during sync. Example: `None` to sync everything; `config.toml sig.txt .github/workflows` to not sync workflow changes. | `config.toml configs sig.txt .github/workflows icons README.md` |
| `UPSTREAM_URL` | [Variable](../../settings/variables/actions) | Overrides the upstream repository URL. | *Auto-detects fork parent* |
| `PAT_TOKEN` | [Secret](../../settings/secrets/actions) | Enables automatic syncing of changes in `.github/workflows/`. | *None* |

### How to create and add `PAT_TOKEN`

By default, GitHub does not allow syncing changes in workflows, and you will have to `Sync fork` manually. If you still want to automatically sync these changes, you need to follow these steps:

1. Go to [**Fine-grained personal access tokens**](https://github.com/settings/personal-access-tokens) and click `Generate new token`.
2. Set **Token name** to `PAT_TOKEN`, set an appropriate **Expiration**, and under **Repository access**, select **Only select repositories** and choose your fork.
3. Grant these **Permissions**: `Contents` (Read and write), `Pull requests` (Read and write), `Workflows` (Read and write).
4. Click `Generate token` and copy the token value immediately.
5. In your fork, go to **Settings** → **Secrets and variables** → **Actions** → [**Secrets**](../../settings/secrets/actions) tab.
6. Click `New repository secret`, name it `PAT_TOKEN`, paste the token, and click `Add secret`.

---

## 💻 Build Locally

### 📋 Requirements

- [Git](https://git-scm.com/downloads)
- [Python](https://www.python.org/downloads/latest/python3.13)
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Java](https://adoptium.net/temurin/releases?version=21&os=any&arch=any)

### 📥 Installation

```bash
git clone --depth 1 https://github.com/nvbangg/builder-for-morphe.git
cd builder-for-morphe
```

No further setup needed, as `uv` handles the Python environment and dependencies automatically.

### ▶️ Running

```bash
uv run main.py # build all apps
uv run main.py SomeApp # build a specific app
uv run main.py SomeApp arm64-v8a # build with arch override
uv run main.py --list # show configured apps, including disabled ones
uv run main.py --target Facebook Messenger HushGram
uv run main.py --brand morphe morphe-dev
uv run main.py --target Facebook Messenger --arch arm64-v8a --dpi nodpi,480dpi,all
uv run main.py --list --brand morphe --arch both # preview without building
uv run main.py --clear # same as clear, removes build/, temp/ and build.md
uv run main.py --help
```

Output APKs are saved to `build/`.

Use the exact target names from `--list`. Brand names are case-insensitive.
When combining filters, every requested target must belong to a selected brand.
Repeated targets build once. Builds skip disabled apps unless explicitly requested,
in which case the command reports an error. Overrides apply only to the current run.

> [!TIP]
> If a scraper encounters a Cloudflare challenge locally, run the solver in the background on port 8000:
>
> ```bash
> # Native with uv:
> git clone https://github.com/sarperavci/CloudflareBypassForScraping.git
> cd CloudflareBypassForScraping && uv run python server.py
>
> # Or via Docker:
> docker run -d -p 8000:8000 ghcr.io/sarperavci/cloudflarebypassforscraping:latest
> ```

## ⚙️ Configuration

The root `config.toml` holds shared settings. Each release brand has a file
under `configs/<brand>/config.toml`. App tables in the root still work.
Target names must be unique across brand files. A matching root table overrides
that target. A new root table defines a standalone app.

### Root app overrides

Append an exact target name to the root `config.toml` after the global settings.

```toml
[Messenger]
version = "latest"

[Facebook]
enabled = false
```

Messenger keeps its brand, patch arguments, download URLs and patch sources.
Facebook is skipped. Use `uv run main.py --list` to preview the result.
Remove an override to restore the brand settings. Committed overrides also apply
to CI. Lists, patch arguments and `[Messenger.patches]` replace the corresponding
field in full. An app cannot re-enable a disabled brand.

### Brand configuration

Edit a brand file to change defaults for its apps. For example, the top of
`configs/morphe-dev/config.toml` defines the experimental YouTube builds.

```toml
brand = "morphe-dev"
enabled = true
version = "exp"

[patches]
"github:MorpheApp/morphe-patches" = { version = "dev" }
```

Add app tables below these defaults. An app inherits the entire `[patches]`
table unless it defines its own `[AppName.patches]`, which replaces it.
The app version selects the stock APK. The version inside `[patches]` selects
the patch bundle. Set `enabled = false` above the tables to disable a brand.

Preview with `uv run main.py --list --brand morphe-dev`. To select multiple
brands, run `uv run main.py --brand hush-facebook hush-messenger hush-instagram`.
The filter matches folder names and release brands. Release names come from
the `brand` setting and can be overridden per app.

CLI overrides take priority over root app overrides, then brand app settings,
brand defaults and global defaults. Keep `parallel-jobs`, `download-parts` and `strict-sigcheck` in the root.
Paths remain relative to the project root.

### App configuration

```toml
[SomeApp]
apkmirror-dlurl = "https://www.apkmirror.com/apk/inc/app"
# uptodown-dlurl = "https://app.en.uptodown.com/android"
# github-dlurl = "https://github.com/owner/repo/releases/tag/app"

[SomeApp.patches]
# Simple form - fetches latest version, applies listed patches
"github:owner/some-patches" = ["Patch name A", "Patch name B"]

# Full form - pin a specific version and/or list patches to include
"github:owner/some-other-patches" = { version = "v1.2.3", include = ["Patch name C"] }
```

### 📱 Available options

| 🔑 Key | 📝 Description | 🔤 Default | 📌 Scope |
| :------: | :--------------: | :----------: | :--------: |
| `parallel-jobs` | Number of concurrent builds | `CPU count` | Global |
| `download-parts` | Concurrent connections per file of at least 10 MB (1–16). Set to 1 to disable. Smaller files and servers without byte-range support use a single stream. | `4` | Global |
| `brand` | Used in output filenames | `Morphe` | Global / Group / Per-app |
| `cli-version` | CLI version to fetch (`latest`, `dev`, or a specific version string) | `latest` | Global / Group / Per-app |
| `cli-source` | CLI repository (`github:owner/repo`, `gitlab:owner/repo`, or `codeberg:owner/repo`) or local JAR | `github:MorpheApp/morphe-desktop` | Global / Group / Per-app |
| `strict-sigcheck` | Fail the build if an app is missing from `sig.txt` (see note below) | `true` | **Global only** |
| `app-name` | Display name used in output filename and build label | `table name (hyphens replaced by spaces)` | Per-app |
| `arch` | Target architecture (`all`, `both`, `arm64-v8a`, `armeabi-v7a`, `x86_64`, `x86`) | `all` | Global / Group / Per-app |
| `dpi` | APKMirror screen density preferences in order, e.g. `nodpi,480dpi,640dpi,all`. Use `all` to accept any density. | `nodpi,480dpi,640dpi` | Global / Group / Per-app |
| `version` | Use `auto` for stable versions, `exp` to include experimental versions, `latest` for the newest available APK, or pin a version. For `latest` and pinned versions, the builder adds `-f` only when Morphe lists neither the selected version nor `Any`. | `auto` | Group / Per-app |
| `changelog-keywords` | List of keywords used to detect if this app was updated in the release notes | `[]` | Per-app |
| `apkmirror-dlurl` | APKMirror page URL | `-` | Per-app |
| `uptodown-dlurl` | Uptodown Android URL. Tried after APKMirror for the same version and compatible architecture. Cannot satisfy pinned Android version codes. | `-` | Per-app |
| `github-dlurl` | GitHub Releases page URL | `-` | Per-app |
| `exclusive-patches` | Only apply patches listed in `[AppName.patches]`, exclude everything else | `false` | Per-app |
| `patcher-args` | Extra arguments passed directly to Morphe CLI | `-` | Per-app |
| `skip-sigcheck` | Completely bypasses signature checks for this app (see note below) | `false` | **Per-app only** |
| `track-apk` | Check for newer APKs independently of patch updates | `false` | Global / Group / Per-app |
| `enabled` | Set to `false` to skip this entry | `true` | Global / Group / Per-app |

**`[AppName.patches]` table** - defines which patch bundles to use and which patches to apply from each:

| Field | Description | Default |
| :-----: | :-----------: | :-------: |
| key | Patch repository (`github:`, `gitlab:`, `codeberg:`), HTTPS manifest (`json:`), or local bundle (`local:`, `file:`) | - |
| `version` | Version to fetch (`latest`, `dev`, or a specific tag) | `latest` |
| `include` | List of patch names to apply from this source. Empty list applies all patches | `[]` |
| `exclude` | List of patch names to explicitly disable from this source | `[]` |

Each patch source is fetched exactly once and reused across all apps that reference the same `(source, version)` pair.

### Codeberg releases and JSON manifests

Choose a trusted source for each patch bundle. The build runs code from the downloaded JAR and patch bundles.

```toml
[SomeApp.patches]
"codeberg:owner/patches" = { version = "latest" }
# Alternatively, replace the line above with a manifest URL
# "json:https://example.org/patches-bundle.json" = []
```

For Codeberg, `latest` selects the newest stable release and `dev` includes prereleases.
Use an exact tag such as `v1.5.0` to pin a release. Attach a `.mpp` file for patches
or a `.jar` file for the CLI.

A patch manifest must provide a version string and an absolute HTTPS download URL.
The release page and description are optional.

```json
{
  "version": "1.5.0",
  "download_url": "https://example.org/patches-1.5.0.mpp",
  "page_url": "https://example.org/releases/1.5.0",
  "description": "Updated Messenger support"
}
```

The manifest URL selects the channel. A pinned version must match the manifest.
Use a new version for each changed bundle. CI compares versions recorded in release
notes, so a timestamp is optional. Use public URLs because release links are published.

### 🔏 Signature verification flags

The build system includes two independent flags for controlling APK signature verification.

- `strict-sigcheck` **(Global root level only | Default: `true`)**\
Controls the strict requirement for `sig.txt`:

> - When set to `false`, the build will not fail if an app is missing from `sig.txt` (useful for forks and local testing). If a signature entry does exist, it is still verified normally.

- `skip-sigcheck` **(Per-app [AppName] level only | Default: `false`)**\
Acts as a total bypass of signature verification for one specific app.

> - When set to `true`, the build completely ignores `sig.txt` and native APK certificate checks for that app. Use this only for pre-modified APKs (e.g. with PairIP removed) where the original certificate is gone.

**How to add a signature entry to `sig.txt`** (only needed when `skip-sigcheck` is `false`):

> - **Method 1 (Quick):** Copy the original SHA-256 fingerprint directly from a trusted source like **APKMirror** (listed on every APK download page).
> - **Method 2 (Manual):** Use the provided toolchain on the original, unmodified APK: `java -jar apksigner.jar verify --print-certs <app.apk>`
>
> Format for `sig.txt`: `<sha256-fingerprint>  <package.name>`

### 🤖 Smart Build

When `changelog-keywords` are defined for an application, the CI will only build that app if its keywords are found in the upstream patch release notes.

- `changelog-keywords` **(Per-app level only | Default: `[]`)**\
A list of keyword strings to search for in the release notes. If not specified, the app will always be built regardless of changelog content.

### ➕ Adding a new patch source

- Create `configs/<brand>/config.toml` with a release brand, shared `[patches]` table and one or more app tables.

### 🔑 Keystore

To sign APKs with a custom keystore, create a `.env` file in the project root:

```env
KEYSTORE_BASE64=<base64-encoded keystore>
KEYSTORE_PASS=<keystore password>
KEYSTORE_ALIAS=<keystore alias>
```

To encode an existing keystore:

```bash
base64 -w 0 my.keystore
```

On **GitHub Actions**, set `KEYSTORE_BASE64`, `KEYSTORE_PASS` and `KEYSTORE_ALIAS` as repository secrets under **Settings → Secrets and variables → Actions** instead of a `.env` file, as they are passed to the build automatically.

If no keystore is configured, `morphe.keystore` is used as a fallback if it exists in the project root. If neither is present, the CLI signs with its built-in debug keystore. On **GitHub Actions** this means every release will have a different signature, making app updates **impossible**.

## 🤝 Contributing

### 🐞 Bug reports

For bugs in the **build script itself**, use the [Script Bug Report](https://github.com/krvstek/uni-apks/issues/new?template=script.yml) template. For bugs in **patched applications**, use the [Build Result Bug Report](https://github.com/krvstek/uni-apks/issues/new?template=build.yml) template.

### 💡 Suggestions

Feature ideas belong in the [Discussions](https://github.com/krvstek/uni-apks/discussions) tab, as this keeps the issue tracker focused on bugs.

### 🛠️ Pull Requests

Pull requests are welcome. AI-assisted contributions are accepted, but all changes must be manually reviewed before submitting, as you are responsible for every line you put your name on. I reserve the right to reject any contribution that does not align with the project's vision. By submitting a pull request, you agree to license your contribution under the terms of the GNU GPLv3 license.
