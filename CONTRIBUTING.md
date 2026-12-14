# Contributing

Thanks for helping improve Roblox Release Check.

## Before opening a pull request

- Run `python tools/validate_package.py` from the repository root.
- Run `python tests/package-regression.py` to check unlisted files, secret-name filters, path traversal, Windows path aliases and reserved device names, and symlinks where supported.
- Build and inspect the install archive with `python tools/build_package.py --output dist/roblox-release-check.zip`.
- Check that the printed SHA-256 matches the generated ZIP, especially when validating a downloaded artifact.
- For instruction or test changes, describe a realistic Roblox case and the expected result.
- Keep Studio-only tests clearly labeled. Do not describe static or mock tests as Roblox runtime coverage.
- Update `VALIDATION.md` when a check was actually run; include the environment and limitations.
- Do not include player data, credentials, private experience code, or purchase identifiers.

Use the repository's issue forms for bug reports and feature ideas. For security issues, follow `SECURITY.md` instead of opening a public issue.

GitHub Actions runs the package validator, allowlist regression, and install archive build. It does not run Roblox Studio or certify security findings.

