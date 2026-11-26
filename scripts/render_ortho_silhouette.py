"""Render pixel-aligned orthographic silhouettes, contour diffs, MatCap, and 3/4 checks.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P scripts/render_ortho_silhouette.py -- \
        --blend blockout.blend --out renders/ --ss 2 --min-iou 0.95
"""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector


ORDERED_VIEWS = ("front", "back", "right", "left", "top")


def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(description="Render orthographic silhouettes, contour overlays, and 3/4 checks.")
    p.add_argument("--blend", required=True, help="Input .blend containing mesh + CAM_<view> / REF_<view>")
    p.add_argument("--out", required=True, help="Output directory for renders and iou.json")
    p.add_argument("--views", help="Comma-separated view list (default: all CAM_<view> found)")
    p.add_argument("--ss", type=int, default=2, help="Supersampling factor relative to reference image (default: 2)")
    p.add_argument("--min-iou", type=float, default=0.0, help="Fail with exit 1 if any view IoU < min-iou")
    p.add_argument("--skip-34", action="store_true", help="Skip perspective 3/4 and MatCap diagnostic renders")
    return p.parse_args(args)


def image_to_array(img):
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    return buf.reshape(h, w, 4)[::-1].copy()


def load_png_array(path):
    img = bpy.data.images.load(path, check_existing=False)
    arr = image_to_array(img)
    bpy.data.images.remove(img)
    return arr


def save_png_array(path, arr):
    arr = np.asarray(arr, dtype=np.float32)
    if arr.ndim == 2:
        arr = np.stack([arr, arr, arr], axis=-1)
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones(arr.shape[:2] + (1,), dtype=np.float32)], axis=-1)
    h, w = arr.shape[:2]
    img = bpy.data.images.new("_tmp_save", w, h, alpha=True)
    img.pixels.foreach_set(np.clip(arr[::-1], 0.0, 1.0).ravel())
    img.filepath_raw = os.path.abspath(path)
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def _shift(m, dy, dx, fill=False):
    out = np.full_like(m, fill)
    h, w = m.shape
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = m[ys, xs]
    return out


def dilate(m):
    out = m.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy != 0 or dx != 0:
                out |= _shift(m, dy, dx, fill=False)
    return out


def erode(m):
    out = m.copy()
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        out &= _shift(m, dy, dx, fill=True)
    return out


