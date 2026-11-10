# Research brief: Fusion-style unified extrude without FreeCAD core changes

**Status:** Independent research pass for implementation planning  
**Date:** 2026-10-31  
**Question:** How much of the requested Fusion 360-style extrusion workflow can FMF provide without modifying upstream FreeCAD?  
**Method:** Correlated the supplied Python-console log, FMF's disabled Smart Extrude implementation and tests, the local FreeCAD upstream reference, current official documentation, current releases, and public FreeCAD issues. Primary source and official project material were preferred.

## Executive finding

FMF can provide all four requested *creation-time interactions* without patching or rebuilding FreeCAD:

1. launch Extrude first, then select a planar face or sketch;
2. accept signed distance and translate its sign into native direction state;
3. drag a viewport handle through zero to reverse direction; and
4. explicitly choose Join, Cut, or New Body, optionally with an Auto default.

The output can remain stock `PartDesign::Pad`, `PartDesign::Pocket`, and `PartDesign::Body` objects. The key is to build a narrow interaction/controller layer and stop trying to create a new geometric feature system.

What an addon cannot cleanly deliver is a universal replacement for stock Pad/Pocket everywhere in FreeCAD, or a single persistent native feature that can later switch between Join, Cut, and New Body while preserving identity and history. Those require upstream command/task-panel and data-model changes. Re-editing an FMF-created result will normally reopen the stock editor for the resulting native type unless FMF adds and maintains its own edit interception.

## Evidence from the supplied log

### The profile-order complaint is real and explained by the command design

The successful sequence in the log selects `Pad002.Face21` first, invokes `PartDesign_Pad`, and creates:

```python
Body.newObject('PartDesign::Pad', 'Pad003')
Pad003.Profile = (Pad002, ['Face21'])
```

Earlier, invoking `PartDesign_Pad` and only then selecting a face creates no Pad. The local upstream command confirms why: `CmdPartDesignPad::activated()` calls `prepareProfileBased()` immediately, and that function resolves the current selection or opens a sketch-picker flow. The Pad task panel does not remain in a general “waiting for profile” mode. See local upstream `src/Mod/PartDesign/Gui/Command.cpp:1180-1300`.

This is not a geometry limitation. An addon can remain active, install a scoped selection observer, and create/open the native feature after the first valid profile is selected.

### Native direction is split between positive length and `Reversed`

The log repeatedly shows positive `Length` values plus a separate `Reversed = 1`. It also records an attempted zero length followed by a positive value. Official documentation for the current stable Pad explicitly says negative values are not possible and users must use Reversed [1].

FMF can expose one signed field while storing `abs(distance)` in `Length` and `distance < 0` in `Reversed`. This is UI translation, not a core geometry change.

The newer local upstream reference is already moving toward signed lengths and native extrusion gizmos (`FeatureExtrude::signedLengthConstraint`, `TaskExtrudeParameters::setupGizmos()`), but the currently released 1.1 documentation still describes positive-only Pad lengths. FreeCAD 1.1.4 is the latest stable release and contains no new features; 26.3 RC2 is pre-release [2][3]. FMF should therefore support the stable positive-length-plus-Reversed representation and detect newer host capabilities instead of depending on unreleased behavior.

### Join is structurally tied to Pad and the active Body

The upstream command tooltip itself describes Pad as adding the profile to the Body. `PartDesign::Pad` is defined as additive/Union, while Pocket is subtractive. FreeCAD's Body is a cumulative feature container intended to represent a single contiguous solid [4][5]. A stock Pad dialog therefore does not offer Fusion's Join/New Body choice because “new Body” is a container/feature-creation decision, not a Pad property.

An addon can make that decision before commit:

- **Join:** create a native Pad in the selected/owning target Body.
- **Cut:** create a native Pocket in the target Body.
- **New Body:** create a new Body, make or reuse a safe profile reference inside it, then create a native Pad.

For a face owned by another Body, a `PartDesign::SubShapeBinder` is the native bridge already attempted by FMF. That path needs live validation because cross-body generated-face references inherit FreeCAD's topological-reference fragility; official guidance warns that references to generated geometry can be less stable [6].

### The constraint noise in this log is not caused by extrusion

