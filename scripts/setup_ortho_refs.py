"""Set up calibrated orthographic Image Empties and pixel-matched ORTHO cameras in Blender 4.x/5.x.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P scripts/setup_ortho_refs.py -- \
        --front front.png --right right.png --back back.png --top top.png \
        --height 1.8 --auto-calibrate --save blockout_refs.blend --meta refs_cal.json
"""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np


VIEWS = ("front", "back", "right", "left", "top")


def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(description="Configure aligned orthographic reference empties and cameras.")
    for v in VIEWS:
        p.add_argument(f"--{v}", help=f"Path to {v} orthographic reference image")
    p.add_argument("--height", type=float, default=1.8, help="Target real-world height (Z) in meters (default: 1.8)")
    p.add_argument("--opacity", type=float, default=0.45, help="Image Empty alpha opacity in [0, 1] (default: 0.45)")
    p.add_argument("--offset-dist", type=float, default=0.5, help="Reference empty offset behind origin in meters")
    p.add_argument("--cam-dist", type=float, default=3.0, help="Orthographic camera standoff distance in meters")
    p.add_argument("--auto-calibrate", action="store_true",
                   help="Detect foreground bounding boxes and align ground=Z0, height=--height, midline=0")
    p.add_argument("--blend-in", help="Optional existing .blend file to add references into")
    p.add_argument("--save", required=True, help="Output .blend path")
    p.add_argument("--meta", help="Optional JSON calibration report output path")
    return p.parse_args(args)


def load_image_rgba(path):
    """Load image via bpy as float32 (H, W, 4) with row 0 at the TOP of the image."""
    img = bpy.data.images.load(os.path.abspath(path), check_existing=True)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, 4)[::-1].copy()
    return img, arr


def _shift(m, dy, dx, fill=False):
    out = np.full_like(m, fill)
    h, w = m.shape
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = m[ys, xs]
    return out


def _morph(m, op_and=True):
    out = m.copy()
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        s = _shift(m, dy, dx, fill=op_and)
        out = (out & s) if op_and else (out | s)
    return out


