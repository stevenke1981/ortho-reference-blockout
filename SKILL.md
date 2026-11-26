---
name: ortho-reference-blockout
description: >
  Orthographic reference-aligned 3D blockout and grey-model construction in
  Blender (4.x/5.x) and Maya: slice and calibrate 2-4 turnaround / model-sheet
  views (front, side, back, top), place locked axis-aligned reference planes,
  build clean all-quad hard-surface, product, prop, or character base meshes
  from primitives or cross-section lofts with Mirror symmetry, shape 3D
  cross-sections and localized relief beyond flat visual hulls, and pass
  three-gate verification (silhouette IoU, MatCap + 3/4 perspective check, and
  manifold/seam/normal audit) before UV, sculpting, or rigging. Use when the
  user has multi-view orthographic references, blueprints, turnarounds, or
  character sheets and wants dimensionally accurate topology. Not for single
  uncalibrated perspective photos, high-frequency sculpting detail,
  photogrammetry, or one-click AI image-to-3D mesh generation.
  Keywords: orthographic reference, turnaround sheet, model sheet, three-view,
  four-view, blueprint modeling, image empty, image plane, box modeling,
  blockout, grey model, gray model, cross-section loft, superellipse,
  hard-surface, character base mesh, quad topology, mirror modifier,
  silhouette IoU.
  中文: 參考圖對位, 三視圖建模, 四視圖建模, 正交視角, 藍圖建模, 背景參考圖,
  粗模, 灰模, 白模, Blocking, 手動建模, 方塊建模, 截面放樣, 硬表面建模,
  產品建模, 角色底模, 四邊面佈線, 鏡像修改器, 剪影比對, IoU驗收
---

# Ortho Reference Blockout

Construct dimensionally accurate, all-quad grey models directly against calibrated orthographic views (front, side, back, top). Clean topology and verified proportions carry straight into UV unwrapping, subdivision detailing, sculpting, or rigging without structural rework.

## Core Rule: Two Axes Per View & Beyond the Visual Hull

1. **Move vertices along only the two axes visible in the active orthographic view.** Front governs `(X, Z)`; Right/Left governs `(Y, Z)`; Top governs `(X, Y)`; Back governs rear `(X, Z)` silhouette and rear-only details. Never free-drag vertices in perspective. Cycle views continuously (`Front -> Side -> Top -> Front`) so edits in one plane do not break another.
2. **Matching orthogonal silhouettes is necessary, not sufficient.** Front + side outlines define only the rectangular visual hull—an oval cross-section and a rounded box share identical front/side profiles. Deliberately shape horizontal cross-sections, localize midline relief, resolve overhangs, and verify form under 3/4 perspective and MatCap lighting.

## Workflow

### 1. Audit & Calibrate References

- **Slice combined sheets without losing baselines**: Split turnaround sheets into separate view files while keeping a shared pixel scale or recording per-view scale factors. Never tight-crop each panel independently without re-calibrating scale.
- **Establish a canonical frame**: Use the Front view as canonical (`m_per_px = target_height_m / (y_bot - y_top)`). Map Side views (`crown` to `chin` or `top` to `ground`) and Back views (`crown` to `ear_bottom` / `shoulder` / `heel` when front landmarks are occluded) via two-landmark linear mapping.
- **Strip protrusions before lofting**: Isolate ears, eyelashes, hair locks, capes, handles, or antennas from primary hull silhouettes so appendages do not inflate hull width or depth; build them as dedicated sub-meshes.
- **Assign view authority**: When AI-generated or hand-drawn views disagree slightly, designate Front as authoritative for `(X, Z)`, Side for `(Y)` scaled to Front `(Z)`, Top for `(X, Y)` cross-section, and Back for rear-only features. If two views depict incompatible designs rather than scale/offset drift, stop and report before modeling.

See [references/reference-calibration.md](./references/reference-calibration.md) for sheet slicing, sub-pixel contour extraction, protrusion stripping, and camera math.

### 2. Scene, Units & Reference Rig

