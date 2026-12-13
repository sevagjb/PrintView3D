# winget (Windows Package Manager)

Package: `sevagjb.PrintView3D` in [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs).

## The parts

| File | What it does |
|---|---|
| [`tools/winget.py`](../../tools/winget.py) | Writes the three manifest files. **All manifest changes go here.** |
| [`.github/workflows/winget.yml`](../../.github/workflows/winget.yml) | Sends a release to winget-pkgs (needs the `WINGET_TOKEN` secret). |
| [`tests/test_winget.py`](../../tests/test_winget.py) | Checks the values winget relies on. |

## When a reviewer asks for a change

1. Fix the open pull request: edit the manifest files on its branch in the
   `sevagjb/winget-pkgs` fork, and reply on the pull request.
2. Make the same change in `tools/winget.py`, so the next release has it too.
   A newer schema version also needs a `wingetcreate` that knows it: change the version
   and its SHA-256 in `winget.yml`.
3. Add a test in `tests/test_winget.py` if it can be checked.
4. Add a line to the history below.

A pull request labelled `Needs-Author-Feedback` is waiting for us and can be closed
automatically if left unanswered.

## History

| Date | What was asked or happened | What was done |
|---|---|---|
| Oct 2026 | First submission, [#458222](https://github.com/microsoft/winget-pkgs/pull/458222) (0.14.3). Microsoft's CLA had to be signed. | CLA signed. |
| Oct 2026 | Releases 0.15.0 to 0.16.1 opened more "New package" pull requests next to the first. | Those were closed. The workflow now sends no release automatically until the package is in winget. |
| Dec 2026 | `DisplayVersion` was the same as `PackageVersion`. | Removed from the pull request and from `tools/winget.py`. |
| 13 Dec 2026 | Schema 1.9.0 is below the supported minimum (1.12). | Now 1.28.0. |
| 13 Dec 2026 | `PrivacyUrl` missing ([policy 1.5.1](https://learn.microsoft.com/windows/package-manager/package/windows-package-manager-policies#151)). | Added, pointing to "Updates and privacy" in the README. |
| 13 Dec 2026 | [#458222](https://github.com/microsoft/winget-pkgs/pull/458222) approved and merged. | `sevagjb.PrintView3D` 0.14.3 is in winget-pkgs. |
| 13 Dec 2026 | `wingetcreate` 1.12.13.0 refused the 1.28.0 manifests; nothing was sent. | The workflow now uses `wingetcreate` 1.28.1.0. |

## Still to do

- Send the newest release by hand: **Actions → winget → Run workflow** (leave the version empty),
  with the current `tools/winget.py` on `main`.
- Check the files in that pull request: `wingetcreate` writes them again when submitting.
- Later releases are sent automatically.
