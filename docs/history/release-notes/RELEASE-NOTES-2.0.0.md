# FMF 2.0.0

FMF 2.0.0 focuses on reliable workbench transitions, native Part Design workflows, and profile
recovery.

- The Ribbon follows FreeCAD into and out of sketch editing. FMF's Extrude action opens the
  native Pad task for the selected sketch regions.
- On the tested Windows FreeCAD 26.3 release, you can again click an enclosed region of a
  mirrored sketch and extrude it with Pad.
- Search can find Pad by both its FreeCAD name and Fusion-familiar terms. Part Extrude remains
  a separate command.
- A failed preference write can be retried at the next save. The release checks exercise
  installation, upgrade, and state recovery in disposable FreeCAD profiles.

## Install or update

Download `FMF-2.0.0.zip` and `FMF-2.0.0.zip.sha256` from this release. Close FreeCAD, back up any
profile you want to keep, replace the entire existing `Mod/FMF` folder, and restart FreeCAD.

See the [installation guide](https://github.com/colintrachte/FusionMyFreeCAD/blob/v2.0.0/docs/user-manual/installation.md) and [full changelog](https://github.com/colintrachte/FusionMyFreeCAD/blob/v2.0.0/docs/history/changelog.md).
