# GitHub release checklist

Repository: [github.com/dudu240315-commits/roblox-release-check](https://github.com/dudu240315-commits/roblox-release-check) (public).

## Prepared in this package

- Skill instructions, Codex metadata, creator-facing README, and official Roblox references.
- Studio-only regression fixtures with documented limits.
- `CONTRIBUTING.md`, `SECURITY.md`, GitHub issue forms, and a pull request checklist.
- A reproducible install ZIP, uploaded inside a 14-day Actions artifact for CI review (download and extract both ZIP layers to install).
- On a published GitHub Release, a workflow validates the tagged source, rebuilds the install ZIP, and attaches it to that Release. The README badges show all-time and latest-release downloads for the exact `roblox-release-check.zip` asset; neither counts people or confirmed installs. Repository ZIPs and Actions artifacts are not counted.
- An explicit package manifest so local/untracked files are excluded from the install ZIP.

## Remaining maintainer decisions

1. **Choose a license.** No license is included because reuse permissions are your choice. Add the complete license text in a root `LICENSE` file, add `LICENSE` to `tools/package_manifest.txt` so it appears in the install ZIP, and update the reminder in README. The package validator now rejects a root license file that is omitted from the manifest. Without a license, GitHub users may view and fork the public repository under GitHub's platform terms, but you have not granted general permission to reuse, modify, or distribute the work.
2. For every change, confirm the Actions run attached to the current `main` commit succeeds before sharing its artifact. Verify the artifact's run and commit SHA, then compare the downloaded inner ZIP's SHA-256 with the checksum printed by the successful build step; pull-request artifacts are review builds. CI validates packaging only; it does not run Roblox Studio fixtures.
3. Add a release tag only after deciding the license and checking the published files. Publish the Release to trigger the install-asset workflow; it leaves an existing ZIP untouched on reruns so its download count is preserved. Keep the install asset name `roblox-release-check.zip` so the badge continues to track it.

## What CI covers

The validation workflow checks required files, the explicit package manifest, skill metadata, unresolved TODO placeholders, and local Markdown links, then runs an allowlist regression in a disposable copy before building and validating the install ZIP on both Ubuntu and Windows. It compares the two SHA-256 values and fails if the archive bytes differ. The regression confirms unlisted files stay out and common secret names, backup variants, traversal paths, Windows aliases, NTFS alternate streams, junctions, and hardlinks are rejected. The validation workflow uploads a 14-day Actions artifact for review. The separate release workflow rebuilds the package for a published tag and attaches the ZIP to the GitHub Release, where GitHub tracks asset downloads. Luau fixtures require Roblox Studio and remain manual. Passing CI validates packaging consistency only; it does not verify runtime behavior or certify the AI skill's security findings.

Optional for a small first release: a Code of Conduct, additional badges, and a changelog. Add them when you have a contributor community or a release cadence.

