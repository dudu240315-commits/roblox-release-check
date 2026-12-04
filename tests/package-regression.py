#!/usr/bin/env python3
"""Exercise the package allowlist using a disposable copy of this repository."""
from __future__ import annotations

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

        for result in (run(repo, *validate_args), run(repo, *build_args)):
            require(result.returncode == 0, f"baseline failed:\n{result.stdout}\n{result.stderr}")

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
                require("symbolic links are not packaged" in result.stderr, "missing symlink diagnostic")
            print("PASS: symlink to an outside file was rejected by both checks")
        else:
            print("SKIP: symlink case unavailable on this system")

    print("PASS: allowlist excludes unlisted files and rejects sensitive directories/backups, path aliases/collisions, NTFS streams, traversal, drive, and UNC paths; protocol-relative links pass")


if __name__ == "__main__":
    main()
