# SourceMod for Windows 7

A fork of [AlliedModders SourceMod](https://github.com/alliedmodders/sourcemod) 1.12.0.7264 that loads natively on Windows 7, with no VxKex or other compatibility layer. Download it from the [Releases](../../releases) page. For installing and using SourceMod, see the [upstream documentation](https://wiki.alliedmods.net/Category:SourceMod_Documentation).

## Part of the Windows 7 CS:S + WCS stack

This repo is one of three releases that together run **WCS (Warcraft: Source) on a Windows 7 Counter-Strike: Source server**, with no VxKex or other compatibility layer. Each does a different job. The full setup needs all three, plus the third-party pieces listed below.

| Release | What it does | Depends on |
|---|---|---|
| [sourcemod-Win7](https://github.com/FootMassage1/sourcemod-Win7) | SourceMod 1.12 that loads on Windows 7. Provides the admin system and SourceMod plugins, including the Master Collection's `custom_ManifestCommandLibrary.smx`. | Metamod:Source |
| [Source.Python-Win7](https://github.com/FootMassage1/Source.Python-Win7) | Source.Python with Python 3.13 for Windows 7. WCS is a Source.Python plugin, so nothing else in the stack runs without this. | Metamod:Source |
| [EventScripts-Emulator-Win7](https://github.com/FootMassage1/EventScripts-Emulator-Win7) | Runs old EventScripts-format content as a Source.Python plugin. The Master Collection's 270+ races are in that format, so WCS needs it to load them. | Source.Python-Win7 |

SourceMod and Source.Python do not depend on each other; both load through Metamod. The emulator runs inside Source.Python, and WCS uses the emulator to read the races.

**Third-party pieces:**
- [Metamod:Source](https://www.metamodsource.net/) 1.12 (the official 32-bit files work as they are)
- [srpg/WCS, branch `Fixed`](https://github.com/srpg/WCS/tree/Fixed)
- [ManifestManah/Content-Package-Master-Collection](https://github.com/ManifestManah/Content-Package-Master-Collection) (races and items)

**Install order:**
1. Metamod:Source, then check the server starts.
2. [sourcemod-Win7](https://github.com/FootMassage1/sourcemod-Win7)
3. [Source.Python-Win7](https://github.com/FootMassage1/Source.Python-Win7)
4. WCS (`Fixed` branch)
5. [EventScripts-Emulator-Win7](https://github.com/FootMassage1/EventScripts-Emulator-Win7)
6. The Master Collection. Load order in `autoexec.cfg` matters: `es_emulator`, then `wcs`, then `commandsx`.

Tested together on Windows 7 with the current CS:S dedicated server: all three load and WCS runs with the Master Collection's races.

## Why

The official 1.12 binaries import two Windows functions that Windows 7 doesn't have, so the DLLs fail to load:

| Function | Where it comes from | Fix |
|---|---|---|
| `RtlPcToFileHeader` | SafetyHook calls it through kernel32, which only forwards it on Windows 8+ | [`win7/patches/safetyhook-win7.patch`](win7/patches/safetyhook-win7.patch) looks it up from ntdll at runtime instead (same function, with a fallback) |
| `GetSystemTimePreciseAsFileTime` | The Microsoft C++ runtime linked into every binary | [`win7/win7_imports.py`](win7/win7_imports.py) can rename the import to `GetSystemTimeAsFileTime` (same signature). The current build, made on the GitHub `windows-2022` runner, doesn't import it, so this step changes nothing; it stays as a safety net |

## What differs from upstream

- No SourceMod source files are modified. The SafetyHook patch is applied at build time.
- `win7/win7_imports.py` also checks every built DLL and fails the build if anything Windows 7 lacks is still imported. It looks for known Windows 8+ functions and `api-ms-*` DLLs; it is not a full comparison against Windows 7.
- [`.github/workflows/win7-build.yml`](.github/workflows/win7-build.yml) builds the 32-bit Counter-Strike: Source version on GitHub Actions, and [`win7-release.yml`](.github/workflows/win7-release.yml) attaches the tested build to each release.

## Status

Tested on Windows 7 with Counter-Strike: Source and the official Metamod:Source 1.12.0.1231: SourceMod loads, 8 extensions load, and admin commands work. Other extensions (SDKHooks, Regex, GeoIP, DHooks, MySQL) and other games are untested. Only the 32-bit Counter-Strike: Source version is built, and the GeoIP database is not included.

Metamod:Source needs no changes; its 32-bit files already work on Windows 7.

SourceMod is by AlliedModders LLC and keeps its original licence terms; see [`licenses/`](licenses/).
