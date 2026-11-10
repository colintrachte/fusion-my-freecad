# Contributing to FMF

FMF is a self-contained FreeCAD add-on that provides a Fusion-familiar adaptive interface while
preserving FreeCAD documents, user preferences, and recovery paths. Contributions should improve
that experience without weakening reversibility, host isolation, or cross-platform behavior.

## Before you start

Read the repository [`README`](../../../../README.md), the [current feature contract](../../current-feature-contract.md),
and the applicable sections of the [maintenance guide](../../maintenance.md). The repository-root
`AGENTS.md` and `CLAUDE.md` define mandatory working and safety rules.

For architecture changes, cross-module refactors, public-contract changes, or ambiguous work,
write an implementation plan and obtain approval before editing. Never change FMF's project
version without explicit prior approval.

## Development setup

FMF supports FreeCAD 1.1 or newer and Python 3.11 or newer. Install the pinned development tools:

```powershell
python -m pip install -r requirements-dev.txt
```

Use [development-install.md](../../development-install.md) to deploy a checkout into a local FreeCAD
profile. Do not commit generated packages, caches, or project-local `ai_poop/` scratch files.

## Engineering expectations

- Reuse existing helpers and standard-library facilities before adding abstractions or dependencies.
- Preserve existing comments, contracts, restoration behavior, and Undo boundaries.
- Keep FreeCAD host discovery isolated: startup and cache generation must not activate native
  workbenches, make network requests, or install application-wide event filters.
- Follow the [Ribbon transition invariants](../../ribbon-transition-invariants.md) when changing Ribbon,
  Sketcher transition, panel construction, or workbench lifecycle code.
- Update the relevant user or developer manual whenever behavior, paths, or procedures change.
- Use Conventional Commits with an imperative summary under 72 characters.

## Validation

Run the smallest authoritative checks for the files changed. The normal offline baseline is:

```powershell
python -m pytest
python validate_addon.py
ruff check .
ruff format --check .
python tools/check_repository_privacy.py
```

Changes to bundled add-ons also require:

```powershell
ruff check --isolated --select F821 --exclude '*.pyi' --exclude '*_ui.py' bundled-addons/
```

Ribbon transitions, focus/event-filter behavior, or host-isolation changes require the additional
contract checks named in `AGENTS.md`. Offline tests do not prove that Qt renders correctly, that
FreeCAD geometry is correct, or that manufacturing output is safe; report any real-FreeCAD checks
that were not performed.

## Bug reports and pull requests

Bug reports should include the operating system, FreeCAD and FMF versions, reproduction steps,
logs or stack traces, and screenshots when presentation matters.

A pull request should explain what changed and why, identify its review tier, list the exact checks
run and their results, describe user-state or document effects, and include matching documentation.
Do not include secrets, personal paths, build artifacts, or unrelated formatting changes.

## Licence

Contributions to the distributed combined work are licensed under GPL-3.0-or-later. FMF's
first-party source is also offered under MIT; see [legal documentation](../../../legal/README.md).
