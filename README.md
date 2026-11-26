# ortho-reference-blockout

Agent skill and headless Blender 4.x/5.x tooling for building dimensionally accurate, all-quad 3D blockout and grey models from calibrated multi-view orthographic references (turnaround sheets, model sheets, and blueprints).

Keywords: orthographic reference, turnaround sheet, model sheet, three-view, four-view, blueprint modeling, image empty, image plane, box modeling, blockout, grey model, cross-section loft, superellipse, hard-surface, character base mesh, quad topology, mirror modifier, silhouette IoU.
中文: 參考圖對位, 三視圖建模, 四視圖建模, 正交視角, 藍圖建模, 背景參考圖, 粗模, 灰模, 白模, Blocking, 手動建模, 方塊建模, 截面放樣, 硬表面建模, 產品建模, 角色底模, 四邊面佈線, 鏡像修改器, 剪影比對, IoU驗收

## Contents

- [SKILL.md](./SKILL.md) — Complete workflow covering reference calibration, primitive selection, cross-section shaping beyond the visual hull, localized relief, overhang loop redirection, three-gate verification, and Blender 4.x/5.x / Maya notes.
- [references/reference-calibration.md](./references/reference-calibration.md) — Turnaround sheet slicing, canonical coordinate frame, two-landmark view mapping, sub-pixel edge extraction, protrusion stripping, and Blender/Maya reference setup.
- [references/modeling-techniques.md](./references/modeling-techniques.md) — Hard-surface & prop decomposition, split front/back superellipse cross-sections, base volume vs. localized `C1` midline relief, overhang fillets, gradual loop-spacing ramps, and curvature-aligned sub-meshes.
- [scripts/setup_ortho_refs.py](./scripts/setup_ortho_refs.py) — Calibrate 1–5 orthographic reference views into locked Image Empties and pixel-matched `ORTHO` cameras.
- [scripts/render_ortho_silhouette.py](./scripts/render_ortho_silhouette.py) — Render pixel-aligned silhouettes, contour diffs, `IoU` reports, 3/4 perspective checks, and MatCap shading views.
- [scripts/mesh_blockout_audit.py](./scripts/mesh_blockout_audit.py) — Audit quad ratio, non-manifold edges, signed volume (outward normals), `X`-mirror symmetry, and applied transforms, then export `.glb` / `.obj`.
- [tests/run_smoke.py](./tests/run_smoke.py) — End-to-end headless Blender verification suite.

## Install as an Agent Skill

```bash
# Project-local skill
git clone https://github.com/stevenke1981/ortho-reference-blockout.git .agents/skills/ortho-reference-blockout

# Or global skill (~/.gemini/config/skills/ on Antigravity)
git clone https://github.com/stevenke1981/ortho-reference-blockout.git ~/.gemini/config/skills/ortho-reference-blockout
```

## Quick CLI Usage

```bash
BLENDER="blender"

# 1. Calibrate turnaround images and build locked reference empties + cameras
$BLENDER -b --factory-startup --python-exit-code 1 -P scripts/setup_ortho_refs.py -- \
    --front front.png --right right.png --back back.png --top top.png \
    --height 1.8 --auto-calibrate --save blockout_refs.blend --meta refs_cal.json

# 2. Verify silhouettes (IoU >= 0.95), 3/4 perspective, and MatCap shading
$BLENDER -b --factory-startup --python-exit-code 1 -P scripts/render_ortho_silhouette.py -- \
    --blend blockout.blend --out renders/ --ss 2 --min-iou 0.95

# 3. Audit mesh hygiene and export GLB / OBJ
$BLENDER -b --factory-startup --python-exit-code 1 -P scripts/mesh_blockout_audit.py -- \
    --blend blockout.blend --require-applied-transform \
    --report work/mesh_report.json --export-glb export/model.glb --export-obj export/model.obj

# Run automated Blender smoke test
python tests/run_smoke.py
```
