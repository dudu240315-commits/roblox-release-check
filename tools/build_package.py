#!/usr/bin/env python3
"""Build and verify a deterministic install ZIP for this skill."""
from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT.parent / f"{ROOT.name}.zip"
MANIFEST = ROOT / "tools/package_manifest.txt"
REQUIRED = {
    "SKILL.md",
    "README.md",
    ".github/workflows/publish-release.yml",
    "agents/openai.yaml",
    "references/review-guide.md",
    "tools/package_manifest.txt",
}
SENSITIVE_NAMES = {
    ".env",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "secrets.json",
    "id_rsa",
    "id_ed25519",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".p8", ".secret"}
BACKUP_SUFFIXES = (".backup", ".bak", ".old", ".orig", ".save", ".swp", ".tmp", "~")
SENSITIVE_DIRECTORIES = {".env", ".ssh", ".aws", ".gnupg", ".azure", ".docker"}
WINDOWS_RESERVED_NAMES = {
    "con", "prn", "aux", "nul",
    *(f"com{number}" for number in range(1, 10)),
    *(f"lpt{number}" for number in range(1, 10)),
    *(f"com{digit}" for digit in "¹²³"),
    *(f"lpt{digit}" for digit in "¹²³"),
}
TEXT_SUFFIXES = {".md", ".py", ".luau", ".txt", ".yaml", ".yml"}
TEXT_FILENAMES = {".gitignore"}


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def is_sensitive_name(name: str) -> bool:
    candidate = name.lower()
    while True:
        if (
            candidate in SENSITIVE_NAMES
            or candidate.startswith(".env.")
            or Path(candidate).suffix in SENSITIVE_SUFFIXES
        ):
            return True
        backup_suffix = next((suffix for suffix in BACKUP_SUFFIXES if candidate.endswith(suffix)), None)
        if backup_suffix is None:
            return False
        candidate = candidate[: -len(backup_suffix)]


def is_windows_reserved_name(component: str) -> bool:
    base_name = component.split(".", 1)[0].rstrip(" ").casefold()
    return base_name in WINDOWS_RESERVED_NAMES


def is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None and is_junction():
        return True
    try:
        attributes = path.lstat().st_file_attributes
    except (AttributeError, OSError):
        return False
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def stable_file_bytes(path: Path) -> bytes:
    raw = path.read_bytes()
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name.lower() not in TEXT_FILENAMES:
        return raw
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.rstrip("\n") + ("\n" if normalized else "")
    return normalized.encode("utf-8")


def package_files() -> list[Path]:
    if not MANIFEST.is_file():
        fail("missing tools/package_manifest.txt")

    entries: list[tuple[str, Path]] = []
    seen: set[str] = set()
    seen_normalized: set[str] = set()
    for line_number, raw in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), start=1):
        normalized = raw.strip()
        if not normalized or normalized.startswith("#"):
            continue
        relative = raw
        if relative != normalized:
            fail(f"unsafe package path with surrounding whitespace on manifest line {line_number}")
        parsed = PurePosixPath(relative)
        windows_path = PureWindowsPath(relative)
        if (
            "\\" in relative
            or ":" in relative
            or parsed.is_absolute()
            or windows_path.is_absolute()
            or bool(windows_path.drive)
            or any(part.endswith((".", " ")) for part in parsed.parts)
            or any(part in {".", ".."} for part in parsed.parts)
            or any(is_windows_reserved_name(part) for part in parsed.parts)
            or parsed.as_posix() != relative
        ):
            fail(f"unsafe package path on manifest line {line_number}: {relative}")
        if relative in seen:
            fail(f"duplicate package path on manifest line {line_number}: {relative}")
        normalized_path = unicodedata.normalize("NFC", relative).casefold()
        if normalized_path in seen_normalized:
            fail(f"duplicate package path after case/Unicode normalization on manifest line {line_number}: {relative}")
        seen.add(relative)
        seen_normalized.add(normalized_path)
        if any(part.lower() in SENSITIVE_DIRECTORIES for part in parsed.parts[:-1]):
            fail(f"sensitive directory cannot be packaged: {relative}")
        if is_sensitive_name(parsed.name):
            fail(f"sensitive file cannot be packaged: {relative}")

        path = ROOT.joinpath(*parsed.parts)
        current = ROOT
        for part in parsed.parts:
            current = current / part
            if is_reparse_point(current):
                fail(f"symbolic links and junctions are not packaged: {relative}")
        if not path.is_file():
            fail(f"manifest file is missing: {relative}")
        if path.stat().st_nlink > 1:
            fail(f"hard linked files are not packaged: {relative}")
        try:
            resolved_relative = path.resolve().relative_to(ROOT.resolve())
        except ValueError:
            fail(f"package path resolves outside the package root: {relative}")
        if any(part.lower() in SENSITIVE_DIRECTORIES for part in resolved_relative.parts[:-1]):
            fail(f"sensitive directory cannot be packaged: {relative}")
        entries.append((relative, path))

    missing = REQUIRED - seen
    if missing:
        fail("manifest is missing required files: " + ", ".join(sorted(missing)))
    if (ROOT / "LICENSE").is_file() and "LICENSE" not in seen:
        fail("LICENSE exists but is not listed in the package manifest")
    entries.sort(key=lambda item: item[0])
    files = [path for _, path in entries]
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"destination ZIP (default: {DEFAULT_OUTPUT})",
    )
    args = parser.parse_args()

    output = args.output.expanduser().resolve()
    try:
        output_relative = output.relative_to(ROOT)
    except ValueError:
        output_relative = None
    if output_relative and (not output_relative.parts or output_relative.parts[0] != "dist"):
        fail("an output inside the package must be under dist/ so it cannot enter the archive")

    files = package_files()
    if output.exists() and any(os.path.samefile(output, path) for path in files):
        fail("output ZIP must not be the same file as a package source")
    relative_files = {path.relative_to(ROOT).as_posix() for path in files}
    missing = REQUIRED - relative_files
    if missing:
        fail("missing required files: " + ", ".join(sorted(missing)))

    output.parent.mkdir(parents=True, exist_ok=True)
    # Stored entries keep archive bytes identical across OS-specific zlib builds.
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for path in files:
            relative = path.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(f"{ROOT.name}/{relative}", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, stable_file_bytes(path))

    expected_names = {f"{ROOT.name}/{relative}" for relative in relative_files}
    with zipfile.ZipFile(output, "r") as archive:
        names = set(archive.namelist())
        if names != expected_names:
            fail("archive contents do not match the package files")
        if any("__pycache__" in PurePosixPath(name).parts or name.endswith((".pyc", ".pyo")) for name in names):
            fail("archive contains generated Python cache files")
        bad_entry = archive.testzip()
        if bad_entry is not None:
            fail(f"CRC check failed for {bad_entry}")

    checksum = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"PASS: {output} ({len(expected_names)} files, top-level {ROOT.name}/, CRC OK)")
    print(f"SHA-256: {checksum}")


if __name__ == "__main__":
    main()