The supplied console transcript contains no explicit Smart Extrude execution and no `FMF_SmartExtrude` command. It does contain two `Sketcher_Paste` sequences that recreate geometry and then apply a suspicious generated constraint list: many unrelated constraints all reference `lastGeoId + 9`, including self-coincident, self-perpendicular, and self-equal constraints. This is temporally aligned with the sketch trouble and is independent of Pad.

FreeCAD implements Sketcher copy/paste as generated Python, and current public issues confirm that copied constraint metadata and expressions can be lost or broken [7][8]. The log alone does not prove which warning text the UI showed, because no solver-error output was captured, but it does show enough to keep Sketcher paste/constraint diagnosis separate from the extrude redesign.

## What FMF already proves

`fmf_extrude.py` already contains working architectural ingredients:

- late profile acquisition through `_ProfileSelectionObserver`;
- signed distance state mapped to native `Length` and `Reversed`;
- a Coin3D dragger capable of crossing zero;
- explicit `auto`, `join`, `cut`, and `new_body` modes;
- native Pad/Pocket/Body commit paths; and
- a SubShapeBinder path for cross-body New Body creation.

The unit tests encode all four desired behaviors (`tests/test_smart_extrude.py:109`, `281`, `302`, `323`, `637`). However, the command is intentionally disabled (`fmf_extrude.py:2460-2545`) and its prior architecture combined too many risky concerns: geometric auto-classification, custom boolean preview, profile repair/diagnostics, target-body inference, custom task UI, custom dragger lifecycle, and native commit. Passing mocked unit tests did not establish reliable live behavior.

This explains why it felt like a Pad clone while also producing unrelated noise: the implementation surface was large, but the primary workflow was not validated end-to-end against real documents and undo/edit lifecycles.

## Addon feasibility by requirement

| Requirement | Without core changes | Recommended implementation | Main limitation |
|---|---:|---|---|
| Invoke tool, then select profile | Yes | Scoped selection observer; wait for one valid sketch/planar face, then create preview/session | Must coexist safely with FreeCAD task dialogs and selection gates |
| Negative number reverses | Yes | Signed FMF field; persist `abs(value)` + native `Reversed` on stable FreeCAD | Stock re-edit shows positive Length and Reversed separately |
| Drag through center reverses | Yes | One FMF linear dragger bound to signed session distance; defer scene changes outside Coin callbacks | Needs real-host lifecycle, undo, document-close, and rapid-drag testing |
| Join vs New Body | Yes | Explicit operation choice before commit; Pad in target Body or new Body + Pad | Cross-body face input may require SubShapeBinder and inherits reference stability risks |
| Cut in same unified command | Yes | Commit native Pocket | Pad/Pocket remain distinct native feature types |
| Auto infer Join/Cut/New Body | Partly | Optional suggestion only; user-visible and overridable | Boolean inference is ambiguous at tangency, multi-body overlap, and near-zero distances |
| One native feature switchable among all operations after creation | No | Requires a new/changed upstream feature model | An addon wrapper harms stock portability or must replace objects on mode change |
| Make stock Pad universally accept post-command profiles and signed drag | No, not cleanly | Upstream `Command.cpp` and task-panel changes | Addon can supply a separate command, not change every stock entry point reliably |

## Recommended scope

Build **Unified Extrude v1** as a deterministic FMF interaction layer, not “Smart Extrude”:

1. Explicit operations: Join, Cut, New Body. Remember the user's last choice; do not auto-switch operations while dragging.
2. Tool-first and selection-first both work. The command waits for a profile if none is preselected.
3. One signed distance field and one viewport linear handle. Crossing zero changes direction only.
4. Preview the raw prism and, where cheap and reliable, the result. Preview failure must never block the native commit path.
5. Commit only native Pad/Pocket/Body objects inside one document transaction.
6. No sketch repair, constraint diagnosis, automatic body hunting across the entire document, or automatic Cut/Join classification in v1.
7. Treat Auto as a later opt-in suggestion system after deterministic behavior is proven. Never silently change operation.

This minimum solution addresses the actual competitive gap while removing most of the failure surface in the disabled implementation.

## Suggested implementation plan (requires approval before edits)

### Phase 0 — Reproduction harness

- Capture exact FreeCAD About/version information and the actual Report View warnings.
- Build a small matrix using copies of representative files: selection-first vs tool-first; sketch vs planar face; positive/negative/zero; Join/Cut/New Body; same-body/cross-body profile; cancel/undo/re-edit/document close.
- Add a project-local `ai_poop/` live probe that records session state and created object properties without modifying models after rollback.

