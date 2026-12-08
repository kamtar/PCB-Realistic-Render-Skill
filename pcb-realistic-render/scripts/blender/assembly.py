"""Populated-board realism: component materials, DNP, placement imprecision, solder joints."""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

import materials as M
import presets as P
from board import k2b
from util import log, descendants, bsdf, lum, sat, matches, prefix, mesh_obj, principled

PASSIVE = {"R", "C", "L", "FB", "RT", "RN", "F"}
SEMI = {"U", "IC", "Q", "D", "LED", "Y", "X"}
CONNECTOR = {"J", "P", "CN", "X", "USB"}


def footprints(B):
    return {f["ref"]: f for f in B.info.get("footprints", [])}


def _dark(m):
    return bool(bsdf(m)) and lum(bsdf(m).inputs["Base Color"].default_value) < 0.15


def body_box(o, dark_only=False):
    """world bbox of a component. dark_only: only the FACES that use a dark body material - leads are often
    in the same mesh as the body, and a whole-mesh box would run out over them (marks then sit off-centre or
    hang in the air past the body end)"""
    ms = [d for d in descendants(o) if d.type == 'MESH']
    pts = []
    if dark_only:
        for d in ms:
            di = {i for i, m in enumerate(d.data.materials) if _dark(m)}
            if di:
                vs = {vi for p in d.data.polygons if p.material_index in di for vi in p.vertices}
                pts += [d.matrix_world @ d.data.vertices[vi].co for vi in vs]
    if not pts:
        pts = [d.matrix_world @ Vector(c) for d in ms for c in d.bound_box]
    if not pts:
        return None
    return Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)])


# ---------------------------------------------------------------- DNP
def remove_dnp(B, cfg):
    a = cfg.get("assembly", {})
    fps = footprints(B)
    dnp = {r for r, f in fps.items() if f.get("dnp")} | set(a.get("dnp", []))
    if not a.get("populate", True):
        dnp |= set(fps)
    keep = set(a.get("fit", []))   # force-fit overrides
    dnp -= keep
    for r in dnp:
        o = B.refs.get(r)
        if o:
            for d in descendants(o):
                bpy.data.objects.remove(d)
            bpy.data.objects.remove(o)
            del B.refs[r]
    B.dnp = dnp
    log("DNP removed:", sorted(dnp))


# ---------------------------------------------------------------- component materials
def _owners(B):
    own = {}
    for ref, o in B.refs.items():
        for d in descendants(o):
            if d.type == 'MESH':
                for m in d.data.materials:
                    if m:
                        own.setdefault(m.name, set()).add(prefix(ref))
    return own


def _gold(c):
    return c[0] > c[1] > c[2] and sat(c) > 0.35 and 0.25 < lum(c) < 0.85 and c[1] / c[0] > 0.55


