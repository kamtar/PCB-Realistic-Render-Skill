"""Board import and bare-board materials.

Frames:
  KiCad   : mm, y down, origin top-left of the sheet.
  board   : mm, x = kx - cx, y = cy - ky (y up), z = GLB z (board bottom face at 0).
            (cx, cy) = centre of the bare board. Everything generated for the board
            (marks, fillets, tents) is built in this frame and parented to BOARD_ROOT.
  world   : BOARD_ROOT.matrix_world (config 'board_transform') maps board -> world.
"""
import math
import os
import random
import re

import bmesh
import bpy
from mathutils import Matrix, Vector

import materials as M
import presets as P
from util import log, descendants, set_active, bsdf, mesh_obj

LAYER_RE = re.compile(r"_(copper|pad|via|silkscreen|soldermask|PCB)(\.\d+)?$")


class Board:
    pass


def import_board(glb, info):
    """import the KiCad GLB into the board frame; returns a Board with classified meshes"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb)
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new("BOARD_ROOT", None); bpy.context.scene.collection.objects.link(root)
    glbroot = bpy.data.objects.new("GLB_ROOT", None); bpy.context.scene.collection.objects.link(glbroot)
    glbroot.parent = root
    for o in new:
        if o.parent is None:
            o.parent = glbroot
    glbroot.matrix_world = Matrix.Scale(1000, 4)
    bpy.context.view_layer.update()

    B = Board(); B.root = root; B.objects = new; B.info = info; B.glb = glb
    B.layers = {}
    for o in new:
        if o.type == 'MESH':
            m = LAYER_RE.search(o.data.name)
            # board layers sit directly under the GLB node; component meshes are deeper
            if m and o.parent and o.parent.parent == glbroot:
                B.layers.setdefault(m.group(1), []).append(o)
    if "PCB" not in B.layers:
        raise SystemExit("no board body mesh in the GLB: export with kicad-cli 9+ (see SKILL.md)")
    pcb = B.layers["PCB"][0]
    pts = [pcb.matrix_world @ v.co for v in pcb.data.vertices]
    mn = Vector([min(p[i] for p in pts) for i in range(3)]); mx = Vector([max(p[i] for p in pts) for i in range(3)])
    c = (mn + mx) / 2
    glbroot.matrix_world = Matrix.Translation((-c.x, -c.y, -mn.z)) @ Matrix.Scale(1000, 4)
    bpy.context.view_layer.update()
    B.cx, B.cy = c.x, -c.y               # KiCad coords of the board centre
    B.size = (mx.x - mn.x, mx.y - mn.y)
    B.z_bot, B.z_top = 0.0, mx.z - mn.z  # laminate faces

    def zr(objs):
        zs = [(o.matrix_world @ v.co).z for o in objs for v in o.data.vertices]
        return (min(zs), max(zs)) if zs else (None, None)
    B.side = {}
    for side, pick in (("top", max), ("bottom", min)):
        d = {}
        for lay in ("soldermask", "silkscreen"):
            objs = B.layers.get(lay, [])
            objs = [o for o in objs if (zr([o])[0] > B.z_top - 0.01) == (side == "top")]
            d[lay] = objs
        d["mask_z"] = (zr(d["soldermask"])[1] if side == "top" else zr(d["soldermask"])[0]) if d["soldermask"] else \
            (B.z_top + 0.035 if side == "top" else B.z_bot - 0.035)
        B.side[side] = d
    cu = B.layers.get("copper", []) + B.layers.get("pad", [])
    lo, hi = zr(B.layers.get("pad", []) or cu)
    B.side["top"]["pad_z"], B.side["bottom"]["pad_z"] = hi, lo
    B.refs = {o.name: o for o in new if o.type == 'EMPTY' and o.parent and o.parent.parent == glbroot}
    log("board %.1f x %.1f mm, thickness %.2f, %d component nodes" % (B.size[0], B.size[1], B.z_top, len(B.refs)))
    return B


def k2b(B, kx, ky):
    return (kx - B.cx, B.cy - ky)


# ---------------------------------------------------------------- copper raster
def _fresh(B, path, px):
    glb_mtime = os.path.getmtime(B.glb) if os.path.exists(B.glb) else 0
    return os.path.exists(path) and os.path.getmtime(path) > glb_mtime and bpy.data.images.load(path).size[0] == px


def raster_copper(B, side, path, px=4096):
    """top-down render of the outer copper of one side (alpha = copper) for the mask shader"""
    B.raster_scale = max(B.size) * 1.02
    if _fresh(B, path, px):
        return path
    keep = set(B.layers.get("copper", []) + B.layers.get("pad", []) + B.layers.get("via", []))
    _ortho_raster(B, side, path, px, keep, min(0.3, 0.25 * B.z_top))
    log("copper raster", side, path)
    return path


def raster_silk(B, side, path, px=4096, blur_mm=0.1):
    """top-down coverage of one side's silkscreen, blurred ~0.1 mm: the silk shader thresholds this soft
    ramp with fine noise, which gives the ragged, slightly soft edge of real screen-printed ink"""
    B.raster_scale = max(B.size) * 1.02
    if _fresh(B, path, px):
        return path
    objs = set(B.side[side]["silkscreen"])
    if not objs:
        return None
    _ortho_raster(B, side, path, px, objs, 5.0)
    import numpy as np
    img = bpy.data.images.load(path); w, h = img.size
    a = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[:, :, 3].astype(np.float64)
    r = max(1, int(round(blur_mm / (B.raster_scale / px) / 1.7)))     # 3 box passes ~ gaussian of ~1.7 r
    for _ in range(3):                                                   # separable box blur (numpy only)
        for ax in (0, 1):
            c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in range(2)], mode="edge"), axis=ax)
            a = (np.take(c, range(2 * r + 1, c.shape[ax]), axis=ax) - np.take(c, range(0, c.shape[ax] - 2 * r - 1), axis=ax)) / (2 * r + 1)
    out = np.ones((h, w, 4), np.float32); out[:, :, :3] = a[:, :, None]
    img.pixels.foreach_set(out.ravel()); img.filepath_raw = path; img.file_format = 'PNG'; img.save()
    bpy.data.images.remove(img)
    log("silk raster", side, path)
    return path


def _ortho_raster(B, side, path, px, keep, depth):
    """workbench orthographic render of `keep` from above (or below), alpha = coverage"""
    S = B.raster_scale
    sc = bpy.context.scene
    saved = {o: o.hide_render for o in bpy.data.objects}
    for o in bpy.data.objects:
        o.hide_render = o.type == 'MESH' and o not in keep
    zs = [(o.matrix_world @ v.co).z for o in keep for v in o.data.vertices]
    cam = bpy.data.objects.new("raster_cam", bpy.data.cameras.new("raster_cam")); sc.collection.objects.link(cam)
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = S
    if side == "top":
        cam.location = (0, 0, max(zs) + 20); cam.rotation_euler = (0, 0, 0)
    else:
        cam.location = (0, 0, min(zs) - 20); cam.rotation_euler = (math.pi, 0, 0)
    cam.data.clip_start = 1; cam.data.clip_end = 20 + depth
    old = (sc.camera, sc.render.engine, sc.render.film_transparent, sc.render.resolution_x, sc.render.resolution_y,
           sc.render.filepath, sc.view_settings.view_transform, sc.render.image_settings.color_mode)
    sc.camera = cam; sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'FLAT'; sc.display.shading.color_type = 'SINGLE'; sc.display.shading.single_color = (1, 1, 1)
    sc.render.film_transparent = True; sc.render.resolution_x = sc.render.resolution_y = px
    sc.view_settings.view_transform = 'Standard'; sc.render.image_settings.color_mode = 'RGBA'
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    (sc.camera, sc.render.engine, sc.render.film_transparent, sc.render.resolution_x, sc.render.resolution_y,
     sc.render.filepath, sc.view_settings.view_transform, sc.render.image_settings.color_mode) = old
    bpy.data.objects.remove(cam)
    for o, h in saved.items():
        o.hide_render = h


def uv_from_board(B, side, x, y):
    S = B.raster_scale
    return (x / S + 0.5, (y if side == "top" else -y) / S + 0.5)


def add_board_uv(B, obj, side):
    me = obj.data
    uv = me.uv_layers.get("board") or me.uv_layers.new(name="board")
    mw = obj.matrix_world
    for loop in me.loops:
        p = mw @ me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = uv_from_board(B, side, p.x, p.y)


# ---------------------------------------------------------------- bare-board materials
def resolve_presets(cfg_board, info):
    def auto_mask(layer):
        col = (info.get("stackup", {}).get(layer, {}).get("color") or "").lower()
        return P.KICAD_MASK_COLOR.get(col, "green")
    mask = cfg_board.get("mask", "auto")
    mask = auto_mask("F.Mask") if mask == "auto" else mask
    maskb = cfg_board.get("mask_bottom", "same")
    maskb = mask if maskb == "same" else (auto_mask("B.Mask") if maskb == "auto" else maskb)
    fin = cfg_board.get("finish", "auto")
    if fin == "auto":
        fin = P.KICAD_FINISH.get((info.get("copper_finish") or "").lower(), "hasl")
    silk = cfg_board.get("silk", "auto")
    if silk == "auto":
        col = (info.get("stackup", {}).get("F.SilkS", {}).get("color") or "").lower()
        silk = col if col in P.SILK else P.DEFAULT_SILK_FOR_MASK.get(mask if isinstance(mask, str) else "", "white")
    sub = cfg_board.get("substrate", "fr4")
    return dict(mask=mask, mask_bottom=maskb, finish=fin, silk=silk, substrate=sub)


def dress_board(B, cfg, build_dir):
    ch = resolve_presets(cfg.get("board", {}), B.info)
    log("board presets", ch)
    B.choice = ch
    sub = P.pick(ch["substrate"], P.SUBSTRATE, "substrate")
    fin = P.pick(ch["finish"], P.FINISH, "finish")
    silk = P.pick(ch["silk"], P.SILK, "silk")
    px = int(cfg.get("board", {}).get("copper_raster_px", 4096))
    level = cfg.get("realism", {}).get("imperfections", 1.0)

    finish = M.finish_material("Finish", fin)
    for k in ("copper", "pad", "via"):
        for o in B.layers.get(k, []):
            o.data.materials.clear(); o.data.materials.append(finish)
    B.finish_mat = finish
    top_mask = P.pick(ch["mask"], P.MASK, "mask")
    edge = M.substrate_material("Laminate", sub, B.z_top, B.layers["PCB"][0].matrix_world.to_scale()[0],
                                top_mask["bare"] if top_mask else None)
    for o in B.layers["PCB"]:
        o.data.materials.clear(); o.data.materials.append(edge)

    B.mask_mat, B.mask_preset = {}, {}
    for side, key in (("top", "mask"), ("bottom", "mask_bottom")):
        pr = P.pick(ch[key], P.MASK, "mask")
        objs = B.side[side]["soldermask"]
        if pr is None:
            for o in objs:
                o.hide_render = True
            continue
        if not objs:
            continue
        ras = raster_copper(B, side, os.path.join(build_dir, "copper_%s.png" % side), px)
        mm = M.mask_material("Mask_" + side, pr, ras)
        sx = 1 if side == "top" else -1
        prints = []
        rnd = random.Random(11 if side == "top" else 12)
        for _ in range(int(cfg.get("realism", {}).get("fingerprints", 2))):
            prints.append((rnd.uniform(-0.35, 0.35) * B.size[0], rnd.uniform(-0.35, 0.35) * B.size[1],
                           rnd.uniform(4.5, 6), rnd.uniform(0, 3.14)))
        M.add_imperfections(mm, level, prints=prints, dust=0.06, smudge=0.05)
        for o in objs:
            add_board_uv(B, o, side)
            o.data.materials.clear(); o.data.materials.append(mm)
        B.mask_mat[side], B.mask_preset[side] = mm, pr

    for side in ("top", "bottom"):
        objs = B.side[side]["silkscreen"]
        if not objs:
            continue
        ras = raster_silk(B, side, os.path.join(build_dir, "silk_%s.png" % side), px)
        silk_m = M.silk_material("Silk_" + side, silk, ras)
        for o in objs:
            add_board_uv(B, o, side)
            o.data.materials.clear(); o.data.materials.append(silk_m)
    if level:
        M.add_imperfections(finish, level, smudge=0.08)


# ---------------------------------------------------------------- tented vias
def via_tents(B, cfg):
    """mask over a tented via: stands proud over the land (copper is ~35 um), small dimple over the
    plated hole, centre copper-backed (light). The whole tent stays ABOVE the GLB mask sheet,
    otherwise that flat sheet hides it and the copper raster's drill hole shows as a dark dot."""
    tent_cfg = cfg.get("board", {}).get("tented_vias", "auto")
    vias = B.info.get("vias", [])
    made = 0
    for side, sgn in (("top", 1), ("bottom", -1)):
        if side not in B.mask_mat:
            continue
        key = "tent_front" if side == "top" else "tent_back"
        sel = [v for v in vias if (v.get(key, True) if tent_cfg == "auto" else bool(tent_cfg))]
        if not sel:
            continue
        mat = M.tent_material(B.mask_mat[side], B.mask_preset[side])
        z0 = B.side[side]["mask_z"]
        bm = bmesh.new(); land = bm.verts.layers.float.new("land"); pit = bm.verts.layers.float.new("pit")
        uvl = bm.loops.layers.uv.new("board")
        rnd = random.Random(5 + made)
        NSEG = 20
        for v in sel:
            vx, vy = k2b(B, v["x"], v["y"]); rd = max(v["drill"], 0.1) / 2; rp = max(v["size"] / 2, rd + 0.05)
            radii = [0.0] + [rp * f for f in (0.1, 0.2, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0)] + [rp + 0.05, rp + 0.1, rp + 0.17]
            sag = rnd.uniform(0.013, 0.020); ox, oy = rnd.uniform(-0.02, 0.02), rnd.uniform(-0.02, 0.02)
            rings = []
            for R in radii:
                row = []
                for j in range(NSEG if R > 0 else 1):
                    th = 2 * math.pi * j / NSEG; wob = 1 + rnd.uniform(-0.06, 0.06)
                    x = vx + R * wob * math.cos(th) + (ox if R < rd else 0)
                    y = vy + R * wob * math.sin(th) + (oy if R < rd else 0)
                    plateau = 1.0 if R <= rp else max(0.0, 1 - (R - rp) / 0.17) ** 2
                    dimple = sag * max(0.0, 1 - (R / (rd * 1.2)) ** 2)
                    vt = bm.verts.new((x, y, z0 + sgn * (0.0015 + 0.022 * plateau - dimple)))
                    vt[land] = min(1.0, 1.6 * max(0.0, 1 - (R / (rp * 0.95)) ** 3))
                    vt[pit] = max(0.0, 1 - (R / (rd * 1.1)) ** 2)
                    row.append(vt)
                rings.append(row)
            faces = [bm.faces.new((rings[0][0], rings[1][j], rings[1][(j + 1) % NSEG])) for j in range(NSEG)]
            for i in range(1, len(radii) - 1):
                for j in range(NSEG):
                    faces.append(bm.faces.new((rings[i][j], rings[i + 1][j], rings[i + 1][(j + 1) % NSEG], rings[i][(j + 1) % NSEG])))
            if sgn < 0:
                for f in faces:
                    f.normal_flip()
        # clip at pad mask openings (pad + ~0.12 mm): the tent skirt reaches past the land and would paint mask
        # over pad edges; a via-in-pad (centre inside the opening) loses its whole tent: the opening exposes it
        inside = _pad_test(B, "F.Cu" if side == "top" else "B.Cu", 0.12)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if any(inside(v.co.x, v.co.y) for v in f.verts)], context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        for f in bm.faces:
            for lp in f.loops:
                lp[uvl].uv = uv_from_board(B, side, lp.vert.co.x, lp.vert.co.y)
        mesh_obj("ViaTents_" + side, bm, mat, smooth=True, parent=B.root)
        made += len(sel)
    log("via tents", made)


