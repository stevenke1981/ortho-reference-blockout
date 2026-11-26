"""Audit blockout mesh hygiene (quads, manifoldness, normals/signed volume, symmetry, transforms) and optionally export GLB/OBJ.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P scripts/mesh_blockout_audit.py -- \
        --blend blockout.blend --require-applied-transform \
        --report work/mesh_report.json --export-glb export/model.glb --export-obj export/model.obj
"""
import argparse
import json
import os
import sys

import bpy
import bmesh
from mathutils import Vector, kdtree


def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(description="Audit blockout topology/manifold/symmetry/transforms and export.")
    p.add_argument("--blend", required=True, help="Input .blend file")
    p.add_argument("--objects", help="Comma-separated mesh object names (default: all visible MESH objects)")
    p.add_argument("--min-quad-ratio", type=float, default=0.90, help="Minimum quad face ratio (default: 0.90)")
    p.add_argument("--require-applied-transform", action="store_true",
                   help="Fail if any audited object has unapplied scale != (1,1,1) or rotation != (0,0,0)")
    p.add_argument("--allow-boundary", action="store_true",
                   help="Allow open boundary edges (skips watertight signed-volume check when open)")
    p.add_argument("--symmetry-tol", type=float, default=1e-4,
                   help="Distance tolerance for X-mirror vertex symmetry check in meters (default: 1e-4)")
    p.add_argument("--no-symmetry-check", action="store_true", help="Disable X-mirror vertex symmetry check")
    p.add_argument("--report", help="Optional JSON report path")
    p.add_argument("--export-glb", help="Optional GLB output path (exported only if audit passes)")
    p.add_argument("--export-obj", help="Optional OBJ output path (exported only if audit passes)")
    return p.parse_args(args)


def evaluated_bmesh(ob, subdiv_on):
    mods = [m for m in ob.modifiers if m.type == 'SUBSURF']
    prev = [m.show_viewport for m in mods]
    for m in mods:
        m.show_viewport = subdiv_on
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    eo = ob.evaluated_get(depsgraph)
    me = eo.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    eo.to_mesh_clear()
    for m, state in zip(mods, prev):
        m.show_viewport = state
    return bm


def audit_object(ob, args):
    bm = evaluated_bmesh(ob, subdiv_on=False)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    nf = len(bm.faces)
    nq = sum(1 for f in bm.faces if len(f.verts) == 4)
    nt = sum(1 for f in bm.faces if len(f.verts) == 3)
    ng = nf - nq - nt
    quad_ratio = (nq / nf) if nf > 0 else 0.0
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    # Do NOT recalculate normals before measuring signed volume, or inverted shells would pass silently.
    signed_vol = float(bm.calc_volume(signed=True)) if nf > 0 else 0.0

    asym = 0
    if not args.no_symmetry_check and len(bm.verts) > 0:
        kd = kdtree.KDTree(len(bm.verts))
        for i, v in enumerate(bm.verts):
            kd.insert(v.co, i)
        kd.balance()
        for v in bm.verts:
            _, _, dist = kd.find(Vector((-v.co.x, v.co.y, v.co.z)))
            if dist > args.symmetry_tol:
                asym += 1

    bms = evaluated_bmesh(ob, subdiv_on=True)
    nf_sub = len(bms.faces)
    bm.free()
    bms.free()

    scale_ok = max(abs(c - 1.0) for c in ob.scale) <= 1e-4
    rot_ok = max(abs(a) for a in ob.rotation_euler) <= 1e-4

    reasons = []
    if nf == 0:
        reasons.append("empty_mesh")
    if quad_ratio < args.min_quad_ratio:
        reasons.append(f"quad_ratio {quad_ratio:.4f} < {args.min_quad_ratio:.4f}")
    if non_manifold > 0:
        reasons.append(f"non_manifold_edges={non_manifold}")
    if boundary > 0 and not args.allow_boundary:
        reasons.append(f"boundary_edges={boundary}")
    if boundary == 0 and signed_vol <= 0.0:
        reasons.append(f"non_positive_signed_volume={signed_vol:.6g}")
    if not args.no_symmetry_check and asym > 0:
        reasons.append(f"asymmetric_verts={asym}")
    if args.require_applied_transform and not (scale_ok and rot_ok):
        reasons.append(f"unapplied_transform(scale={tuple(round(c,4) for c in ob.scale)}, rot={tuple(round(a,4) for a in ob.rotation_euler)})")

    return {
        "faces": nf,
        "quads": nq,
        "tris": nt,
        "ngons": ng,
        "quad_ratio": round(quad_ratio, 4),
        "non_manifold_edges": non_manifold,
        "boundary_edges": boundary,
        "signed_volume_m3": signed_vol,
        "asymmetric_verts": asym,
        "faces_with_subdivision": nf_sub,
        "scale_applied": scale_ok,
        "rotation_applied": rot_ok,
        "dimensions_m": [round(float(d), 4) for d in ob.dimensions],
        "pass": len(reasons) == 0,
        "failures": reasons,
    }


def main():
    args = parse_args()
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.blend))

    if args.objects:
        names = [n.strip() for n in args.objects.split(",") if n.strip()]
        meshes = []
        for n in names:
            ob = bpy.data.objects.get(n)
            if ob is None or ob.type != 'MESH':
                raise SystemExit(f"ERROR: Mesh object not found: {n}")
            meshes.append(ob)
    else:
        meshes = [ob for ob in bpy.data.objects if ob.type == 'MESH' and not ob.hide_render]

    if not meshes:
        raise SystemExit("ERROR: No visible MESH objects to audit.")

    per_obj = {ob.name: audit_object(ob, args) for ob in meshes}
    all_pass = all(v["pass"] for v in per_obj.values())
    report = {
        "all_pass": all_pass,
        "total_faces_base": sum(v["faces"] for v in per_obj.values()),
        "total_faces_subdivided": sum(v["faces_with_subdivision"] for v in per_obj.values()),
        "objects": per_obj,
    }

    if args.report:
        rep_dir = os.path.dirname(os.path.abspath(args.report))
        if rep_dir:
            os.makedirs(rep_dir, exist_ok=True)
        with open(os.path.abspath(args.report), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    print("MESH_AUDIT", json.dumps(report, indent=2))
    if not all_pass:
        raise SystemExit(1)

    if args.export_glb or args.export_obj:
        bpy.ops.object.select_all(action='DESELECT')
        for ob in meshes:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]

    if args.export_glb:
        out_glb = os.path.abspath(args.export_glb)
        os.makedirs(os.path.dirname(out_glb), exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', use_selection=True, export_apply=True)
        print("EXPORTED_GLB", out_glb)

    if args.export_obj:
        out_obj = os.path.abspath(args.export_obj)
        os.makedirs(os.path.dirname(out_obj), exist_ok=True)
        bpy.ops.wm.obj_export(filepath=out_obj, export_selected_objects=True,
                              apply_modifiers=True, export_materials=True)
        print("EXPORTED_OBJ", out_obj)


if __name__ == "__main__":
    main()