def fix_component_materials(B, cfg):
    """KiCad's GLB marks every component material metallic; decide plastic vs metal and add
    surface texture (sandblasted epoxy, chip-resistor alumina sides, sintered MLCC, matte tin)"""
    a = cfg.get("assembly", {})
    chip_r = set(a.get("chip_resistor_prefixes", ["R", "RT", "RN"]))
    own = _owners(B)
    lvl = cfg.get("realism", {}).get("wear", cfg.get("realism", {}).get("imperfections", 1.0))
    for name, users in own.items():
        m = bpy.data.materials.get(name); b = bsdf(m)
        if not b:
            continue
        c = tuple(b.inputs["Base Color"].default_value)[:3]
        L, S = lum(c), sat(c)
        nt = m.node_tree
        if L < 0.15 or L > 0.80 or (S > 0.35 and not _gold(c)):
            b.inputs["Metallic"].default_value = 0.0; b.inputs["Roughness"].default_value = 0.42
            metal = False
        else:
            b.inputs["Metallic"].default_value = 1.0; b.inputs["Roughness"].default_value = 0.3
            metal = True
        if not a.get("surface_textures", True):
            continue
        sd = (sum(map(ord, m.name)) % 97) / 97.0          # per-material seed: no two parts wear alike
        n, l = nt.nodes, nt.links
        geo = n.new("ShaderNodeNewGeometry")
        if L < 0.04 and users and users <= chip_r:
            sep = n.new("ShaderNodeSeparateXYZ"); l.new(geo.outputs["Normal"], sep.inputs[0])
            side = M._maprange(n, l, M._math(n, l, 'ABSOLUTE', sep.outputs[2]), 0.6, 0.4, 0, 1)
            l.new(M._mix_rgb(n, l, side, (0.025, 0.025, 0.027), (0.70, 0.68, 0.62)), b.inputs["Base Color"])
            nz = M._noise(n, l, geo.outputs["Position"], 30, 5, 0.6)
            l.new(M._maprange(n, l, nz, 0, 1, 0.45, 0.7), b.inputs["Roughness"]); M._bump(n, l, nz, 0.15, 0.004, b)
            M.wear(m, lvl, scratches=0.12, smudge=0.06, seed=sd)
        elif L < 0.06:
            b.inputs["Base Color"].default_value = (0.028, 0.028, 0.03, 1)
            nz = M._noise(n, l, geo.outputs["Position"], 60, 6, 0.65)
            l.new(M._maprange(n, l, nz, 0, 1, 0.48, 0.68), b.inputs["Roughness"]); M._bump(n, l, nz, 0.12, 0.003, b)
            M.wear(m, lvl, scratches=0.12, smudge=0.06, seed=sd)          # handling marks on flat package tops
        elif not metal and users and users <= {"C"} and L < 0.3:
            nz = M._noise(n, l, geo.outputs["Position"], 25, 6, 0.7)
            blot = M._noise(n, l, geo.outputs["Position"], 2.5, 3, 0.5)
            oi = n.new("ShaderNodeObjectInfo")
            hsv = n.new("ShaderNodeHueSaturation"); hsv.inputs["Color"].default_value = (*c, 1)
            v = M._math(n, l, 'ADD', M._math(n, l, 'MULTIPLY', blot, 0.5), M._maprange(n, l, oi.outputs["Random"], 0, 1, 0.55, 0.95))
            l.new(v, hsv.inputs["Value"]); l.new(hsv.outputs[0], b.inputs["Base Color"])
            l.new(M._maprange(n, l, nz, 0, 1, 0.5, 0.8), b.inputs["Roughness"]); M._bump(n, l, nz, 0.25, 0.005, b)
            M.wear(m, lvl, smudge=0.08, seed=sd)
        elif metal and S < 0.2 and users and users <= (PASSIVE | SEMI):
            b.inputs["Base Color"].default_value = (0.72, 0.72, 0.70, 1)
            nz = M._noise(n, l, geo.outputs["Position"], 80, 6, 0.7)
            l.new(M._maprange(n, l, nz, 0, 1, 0.25, 0.5), b.inputs["Roughness"]); M._bump(n, l, nz, 0.2, 0.003, b)
            M.wear(m, lvl, tone=0.08, pits=0.25, smudge=0.10, seed=sd)    # plated tin: dull spots, tiny pits
        elif metal and users and users <= CONNECTOR:
            # stamped, plated sheet (connector shells): faint rolling streaks, smudges, a few scratches
            M.wear(m, lvl, streaks=0.14, smudge=0.18, scratches=0.14, tone=0.04, pits=0.15, seed=sd)
        elif metal:
            M.add_imperfections(m, lvl, scratch=0.12, smudge=0.06)
    # explicit overrides per designator pattern
    for pat, spec in a.get("component_materials", {}).items():
        for ref, o in B.refs.items():
            if not matches(ref, [pat]):
                continue
            for d in descendants(o):
                if d.type != 'MESH':
                    continue
                for i, m in enumerate(d.data.materials):
                    if not bsdf(m):
                        continue
                    mm = m.copy(); d.data.materials[i] = mm; b = bsdf(mm)
                    s = {"plastic": dict(metallic=0.0, roughness=0.4), "metal": dict(metallic=1.0, roughness=0.3)}.get(spec, spec)
                    if "color" in s:
                        b.inputs["Base Color"].default_value = (*s["color"], 1)
                    if "metallic" in s:
                        b.inputs["Metallic"].default_value = s["metallic"]
                    if "roughness" in s and not b.inputs["Roughness"].is_linked:
                        b.inputs["Roughness"].default_value = s["roughness"]


# ---------------------------------------------------------------- placement imprecision
DEFAULT_FIXED = ["J*", "P*", "SW*", "BT*", "LED*", "H*", "MH*", "TP*", "FID*", "LOGO*", "K*", "CN*"]


