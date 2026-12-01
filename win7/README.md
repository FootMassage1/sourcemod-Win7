# SourceMod for Windows 7

This fork rebuilds an upstream SourceMod release (branch `win7-1.12.0.7264` = tag 1.12.0.7264) so the
32-bit files load on Windows 7 without VxKex. Nothing else about SourceMod is changed.

Official 1.12 builds import two functions that Windows 7 does not have:

| Function | Cause | Fix |
|---|---|---|
| `RtlPcToFileHeader` (kernel32) | SafetyHook calls it; kernel32 only forwards it on Windows 8+ | `patches/safetyhook-win7.patch` loads it from ntdll instead (applied by CI, upstream source untouched) |
| `GetSystemTimePreciseAsFileTime` | the MSVC runtime that gets linked into every binary | `win7_imports.py patch` renames the import to `GetSystemTimeAsFileTime` (same signature, clock resolution of a few milliseconds, same as SourceMod 1.11) |

`win7_imports.py check` then scans every DLL/EXE and fails the build if anything non-Windows-7 is left
(known Windows 8+ APIs and API-set DLLs such as `api-ms-win-*`). It is a denylist check, not a diff against a
real Windows 7 export list.

## Building

Push to any `win7-*` branch (or run the "Win7 build" workflow by hand). The workflow builds 32-bit
Counter-Strike: Source only, needs no secrets, and uploads the package as the `sourcemod-win7-x86` artifact.
If the import check fails, no package is uploaded and the run summary lists the offending imports.

## Installing

Download the artifact from the Actions run, extract it, and copy `addons/sourcemod/bin` and
`addons/sourcemod/extensions` over your existing install. Leave your own `configs` and `plugins` alone.
