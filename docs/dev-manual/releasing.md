# Make a new FMF release

This is the maintainer's start-to-finish release runbook. The preparation command updates the
version everywhere it belongs. GitHub then repeats all automated checks, builds the archive, and
tests that archive in FreeCAD before uploading a **draft** release. Nothing becomes public until
you review the draft and click
**Publish release**.

## One-time setup

1. Install Python 3.11 or newer and Git.
2. Clone the repository and open a terminal in its top-level folder.
3. Install the pinned release tools:

   ```powershell
   python -m pip install -r requirements-dev.txt
   ```

4. On GitHub, open **Settings → Actions → General**. Under **Workflow permissions**, allow GitHub
   Actions to create releases. Repository or organization policy may already provide this.

## 1. Prepare the release

Obtain explicit approval for the new FMF version before running the preparation command.
Start from `main` after all intended changes are committed or safely set aside. Confirm
`git status --short` shows no unexpected files, then run:

```powershell
python tools/prepare_release.py 1.3.0
```

Replace `1.3.0` with the new version. The command updates `package.xml`, both Ribbon layout
versions, the current download links, and the release date. It also creates:

- a new section at the top of `docs/history/changelog.md`;
- `docs/history/release-notes/RELEASE-NOTES-1.3.0.md` for the text shown on GitHub.

Complete the new changelog section and release-notes file with plain-language changes, fixes, and
any upgrade warning. Historical release notes stay with their original releases.

## 2. Validate the exact release candidate

Run the automated checks and build locally:

```powershell
ruff check .
ruff format --check .
ruff check --isolated --select F821 --exclude '*.pyi' --exclude '*_ui.py' bundled-addons/
python tools/check_repository_privacy.py
python tools/check_ribbon_transition_contract.py
python -m pytest tests -q
python tools/validate_layout_contracts.py
python tools/validate_release_metadata.py 1.3.0
python tools/build_addon_package.py
```

The last command creates these ignored files under `dist/`:

- `FMF-1.3.0.zip`
- `FMF-1.3.0.zip.sha256`

Complete the **Interactive FreeCAD checklist** in `docs/dev-manual/maintenance.md`. Use a disposable or backed-up
FreeCAD profile. Automated tests do not validate the real FreeCAD UI or production CAD output.
Run the non-destructive real-FreeCAD command smoke check documented there before the manual pass.

Inspect the ZIP before continuing. It must contain one top-level `FMF` folder, with
`InitGui.py`, `package.xml`, `Resources`, and `bundled-addons` directly inside it.

## 3. Commit and push

Review the diff and commit the prepared release candidate. Push when explicitly authorized:

```powershell
git diff --check
git status --short
git add package.xml README.md docs/history/changelog.md docs/user-manual/installation.md docs/history/release-notes/RELEASE-NOTES-1.3.0.md Resources/FMF/layout-v3.json Resources/FMF/layout-manifest.json
git commit -m "Prepare FMF 1.3.0"
git push origin main
```

Use your actual version in the filename and message. Do not add `dist/`; GitHub builds fresh files
from the committed source.

## 4. Build and upload on GitHub

1. Open the repository on GitHub.
2. Choose **Actions → Build and upload draft release → Run workflow**.
3. Leave the branch set to `main`, enter the version without `v` (for example `1.3.0`), and run it.
4. Open the completed run. Its summary links to the draft release.
5. Review the FreeCAD 1.1.0 and 26.3 qualification artifacts. They record the tested ZIP digest,
   FreeCAD/Qt versions, clean-install, migrated-profile and interrupted-state recovery results,
   and any fatal host errors.
   Download the ZIP and checksum once. Verify the filenames, checksum, archive structure, release
   title and notes, and a clean installation with **Verify FMF**.
6. After explicit publication approval, click **Edit**, then **Publish release**.

The workflow refuses to release from another branch, a mismatched version, missing or unfinished
release notes, failed lint/format/tests, an invalid archive, or failed FreeCAD qualification. It
creates tag `v1.3.0` at the exact commit it built and uploads both release files.

For a FreeCAD release candidate or a local reproduction, run the same qualification against the
candidate executable and the FMF ZIP you intend to ship:

```powershell
python tools/qualify_freecad.py --freecad "<FreeCAD install>/bin/freecad.exe" --archive dist/FMF-1.3.0.zip --output-dir ai_poop/release-qualification
```

When a new FreeCAD release becomes the stable qualification target, update the Windows asset URL,
published SHA-256, and expected version together in `.github/workflows/release.yml`.

## If something fails

- **A check fails:** fix the source, rerun the local checks, commit, push, and start the workflow
  again.
- **The workflow cannot create the release:** confirm **Settings → Actions → General → Workflow
  permissions** permits write access.
- **A draft was created but needs changes:** leave it unpublished while you correct the source.
  Obtain explicit approval before deleting the draft or its tag and rerunning the same version.
  For a published release, prepare a new approved version.
- **The version is wrong:** do not edit generated ZIP filenames. Correct the committed metadata by
  rerunning `prepare_release.py` with the intended version, then rebuild.