def placement_jitter(B, cfg):
    """parts sit a hair rotated/shifted on their pads after reflow. Marks parented to the part move with it.
    Run after markings and before fillets."""
    a = cfg.get("assembly", {})
    k = float(a.get("placement_jitter", 1.0))
    if k <= 0:
        return
    fixed = a.get("fixed_parts", DEFAULT_FIXED)
    fps = footprints(B)
    rj = random.Random(17)
    bpy.context.view_layer.update()   # fresh objects have stale matrix_world otherwise
    n = 0
    for ref, o in B.refs.items():
        f = fps.get(ref)
        if not f or matches(ref, fixed) or any(p["kind"] != "smd" for p in f["pads"]):
            continue
        bb = body_box(o)
        if not bb:
            continue
        c = (bb[0] + bb[1]) / 2
        small = len(f["pads"]) <= 3 and prefix(ref) in PASSIVE | {"D", "Q"}
        lim = math.radians(1.6)
        ang = max(-lim, min(lim, math.radians(rj.gauss(0, 0.7 if small else 0.25) * k)))
        dx, dy = (rj.gauss(0, (0.025 if small else 0.012) * k) for _ in range(2))
        Mx = Matrix.Translation((c.x + dx, c.y + dy, 0)) @ Matrix.Rotation(ang, 4, 'Z') @ Matrix.Translation((-c.x, -c.y, 0))
        o.matrix_world = Mx @ o.matrix_world
        n += 1
    bpy.context.view_layer.update()
    log("placement jitter on", n, "parts")


# ---------------------------------------------------------------- SMD fillets
def _fillet_height(ref, body_h, table):
    p = prefix(ref)
    spec = table.get(p, table.get(p[:1], table["default"]))
    if isinstance(spec, (list, tuple)) and spec[0] == "chip":
        return min(spec[1], 0.45 * body_h)
    return spec


def smd_fillets(B, cfg):
    """concave meniscus from the pad's outer edge up the terminal end face (not a dome)"""
    a = cfg.get("assembly", {})
    if not a.get("solder_fillets", True):
        return
    table = dict(P.FILLET_HEIGHT); table.update(a.get("fillet_height", {}))
    solder = M.solder_material("Solder", P.SOLDER)
    M.add_imperfections(solder, cfg.get("realism", {}).get("imperfections", 1.0), smudge=0.15)
    B.solder_mat = solder
    bpy.context.view_layer.update()
    rnd = random.Random(3)
    NS, NT = 16, 8
    for side, sgn, cu in (("top", 1, "F.Cu"), ("bottom", -1, "B.Cu")):
        bm = bmesh.new(); nfil = 0
        z0 = B.side[side]["pad_z"]
        for f in B.info.get("footprints", []):
            ref = f["ref"]; o = B.refs.get(ref)
            if o is None or not f.get("has_model"):
                continue
            bb = body_box(o)
            if not bb:
                continue
            mn, mx = bb; cc = (mn + mx) / 2
            body_h = (mx.z - z0) if sgn > 0 else (z0 - mn.z)
            for p in f["pads"]:
                if p["kind"] != "smd" or cu not in p["layers"] or p["w"] <= 0 or p["h"] <= 0:
                    continue
                w, h = p["w"], p["h"]
                x0, y0 = k2b(B, p["x"], p["y"])
                ang = math.radians(p["rot"])
                ex = Vector((math.cos(ang), math.sin(ang))); ey = Vector((-math.sin(ang), math.cos(ang)))
                d = Vector((x0, y0)) - cc.xy
                if abs(d.dot(ex)) / w >= abs(d.dot(ey)) / h:
                    axis, perp, L, W = ex * (1 if d.dot(ex) >= 0 else -1), ey, w, h
                else:
                    axis, perp, L, W = ey * (1 if d.dot(ey) >= 0 else -1), ex, h, w
                # where the body ends along the axis (terminal end face / lead tip), in pad-axis coords
                proj = [(Vector((cx_, cy_)) - Vector((x0, y0))).dot(axis) for cx_ in (mn.x, mx.x) for cy_ in (mn.y, mx.y)]
                face_s = max(proj)
                s0, s1 = -L / 2 * 0.97, L / 2 * 0.97
                hf = _fillet_height(ref, body_h, table)
                if face_s > s1 - 0.08:            # pad under the body (QFN/DFN/BGA-ish): small toe only
                    face_s = s1 - 0.08; hf = min(hf, 0.06)
                face_s = max(face_s, s0 + 0.05)
                hf *= rnd.uniform(0.85, 1.08)
                grid = []
                for i in range(NS + 1):
                    sv = s0 + (s1 - s0) * i / NS
                    row = []
                    for j in range(NT + 1):
                        tv = -1 + 2 * j / NT
                        zz = hf if sv <= face_s else hf * (1 - (sv - face_s) / (s1 - face_s)) ** 2.4
                        zz *= (1 - abs(tv) ** 5) ** 0.6
                        pos = Vector((x0, y0)) + axis * sv + perp * (tv * W / 2 * 0.97)
                        row.append(bm.verts.new((pos.x, pos.y, z0 + sgn * (0.004 + zz))))
                    grid.append(row)
                for i in range(NS):
                    for j in range(NT):
                        q = (grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1])
                        fc = bm.faces.new(q if sgn > 0 else q[::-1])
                nfil += 1
        if nfil:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            mesh_obj("Solder_SMD_" + side, bm, solder, smooth=True, parent=B.root)
        else:
            bm.free()
        log("fillets", side, nfil)


