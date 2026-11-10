# Sketch Internal Faces and Ray-Pick Safety

This document describes the root cause, upstream defect, and FMF architectural invariants for
handling sketch internal planar faces (`sketch.InternalShape`) without triggering FreeCAD access
violations.

---

## The Bug and Symptom

When leaving edit mode (`Sketcher_LeaveSketch`) on a sketch containing internal closed regions (such
as cell dividers or mirrored enclosed profiles), or when hovering the mouse over the sketch in the
3D viewport, FreeCAD displays a red error notification dialog in the 3D view:

```text
Unhandled Base::Exception caught in GUIApplication::notify.
The error message is: Access violation
```

The application survives because `GUIApplication::notify` catches `Base::Exception`, but the
notification popup interrupts the user workflow on every hover or sketch exit.

---

## Root Cause Analysis

### 1. Upstream FreeCAD C++ Dangling Reference Defect

In FreeCAD 1.1:
- `SketchObject.h`:
  ```cpp
  const std::map<std::string, std::string> getInternalElementMap() const;
  ```
  Returns a `std::map` **by value** (a temporary object).
- `src/Mod/Sketcher/Gui/ViewProviderSketch.cpp` inside `ViewProviderSketch::getElementPicked`:
  ```cpp
  bool ViewProviderSketch::getElementPicked(const SoPickedPoint* pp, std::string& subname) const
  {
      if (pp->getPath()->containsNode(pcSketchFaces) && !isInEditMode()) {
          if (ViewProvider2DObject::getElementPicked(pp, subname)) {
              subname = SketchObject::internalPrefix() + subname;
              auto& elementMap = getSketchObject()->getInternalElementMap();

              if (auto it = elementMap.find(subname); it != elementMap.end()) {
                  subname = it->second;
              }
              return true;
          }
      }
      return ViewProvider2DObject::getElementPicked(pp, subname);
  }
  ```

Binding `auto& elementMap` to the temporary `std::map` returned by value leaves `elementMap` as a
dangling reference to a destroyed map. Calling `elementMap.find(subname)` dereferences freed memory,
triggering a Windows SEH `EXCEPTION_ACCESS_VIOLATION` (0xC0000005). FreeCAD's SEH filter converts
this to `Base::AccessViolation`, which `GUIApplication::notify` logs and displays.

### 2. How FMF Triggered This Code Path

1. **Face Decomposition:** To allow individual closed cells in multi-region sketches to be padded
   independently (Fusion 360-style region extrude), `fmf_sketch_tools.repair_sketch_internal_faces`
   slices closed planar regions using `BOPTools.SplitAPI.slice` and populates `sketch.InternalShape`.
2. **Coin3D Attachment:** FreeCAD's `ViewProviderSketch` puts `InternalShape` faces into an
   `SoSketchFaces` node (`pcSketchFaces`) childed under an `SoToggleSwitch` (`pcSketchFacesToggle`).
3. **Visibility Override:** `_SketchRepairObserver.slotChangedObject` previously forced
   `sketch_obj.Visibility = True` whenever a Pad's profile had empty sub-elements (`is_empty_subs`),
   even if the Pad was already complete and possessed a valid solid body.
4. **Trigger Condition:** Once `sketch.Visibility = True` and the sketch is not in edit mode
   (`!isInEditMode()`), any mouse hover or viewport query runs Coin3D ray-picking. Ray-picking hits
   `pcSketchFaces`, satisfies `pp->getPath()->containsNode(pcSketchFaces) && !isInEditMode()`, and
   triggers the upstream dangling reference crash.

---

## Permanent Invariants and Guardrails

To prevent this issue from recurring, FMF maintains two permanent guardrails:

### Invariant 1: Immunize `pcSketchFacesToggle` with `SoPickStyle(UNPICKABLE)`

