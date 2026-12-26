# APKM / APKG — Android APK manager

[Migrate an existing repository](https://villager1314.github.io/apkm/MIGRATION.md)

[简体中文](https://github.com/villager1314/apkm/blob/main/README.zh-CN.md) | English

[![CI](https://github.com/villager1314/apkm/actions/workflows/ci.yml/badge.svg)](https://github.com/villager1314/apkm/actions/workflows/ci.yml)
[![Pages](https://github.com/villager1314/apkm/actions/workflows/pages.yml/badge.svg)](https://github.com/villager1314/apkm/actions/workflows/pages.yml)
[![Version](https://img.shields.io/badge/version-0.5.3-blue)](https://github.com/villager1314/apkm/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/villager1314/apkm/blob/main/LICENSE)

Download verified APKs from signed repositories and install them through authorized ADB or Android host root. **APKM is the repository frontend; APKG is the installation backend.** The name APKM refers to this project, not the `.apkm` container format. APKG manages Android apps, not Arch Linux pkg archives. Standalone APKs and selected split-APK archive layouts are supported; see [archive support](https://github.com/villager1314/apkm/blob/main/docs/ARCHIVES.md).

## Contents

- [Architecture](#architecture)
- [Supported environments](#supported-environments)
- [Install](#install)
- [Use](#use)
- [Trust and cache](#trust-and-cache)
- [Troubleshooting](#troubleshooting)
- [Development and releases](#development-and-releases)
- [Documentation](#documentation)
- [New commands and four-step review](https://github.com/villager1314/apkm/blob/main/docs/COMMANDS.md)

## Architecture

```mermaid
flowchart TD
    R[Signed HTTPS repository] -->|Index signature and APK hashes| M[apkm frontend]
    C[Verified local index cache] --> M
    M -->|Install or remove command| P[apkg subprocess]
    P -->|JSON events| M
    P --> A[Authorized ADB]
    P --> S[Android host root pm]
    A --> D[Android package manager]
    S --> D
```

APKM resolves repository metadata, verifies downloads and reads live JSON events from APKG. Android owns the installed-app state and enforces APK signing compatibility. Downloads show actual byte counts; installation reports Android status, without simulated percentages.

## Supported environments

| Environment | Package / repository | Targets |
| --- | --- | --- |
| Debian / Ubuntu | Debian `all` package | amd64, arm64 |
| Arch / Arch Linux ARM | Arch `any` package | x86_64, aarch64 |
| Termux, standard `com.termux` prefix | Separate Termux `all` package | aarch64, x86_64 |

CachyOS compatibility remains to be tested. Linux root, chroot root and PRoot simulated root do not grant Android host root. Physical Android installation/removal and native Arch/ARM64/Termux compatibility remain outside the completed test coverage; see [validation](https://github.com/villager1314/apkm/blob/main/VALIDATION.md).

## Install

Repository signing-key fingerprint:

```text
C198FBB87F5D87047E86DD24995549BDF64D01F9
```

Cross-check it through an independent trusted channel before trusting the key. A fingerprint and key downloaded from this same website alone do not independently authenticate the publisher.

### Debian / Ubuntu

Download the key and install it after checking the fingerprint:

```sh
curl -fL https://villager1314.github.io/apkm/keys/apkm.gpg -o apkm.gpg
gpg --show-keys --with-fingerprint apkm.gpg
sudo install -m 644 apkm.gpg /usr/share/keyrings/apkm.gpg
```

Add one line to `/etc/apt/sources.list.d/apkm.list`:

```text
deb [arch=amd64 signed-by=/usr/share/keyrings/apkm.gpg] https://villager1314.github.io/apkm/debian/amd64/ ./
```

For ARM64, replace both `amd64` occurrences with `arm64`.

```sh
sudo apt update
sudo apt install --no-install-recommends apkm
```

### Arch / Arch Linux ARM

Download and check the same key, then replace `FINGERPRINT` with the full fingerprint above:

```sh
sudo pacman-key --add apkm.gpg
sudo pacman-key --lsign-key FINGERPRINT
```

Append to `/etc/pacman.conf`:

```ini
[apkm]
SigLevel = Required
Server = https://villager1314.github.io/apkm/arch/$arch/
```

```sh
sudo pacman -Syu apkm
```

### Termux

Follow [the Termux guide](https://github.com/villager1314/apkm/blob/main/docs/TERMUX.md) for the dedicated repository, key setup and wireless ADB. Use `apt install --no-install-recommends apkm` to avoid Python's recommended development toolchain. Use Debian packages inside Debian/Ubuntu PRoot, and Termux packages in native Termux.

## Use

```sh
apkm source add fdroid https://f-droid.org/repo --type fdroid
apkm search termux
apkm info com.termux
apkm install com.termux
apkm install --download-only --output-dir ./apks org.fdroid.fdroid
apkm install --keep-apk org.fdroid.fdroid
apkm update fdroid
apkm upgrade
apkm remove com.example.app
apkg install ./example.apk
apkg install ./example.apkm
apkg install ./example.apks
apkg install ./example.xapk
apkm doctor
```

ADB is the default backend; `apkg install PATH` needs no mode flag. Use `--mode root` explicitly for Android host root. `--mode auto` remains available for deliberate fallback.

Common global options can appear before or after the command:

```sh
apkm --serial DEVICE install com.example.app
apkm --yes remove com.example.app
apkg --mode root install ./example.apk
LANG=C apkm --help
man apkm
man apkg
```

Removal uses Android package IDs, requires confirmation or `--yes`, and normally deletes app data. Duplicate IDs are deduplicated, absent apps are skipped, and processing stops at the first failure. Successfully removed apps remain removed. Removal by Android package ID requires no repository index; friendly names use the cached catalog.

Run `apkm` or `apkg` without arguments to show help. `-h` / `--help` shows help, `-v` / `--version` shows the version, and `-y` / `--yes` skips repository install, removal and cleanup confirmations. Common global flags can appear before or after the command; use `--` for literal filenames.

Help uses Chinese for `zh` locales and English otherwise. The manuals are English; human-readable logs follow the locale. `LC_ALL=C` overrides other locale settings when requesting English help.

## Additional commands

```sh
apkm show com.example.app
apkm list --upgradable
apkm versions com.example.app
apkm install com.example.app=123 --source fdroid --simulate
apkm download com.example.app
apkm reinstall com.example.app
apkm install ./application.apkm
apkg -i ./application.apk
apkg -I ./application.apkm
apkm cache-info
apkm clean -y
```

`apkm list` now lists cached repository entries; device applications remain available through `apkg list`. `--installed` and `--upgradable` are limited to repository-known packages. APKG adds selected DPKG-style aliases; its `-s` means status, while APKM `-s` means simulation. Reinstall never silently downgrades. Holds are connection-scoped and only affect APKM upgrade.

See the [command guide](https://github.com/villager1314/apkm/blob/main/docs/COMMANDS.md) and [four-step feasibility/results review](https://github.com/villager1314/apkm/blob/main/docs/FOUR-STEPS.md) for the exact implemented scope and deferred items. These tools do not implement Debian dependency resolution or complete DPKG compatibility.

## Trust and cache

The production client supports the project's signed APKM index and F-Droid v1 JSON with detached GPG signatures. Generic signed-JAR adapters for IzzyOnDroid, Guardian, microG and NewPipe remain unimplemented; see [source compatibility](https://github.com/villager1314/apkm/blob/main/docs/APK-SOURCES.md).

Source addition, mirror switching and `apkm update` download and verify indexes. Search, info, install and upgrade read the verified local cache. The F-Droid main index is about 64 MB; incremental updates are not implemented. Each source replaces its cache instead of retaining historical copies. Duplicate configured sources can still occupy separate cache space.

```sh
apkm source set-url fdroid https://mirrors.tuna.tsinghua.edu.cn/fdroid/repo
```

TUNA and NYIST mirror F-Droid's main repository, not the third-party repositories listed above. Mirror switching retains the trusted key and rollback checks. APKs are deleted only after successful installation and installed-version confirmation. Failed installs and download-only operations retain them; `--keep-apk` preserves successful downloads. APKG never deletes user-supplied local APKs.

Version 0.5.2 supports one-base APKM/APKS/XAPK archives through ADB and Android host root. OBB files are skipped with an explicit warning. Universal bundletool APKS work; multi-variant `toc.pb` sets use the optional `--bundletool JAR` adapter with Java installed separately. See [archive support](https://github.com/villager1314/apkm/blob/main/docs/ARCHIVES.md) for selection and limits. Updates do not bypass signing conflicts by uninstalling apps. The self-hosted APK repository starts empty; maintainers must add APKs they have permission to distribute.

## Troubleshooting

Start with `apkm doctor` and `adb devices`. See [the troubleshooting guide](https://github.com/villager1314/apkm/blob/main/docs/TROUBLESHOOTING.md) for pairing failures, multiple devices, trust failures, APK signing conflicts, missing caches and Termux library mismatches.

## Development and releases

```sh
python3 -m unittest discover -s tests -v
python3 scripts/check_repositories.py
```

Repository checks require `dpkg-deb`, APT, `gpgv` and `zstd`, and operate with isolated APT state. Builds additionally require signing tools. [Maintainer instructions](https://github.com/villager1314/apkm/blob/main/docs/MAINTAINING.md) cover package builds, signing and release assets. GitHub Pages publishes `site/`; private signing keys must never enter the repository or CI.

[Changelog](https://github.com/villager1314/apkm/blob/main/CHANGELOG.md) · [Releases](https://github.com/villager1314/apkm/releases) · [Contributing](https://github.com/villager1314/apkm/blob/main/CONTRIBUTING.md) · [Report an issue](https://github.com/villager1314/apkm/issues/new/choose)

## Documentation

- [Termux](https://github.com/villager1314/apkm/blob/main/docs/TERMUX.md), [F-Droid](https://github.com/villager1314/apkm/blob/main/docs/FDROID.md), [other APK sources](https://github.com/villager1314/apkm/blob/main/docs/APK-SOURCES.md): detailed guides currently in Chinese.
- [Archive support](https://github.com/villager1314/apkm/blob/main/docs/ARCHIVES.md): APKM/APKS/XAPK layout support, OBB behavior and examples.
- [Troubleshooting](https://github.com/villager1314/apkm/blob/main/docs/TROUBLESHOOTING.md), [maintenance](https://github.com/villager1314/apkm/blob/main/docs/MAINTAINING.md), [contributing](https://github.com/villager1314/apkm/blob/main/CONTRIBUTING.md): English.
- [Validation](https://github.com/villager1314/apkm/blob/main/VALIDATION.md): versioned test coverage and device limitations.
- English man pages: [apkm](https://github.com/villager1314/apkm/blob/main/docs/apkm.1), [apkg](https://github.com/villager1314/apkm/blob/main/docs/apkg.1).

Licensed under [MIT](https://github.com/villager1314/apkm/blob/main/LICENSE).

## Application name lookup (0.5.2)

After upgrading, run `apkm update` once to populate multilingual metadata. Search matches all indexed names, summaries and descriptions; `--names-only` matches repository names, Android IDs and display names, while `--exact` matches a complete name. Installation, download, reinstall, upgrade with explicit names, show/info, versions and policy accept a unique complete display name. Quote names containing spaces: `apkm install "Example App"`. All complete names and IDs participate in ambiguity checks. Duplicate display names produce candidates and stop before device access/download; use the listed repository name/package ID and --source where needed. No fuzzy installation or automatic translation is performed. Existing remove behavior is unchanged.

## 0.5.2: search, confirmation and history

Run `apkm update` once after upgrading. On successful refresh F-Droid moves from legacy JSON to a per-source SQLite cache with app-level translations. Search filters before decoding candidate records, ranks full names, prefixes, substrings and body matches, and prefers the current locale. Custom indexes stay in JSON.

```sh
apkm search Termux
apkm policy Termux
apkm install com.termux --source fdroid -s
apkm install com.termux --source fdroid
apkm history --limit 10
```

Sources coexist; use `--source` and the package ID for collisions. Run upgrades separately by source if candidates conflict. Repository installs, reinstalls and upgrades show one plan and total bytes (including cached files); scripts and JSON clients must supply `-y` when installing. Local paths and download-only operations do not prompt. Installation is sequential with no rollback. The planner considers SDK, ABI and required features. APKG checks the selected manifest ID and version against repository metadata before installation and verifies the installed version afterward.

Transient APK transfer errors allow up to three attempts. Repeating the same command resumes partial files if the server honors Range; otherwise the file restarts. The entire file must match the signed SHA256. Clean also removes managed partials in the default cache. Concurrent writers sharing a configuration directory fail fast. Successful installs, upgrades and removals are recorded from this release onward in `$XDG_CONFIG_HOME/apkm/history.jsonl` (default `~/.config/apkm/history.jsonl`), without serials, local paths or URLs. Packages ship command and option completions for Bash, Zsh and Fish; enable your shell's completion system.
