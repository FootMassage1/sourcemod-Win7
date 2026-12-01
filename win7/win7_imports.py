#!/usr/bin/env python3
"""Windows 7 import tooling for the SourceMod Win7 fork.

  win7_imports.py patch DIR   Rewrite imports that only exist on Windows 8+ but have a
                              drop-in Windows 7 equivalent (in place, DLLs under DIR).
  win7_imports.py check DIR   Fail (exit 1) if any DLL/EXE under DIR still imports
                              something Windows 7 does not have.
  win7_imports.py inventory DIR   List every file and every distinct import (for manual review).

Why a patch step exists: the MSVC STL linked into every binary calls
GetSystemTimePreciseAsFileTime (Windows 8+). GetSystemTimeAsFileTime has the exact same
signature (void, one FILETIME*) and exists on Windows 7, so we rename the import in the
import table. The only cost is coarser clock resolution, which is what SourceMod 1.11
had anyway.

The check is a denylist of well-known Windows 8+ APIs plus a rule against API-set DLLs
(api-ms-*, ext-ms-*). It is not a full diff against a real Windows 7 export list.
"""
import argparse
import os
import sys

import pefile

# (module, old name) -> new name. New name must be shorter or equal in length (patched in place).
RENAMES = {
    ("kernel32.dll", "GetSystemTimePreciseAsFileTime"): "GetSystemTimeAsFileTime",
    ("kernelbase.dll", "GetSystemTimePreciseAsFileTime"): "GetSystemTimeAsFileTime",
}

# Names that fail the check wherever they are imported from.
DENY = {
    "GetSystemTimePreciseAsFileTime", "WaitOnAddress", "WakeByAddressSingle", "WakeByAddressAll",
    "CreateFile2", "CopyFile2", "GetTempPath2A", "GetTempPath2W", "SetThreadDescription",
    "GetThreadDescription", "CompareObjectHandles", "GetCurrentThreadStackLimits",
    "GetProcessInformation", "SetProcessInformation", "GetThreadInformation", "SetThreadInformation",
    "InitializeSynchronizationBarrier", "EnterSynchronizationBarrier", "DeleteSynchronizationBarrier",
    "VirtualAlloc2", "VirtualAlloc2FromApp", "MapViewOfFile3", "UnmapViewOfFile2",
    "OfferVirtualMemory", "ReclaimVirtualMemory", "DiscardVirtualMemory", "PrefetchVirtualMemory",
    "GetOverlappedResultEx", "QueryInterruptTime", "QueryInterruptTimePrecise",
    "QueryUnbiasedInterruptTimePrecise", "GetFirmwareType", "SetProcessMitigationPolicy",
    "GetProcessMitigationPolicy", "LoadPackagedLibrary", "GetCurrentPackageFullName",
}
DENY_PREFIXES = ("PathCch",)

# RtlPcToFileHeader is fine from ntdll (it exists there on Windows 7); kernel32 only forwards it on Win8+.
DENY_UNLESS_NTDLL = {"RtlPcToFileHeader"}

# Need a Windows 7 update (KB2533623): warn, do not fail.
WARN = {"AddDllDirectory", "RemoveDllDirectory", "SetDefaultDllDirectories"}

DENY_MODULES = {"shcore.dll"}


def iter_binaries(root):
    for base, _dirs, files in os.walk(root):
        for name in sorted(files):
            if name.lower().endswith((".dll", ".exe")):
                yield os.path.join(base, name)


def iter_imports(pe):
    """Yield (module_lower, name_or_None, hint_name_rva_or_None) for normal and delay-load imports."""
    for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
        for entry in getattr(pe, attr, []) or []:
            module = entry.dll.decode("ascii", "replace").lower()
            for imp in entry.imports:
                name = imp.name.decode("ascii", "replace") if imp.name else None
                yield module, name, getattr(imp, "hint_name_table_rva", None)


def load(path):
    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories(
        directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
        ]
    )
    return pe


