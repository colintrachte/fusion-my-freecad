# FMF 1.9.8

FMF 1.9.8 improves Sketcher constraints and startup diagnostics. It also includes the sketch
stability fixes recorded for 1.9.7, which was prepared but never published on GitHub.

- **Mirror with Constraints** removes redundant copied dimensions and relations so mirrored
  geometry can stay linked to its source.
- **Collinear** works on preselected straight lines and removes orientation constraints made
  redundant by collinearity.
- **Sketch stability** includes protection against a FreeCAD crash when hovering over some
  multi-region sketches and recovery for stranded `?InternalFace` references used by Pads.
- **Startup diagnostics** suppress floating FreeCAD notification popups while FMF is enabled,
  keep messages available in Report view, and add opt-in error logging.
- **Development installs** verify the ZIP before replacing FMF and restore the previous copy if
  replacement fails.

## Install or update

Download `FMF-1.9.8.zip` and `FMF-1.9.8.zip.sha256` from this release. Replace the entire existing
`Mod/FMF` folder, then restart FreeCAD.

See the [installation guide](https://github.com/colintrachte/FusionMyFreeCAD/blob/v1.9.8/docs/user-manual/installation.md) and [full changelog](https://github.com/colintrachte/FusionMyFreeCAD/blob/v1.9.8/docs/history/changelog.md).