def hasl_caps(B, cfg, fitted):
    """pads with nothing soldered on them (unfitted parts, test pads) on a HASL board are not flat: hot-air
    levelling leaves a domed, uneven tin cap, thin at the edges, thicker toward one side, mottled
    shiny/frosted with a crystalline sparkle. 'fitted' = designators whose pads carry solder joints."""
    fin = P.pick(B.choice["finish"], P.FINISH, "finish")
    if not fin.get("caps") or not cfg.get("board", {}).get("hasl_caps", True):
        return
    import mathutils.noise as mnoise
    c = P.HASL_CAP
    mat = M.principled("HASL_cap", c["tone"][1], 0.27, 1.0)
    M.tin_texture(mat, dict(bump=0.15, roughness=c["roughness"], tone=c["tone"], patch_scale=3.5, facet_scale=90))
    extra = set(cfg.get("board", {}).get("bare_pads", []))
    rnd = random.Random(31)
    for side, sgn, cu in (("top", 1, "F.Cu"), ("bottom", -1, "B.Cu")):
        bm = bmesh.new(); n = 0
        z0 = B.side[side]["pad_z"]
        for f in B.info.get("footprints", []):
            if f["ref"] in fitted and f["ref"] not in extra:
                continue
            for p in f["pads"]:
                if p["kind"] == "np_thru_hole" or (cu not in p["layers"] and "*.Cu" not in p["layers"]) or p["w"] <= 0:
                    continue
                px, py = k2b(B, p["x"], p["y"]); a = math.radians(p["rot"]); ca, sa = math.cos(a), math.sin(a)
                hw, hh = p["w"] / 2, p["h"] / 2
                rd = p["drill"] / 2 + 0.03 if p["drill"] else 0
                circ = p["shape"] == "circle"
                h0 = rnd.uniform(*c["height"]); tilt = rnd.uniform(-0.6, 0.6); tdir = rnd.uniform(0, 2 * math.pi)
                seed = Vector((rnd.uniform(0, 100), rnd.uniform(0, 100), 0))
                NX = max(8, int(p["w"] / 0.06)); NY = max(8, int(p["h"] / 0.06))
                grid = {}
                for i in range(NX + 1):
                    for j in range(NY + 1):
                        lx = -hw + 2 * hw * i / NX; ly = -hh + 2 * hh * j / NY
                        r = math.hypot(lx, ly)
                        if circ:
                            if r > hw + 1e-6:
                                continue
                            d = hw - r
                        else:
                            d = min(hw - abs(lx), hh - abs(ly))
                        if rd:
                            if r < rd:
                                continue
                            d = min(d, r - rd)
                        prof = min(1.0, d / 0.18) ** 0.6                     # meniscus: thin at the edges
                        sk = 1 + tilt * (lx * math.cos(tdir) + ly * math.sin(tdir)) / max(hw, hh)
                        lump = 1 + 0.35 * mnoise.noise(seed + Vector((lx * 2.5, ly * 2.5, 0)))
                        z = z0 + sgn * (0.0008 + h0 * prof * sk * lump)
                        grid[(i, j)] = bm.verts.new((px + lx * ca - ly * sa, py + lx * sa + ly * ca, z))
                for i in range(NX):
                    for j in range(NY):
                        q = [grid.get(k) for k in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
                        if all(q):
                            bm.faces.new(q if sgn > 0 else q[::-1])
                n += 1
        if n:
            mesh_obj("HASL_caps_" + side, bm, mat, smooth=True, parent=B.root)
        else:
            bm.free()
        log("HASL caps", side, n)


def _pad_test(B, layer, margin):
    """returns inside(x, y) for board-frame points: True inside any pad on 'layer' (+margin)"""
    grid = {}
    for f in B.info.get("footprints", []):
        for p in f["pads"]:
            if layer not in p["layers"] and "*.Cu" not in p["layers"]:
                continue
            x, y = k2b(B, p["x"], p["y"]); a = math.radians(p["rot"])
            hw, hh = p["w"] / 2 + margin, p["h"] / 2 + margin
            r = math.hypot(hw, hh)
            rec = (x, y, math.cos(a), math.sin(a), hw, hh)
            for gx in range(int(math.floor((x - r) / 2)), int(math.floor((x + r) / 2)) + 1):
                for gy in range(int(math.floor((y - r) / 2)), int(math.floor((y + r) / 2)) + 1):
                    grid.setdefault((gx, gy), []).append(rec)

    def inside(px, py):
        for (x, y, ca, sa, hw, hh) in grid.get((int(math.floor(px / 2)), int(math.floor(py / 2))), ()):
            dx, dy = px - x, py - y
            if abs(dx * ca + dy * sa) <= hw and abs(-dx * sa + dy * ca) <= hh:
                return True
        return False
    return inside


def bevel_parts(B, um=25):
    """10-50 um bevels on hard CAD edges catch highlights like real parts"""
    if not um:
        return
    n = 0
    for o in B.objects:
        if o.name not in bpy.data.objects or o.type != 'MESH':
            continue
        is_layer = LAYER_RE.search(o.data.name) and o.parent and o.parent.name == "GLB_ROOT"
        if is_layer and o not in B.layers["PCB"]:
            continue
        scale = o.matrix_world.to_scale()[0] or 1.0      # GLB meshes are in metres under a x1000 parent
        bv = o.modifiers.new("bevel", 'BEVEL'); bv.width = um * 1e-3 * (1.4 if is_layer else 1.0) / scale
        bv.segments = 2; bv.limit_method = 'ANGLE'; bv.angle_limit = math.radians(40); bv.use_clamp_overlap = True
        n += 1
    log("bevelled", n)
