"""Blender entry point. Run through ../pcbrender.py, or directly:

  blender -b --factory-startup -P main.py -- render   --config render.json [--view persp --view top] [--res 900] [--samples 48] [--out DIR] [--save-blend]
  blender -b --factory-startup -P main.py -- fitcheck --config render.json [--clearance 0.3]
  blender -b --factory-startup -P main.py -- probe    --config render.json [--at KX,KY ...] [--ref U1 ...] [--list PATTERN]
  blender -b --factory-startup -P main.py -- crop     --image in.png --box X0,Y0,X1,Y1 --out crop_003.png [--scale 2]
  blender -b --factory-startup -P main.py -- post     --image in.png --out out.png
  blender -b --factory-startup -P main.py -- modelcheck --config render.json [--ref U3 ...]
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import assembly  # noqa: E402
import board  # noqa: E402
import markings  # noqa: E402
import materials  # noqa: E402
import modelcheck  # noqa: E402
import postfx  # noqa: E402
import scene  # noqa: E402
from util import log, script_args, matches  # noqa: E402


def load_cfg(path):
    path = os.path.abspath(path)
    cfg = json.load(open(path, encoding="utf-8"))
    base = os.path.dirname(path)
    rel = lambda p: p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))  # noqa: E731
    cfg["_base"] = base
    cfg["_board_json"] = rel(cfg.get("board_json", "board.json"))
    cfg["_glb"] = rel(cfg.get("glb", "board.glb"))
    cfg["_build"] = rel(cfg.get("build_dir", "."))
    cfg["_out"] = rel(cfg.get("out_dir", "renders"))
    return cfg


def build(cfg, full=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    info = json.load(open(cfg["_board_json"], encoding="utf-8"))
    B = board.import_board(cfg["_glb"], info)
    if full:
        board.dress_board(B, cfg, cfg["_build"])
        assembly.remove_dnp(B, cfg)
        assembly.fix_component_materials(B, cfg)
        markings.apply(B, cfg)
        assembly.placement_jitter(B, cfg)
        assembly.smd_fillets(B, cfg)
        assembly.tht_joints(B, cfg)
        fitted = set(B.refs) if cfg.get("assembly", {}).get("populate", True) else set()
        board.hasl_caps(B, cfg, {r for r in fitted if any(f["ref"] == r and f.get("has_model") for f in B.info["footprints"])})
        board.via_tents(B, cfg)
        board.bevel_parts(B, cfg.get("realism", {}).get("bevel_um", 25))
    else:
        assembly.remove_dnp(B, cfg)
    B.root.matrix_world = scene.xform(cfg.get("board_transform"))
    bpy.context.view_layer.update()
    enc = scene.import_enclosure(cfg, cfg["_base"])
    B.enclosure = enc
    for h in cfg.get("hooks", []) if full else []:
        hp = h if os.path.isabs(h) else os.path.join(cfg["_base"], h)
        log("hook", hp)
        g = dict(bpy=bpy, B=B, cfg=cfg, k2b=lambda kx, ky: board.k2b(B, kx, ky), assembly=assembly,
                 materials=materials, board=board, scene=scene, Vector=Vector, math=math, __file__=hp)
        exec(compile(open(hp, encoding="utf-8").read(), hp, "exec"), g)
    bpy.context.view_layer.update()
    return B


def board_world_bounds(B):
    objs = [o for o in bpy.data.objects if o.type == 'MESH' and o.visible_get() is not False]
    mn, mx = scene.scene_bounds(objs)
    T = B.root.matrix_world
    corners = [T @ Vector((sx * B.size[0] / 2, sy * B.size[1] / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (B.z_bot, B.z_top)]
    c = sum(corners, Vector()) / len(corners)
    return mn, mx, c


# ---------------------------------------------------------------- modes
def do_render(cfg, a):
    B = build(cfg)
    mn, mx, c = board_world_bounds(B)
    enc = B.enclosure
    if enc:
        emn, emx = scene.scene_bounds(enc)
        size = max(emx.x - emn.x, emx.y - emn.y)
        c = Vector(((emn.x + emx.x) / 2, (emn.y + emx.y) / 2, c.z))
    else:
        size = max(B.size)
    floor = cfg.get("scene", {}).get("floor_z", mn.z - 0.01)
    scene.backdrop(cfg, floor, size)
    scene.world_and_lights(cfg, c, size)
    views = cfg.get("views", {"persp": {"preset": "oblique"}})
    names = a.view or list(views)
    os.makedirs(a.out or cfg["_out"], exist_ok=True)
    for name in names:
        if name not in views:
            raise SystemExit("view '%s' not in config (have: %s)" % (name, ", ".join(views)))
        for o in [o for o in bpy.data.objects if o.name.startswith(("cam", "cam_target"))]:
            bpy.data.objects.remove(o)
        aspect = scene.camera(B, cfg, views[name], c, size, None)
        scene.render_settings(cfg, aspect, a.res, a.samples)
        vv = dict(scene.VIEW_PRESETS.get(views[name].get("preset", "oblique"), {})); vv.update(views[name])
        post = vv.get("post", cfg.get("render", {}).get("post", False))
        if post:
            postfx.post_process(bpy.context.scene, bpy.context.scene.render.resolution_x, opts=post if isinstance(post, dict) else None)
        else:
            postfx.off(bpy.context.scene)
        out = os.path.abspath(os.path.join(a.out or cfg["_out"], "%s%s.png" % (cfg.get("name_prefix", ""), name)))
        bpy.context.scene.render.filepath = out
        if a.save_blend:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(cfg["_build"], "scene_%s.blend" % name))
        if not a.no_render:
            bpy.ops.render.render(write_still=True)
            log("saved", out)


def _bvh(o, dg, lift=0.0):
    import bmesh
    bm = bmesh.new(); bm.from_object(o, dg); bm.transform(o.matrix_world)
    if lift:
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, lift))
    return BVHTree.FromBMesh(bm), bm


def do_fitcheck(cfg, a):
    """numeric fit of board + parts against the enclosure: overlaps, tight clearances, hole/boss alignment, headroom"""
    B = build(cfg, full=False)
    if not B.enclosure:
        raise SystemExit("fitcheck: no enclosure.parts in the config")
    dg = bpy.context.evaluated_depsgraph_get()
    cases = [(_bvh(o, dg)) for o in B.enclosure]
    meshes = [o for o in B.objects if o.name in bpy.data.objects and o.type == 'MESH']
    print("== FIT CHECK ==")
    emn, emx = scene.scene_bounds(B.enclosure); bmn, bmx = scene.scene_bounds(meshes)
    print("enclosure bounds", [round(v, 2) for v in emn], [round(v, 2) for v in emx])
    print("board+parts bounds", [round(v, 2) for v in bmn], [round(v, 2) for v in bmx])
    lift = cfg.get("fitcheck", {}).get("lift_mm", 0.02)   # avoids counting the face resting on the bosses
    worst = []
    for o in meshes:
        t, bm = _bvh(o, dg, lift)
        owner = o
        while owner.parent and owner.parent.name not in ("GLB_ROOT", "BOARD_ROOT"):
            owner = owner.parent
        for ct, cbm in cases:
            ov = t.overlap(ct)
            dmin, where = 99.0, None
            for v in bm.verts:
                hit = ct.find_nearest(v.co)
                if hit[0] is not None and hit[3] < dmin:
                    dmin, where = hit[3], v.co.copy()
            if ov or dmin < a.clearance:
                worst.append((owner.name, o.data.name, len(ov), round(dmin, 3), tuple(round(x, 2) for x in where) if where else None))
    print("overlaps / clearance < %.2f mm  (part, mesh, overlapping faces, min distance, at world xyz):" % a.clearance)
    for w in sorted(worst, key=lambda w: (-w[2], w[3])):
        print("  ", w)
    if not worst:
        print("   none")
    # mounting holes: is there a boss under the board, and is the bore centred?
    T = B.root.matrix_world
    case_objs = B.enclosure
    for f in B.info["footprints"]:
        for p in f["pads"]:
            if p["drill"] < 2.0:
                continue
            x, y = board.k2b(B, p["x"], p["y"])
            cw = T @ Vector((x, y, B.z_bot))
            res = []
            for r in (0.6 * p["drill"] / 2, 1.4 * p["drill"] / 2 + 0.3):
                zs = []
                for k in range(8):
                    th = k * math.pi / 4
                    o0 = cw + Vector((r * math.cos(th), r * math.sin(th), -0.05))
                    best = None
                    for co in case_objs:
                        inv = co.matrix_world.inverted()
                        ok, loc, nrm, idx = co.ray_cast(inv @ o0, (inv.to_3x3() @ Vector((0, 0, -1))).normalized())
                        if ok:
                            z = (co.matrix_world @ loc).z
                            best = z if best is None else max(best, z)
                    zs.append(best)
                res.append(zs)
            ring = [z for z in res[1] if z is not None]
            gap = (cw.z - max(ring)) if ring else None
            print("hole %s.%s d%.2f at board (%.2f, %.2f): boss gap under board %s mm, bore hits %s" % (
                f["ref"], p["pad"], p["drill"], x, y, None if gap is None else round(gap, 3),
                [None if z is None else round(cw.z - z, 2) for z in res[0]]))
    lid = cfg.get("fitcheck", {}).get("lid_z")
    if lid is not None:
        print("headroom to lid plane z=%.2f: %.2f mm" % (lid, lid - bmx.z))


def do_probe(cfg, a):
    """build the scene without rendering and ray-cast from above: is the geometry what the camera hits?"""
    B = build(cfg)
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get()
    T = B.root.matrix_world
    pts = []
    for s in a.at or []:
        kx, ky = (float(v) for v in s.split(","))
        pts.append(("(%s)" % s, board.k2b(B, kx, ky)))
    for r in a.ref or []:
        f = next((f for f in B.info["footprints"] if f["ref"] == r), None)
        if f:
            pts.append((r, board.k2b(B, f["x"], f["y"])))
    for label, (x, y) in pts:
        w = T @ Vector((x, y, 0))
        for dx, dy in ((0, 0), (0.2, 0), (0, 0.2)):
            hit = sc.ray_cast(dg, Vector((w.x + dx, w.y + dy, w.z + 200)), Vector((0, 0, -1)))
            print("PROBE %s +(%.1f,%.1f): %s z=%.4f" % (label, dx, dy, hit[4].name if hit[0] else None, hit[1].z if hit[0] else float('nan')))
    for pat in a.list or []:
        for o in bpy.data.objects:
            if matches(o.name, [pat]):
                print("OBJ", o.name, o.type, tuple(round(v, 3) for v in o.matrix_world.translation),
                      tuple(round(v, 3) for v in o.dimensions), "hide_render" if o.hide_render else "")


def do_crop(a):
    import numpy as np
    img = bpy.data.images.load(os.path.abspath(a.image))
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32); img.pixels.foreach_get(px); px = px.reshape(h, w, 4)
    x0, y0, x1, y1 = (int(v) for v in a.box.split(","))       # top-left origin, pixels
    crop = px[h - y1:h - y0, x0:x1]
    if a.scale and a.scale > 1:
        crop = crop.repeat(a.scale, axis=0).repeat(a.scale, axis=1)
    ch, cw = crop.shape[:2]
    out = bpy.data.images.new("crop", cw, ch, alpha=True)
    out.pixels.foreach_set(crop.ravel())
    out.filepath_raw = os.path.abspath(a.out); out.file_format = 'PNG'; out.save()
    log("crop saved", a.out, cw, ch)


def do_modelcheck(cfg, a):
    B = build(cfg, full=False)
    modelcheck.report(B, set(a.ref) if a.ref else None)


def main():
    ap = argparse.ArgumentParser(prog="main.py")
    ap.add_argument("mode", choices=["render", "fitcheck", "probe", "crop", "post", "modelcheck"])
    ap.add_argument("--config")
    ap.add_argument("--view", action="append")
    ap.add_argument("--res", type=int)
    ap.add_argument("--samples", type=int)
    ap.add_argument("--out")
    ap.add_argument("--save-blend", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--clearance", type=float, default=0.3)
    ap.add_argument("--at", action="append")
    ap.add_argument("--ref", action="append")
    ap.add_argument("--list", action="append")
    ap.add_argument("--image"); ap.add_argument("--box"); ap.add_argument("--scale", type=int, default=1)
    a = ap.parse_args(script_args())
    if a.mode == "crop":
        return do_crop(a)
    if a.mode == "post":
        return postfx.process_file(os.path.abspath(a.image), os.path.abspath(a.out))
    cfg = load_cfg(a.config)
    {"render": do_render, "fitcheck": do_fitcheck, "probe": do_probe, "modelcheck": do_modelcheck}[a.mode](cfg, a)


main()