def extract_ref_mask(arr):
    h, w = arr.shape[:2]
    if float(arr[..., 3].min()) < 0.95:
        return arr[..., 3] > 0.5
    b = max(1, min(10, h // 8, w // 8))
    border = np.concatenate([
        arr[:b, :, :3].reshape(-1, 3),
        arr[-b:, :, :3].reshape(-1, 3),
        arr[:, :b, :3].reshape(-1, 3),
        arr[:, -b:, :3].reshape(-1, 3),
    ])
    bg = np.median(border, axis=0)
    return np.linalg.norm(arr[..., :3] - bg, axis=-1) > 0.08


def downsample(arr, k):
    if k <= 1:
        return arr
    h, w = (arr.shape[0] // k) * k, (arr.shape[1] // k) * k
    trimmed = arr[:h, :w]
    return trimmed.reshape(h // k, k, w // k, k, *trimmed.shape[2:]).mean(axis=(1, 3))


def setup_workbench(scene):
    scene.render.engine = 'BLENDER_WORKBENCH'
    sh = scene.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'SINGLE'
    sh.single_color = (0.62, 0.62, 0.62)
    sh.show_cavity = True
    sh.cavity_type = 'BOTH'
    sh.cavity_ridge_factor = 0.5
    sh.cavity_valley_factor = 0.8
    sh.show_shadows = False
    sh.show_specular_highlight = True
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    scene.display.render_aa = '8'


def render_view(scene, cam, path, rx, ry):
    scene.camera = cam
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.resolution_percentage = 100
    scene.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)


def visible_mesh_bounds():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    pts = []
    for ob in bpy.data.objects:
        if ob.type == 'MESH' and not ob.hide_render:
            eo = ob.evaluated_get(depsgraph)
            mw = eo.matrix_world
            for corner in eo.bound_box:
                pts.append(mw @ Vector(corner))
    if not pts:
        return Vector((-0.5, -0.5, 0.0)), Vector((0.5, 0.5, 1.0))
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def main():
    args = parse_args()
    os.makedirs(args.out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.blend))
    scene = bpy.context.scene

    for ob in bpy.data.objects:
        if ob.type == 'EMPTY':
            ob.hide_render = True

    setup_workbench(scene)

    if args.views:
        views = [v.strip() for v in args.views.split(",") if v.strip()]
    else:
        views = [v for v in ORDERED_VIEWS if bpy.data.objects.get(f"CAM_{v}") is not None]
    if not views:
        raise SystemExit("ERROR: No CAM_<view> orthographic cameras found in blend file.")

    bg_col = np.array([0.16, 0.18, 0.22], dtype=np.float32)
    results = {"min_iou": args.min_iou, "views": {}}
    ss = max(1, args.ss)

    for v in views:
        cam = bpy.data.objects.get(f"CAM_{v}")
        if cam is None:
            raise SystemExit(f"ERROR: Missing camera CAM_{v}")
        ref_ob = bpy.data.objects.get(f"REF_{v}")
        if ref_ob is not None and ref_ob.data is not None:
            ref_arr = image_to_array(ref_ob.data)
            h, w = ref_arr.shape[:2]
            ref_mask = extract_ref_mask(ref_arr)
        else:
            w, h = 512, 512
            ref_mask = None

        raw_path = os.path.join(args.out, f"ortho_{v}.png")
        render_view(scene, cam, raw_path, w * ss, h * ss)
        rgba = load_png_array(raw_path)
        alpha = rgba[..., 3]
        save_png_array(os.path.join(args.out, f"alpha_{v}.png"), alpha)
        comp = rgba[..., :3] * alpha[..., None] + bg_col[None, None, :] * (1.0 - alpha[..., None])
        save_png_array(raw_path, comp)

        if ref_mask is not None:
            mod_mask = downsample(alpha, ss) > 0.5
            ch = min(ref_mask.shape[0], mod_mask.shape[0])
            cw = min(ref_mask.shape[1], mod_mask.shape[1])
            rm = ref_mask[:ch, :cw]
            mm = mod_mask[:ch, :cw]
            inter = int(np.logical_and(rm, mm).sum())
            uni = int(np.logical_or(rm, mm).sum())
            iou_val = float(inter) / max(1, uni)
            passed = (iou_val >= args.min_iou) if args.min_iou > 0 else True

            overlay = comp[:ch * ss, :cw * ss].copy()
            e_ref = rm & ~erode(rm)
            e_mod = mm & ~erode(mm)
            if ss > 1:
                e_ref = np.repeat(np.repeat(e_ref, ss, axis=0), ss, axis=1)
                e_mod = np.repeat(np.repeat(e_mod, ss, axis=0), ss, axis=1)
            overlay[dilate(e_mod)] = (0.1, 0.9, 1.0)
            overlay[dilate(e_ref)] = (1.0, 0.15, 0.1)
            save_png_array(os.path.join(args.out, f"compare_{v}.png"), overlay)

            results["views"][v] = {
                "iou": round(iou_val, 4),
                "pass": passed,
                "ref_px": int(rm.sum()),
                "model_px": int(mm.sum()),
            }
        else:
            results["views"][v] = {"iou": None, "pass": True, "note": "No REF_<view> attached"}

    if not args.skip_34:
        scene.render.film_transparent = False
        world = scene.world or bpy.data.worlds.new("_AuditWorld")
        scene.world = world
        world.color = (0.18, 0.20, 0.24)

        bmin, bmax = visible_mesh_bounds()
        center = 0.5 * (bmin + bmax)
        size = bmax - bmin
        span = max(float(size.length), 0.2)

        cam_data = bpy.data.cameras.new("_CAM_34")
        cam_data.lens = 70.0
        cam_data.clip_start = 0.01
        cam_data.clip_end = 100.0
        cam34 = bpy.data.objects.new("_CAM_34", cam_data)
        scene.collection.objects.link(cam34)
        ang = math.radians(40.0)
        dist = span * 2.1
        cam34.location = Vector((
            center.x + math.sin(ang) * dist,
            center.y - math.cos(ang) * dist,
            center.z + size.z * 0.22,
        ))
        cam34.rotation_euler = (center - cam34.location).to_track_quat('-Z', 'Y').to_euler()
        render_view(scene, cam34, os.path.join(args.out, "three_quarter.png"), 1024, 1024)

        cam_front = bpy.data.objects.get("CAM_front")
        matcaps = [l.name for l in bpy.context.preferences.studio_lights if l.type == 'MATCAP']
        if cam_front is not None and matcaps:
            pick = next((m for m in matcaps if m.startswith("basic_1")), matcaps[0])
            sh = scene.display.shading
            sh.light = 'MATCAP'
            sh.studio_light = pick
            ref_front = bpy.data.objects.get("REF_front")
            fw, fh = ref_front.data.size if (ref_front and ref_front.data) else (512, 512)
            render_view(scene, cam_front, os.path.join(args.out, "front_matcap.png"), fw * ss, fh * ss)
            sh.light = 'STUDIO'

    measured = [v for v in results["views"].values() if v.get("iou") is not None]
    results["all_pass"] = all(v["pass"] for v in measured)
    with open(os.path.join(args.out, "iou.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("SILHOUETTE_CHECK", json.dumps(results, indent=2))
    if args.min_iou > 0 and not results["all_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