# ---------------------------------------------------------------- THT / hand joints
def spin_profile(name, prof, center, mat, segs=64, parent=None):
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in prof]
    for i in range(len(vs) - 1):
        bm.edges.new((vs[i], vs[i + 1]))
    bmesh.ops.spin(bm, geom=bm.verts[:] + bm.edges[:], cent=(0, 0, 0), axis=(0, 0, 1), angle=2 * math.pi, steps=segs, use_duplicate=False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    o = mesh_obj(name, bm, mat, smooth=True, parent=parent)
    o.location = center
    return o


def flux_blob(B, x, y, z, r0, seed, wob=0.35, thick=None, pool=True, up=1, name="Flux"):
    """irregular rosin puddle (board-frame mm): wobbly outline, uneven thickness (noise lumps), pooling toward
    the joint (pool=True) or a domed droplet (pool=False). Vertex attribute 'th' = local thickness 0..1 drives
    the amber depth. Open bottom: the film is in optical contact with the mask; a bottom face would add a
    glass/air interface that hazes it."""
    from mathutils import noise as mnoise
    mat = bpy.data.materials.get("Rosin") or M.flux_material()
    thick = P.FLUX["thick"] if thick is None else thick
    rnd = random.Random(seed)
    nofs = Vector((rnd.uniform(0, 100), rnd.uniform(0, 100), 0))

    def lump(px_, py_):
        return max(0.0, min(1.0, 0.5 + 0.9 * mnoise.noise(Vector((px_ * 1.4, py_ * 1.4, 0)) + nofs)))
    harm = [(k, rnd.uniform(0, wob / k ** 0.7), rnd.uniform(0, 6.28)) for k in range(2, 9)]
    bm = bmesh.new(); NSEG, NR = 160, 20
    rings = []
    for i in range(1, NR + 1):
        f = i / NR; ring = []
        for j in range(NSEG):
            a = 2 * math.pi * j / NSEG
            rr = r0 * (1 + sum(c * math.sin(k * a + ph) for k, c, ph in harm)) * f
            px_, py_ = x + rr * math.cos(a), y + rr * math.sin(a)
            prof = 1.5 * (1 - f) if pool else (1 - f ** 2) ** 0.6
            ring.append(bm.verts.new((px_, py_, z + up * thick * prof * (0.25 + 1.5 * lump(px_, py_)))))
        rings.append(ring)
    c = bm.verts.new((x, y, z + up * thick * (1.5 if pool else 1.0) * (0.25 + 1.5 * lump(x, y))))
    for j in range(NSEG):
        bm.faces.new((c, rings[0][j], rings[0][(j + 1) % NSEG]))
    for i in range(NR - 1):
        for j in range(NSEG):
            bm.faces.new((rings[i][j], rings[i + 1][j], rings[i + 1][(j + 1) % NSEG], rings[i][(j + 1) % NSEG]))
    lth = bm.verts.layers.float.new("th")
    for v in bm.verts:
        v[lth] = min(1.0, max(0.0, up * (v.co.z - z) / (thick * 1.1)))
    if up < 0:
        for fc in bm.faces:
            fc.normal_flip()
    o = mesh_obj(name, bm, mat, smooth=True, parent=B.root)
    o.data.set_sharp_from_angle(angle=math.radians(45))
    return o


def flux_residue(B, x, y, side, pad_r, seed):
    """rosin film around a hand-soldered joint plus a few spatter droplets from the flux core"""
    rnd = random.Random(7000 + seed)
    sgn = 1 if side == "top" else -1
    mz = B.side[side]["mask_z"] + sgn * 0.001
    F = P.FLUX
    flux_blob(B, x + rnd.uniform(-0.2, 0.2), y + rnd.uniform(-0.2, 0.2), mz, pad_r + 0.5 + rnd.uniform(0.1, 0.35),
              seed, 0.12 + 0.04 * (seed % 3), up=sgn)
    for d in range(rnd.randint(*F["droplets"])):
        a = rnd.uniform(0, 6.28); rd = pad_r + rnd.uniform(*F["droplet_dist"])
        flux_blob(B, x + rd * math.cos(a), y + rd * math.sin(a), mz, rnd.uniform(*F["droplet_r"]),
                  seed * 10 + d + 300, 0.25, thick=F["thick"] * 0.75, pool=False, up=sgn, name="FluxDrop")


def tht_joint(B, x, y, side, pad_r, lead_r, height=None, hand=False, seed=0, defect=None, flux=None):
    """concave cone from the pad ring up the lead (board-frame mm). hand=True: each joint a bit
    different, optional defect ('sidelump' | 'offcentre'), rosin flux residue. Returns the joint object."""
    rnd = random.Random(1000 + seed)
    sgn = 1 if side == "top" else -1
    z0 = B.side[side]["pad_z"]
    mat = bpy.data.materials.get("SolderHand" if hand else "SolderTHT") or \
        M.solder_material("SolderHand" if hand else "SolderTHT", P.SOLDER_HAND if hand else P.SOLDER)
    h = height if height is not None else (rnd.uniform(0.95, 1.3) if hand else 0.55)
    p = rnd.uniform(2.0, 2.6) if hand else 2.3
    prof = []
    for i in range(21):
        t = i / 20
        prof.append((lead_r + 0.004 + (pad_r - lead_r) * (1 - t) ** p, sgn * h * t))
    prof.append((0.0, sgn * (h - 0.05)))
    j = spin_profile("SolderJoint", prof, (x, y, z0), mat, segs=72, parent=B.root)
    j.scale = (rnd.uniform(1.0, 1.06), rnd.uniform(0.94, 1.0), 1.0)
    j.rotation_euler.z = rnd.uniform(0, 3.14)
    if hand:
        tex = bpy.data.textures.new("lump%d" % seed, 'CLOUDS'); tex.noise_scale = rnd.uniform(1.4, 2.0); tex.noise_depth = 2
        d = j.modifiers.new("lumps", 'DISPLACE'); d.texture = tex; d.strength = rnd.uniform(0.03, 0.04); d.texture_coords = 'GLOBAL'
        sm = j.modifiers.new("smooth", 'SUBSURF'); sm.levels = 1; sm.render_levels = 2
        a = rnd.uniform(0, 6.28)
        if defect == "sidelump":       # small frozen drip on the slope
            bl = spin_profile("SolderDefect", [(0.0, 0.0), (0.35, 0.0), (0.3, sgn * 0.15), (0.15, sgn * 0.26), (0.0, sgn * 0.28)],
                              (x + 0.6 * pad_r * math.cos(a), y + 0.6 * pad_r * math.sin(a), z0 + sgn * 0.06), mat, segs=24, parent=B.root)
            bl.scale = (1.4, 0.9, 1.0); bl.rotation_euler.z = a
        elif defect == "offcentre":    # one side not fully wetted: a sliver of bare ring shows
            j.location.x += 0.09 * pad_r * math.cos(a); j.location.y += 0.09 * pad_r * math.sin(a)
        if flux is None or flux:
            flux_residue(B, x, y, side, pad_r, seed)
    return j


def tht_joints(B, cfg):
    """solder on through-hole pins: full cone + lead stub on the solder side, a small fillet on the
    component side. Parts listed in assembly.hand_soldered get irregular joints and rosin flux residue."""
    a = cfg.get("assembly", {})
    if not a.get("solder_fillets", True):
        return
    hand = a.get("hand_soldered", [])
    defects = ["sidelump", None, "offcentre", None]
    n = 0
    for f in B.info.get("footprints", []):
        if f["ref"] not in B.refs:
            continue
        comp_side = f["side"]; solder_side = "bottom" if comp_side == "top" else "top"
        is_hand = matches(f["ref"], hand)
        for p in f["pads"]:
            if p["kind"] != "thru_hole" or p["drill"] <= 0:
                continue
            x, y = k2b(B, p["x"], p["y"])
            pad_r = min(p["w"], p["h"]) / 2 * 0.97; lead_r = min(p["drill"] / 2 * 0.65, pad_r * 0.6)
            tht_joint(B, x, y, solder_side, pad_r, lead_r, hand=is_hand, seed=n,
                      defect=defects[n % 4] if is_hand else None)
            tht_joint(B, x, y, comp_side, pad_r, lead_r, height=0.25, seed=n + 5000)
            # clipped lead stub on the solder side
            sgn = 1 if solder_side == "top" else -1
            spin_profile("LeadStub", [(lead_r * 0.9, 0), (lead_r * 0.9, sgn * 1.3), (0, sgn * 1.32)],
                         (x, y, B.side[solder_side]["pad_z"]), bpy.data.materials["SolderTHT"], segs=16, parent=B.root)
            n += 1
    log("THT joints", n)