- Work in **Metric** real-world units with ground/datum on `Z = 0` (Blender) or `Y = 0` (Maya) and symmetry centered on `X = 0` (character facing `-Y` in Blender, `+Z` in Maya).
- **Blender Image Empties**: Add locked empties (`empty_display_type = 'IMAGE'`, `show_empty_image_orthographic = True`, `show_empty_image_perspective = False`, `show_empty_image_only_axis_aligned = True`, `empty_image_depth = 'BACK'`, `color[3] = 0.45`, `hide_select = True`) paired with pixel-aligned `ORTHO` cameras via `scripts/setup_ortho_refs.py`.
- **Maya Image Planes**: Attach per-camera planes on `front`, `side`, and `top` cameras in a `Reference` Display Layer (`Alpha Gain` ~0.45, uniform `Size`/`Offset` anchored on `Y = 0`, negative `Depth` behind geometry).

### 3. Primary Blockout & Sub-Mesh Decomposition

Start with the lowest edge count that captures the primary contour (`Mirror` on `X` with `Clipping` and `Merge` active from vertex zero). Keep distinct anatomical or mechanical parts as separate closed sub-meshes during blockout; delay Booleans, `Subdivision`, and `Bevel` modifiers until silhouette sign-off.

| Form Class | Starting Primitive & Symmetry | Key Setup & First Cuts |
|---|---|---|
| Boxy mechanical / housings / furniture | `Cube` + `Mirror` (X) | Extrude major volume blocks first; align corner vertices to Front/Side/Top extents before adding bevels. |
| Cylindrical / radial parts | `Cylinder` with **4k** sides (`8, 12, 16, 24`) | Choose side counts divisible by 4 so `X = 0` and `Y = 0` centerlines sit cleanly on vertices for `Mirror`. |
| Axisymmetric bottles / wheels / nozzles | 2D profile curve/edge + `Screw` + `Solidify` | Keep `Steps = Render Steps`; trace inner/outer wall thickness cleanly before applying modifiers. |
| Organic / character heads, torsos, creatures | Quad-sphere (`Round Cube`) or cross-section ring loft + `Mirror` | Avoid UV-sphere triangle poles on deforming or subdivided surfaces; align horizontal loops to key landmarks. |

### 4. Cross-Sections, Relief, Overhangs & Topology

See [references/modeling-techniques.md](./references/modeling-techniques.md) for exact equations, loop redirection rules, and edge-control workflows:

- **Shape horizontal cross-sections explicitly**: Transition smoothly between oval, V-tapered, and rounded-box cross-sections (e.g., split front/back superellipses) instead of leaving flat visual-hull walls.
- **Separate base volume from localized relief**: Do not push an entire horizontal ring forward to match a narrow side-profile spike (nose, lips, visor crest, dorsal fin). Drive broad cross-sections from a smooth base envelope and apply midline relief with rapid lateral falloff. Ensure off-center paired lobes fade with zero `X`-slope at `X = 0` so the `Mirror` seam stays `C1`-smooth.
- **Redirect loops for overhangs & apertures**: Where geometry folds back vertically (jawline-to-neck underside, chin overhang, wheel arches, helmet rims) or frames an opening (eye, mouth, recessed panel), trace tilted quad loops along the feature contour rather than forcing horizontal rings across an undercut.
- **Ramp loop density gradually**: Keep adjacent edge-loop spacing steps gradual (`<= 1.4x` neighbor spacing) and smooth exponent/profile transitions; abrupt ring-density jumps create visible horizontal shading bands under Catmull-Clark subdivision.
- **Yaw and inset socketed sub-meshes**: Rotate curved inserts (eyeballs, headlamps, ears, lenses, vents) to match the host surface tangent and inset their edges so outer corners do not poke through.

### 5. Three-Gate Verification

Every blockout must clear three independent gates before UV unwrapping, high-res sculpting, or rigging:

1. **Gate A — Orthographic Silhouette & IoU**: Render pixel-aligned orthographic silhouettes via `scripts/render_ortho_silhouette.py` and inspect contour diffs (`compare_<view>.png`). Target `IoU >= 0.95` on the primary blockout region; `< 0.90` requires structural rework before adding detail.
2. **Gate B — 3/4 Perspective & MatCap / Oblique Lighting**: Inspect at 35°–45° yaw with slight elevation under neutral grey and a `MATCAP` / oblique light. A shading seam or ripple that disappears under one light is a real geometry kink—fix the cross-section or loop ramp now.
3. **Gate C — Mesh Hygiene Gate**: Run `scripts/mesh_blockout_audit.py`. Confirm applied transforms (`scale = (1,1,1)`, `rotation = (0,0,0)`), `>= 90%–95%` quads on deforming/subdiv meshes, `0` non-manifold edges, `signed_volume > 0` (outward normals), and watertight `X = 0` mirror symmetry.

