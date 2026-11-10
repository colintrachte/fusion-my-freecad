# FMF 1.9.7

FMF 1.9.7 is a targeted stability and reliability release addressing FreeCAD 1.1 sketch ray-pick crashes, topological naming profile recovery, and adding collinear line constraints.

## Highlights

- **Crash Prevention on Multi-Region Sketches**: Resolved an upstream FreeCAD 1.1 access violation (`EXCEPTION_ACCESS_VIOLATION` 0xC0000005) caught in `GUIApplication::notify` when hovering over or exiting sketches containing internal planar face regions. FMF now immunizes the Coin3D face scenegraph with an unpickable style guard outside edit mode, preventing dangling-reference crashes while keeping face fills visible and edges/vertices snappable.
- **Automatic Recovery of Stranded `?InternalFace` References**: Fixed `Pad: Sub shape not found: ...?InternalFace1` errors caused by FreeCAD 1.1's topological naming system invalidating dependent profiles during sketch edits. FMF automatically detects and clears stranded `?` markers on sketch exit and profile change, cleanly recovering Pad features to valid solid bodies.
- **Collinear Constraint Command**: Added `FMF_ConstrainCollinear` to the FMF Sketch ribbon and command catalog, enabling fast collinear alignment of multiple line segments through FreeCAD's unified solver constraint.
- **Documentation Restructuring & Safety Invariants**: Reorganized project documentation into structured developer (`docs/dev-manual/`), user (`docs/user-manual/`), history (`docs/history/`), and legal (`docs/legal/`) guides, documenting permanent invariants for sketch face safety and reference recovery.

## Install or update

Download `FMF-1.9.7.zip` and `FMF-1.9.7.zip.sha256` from this release. Replace the entire existing `Mod/FMF` folder; do not merge it with an older version.

See the [installation guide](https://github.com/colintrachte/FusionMyFreeCAD/blob/v1.9.7/docs/user-manual/installation.md) and [full changelog](https://github.com/colintrachte/FusionMyFreeCAD/blob/v1.9.7/docs/history/changelog.md).
