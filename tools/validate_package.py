#!/usr/bin/env python3
"""Dependency-free packaging checks; does not run Luau or certify skill behavior."""
from __future__ import annotations

import re
import stat
import sys
import unicodedata
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "SKILL.md",
    "README.md",
    "VALIDATION.md",
    "CONTRIBUTING.md",
    "PUBLISHING.md",
    "SECURITY.md",
    ".gitignore",
    ".github/workflows/validate.yml",
    ".github/workflows/publish-release.yml",
    "agents/openai.yaml",
    "references/review-guide.md",
    "tests/security-server.luau",
    "tests/security-client.luau",
    "tests/studio-regression.luau",
    "tests/failure-regression.luau",
    "tests/receipt-regression.luau",
    "tests/MUTATIONS.md",
    "tests/package-regression.py",
    "tools/build_package.py",
    "tools/package_manifest.txt",
)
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


for relative in REQUIRED:
    if not (ROOT / relative).is_file():
        fail(f"missing required package file: {relative}")

manifest_path = ROOT / "tools/package_manifest.txt"
manifest_entries: list[str] = []
manifest_normalized: set[str] = set()
for line_number, raw in enumerate(manifest_path.read_text(encoding="utf-8").splitlines(), start=1):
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
    if is_sensitive_name(parsed.name):
        fail(f"sensitive file cannot be packaged: {relative}")
    if relative in manifest_entries:
        fail(f"duplicate package path in manifest: {relative}")
    normalized_path = unicodedata.normalize("NFC", relative).casefold()
    if normalized_path in manifest_normalized:
        fail(f"duplicate package path after case/Unicode normalization: {relative}")
    manifest_normalized.add(normalized_path)
    if any(part.lower() in SENSITIVE_DIRECTORIES for part in parsed.parts[:-1]):
        fail(f"sensitive directory cannot be packaged: {relative}")
    target = ROOT
    for part in parsed.parts:
        target = target / part
        if is_reparse_point(target):
            fail(f"symbolic links and junctions are not packaged: {relative}")
    try:
        resolved_relative = target.resolve().relative_to(ROOT.resolve())
    except ValueError:
        fail(f"package path resolves outside the package root: {relative}")
    if any(part.lower() in SENSITIVE_DIRECTORIES for part in resolved_relative.parts[:-1]):
        fail(f"sensitive directory cannot be packaged: {relative}")
    if not target.is_file():
        fail(f"manifest file does not exist: {relative}")
    if target.stat().st_nlink > 1:
        fail(f"hard linked files are not packaged: {relative}")
    manifest_entries.append(relative)

if not set(REQUIRED).issubset(manifest_entries):
    fail("package manifest does not include all required package files")
if (ROOT / "LICENSE").is_file() and "LICENSE" not in manifest_entries:
    fail("LICENSE exists but is not listed in the package manifest")

for path in ROOT.rglob("*"):
    if path.is_dir() and path.name == "__pycache__":
        fail(f"generated Python cache directory must not be packaged: {path.relative_to(ROOT)}")
    if path.is_file() and (path.suffix in {".pyc", ".pyo"}):
        fail(f"generated Python bytecode must not be packaged: {path.relative_to(ROOT)}")

skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", skill, re.S)
if not match:
    fail("SKILL.md is missing frontmatter delimiters")
# These lightweight checks catch common packaging mistakes; this script does
# not parse or validate the full YAML specification.
frontmatter = match.group(1)
name = re.search(r"(?m)^name:\s*([a-z0-9-]+)\s*$", frontmatter)
description = re.search(r"(?m)^description:\s*(\S.*)$", frontmatter)
if not name or name.group(1) != ROOT.name:
    fail("frontmatter name must match the skill folder name")
if not description:
    fail("frontmatter description must be non-empty")
if len(description.group(1)) > 1024:
    fail("frontmatter description exceeds 1024 characters")

metadata = (ROOT / "agents/openai.yaml").read_text(encoding="utf-8")
for key in ("display_name", "short_description", "default_prompt"):
    if not re.search(rf"(?m)^\s*{key}:\s*\"[^\"]+\"\s*$", metadata):
        fail(f"agents/openai.yaml is missing a quoted {key}")
if "$roblox-release-check" not in metadata:
    fail("default_prompt must invoke $roblox-release-check")

for path in ROOT.rglob("*.md"):
    if any(part in {".git", ".github"} for part in path.parts):
        continue
    content = path.read_text(encoding="utf-8")
    if re.search(r"(?m)^\s*\[TODO:[^\]]*\]\s*$", content):
        fail(f"unfinished TODO placeholder in {path.relative_to(ROOT)}")
    for target in re.findall(r"!?(?:\[[^\]]*\])\(([^)]+)\)", content):
        target = target.strip().split()[0] if target.strip() else ""
        if not target or target.startswith(("https://", "http://", "//", "mailto:", "#")):
            continue
        local = unquote(target.split("#", 1)[0])
        if not local:
            continue
        resolved = (path.parent / local).resolve()
        if ROOT.resolve() not in resolved.parents and resolved != ROOT.resolve():
            fail(f"link escapes package in {path.relative_to(ROOT)}: {target}")
        if not resolved.exists():
            fail(f"broken local link in {path.relative_to(ROOT)}: {target}")

print(f"PASS: package structure, metadata, placeholders, and local links ({len(REQUIRED)} required files)")
print("NOTE: this check does not run Luau/Studio tests or assess security-review accuracy")
if not (ROOT / "LICENSE").exists():
    print("ACTION: choose a license and add LICENSE before inviting reuse")