def extract_fg_bbox(arr):
    """Return foreground mask and (x0, y0, x1, y1, x_mid, y_mid) in top-down pixel coordinates."""
    h, w = arr.shape[:2]
    alpha = arr[..., 3]
    if float(alpha.min()) < 0.95:
        fg = alpha > 0.1
    else:
        b = max(1, min(10, h // 8, w // 8))
        border = np.concatenate([
            arr[:b, :, :3].reshape(-1, 3),
            arr[-b:, :, :3].reshape(-1, 3),
            arr[:, :b, :3].reshape(-1, 3),
            arr[:, -b:, :3].reshape(-1, 3),
        ])
        bg = np.median(border, axis=0)
        dist = np.linalg.norm(arr[..., :3] - bg, axis=-1)
        fg = dist > 0.08
    if fg.any():
        opened = _morph(_morph(fg, op_and=True), op_and=False)
        if opened.any():
            fg = opened
    ys, xs = np.nonzero(fg)
    if len(ys) == 0:
        return fg, (0, 0, w, h, w / 2.0, h / 2.0)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    row_mids = []
    for y in range(y0, y1):
        rx = np.nonzero(fg[y])[0]
        if len(rx):
            row_mids.append(0.5 * (int(rx[0]) + int(rx[-1]) + 1))
    x_mid = float(np.median(row_mids)) if row_mids else 0.5 * (x0 + x1)
    y_mid = 0.5 * (y0 + y1)
    return fg, (x0, y0, x1, y1, x_mid, y_mid)


def get_or_create_collection(name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
    if coll.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(coll)
    return coll


def clear_existing_ref(name):
    ob = bpy.data.objects.get(name)
    if ob is not None:
        bpy.data.objects.remove(ob, do_unlink=True)


def compute_view_transform(view, w, h, x_mid, y_mid, y_bot, mpp, offset_dist, cam_dist):
    cz = (y_bot - h / 2.0) * mpp
    if view == "front":
        rot = (90.0, 0.0, 0.0)
        emp_loc = ((w / 2.0 - x_mid) * mpp, offset_dist, cz)
        cam_loc = ((w / 2.0 - x_mid) * mpp, -cam_dist, cz)
    elif view == "back":
        rot = (90.0, 0.0, 180.0)
        emp_loc = (-(w / 2.0 - x_mid) * mpp, -offset_dist, cz)
        cam_loc = (-(w / 2.0 - x_mid) * mpp, cam_dist, cz)
    elif view == "right":
        rot = (90.0, 0.0, 90.0)
        emp_loc = (-offset_dist, (w / 2.0 - x_mid) * mpp, cz)
        cam_loc = (cam_dist, (w / 2.0 - x_mid) * mpp, cz)
    elif view == "left":
        rot = (90.0, 0.0, -90.0)
        emp_loc = (offset_dist, -(w / 2.0 - x_mid) * mpp, cz)
        cam_loc = (-cam_dist, -(w / 2.0 - x_mid) * mpp, cz)
    elif view == "top":
        rot = (0.0, 0.0, 0.0)
        emp_loc = ((w / 2.0 - x_mid) * mpp, (y_mid - h / 2.0) * mpp, -offset_dist)
        cam_loc = ((w / 2.0 - x_mid) * mpp, (y_mid - h / 2.0) * mpp, cam_dist)
    else:
        raise ValueError(f"Unknown view: {view}")
    return rot, emp_loc, cam_loc


def main():
    args = parse_args()
    supplied = {v: getattr(args, v) for v in VIEWS if getattr(args, v)}
    if not supplied:
        raise SystemExit("ERROR: Provide at least one reference view (--front/--back/--right/--left/--top).")
    for v, p in supplied.items():
        if not os.path.isfile(p):
            raise SystemExit(f"ERROR: Image not found for --{v}: {p}")

    if args.blend_in:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.blend_in))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    coll = get_or_create_collection("REFERENCES")

    loaded = {}
    for view, path in supplied.items():
        img, arr = load_image_rgba(path)
        h, w = arr.shape[:2]
        if args.auto_calibrate:
            _, (x0, y0, x1, y1, x_mid, y_mid) = extract_fg_bbox(arr)
            if view in ("right", "left"):
                x_mid = 0.5 * (x0 + x1)
        else:
            x0, y0, x1, y1 = 0, 0, w, h
            x_mid, y_mid = w / 2.0, h / 2.0
        loaded[view] = dict(img=img, path=os.path.abspath(path), w=w, h=h,
                            bbox=[x0, y0, x1, y1], x_mid=x_mid, y_mid=y_mid)

    # Determine meters-per-pixel for each view; Top aligns width to front/back if available.
    canonical_width_m = None
    canonical_mpp = None
    for ref_v in ("front", "back", "right", "left"):
        if ref_v in loaded:
            d = loaded[ref_v]
            span_z = max(1, d["bbox"][3] - d["bbox"][1])
            mpp_v = args.height / float(span_z)
            if ref_v in ("front", "back"):
                canonical_width_m = max(1, d["bbox"][2] - d["bbox"][0]) * mpp_v
            if canonical_mpp is None:
                canonical_mpp = mpp_v

    report = {"height_m": args.height, "auto_calibrate": args.auto_calibrate, "views": {}}
    for view, d in loaded.items():
        w, h = d["w"], d["h"]
        x0, y0, x1, y1 = d["bbox"]
        if view == "top":
            if args.auto_calibrate and canonical_width_m is not None:
                mpp = canonical_width_m / float(max(1, x1 - x0))
            elif canonical_mpp is not None:
                mpp = canonical_mpp
            else:
                mpp = args.height / float(max(1, y1 - y0))
        else:
            mpp = args.height / float(max(1, y1 - y0))

        rot_deg, emp_loc, cam_loc = compute_view_transform(
            view, w, h, d["x_mid"], d["y_mid"], y1, mpp, args.offset_dist, args.cam_dist
        )
        rot_rad = tuple(math.radians(a) for a in rot_deg)
        scale_m = max(w, h) * mpp

        clear_existing_ref(f"REF_{view}")
        clear_existing_ref(f"CAM_{view}")

        emp = bpy.data.objects.new(f"REF_{view}", None)
        emp.empty_display_type = 'IMAGE'
        emp.data = d["img"]
        emp.empty_display_size = scale_m
        emp.empty_image_offset = (-0.5, -0.5)
        emp.use_empty_image_alpha = True
        emp.color = (1.0, 1.0, 1.0, args.opacity)
        emp.show_empty_image_orthographic = True
        emp.show_empty_image_perspective = False
        emp.show_empty_image_only_axis_aligned = True
        emp.empty_image_depth = 'BACK'
        emp.rotation_euler = rot_rad
        emp.location = emp_loc
        emp.hide_select = True
        emp.hide_render = True
        coll.objects.link(emp)

        cam_data = bpy.data.cameras.new(f"CAM_{view}")
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = scale_m
        cam_data.sensor_fit = 'AUTO'
        cam_data.clip_start = 0.01
        cam_data.clip_end = 100.0
        cam_ob = bpy.data.objects.new(f"CAM_{view}", cam_data)
        cam_ob.rotation_euler = rot_rad
        cam_ob.location = cam_loc
        coll.objects.link(cam_ob)

        report["views"][view] = {
            "image": d["path"],
            "size_px": [w, h],
            "fg_bbox": d["bbox"],
            "m_per_px": mpp,
            "ortho_scale_m": scale_m,
            "empty_location": list(emp_loc),
            "camera_location": list(cam_loc),
            "rotation_deg": list(rot_deg),
        }

    save_dir = os.path.dirname(os.path.abspath(args.save))
    if save_dir:
        os.makedirs(save_dir, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save))

    if args.meta:
        meta_dir = os.path.dirname(os.path.abspath(args.meta))
        if meta_dir:
            os.makedirs(meta_dir, exist_ok=True)
        with open(os.path.abspath(args.meta), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    print("SETUP_ORTHO_REFS", json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