def cmd_patch(root):
    scanned = patched_files = patched_imports = 0
    for path in iter_binaries(root):
        scanned += 1
        pe = load(path)
        edits = []
        for module, name, hn_rva in iter_imports(pe):
            new = RENAMES.get((module, name))
            if new is None or hn_rva is None:
                continue
            assert len(new) <= len(name)
            off = pe.get_offset_from_rva(hn_rva) + 2  # skip the 2-byte hint
            edits.append((off, name, new))
        pe.close()
        if not edits:
            continue
        with open(path, "rb") as fh:
            data = bytearray(fh.read())
        for off, old, new in edits:
            if bytes(data[off:off + len(old)]) != old.encode("ascii"):
                print(f"ERROR: {path}: expected {old!r} at file offset {off:#x}", file=sys.stderr)
                return 1
            data[off:off + len(old) + 1] = new.encode("ascii") + b"\x00" * (len(old) - len(new) + 1)
        with open(path, "wb") as fh:
            fh.write(data)
        patched_files += 1
        patched_imports += len(edits)
        print(f"patched {os.path.relpath(path, root)}: {len(edits)} import(s)")
    print(f"scanned {scanned} file(s), patched {patched_imports} import(s) in {patched_files} file(s)")
    if scanned == 0:
        print("ERROR: no DLL/EXE files found under " + root, file=sys.stderr)
        return 1
    return 0


def cmd_check(root):
    scanned = 0
    violations = []  # (relpath, module, name, why)
    warnings = []
    machines = {}
    for path in iter_binaries(root):
        scanned += 1
        rel = os.path.relpath(path, root)
        pe = load(path)
        machines[pe.FILE_HEADER.Machine] = machines.get(pe.FILE_HEADER.Machine, 0) + 1
        reported_modules = set()
        for module, name, _ in iter_imports(pe):
            if module not in reported_modules:
                if module.startswith(("api-ms-", "ext-ms-")):
                    violations.append((rel, module, "*", "API-set DLL (not present on Windows 7)"))
                    reported_modules.add(module)
                elif module in DENY_MODULES:
                    violations.append((rel, module, "*", "module is Windows 8.1+"))
                    reported_modules.add(module)
            if not name:
                continue
            if name in DENY or name.startswith(DENY_PREFIXES):
                violations.append((rel, module, name, "Windows 8+ API"))
            elif name in DENY_UNLESS_NTDLL and module != "ntdll.dll":
                violations.append((rel, module, name, "only forwarded by kernel32 on Windows 8+"))
            elif name in WARN:
                warnings.append((rel, module, name, "needs KB2533623 on Windows 7"))
        pe.close()

    print(f"scanned {scanned} file(s); machine types: "
          + ", ".join(f"{hex(m)} x{n}" for m, n in sorted(machines.items())))
    for rel, module, name, why in warnings:
        print(f"WARNING {rel}: {module}!{name} - {why}")

    if scanned == 0:
        print(f"::error::No DLL/EXE files found under {root}; refusing to report a pass.")
        return 1

    if violations:
        by_import = {}
        for rel, module, name, why in violations:
            by_import.setdefault((module, name, why), []).append(rel)
        print(f"FAIL: {len(violations)} non-Windows-7 import(s) in "
              f"{len({v[0] for v in violations})} file(s)")
        for (module, name, why), files in sorted(by_import.items()):
            print(f"  {module}!{name} ({why}) <- {len(files)} file(s), e.g. {', '.join(files[:3])}")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write("## Win7 import check: FAILED\n\n| Import | Why | Files |\n|---|---|---|\n")
                for (module, name, why), files in sorted(by_import.items()):
                    fh.write(f"| `{module}!{name}` | {why} | {len(files)} (e.g. `{files[0]}`) |\n")
        for (module, name, why), files in sorted(by_import.items()):
            print(f"::error::Win7 import check: {module}!{name} ({why}) in {len(files)} file(s), e.g. {files[0]}")
        return 1

    print("PASS: no non-Windows-7 imports found")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"## Win7 import check: passed\n\nScanned {scanned} files.\n")
    return 0


def cmd_inventory(root):
    """Print every file and every distinct module!function imported (for manual review)."""
    files = list(iter_binaries(root))
    print(f"{len(files)} file(s):")
    table = {}
    for path in files:
        rel = os.path.relpath(path, root)
        pe = load(path)
        print(f"  {rel} ({hex(pe.FILE_HEADER.Machine)})")
        for module, name, _ in iter_imports(pe):
            table.setdefault((module, name or "?"), set()).add(rel)
        pe.close()
    print(f"{len(table)} distinct import(s): module!function <number of files>")
    for (module, name), fs in sorted(table.items()):
        print(f"{module}!{name} {len(fs)}")
    return 0 if files else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["patch", "check", "inventory"])
    ap.add_argument("directory")
    args = ap.parse_args()
    return {"patch": cmd_patch, "check": cmd_check, "inventory": cmd_inventory}[args.command](args.directory)


if __name__ == "__main__":
    sys.exit(main())
