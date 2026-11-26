"""End-to-end headless Blender smoke test for ortho-reference-blockout scripts.

Usage:
    python tests/run_smoke.py
    BLENDER="C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" python tests/run_smoke.py
"""
import argparse
import json
import os
import shutil
import subprocess
import sys


REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_DIR, "tests", "out")


def find_blender():
    env = os.environ.get("BLENDER")
    if env and os.path.isfile(env):
        return env
    which = shutil.which("blender")
    if which:
        return which
    candidates = [
        r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    raise RuntimeError("Could not find Blender executable. Set BLENDER env var.")


FIXTURE_SCRIPT = r'''
import json, math, os, sys
import bpy, bmesh
from mathutils import Vector

out_dir = sys.argv[sys.argv.index("--") + 1]
refs_dir = os.path.join(out_dir, "refs")
os.makedirs(refs_dir, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'

# Build an all-quad half-mesh (X >= 0) with Mirror + Subdivision:
# tapered superellipsoid torso/pod, height 1.6 m (Z in [0, 1.6]), asymmetric in Y.
bm = bmesh.new()
nz, nt = 16, 12
rings = []
for iz in range(nz + 1):
    tz = iz / nz
    z = tz * 1.6
    # smooth profile radius + front/back asymmetry (snout/chest towards -Y)
    env = math.sin(math.pi * (0.08 + 0.84 * tz)) ** 0.75
    w = max(0.08, 0.36 * env * (1.0 - 0.15 * tz))
    yf = max(0.08, (0.28 + 0.10 * math.sin(math.pi * tz)) * env)
    yb = max(0.08, 0.24 * env)
    ring = []
    for it in range(nt + 1):
        th = math.pi * it / nt
        sn, cs = math.sin(th), math.cos(th)
        x = w * (abs(sn) ** (2.0 / 2.6))
        if it == 0 or it == nt:
            x = 0.0
        y = -(yf * (abs(cs) ** (2.0 / 2.2))) if cs >= 0 else (yb * (abs(cs) ** (2.0 / 2.2)))
        ring.append(bm.verts.new((x, y, z)))
    rings.append(ring)

for iz in range(nz):
    for it in range(nt):
        bm.faces.new((rings[iz][it], rings[iz + 1][it], rings[iz + 1][it + 1], rings[iz][it + 1]))

top_p = bm.verts.new((0.0, 0.0, 1.6))
bot_p = bm.verts.new((0.0, 0.0, 0.0))
for it in range(0, nt, 2):
    bm.faces.new((bot_p, rings[0][it + 2], rings[0][it + 1], rings[0][it]))
    bm.faces.new((top_p, rings[nz][it], rings[nz][it + 1], rings[nz][it + 2]))

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("BlockoutBody")
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True

ob = bpy.data.objects.new("BlockoutBody", me)
scene.collection.objects.link(ob)

mir = ob.modifiers.new("Mirror", 'MIRROR')
mir.use_axis[0] = True
mir.use_clip = True
mir.use_mirror_merge = True
mir.merge_threshold = 1e-4

sub = ob.modifiers.new("Subdivision", 'SUBSURF')
sub.levels = 1
sub.render_levels = 1

# Re-center bounding box in Y so world Y center is 0 (front=-Y, back=+Y)
dg = bpy.context.evaluated_depsgraph_get()
eo = ob.evaluated_get(dg)
ys = [(eo.matrix_world @ Vector(c)).y for c in eo.bound_box]
y_shift = -0.5 * (min(ys) + max(ys))
for v in ob.data.vertices:
    v.co.y += y_shift
ob.data.update()

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, "asset_only.blend"))

# Render off-center/varied-scale reference images to verify --auto-calibrate alignment
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'SINGLE'
scene.display.shading.single_color = (0.65, 0.65, 0.65)
scene.render.film_transparent = True
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'

cam_specs = {
    "front": ((0.06, -4.0, 0.85), (90, 0, 0), 2.2, (240, 260)),
    "back":  ((-0.05, 4.0, 0.78), (90, 0, 180), 2.5, (250, 250)),
    "right": ((4.0, 0.04, 0.82), (90, 0, 90), 2.4, (240, 280)),
    "left":  ((-4.0, -0.05, 0.76), (90, 0, -90), 2.1, (260, 240)),
    "top":   ((0.03, -0.04, 4.0), (0, 0, 0), 1.6, (220, 220)),
}
for name, (loc, rot, ortho, (rx, ry)) in cam_specs.items():
    cd = bpy.data.cameras.new("TMP_" + name)
    cd.type = 'ORTHO'
    cd.ortho_scale = ortho
    co = bpy.data.objects.new("TMP_" + name, cd)
    scene.collection.objects.link(co)
    co.location = loc
    co.rotation_euler = tuple(math.radians(a) for a in rot)
    scene.camera = co
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.filepath = os.path.join(refs_dir, f"{name}.png")
    bpy.ops.render.render(write_still=True)

print("FIXTURE_READY")
'''

ASSEMBLE_CASES_SCRIPT = r'''
import os, sys
import bpy, bmesh

out_dir = sys.argv[sys.argv.index("--") + 1]
ref_blend = os.path.join(out_dir, "ref_scene.blend")
asset_blend = os.path.join(out_dir, "asset_only.blend")

def append_asset(target_blend):
    bpy.ops.wm.open_mainfile(filepath=ref_blend)
    with bpy.data.libraries.load(asset_blend, link=False) as (data_from, data_to):
        data_to.objects = ["BlockoutBody"]
    for obj in data_to.objects:
        if obj is not None:
            bpy.context.scene.collection.objects.link(obj)
    bpy.ops.wm.save_as_mainfile(filepath=target_blend)
    return bpy.data.objects["BlockoutBody"]

# 1. Valid model.blend
append_asset(os.path.join(out_dir, "model.blend"))

# 2. Shrunk model for bad_iou.blend (fails IoU >= 0.95)
ob = append_asset(os.path.join(out_dir, "bad_iou.blend"))
ob.scale = (0.55, 0.55, 0.55)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, "bad_iou.blend"))

# 3. Broken mesh for bad_mesh.blend (inverted normals + open boundary + unapplied scale)
ob = append_asset(os.path.join(out_dir, "bad_mesh.blend"))
ob.modifiers.clear()
bm = bmesh.new()
bm.from_mesh(ob.data)
bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.faces[0]], context='FACES')
for f in bm.faces:
    f.normal_flip()
bm.to_mesh(ob.data)
bm.free()
ob.scale = (1.0, 1.25, 1.0)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, "bad_mesh.blend"))

print("CASES_READY")
'''


def run_cmd(cmd, expect_exit=0, label=""):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ok = proc.returncode == expect_exit
    status = "OK  " if ok else "FAIL"
    print(f"[{status}] {label} (exit={proc.returncode}, want={expect_exit})")
    if not ok:
        print(proc.stdout[-3000:])
        raise RuntimeError(f"Smoke check failed: {label}")
    return proc.stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-out", action="store_true", help="Keep tests/out artifacts after passing")
    args = parser.parse_args()

    if os.path.exists(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(OUT_DIR, exist_ok=True)

    blender = find_blender()
    print(f"Using Blender: {blender}")

    fixture_py = os.path.join(OUT_DIR, "_make_fixture.py")
    assemble_py = os.path.join(OUT_DIR, "_assemble_cases.py")
    with open(fixture_py, "w", encoding="utf-8") as f:
        f.write(FIXTURE_SCRIPT)
    with open(assemble_py, "w", encoding="utf-8") as f:
        f.write(ASSEMBLE_CASES_SCRIPT)

    def bcmd(script_path, *script_args):
        return [blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", script_path, "--", *script_args]

    # 1. Generate synthetic mesh and off-center turnaround views
    run_cmd(bcmd(fixture_py, OUT_DIR), expect_exit=0, label="generate fixture & off-center refs")

    # 2. setup_ortho_refs.py with --auto-calibrate across all 5 views
    refs = os.path.join(OUT_DIR, "refs")
    cal_json = os.path.join(OUT_DIR, "cal.json")
    ref_blend = os.path.join(OUT_DIR, "ref_scene.blend")
    run_cmd(
        bcmd(
            os.path.join(REPO_DIR, "scripts", "setup_ortho_refs.py"),
            "--front", os.path.join(refs, "front.png"),
            "--back", os.path.join(refs, "back.png"),
            "--right", os.path.join(refs, "right.png"),
            "--left", os.path.join(refs, "left.png"),
            "--top", os.path.join(refs, "top.png"),
            "--height", "1.6",
            "--auto-calibrate",
            "--save", ref_blend,
            "--meta", cal_json,
        ),
        expect_exit=0,
        label="setup_ortho_refs.py (--auto-calibrate, 5 views)",
    )
    with open(cal_json, "r", encoding="utf-8") as f:
        cal = json.load(f)
    assert set(cal["views"].keys()) == {"front", "back", "right", "left", "top"}

    # 3. Build model.blend, bad_iou.blend, bad_mesh.blend
    run_cmd(bcmd(assemble_py, OUT_DIR), expect_exit=0, label="assemble valid & failing test scenes")

    # 4. render_ortho_silhouette.py pass case
    renders_ok = os.path.join(OUT_DIR, "renders_ok")
    run_cmd(
        bcmd(
            os.path.join(REPO_DIR, "scripts", "render_ortho_silhouette.py"),
            "--blend", os.path.join(OUT_DIR, "model.blend"),
            "--out", renders_ok,
            "--ss", "1",
            "--min-iou", "0.95",
        ),
        expect_exit=0,
        label="render_ortho_silhouette.py passes IoU >= 0.95 on all 5 views",
    )
    with open(os.path.join(renders_ok, "iou.json"), "r", encoding="utf-8") as f:
        iou_rep = json.load(f)
    assert iou_rep["all_pass"] is True
    assert os.path.isfile(os.path.join(renders_ok, "three_quarter.png"))
    for v, info in iou_rep["views"].items():
        print(f"    {v}: IoU={info['iou']}")

    # 5. render_ortho_silhouette.py failure gate case
    run_cmd(
        bcmd(
            os.path.join(REPO_DIR, "scripts", "render_ortho_silhouette.py"),
            "--blend", os.path.join(OUT_DIR, "bad_iou.blend"),
            "--out", os.path.join(OUT_DIR, "renders_bad"),
            "--ss", "1",
            "--min-iou", "0.95",
            "--skip-34",
        ),
        expect_exit=1,
        label="render_ortho_silhouette.py fails shrunk mesh below min-iou",
    )

    # 6. mesh_blockout_audit.py pass + GLB/OBJ export case
    audit_json = os.path.join(OUT_DIR, "audit.json")
    glb_out = os.path.join(OUT_DIR, "export", "model.glb")
    obj_out = os.path.join(OUT_DIR, "export", "model.obj")
    run_cmd(
        bcmd(
            os.path.join(REPO_DIR, "scripts", "mesh_blockout_audit.py"),
            "--blend", os.path.join(OUT_DIR, "model.blend"),
            "--require-applied-transform",
            "--report", audit_json,
            "--export-glb", glb_out,
            "--export-obj", obj_out,
        ),
        expect_exit=0,
        label="mesh_blockout_audit.py passes hygiene & exports GLB/OBJ",
    )
    assert os.path.getsize(glb_out) > 100 and os.path.getsize(obj_out) > 100

    # 7. mesh_blockout_audit.py failure gate case
    run_cmd(
        bcmd(
            os.path.join(REPO_DIR, "scripts", "mesh_blockout_audit.py"),
            "--blend", os.path.join(OUT_DIR, "bad_mesh.blend"),
            "--require-applied-transform",
        ),
        expect_exit=1,
        label="mesh_blockout_audit.py rejects broken normals/boundary/scale",
    )

    if not args.keep_out:
        shutil.rmtree(OUT_DIR)
    print("ALL SMOKE CHECKS PASSED (7/7)")


if __name__ == "__main__":
    main()
