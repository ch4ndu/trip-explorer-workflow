#!/usr/bin/env python3
"""Build or verify an offline, versioned TRIP Explorer source bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
from validate_package import REQUIRED, REQUIRED_RUNTIME

MAX_BUNDLE_BYTES = 32 * 1024 * 1024
TOP_FILES = ("README.md", "VERSION", "RELEASE_NOTES.md", "MILESTONES.md")
PACKAGE_FILES = ("SKILL.md", "VERSION", "runtime-files.json")
TREES = {
    "agents": {".yaml"}, "assets/templates": {".md", ".yaml", ".json"},
    "references": {".md"}, "scripts": {".py"}, "tests": {".py"},
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sources(root: Path) -> dict[str, bytes]:
    paths = [root / name for name in TOP_FILES]
    package = root / "trip-explorer-install"
    if package.is_symlink():
        raise ValueError("symlink in source tree: trip-explorer-install")
    paths.extend(package / name for name in PACKAGE_FILES)
    for directory, suffixes in TREES.items():
        tree = package / directory
        if not tree.is_dir():
            raise ValueError(f"missing source directory: {directory}")
        for directory_path, subdirectories, filenames in os.walk(tree, followlinks=False):
            subdirectories[:] = sorted(name for name in subdirectories
                                       if not name.startswith(".") and name not in ("__pycache__", "node_modules"))
            for name in subdirectories + sorted(filenames):
                path = Path(directory_path) / name
                if name.startswith("."):
                    continue
                if path.is_symlink():
                    raise ValueError(f"symlink in source tree: {path.relative_to(root)}")
                if path.is_file() and path.suffix in suffixes:
                    # Runtime/source scripts and tests have explicit entrypoint names.
                    if directory == "scripts" and (path.parent != tree or name not in REQUIRED_RUNTIME | {"install.py", "export_bundle.py", "validate_package.py"}):
                        continue
                    if directory == "tests" and (path.parent != tree or not name.startswith("test_")):
                        continue
                    paths.append(path)
    result = {}
    for path in sorted(paths):
        cursor = path
        while cursor != root:
            if cursor.is_symlink():
                raise ValueError(f"symlink in source tree: {cursor.relative_to(root)}")
            cursor = cursor.parent
        if not path.is_file():
            raise ValueError(f"missing source file: {path.relative_to(root)}")
        result[path.relative_to(root).as_posix()] = path.read_bytes()
    if sum(map(len, result.values())) > MAX_BUNDLE_BYTES:
        raise ValueError("bundle source exceeds size limit")
    return result


def source_identity(root: Path) -> dict:
    revision = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=False)
    status = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--",
                             *TOP_FILES, "trip-explorer-install"],
                            capture_output=True, text=True, check=False)
    return {"commit": revision.stdout.strip() if revision.returncode == 0 else None,
            "dirty": bool(status.stdout) if status.returncode == 0 else None}


def export_bundle(root: Path, output: Path) -> dict:
    root = root.resolve(strict=True)
    files = sources(root)
    version = files["VERSION"].decode().strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("invalid source version")
    if files["trip-explorer-install/VERSION"].decode().strip() != version:
        raise ValueError("root and installer VERSION differ")
    validation = subprocess.run([sys.executable, str(root / "trip-explorer-install/scripts/validate_package.py"),
                                 "--root", str(root / "trip-explorer-install")],
                                capture_output=True, text=True, check=False)
    if validation.returncode != 0:
        raise ValueError("package validation failed: " + validation.stdout.strip())
    manifest = {"schema_version": 1, "version": version, "source": source_identity(root),
                "files": {name: digest(data) for name, data in files.items()}}
    prefix = f"trip-explorer-workflow-{version}/"
    output.parent.mkdir(parents=True, exist_ok=True)
    checksum = output.with_name(output.name + ".sha256")
    if output.exists() or output.is_symlink() or checksum.exists() or checksum.is_symlink():
        raise ValueError("bundle and checksum paths must be unused")
    with tempfile.TemporaryDirectory(prefix=".bundle-", dir=output.parent) as temporary:
        archive = Path(temporary) / "bundle.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            entries = {**files, "bundle-manifest.json": (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()}
            for name, data in sorted(entries.items()):
                info = zipfile.ZipInfo(prefix + name, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                bundle.writestr(info, data)
        verify_bundle(archive)
        # Link is an atomic create-if-absent; an existing output is never replaced.
        os.link(archive, output)
    with checksum.open("x", encoding="utf-8") as stream:
        stream.write(f"{digest(output.read_bytes())}  {output.name}\n")
    return {"archive": str(output), "checksum": str(checksum), "version": version,
            "source": manifest["source"], "files": len(files)}


def verify_bundle(path: Path) -> dict:
    if path.stat().st_size > MAX_BUNDLE_BYTES:
        raise ValueError("archive exceeds size limit")
    with zipfile.ZipFile(path) as bundle:
        entries = bundle.infolist()
        names = [info.filename for info in entries]
        if len(names) != len(set(names)) or not names:
            raise ValueError("archive contains duplicate names or is empty")
        if sum(info.file_size for info in entries) > MAX_BUNDLE_BYTES:
            raise ValueError("uncompressed archive exceeds size limit")
        for info in entries:
            name = PurePosixPath(info.filename)
            mode = info.external_attr >> 16
            if name.is_absolute() or ".." in name.parts or "\\" in info.filename or len(name.parts) < 2 or str(name) != info.filename:
                raise ValueError("unsafe archive path")
            if info.is_dir() or stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG)):
                raise ValueError("archive may contain only regular files")
        prefix = names[0].split("/")[0] + "/"
        if any(not name.startswith(prefix) for name in names):
            raise ValueError("archive has multiple roots")
        manifest = json.loads(bundle.read(prefix + "bundle-manifest.json"))
        if not isinstance(manifest, dict):
            raise ValueError("bundle manifest must be a JSON object")
        version = manifest.get("version")
        if manifest.get("schema_version") != 1 or not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("invalid bundle manifest")
        if prefix != f"trip-explorer-workflow-{version}/":
            raise ValueError("archive root does not match version")
        expected = manifest.get("files")
        if not isinstance(expected, dict):
            raise ValueError("manifest requires file checksums")
        actual = {name[len(prefix):]: digest(bundle.read(name)) for name in names
                  if name != prefix + "bundle-manifest.json"}
        if actual != expected:
            raise ValueError("bundle contents do not match manifest checksums")
        required = {*TOP_FILES, *("trip-explorer-install/" + name for name in (*PACKAGE_FILES, *REQUIRED))}
        if not required.issubset(actual):
            raise ValueError("bundle lacks required source files")
        runtime = json.loads(bundle.read(prefix + "trip-explorer-install/runtime-files.json"))
        if not isinstance(runtime, list) or not runtime or any(
            not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]*\.py", name)
            or "trip-explorer-install/scripts/" + name not in actual for name in runtime
        ) or len(runtime) != len(set(runtime)):
            raise ValueError("invalid or incomplete runtime manifest")
        if not REQUIRED_RUNTIME.issubset(runtime):
            raise ValueError("runtime manifest omits required helpers")
        for name in ("VERSION", "trip-explorer-install/VERSION"):
            if bundle.read(prefix + name).decode().strip() != version:
                raise ValueError("bundle version mismatch")
    return {"valid": True, "version": version, "files": len(actual), "source": manifest.get("source")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--output", type=Path, help="Unused .zip output path")
    operation.add_argument("--verify", type=Path, help="Verify checksums without extracting or executing bundle code")
    args = parser.parse_args()
    try:
        report = verify_bundle(args.verify) if args.verify else export_bundle(args.root, args.output)
    except (OSError, ValueError, KeyError, RecursionError, zipfile.BadZipFile) as error:
        print(json.dumps({"valid": False, "error": str(error)}, sort_keys=True))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
