#!/usr/bin/env python3
"""Exercise the package allowlist using a disposable copy of this repository."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


SOURCE_ROOT = Path(__file__).resolve().parents[1]


def run(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="roblox-release-check-") as temp_name:
        temp_root = Path(temp_name)
        repo = temp_root / "roblox-release-check"
        shutil.copytree(
            SOURCE_ROOT,
            repo,
            symlinks=True,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "*.pyo", "dist"),
        )
        archive = temp_root / "install.zip"
        validate_args = ("tools/validate_package.py",)
        build_args = ("tools/build_package.py", "--output", str(archive))

        validate_result = run(repo, *validate_args)
        build_result = run(repo, *build_args)
        for result in (validate_result, build_result):
            require(result.returncode == 0, f"baseline failed:\n{result.stdout}\n{result.stderr}")
        expected_checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
        require(f"SHA-256: {expected_checksum}" in build_result.stdout, "builder checksum did not match the archive")
        with zipfile.ZipFile(archive) as package:
            require(
                all(entry.compress_type == zipfile.ZIP_STORED for entry in package.infolist()),
                "archive compression must stay cross-platform reproducible",
            )
            require(
                all(entry.create_system == 3 for entry in package.infolist()),
                "archive creator metadata must stay cross-platform reproducible",
            )

        newline_source = repo / "README.md"
        original_newline_bytes = newline_source.read_bytes()
        canonical_newlines = original_newline_bytes.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        crlf_with_extra_blank_lines = canonical_newlines.rstrip(b"\n").replace(b"\n", b"\r\n") + b"\r\n\r\n"
        newline_source.write_bytes(crlf_with_extra_blank_lines)
        newline_archive = temp_root / "install-crlf.zip"
        newline_result = run(repo, "tools/build_package.py", "--output", str(newline_archive))
        require(newline_result.returncode == 0, f"CRLF build failed:\n{newline_result.stderr}")
        require(
            hashlib.sha256(newline_archive.read_bytes()).hexdigest() == expected_checksum,
            "archive checksum changed with CRLF line endings or trailing blank lines",
        )
        newline_source.write_bytes(original_newline_bytes)

        binary_source = repo / "dist" / "fixture.png"
        binary_source.parent.mkdir(parents=True, exist_ok=True)
        binary_bytes = b"\x89PNG\r\n\x1a\n\x00\xff"
        binary_source.write_bytes(binary_bytes)
        manifest = repo / "tools/package_manifest.txt"
        original_manifest = manifest.read_text(encoding="utf-8")
        manifest.write_text(original_manifest + "dist/fixture.png\n", encoding="utf-8")
        binary_archive = temp_root / "install-binary.zip"
        binary_result = run(repo, "tools/build_package.py", "--output", str(binary_archive))
        require(binary_result.returncode == 0, f"binary fixture build failed:\n{binary_result.stderr}")
        with zipfile.ZipFile(binary_archive) as package:
            require(
                package.read("roblox-release-check/dist/fixture.png") == binary_bytes,
                "binary package files were changed by newline normalization",
            )
        manifest.write_text(original_manifest, encoding="utf-8")

        # Unlisted local secrets and notes must stay out of the archive.
        local_secret = repo / ".env.local"
        local_secret.write_text("placeholder=not-a-real-secret\n", encoding="utf-8")
        result = run(repo, *build_args)
        require(result.returncode == 0, f"unlisted file blocked the build:\n{result.stderr}")
        with zipfile.ZipFile(archive) as package:
            require(
                all(not name.endswith("/.env.local") for name in package.namelist()),
                "unlisted .env.local entered the archive",
            )

        manifest = repo / "tools/package_manifest.txt"
        original_manifest = manifest.read_text(encoding="utf-8")
        license_file = repo / "LICENSE"
        license_file.write_text("placeholder license text for a disposable regression only\n", encoding="utf-8")
        for args in (validate_args, build_args):
            result = run(repo, *args)
            require(result.returncode != 0, "an unlisted LICENSE file was accepted")
            require("LICENSE exists but is not listed" in result.stderr, "missing LICENSE manifest diagnostic")
        manifest.write_text(original_manifest + "LICENSE\n", encoding="utf-8")
        for args in (validate_args, build_args):
            result = run(repo, *args)
            require(result.returncode == 0, f"a listed LICENSE file was rejected:\n{result.stderr}")
        manifest.write_text(original_manifest, encoding="utf-8")
        license_file.unlink()

        manifest.write_text(original_manifest + ".env.local\n", encoding="utf-8")
        for args in (validate_args, build_args):
            result = run(repo, *args)
            combined = result.stdout + result.stderr
            require(result.returncode != 0, "a listed .env.local was accepted")
            require("sensitive file cannot be packaged" in combined, "missing sensitive-file diagnostic")

        for backup_name in ("credentials.json.bak", "secrets.json.old", "id_rsa.backup", "sample.pem~"):
            backup_file = repo / backup_name
            backup_file.write_text("placeholder=not-a-real-secret\n", encoding="utf-8")
            manifest.write_text(original_manifest + backup_name + "\n", encoding="utf-8")
            for args in (validate_args, build_args):
                result = run(repo, *args)
                combined = result.stdout + result.stderr
                require(result.returncode != 0, f"a sensitive backup file was accepted: {backup_name}")
                require("sensitive file cannot be packaged" in combined, "missing sensitive-backup diagnostic")

        for sensitive_path in (".env/production", ".ssh/config", ".aws/credentials"):
            target = repo / sensitive_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("placeholder=not-a-real-secret\n", encoding="utf-8")
            manifest.write_text(original_manifest + sensitive_path + "\n", encoding="utf-8")
            for args in (validate_args, build_args):
                result = run(repo, *args)
                combined = result.stdout + result.stderr
                require(result.returncode != 0, f"a file in a sensitive directory was accepted: {sensitive_path}")
                require("sensitive directory cannot be packaged" in combined, "missing sensitive-directory diagnostic")

        manifest.write_text(original_manifest + "readme.md\n", encoding="utf-8")
        for args in (validate_args, build_args):
            result = run(repo, *args)
            require(result.returncode != 0, "a case-insensitive manifest collision was accepted")
            require("duplicate package path" in result.stderr, "missing normalized-duplicate diagnostic")

        manifest.write_text(original_manifest, encoding="utf-8")
        readme = repo / "README.md"
        original_readme = readme.read_text(encoding="utf-8")
        readme.write_text(original_readme + "\n[External](//example.com/path)\n", encoding="utf-8")
        result = run(repo, *validate_args)
        require(result.returncode == 0, f"protocol-relative link was treated as local:\n{result.stderr}")

        # On Windows, trailing dots/spaces can alias a canonical protected file.
        (repo / ".npmrc").write_text("placeholder=not-a-real-secret\n", encoding="utf-8")
        (repo / "sample.pem").write_text("placeholder=not-a-real-key\n", encoding="utf-8")
        if sys.platform == "win32":
            require((repo / ".npmrc.").is_file(), "Windows fixture did not resolve the trailing-dot alias")
            require((repo / "sample.pem ").is_file(), "Windows fixture did not resolve the trailing-space alias")
            alternate_stream = Path(str(repo / "sample.pem") + ":payload")
            alternate_stream.write_text("placeholder=not-a-real-stream\n", encoding="utf-8")
            require(alternate_stream.is_file(), "Windows fixture did not create the NTFS alternate stream")
        for unsafe_path in (
            "../outside.txt",
            "C:/outside.txt",
            "C:outside.txt",
            "//server/share/outside.txt",
            ".npmrc.",
            "sample.pem.",
            "sample.pem ",
            "sample.pem:payload",
            "folder /safe.txt",
        ):
            manifest.write_text(original_manifest + unsafe_path + "\n", encoding="utf-8")
            for args in (validate_args, build_args):
                result = run(repo, *args)
                combined = result.stdout + result.stderr
                require(result.returncode != 0, f"unsafe path was accepted: {unsafe_path}")
                require("unsafe package path" in combined, "missing unsafe-path diagnostic")

        # These names are ordinary files on POSIX but reserved by Windows, even with extensions.
        for reserved_path in ("CON.txt", "nested/NUL.tar.gz", "COM¹.log", "LPT³.md"):
            if sys.platform != "win32":
                target = repo / reserved_path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("benign regression fixture\n", encoding="utf-8")
            manifest.write_text(original_manifest + reserved_path + "\n", encoding="utf-8")
            for args in (validate_args, build_args):
                result = run(repo, *args)
                combined = result.stdout + result.stderr
                require(result.returncode != 0, f"reserved Windows device path was accepted: {reserved_path}")
                require("unsafe package path" in combined, "missing reserved-device diagnostic")

        outside_file = temp_root / "outside.txt"
        outside_file.write_text("placeholder=not-a-real-secret\n", encoding="utf-8")
        symlink = repo / "outside-link.txt"
        try:
            symlink.symlink_to(outside_file)
        except (NotImplementedError, OSError):
            symlink_supported = False
        else:
            symlink_supported = True
        if symlink_supported:
            manifest.write_text(original_manifest + "outside-link.txt\n", encoding="utf-8")
            for args in (validate_args, build_args):
                result = run(repo, *args)
                require(result.returncode != 0, "a symlink to an outside file was accepted")
                require("symbolic links and junctions are not packaged" in result.stderr, "missing symlink diagnostic")
            print("PASS: symlink to an outside file was rejected by both checks")
        else:
            print("SKIP: symlink case unavailable on this system")

        manifest.write_text(original_manifest, encoding="utf-8")
        if sys.platform == "win32":
            junction = repo / "sensitive-alias"
            sensitive_directory = repo / ".ssh"
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(junction), str(sensitive_directory)],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                manifest.write_text(original_manifest + "sensitive-alias/config\n", encoding="utf-8")
                for args in (validate_args, build_args):
                    checked = run(repo, *args)
                    require(checked.returncode != 0, "a junction into a sensitive directory was accepted")
                    require("junctions are not packaged" in checked.stderr, "missing junction diagnostic")
                print("PASS: junction into a sensitive directory was rejected")
            else:
                print("SKIP: junction creation unavailable on this system")

        manifest.write_text(original_manifest, encoding="utf-8")
        hardlink = repo / "linked-secret.txt"
        try:
            hardlink.hardlink_to(outside_file)
        except (NotImplementedError, OSError):
            print("SKIP: hardlink case unavailable on this system")
        else:
            manifest.write_text(original_manifest + "linked-secret.txt\n", encoding="utf-8")
            for args in (validate_args, build_args):
                result = run(repo, *args)
                require(result.returncode != 0, "a hardlink to an outside file was accepted")
                require("hard linked files are not packaged" in result.stderr, "missing hardlink diagnostic")
            print("PASS: hardlink to an outside file was rejected by both checks")

        # A destination hardlinked to a source must be rejected before ZIP open can truncate it.
        source = repo / "README.md"
        source_before = source.read_bytes()
        output_dir = repo / "dist"
        output_dir.mkdir(exist_ok=True)
        linked_output = output_dir / "output.zip"
        try:
            linked_output.hardlink_to(source)
        except (NotImplementedError, OSError):
            print("SKIP: output hardlink case unavailable on this system")
        else:
            result = run(repo, "tools/build_package.py", "--output", str(linked_output))
            require(result.returncode != 0, "output hardlink to a package source was accepted")
            require(source.read_bytes() == source_before, "output hardlink truncated its source file")
        linked_output.unlink(missing_ok=True)

        same_output_source = output_dir / "source.txt"
        same_output_source.write_text("placeholder source\n", encoding="utf-8")
        manifest.write_text(original_manifest + "dist/source.txt\n", encoding="utf-8")
        source_before = same_output_source.read_bytes()
        result = run(repo, "tools/build_package.py", "--output", str(same_output_source))
        require(result.returncode != 0, "builder overwrote a manifest-listed output source")
        require("output ZIP must not be the same file" in result.stderr, "missing output/source diagnostic")
        require(same_output_source.read_bytes() == source_before, "builder truncated its output source")

    print("PASS: allowlist/path safeguards; archive SHA-256 ignores text newline variance and preserves binary files")


if __name__ == "__main__":
    main()