`fmf_sketch_tools.immunize_sketch_internal_faces(sketch_or_vp)` traverses the view provider's
Coin3D root node to locate `pcSketchFacesToggle` (`SoToggleSwitch` / `SoSwitch` holding `SoSketchFaces`).
It inserts an `SoPickStyle(style=UNPICKABLE)` node at index 0 of the switch.

- **ViewProvider resolution:** Must use `getattr(sketch_or_vp, "ViewObject", None)` (or
  `Gui.ActiveDocument.getObject()`), not non-existent `Gui.getDocument()`.
- **Target verification:** Node traversal verifies that `SoSketchFaces` is a direct child of the
  switch before inserting `SoPickStyle`, ensuring other toggle nodes are unaffected.
- **Why this works:** During rendering (`SoGLRenderAction`), `SoPickStyle` has no effect, so face
  visuals render normally. During ray picking (`SoRayPickAction`), Coin3D skips `pcSketchFaces`
  entirely. `pp->getPath()->containsNode(pcSketchFaces)` is never true outside edit mode, so the
  buggy upstream branch is never entered.
- **Edge and vertex picking is preserved:** The pick style is scoped inside `pcSketchFacesToggle`,
  leaving sketch wires, points, and constraints pickable and snappable.
- **Where it is called:**
  - At the end of `fmf_sketch_tools.repair_sketch_internal_faces()`.
  - In `fmf_bootstrap._SketchEditWorkbenchObserver.slotResetEdit()` on leaving edit mode.
  - In `fmf_bootstrap._SketchRepairObserver.slotChangedObject()` when profile changes occur.

### Invariant 2: Scoped Profile Visibility on Feature Pads

In `fmf_bootstrap._SketchRepairObserver.slotChangedObject`:

```python
if sketch_obj and hasattr(sketch_obj, "InternalShape") and is_empty_subs:
    int_faces = getattr(sketch_obj.InternalShape, "Faces", []) or []
    if len(int_faces) > 1:
        shape = getattr(obj, "Shape", None)
        solids = (
            getattr(shape, "Solids", ())
            if shape is not None and not getattr(shape, "isNull", lambda: True)()
            else ()
        )
        if len(solids) == 0:
            sketch_obj.Visibility = True
```

`sketch_obj.Visibility = True` must **only** be set if the Pad has not yet produced a valid solid
(`len(solids) == 0`). If the Pad already has a solid body, the profile sketch must remain hidden
(`Visibility = False`) in accordance with standard PartDesign conventions.

### Invariant 3: Automatic Recovery of Stranded `?InternalFace` References

When a sketch is opened for edit mode, FreeCAD 1.1's topological naming system invalidates dependent
sub-elements by prepending a `?` marker (e.g. `?InternalFace1`), throwing `CADKernelError: Sub shape not found`.
FreeCAD leaves this `?` marker stranded even after edit mode closes and `InternalShape` is recomputed.

`_SketchEditWorkbenchObserver.slotResetEdit` and `_SketchRepairObserver.slotChangedObject` check for
stranded `?InternalFace*` entries on any dependent Pad or Pocket `Profile`. If the referenced sketch
contains the named sub-element (e.g. `sketch.getSubObject("InternalFace1")` resolves), FMF strips
the `?` prefix, restores the clean name to `obj.Profile`, and triggers recomputation so the feature
recovers immediately to a valid solid body.

---

## Verification

When modifying sketch tools or PartDesign observers, verify against ray-pick access violations by
running an `SoRayPickAction` on a visible sketch view provider root node:

```python
import FreeCAD as App
import FreeCADGui as Gui
import pivy.coin as coin

gui_doc = Gui.getDocument(doc_name)
vp = gui_doc.getObject("Sketch")
vp.Visibility = True

rp = coin.SoRayPickAction(coin.SbViewportRegion(400, 300))
rp.setRay(coin.SbVec3f(0, 0, 100), coin.SbVec3f(0, 0, -1))
rp.apply(vp.RootNode)  # Must complete without SEH Access Violation
```