### 6. Delivery & Handoff

- Leave `Mirror` and `Subdivision` non-destructive in `.blend` when handing off for sculpting/retopology/rigging; apply modifiers only on export (`export_apply=True` for glTF/GLB, `apply_modifiers=True` for OBJ).
- Keep blockout tolerance within ~1–2% of object height so perspective residue and raster noise from 2D concept art are not baked into mesh waves.
- Report: views used and authoritative axes, calibration adjustments made, per-view IoU scores, base & subdivided face/quad counts, and any unresolved cross-section ambiguities.

## Scripts

Run standalone inside Blender 4.x/5.x headless Python (`--python-exit-code 1` ensures script failures return non-zero exit codes):

```bash
BLENDER="blender"

# 1. Calibrate turnaround crops and generate locked Image Empties + ORTHO cameras
$BLENDER -b --factory-startup --python-exit-code 1 -P scripts/setup_ortho_refs.py -- \
    --front front.png --right right.png --back back.png --top top.png \
    --height 1.8 --auto-calibrate --save blockout_refs.blend --meta refs_cal.json

# 2. Render orthographic silhouettes, contour overlays, MatCap front, and 3/4 view
$BLENDER -b --factory-startup --python-exit-code 1 -P scripts/render_ortho_silhouette.py -- \
    --blend blockout.blend --out renders/ --ss 2 --min-iou 0.95

# 3. Audit quad ratio, manifoldness, signed volume, symmetry, and export GLB/OBJ
$BLENDER -b --factory-startup --python-exit-code 1 -P scripts/mesh_blockout_audit.py -- \
    --blend blockout.blend --require-applied-transform \
    --report work/mesh_report.json --export-glb export/model.glb --export-obj export/model.obj

# Run automated end-to-end Blender smoke tests
python tests/run_smoke.py
```

## Gotchas & Blender 4.x/5.x Headless Notes

- **Visual-hull boxiness**: Passing front and side IoU does not guarantee roundness; always check Top view and 3/4 MatCap early.
- **Spreading midline spikes laterally**: Stretching narrow side-view protrusions (nose, chin, ridge) across the full cheek or panel width produces flat shelves—isolate relief to a narrow lateral falloff.
- **Unapplied object scale or open mirror seam**: Non-uniform scale breaks bevel/solidify widths and rigging; missing `Clipping`/`Merge` splits `X = 0` when `Mirror` applies.
- **`Image.pixels` row order**: Blender stores `Image.pixels` bottom-to-top (`row 0 = bottom`). Flip `arr[::-1]` on read and write so image coordinates match top-down pixel rows.
- **`empty_display_size` scaling**: Scales by `max(width, height)` rather than height alone; multiply target world size by `max(w, h) / h` and pair `empty_image_offset = (-0.5, -0.5)` with `cam.ortho_scale = max(w, h) * mpp`.
- **Blender 5.x headless API differences**: Use `'BLENDER_WORKBENCH'` for silhouettes and `'BLENDER_EEVEE'` for lit previews (`'BLENDER_EEVEE_NEXT'` was removed in 5.x); `Material.use_nodes` is deprecated; export OBJ with `bpy.ops.wm.obj_export(apply_modifiers=True)` and glTF with `bpy.ops.export_scene.gltf(export_apply=True)`.

## Related Skills

- `eyelid-crease-modeling` — Double eyelid structure and grey-model eye validation after head blockout.
- `character-clothing` — Deriving garments from rigged base meshes, weight transfer, and clipping fixes.
- `create-game-assets` — Asset direction, sprite/texture QA, and material families.
- `threejs-asset-pipeline`, `godot-essentials`, `unity-essentials`, `unreal-essentials` — Engine export, compression, and import pipelines.