Exit criterion: every current failure has a deterministic reproducer and is classified as FMF, FreeCAD, model, or Sketcher-paste behavior.

### Phase 1 — Deterministic Unified Extrude

- Extract the smallest useful pieces from `fmf_extrude.py`; do not re-enable the current command wholesale.
- Implement late profile selection, signed numeric direction, explicit operation, and native commit.
- Prefer the host's native gizmo API when capability-detected; use a narrowly scoped custom dragger only on hosts that lack it or cannot cross zero.
- Keep target-body selection explicit when multiple Bodies are plausible.

Exit criterion: the four requested workflows pass the live matrix, cancel leaves no objects, undo is one step, and output opens in stock FreeCAD without FMF.

### Phase 2 — New Body hardening

- Validate SubShapeBinder creation from sketches and selected planar faces.
- Verify placement, visibility, Tip, ownership, recompute, save/reopen, and source-feature edits.
- Provide a clear refusal instead of a malformed Body when the selected profile cannot be represented safely.

Exit criterion: save/reopen and upstream-only edit tests pass on representative same-body and cross-body inputs.

### Phase 3 — Optional Auto suggestion

- Reintroduce classification only as a non-binding suggested operation.
- Test tangency, intersection with multiple Bodies, disconnected solids, reversed direction, zero distance, and tolerances.
- Require the UI to show the chosen target Body and operation before commit.

Exit criterion: suggestion accuracy is measured on a fixture corpus, and incorrect suggestions are harmless and trivially overridden.

## Contradictions and uncertainty

- The local upstream `main` reference contains newer signed-length and gizmo code, while stable Pad documentation still says negative lengths are impossible. This is a release-line difference, not proof that the local installed build supports those capabilities.
- The console transcript captures commands, not the visible warning text or solver diagnostics. It strongly implicates Sketcher paste in the constraint complaints but cannot establish the precise UI error without Report View output or the affected `.FCStd` file.
- FMF's mocked tests prove intended mappings, not Coin/Qt lifecycle correctness in FreeCAD. Live integration tests are essential.
- Exact Fusion 360 parity around “New Component,” thin extrude, extent-to-object, symmetric/two-sided extents, and profile-region selection was outside this question.

## Suggested decision

Proceed without upstream modification for the user-facing creation workflow. Approve a phased rebuild around a small deterministic Unified Extrude command and leave the existing Smart Extrude disabled. Separately file or contribute upstream changes for post-command profile acquisition and consistent signed native gizmo behavior, because those improve stock FreeCAD but are not blockers for FMF.

No second independent research pass is needed before deciding the architectural boundary. The next uncertainty is empirical and should be resolved with a live FreeCAD reproduction matrix, not more desk research.

## Sources

1. FreeCAD documentation, PartDesign Pad: https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/PartDesign_Pad.md?plain=1
2. FreeCAD releases (1.1.4 stable; 26.3 release candidates and weekly builds): https://github.com/FreeCAD/FreeCAD/releases
3. FreeCAD 1.1.4 release announcement: https://devtalk.freecad.org/t/freecad-1-1-4-now-available-for-download/7247
4. FreeCAD documentation, Part Design Workbench: https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/PartDesign_Workbench.md
5. FreeCAD documentation, Part and PartDesign concepts: https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Part_and_PartDesign.md
6. FreeCAD documentation, feature editing and generated-geometry stability: https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Feature_editing.md
7. FreeCAD issue #32697, constraint names lost during copy/paste: https://github.com/FreeCAD/FreeCAD/issues/32697
8. FreeCAD issue #15579, expressions broken during Sketcher copy/paste: https://github.com/FreeCAD/FreeCAD/issues/15579
9. FreeCAD source, Part Design Pad command: https://github.com/FreeCAD/FreeCAD/blob/main/src/Mod/PartDesign/Gui/Command.cpp
10. FreeCAD source, Part Design extrusion task panel and gizmos: https://github.com/FreeCAD/FreeCAD/blob/main/src/Mod/PartDesign/Gui/TaskExtrudeParameters.cpp
11. FreeCAD source, extrusion model: https://github.com/FreeCAD/FreeCAD/blob/main/src/Mod/PartDesign/App/FeatureExtrude.cpp
