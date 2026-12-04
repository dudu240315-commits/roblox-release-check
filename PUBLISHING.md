# GitHub release checklist

Repository: [github.com/dudu240315-commits/roblox-release-check](https://github.com/dudu240315-commits/roblox-release-check) (public).

## Prepared in this package

- Skill instructions, Codex metadata, creator-facing README, and official Roblox references.
- Studio-only regression fixtures with documented limits.
- `CONTRIBUTING.md`, `SECURITY.md`, and a GitHub Actions packaging check.
- A reproducible ZIP builder and a 14-day downloadable artifact from each Actions run.
- An explicit package manifest so local/untracked files are excluded from the install ZIP.

## Remaining maintainer decisions

1. **Choose a license.** No license is included because reuse permissions are your choice. Add the complete license text in a root `LICENSE` file and update the reminder in README. Without a license, GitHub users may view and fork the public repository under GitHub's platform terms, but you have not granted general permission to reuse, modify, or distribute the work.
2. The prior verified baseline passed [`Validate package` workflow run #47](https://github.com/dudu240315-commits/roblox-release-check/actions/runs/47331372202). For every new change, confirm the Actions run attached to the current commit succeeds before sharing its artifact. CI validates packaging only; it does not run Roblox Studio fixtures.
3. Add a release tag only after deciding the license and checking the published files.

## What CI covers

The workflow checks required files, the explicit package manifest, skill metadata, unresolved TODO placeholders, and local Markdown links, then runs an allowlist regression in a disposable copy before building and validating the install ZIP. The regression confirms unlisted files stay out and `.env` variants and path traversal entries are rejected. The ZIP is uploaded as a 14-day workflow artifact, not a GitHub Release asset. Luau fixtures require Roblox Studio and remain manual. Passing CI validates packaging consistency only; it does not verify runtime behavior or certify the AI skill's security findings.

Optional for a small first release: Code of Conduct, issue forms, badges, and a changelog. Add them when you have a contributor community or a release cadence.

