"""3D-printed part from the user's own slicer G-code: every visible extrusion bead becomes geometry.

A shader can only fake layer lines; the real G-code gives the actual perimeters, seam, top-skin direction,
overhangs and elephant foot. This module never runs a slicer: the user slices the part the way it is (or
will be) printed and gives the .gcode file.

Understands G-code with role comments from PrusaSlicer/SuperSlicer/OrcaSlicer/Bambu Studio
(';TYPE:External perimeter', ';WIDTH:', ';HEIGHT:') and Cura (';TYPE:WALL-OUTER', ';LAYER:'); widths fall
back to the extruded volume when not annotated. Relative or absolute E, G92 resets, G2/G3 arcs.

  parse()    G-code -> extrusion paths with role / z / width / height
  visible()  keep outer walls always; other beads only where the next layer doesn't cover them; drop support etc.
  build()    numpy mesh: squashed-stadium bead profile swept along each path, seam blobs, elephant foot,
             per-layer XY wobble and flow variation; per-vertex attributes 'layer_rand', 'outer'
  to_blender(), place() - mesh object aligned to the part's mesh in the scene
"""
import math
import os
import random
import re

import numpy as np

OUTER = {"external perimeter", "outer wall", "overhang perimeter", "overhang wall", "wall-outer"}
SKIP = {"support material", "support material interface", "support", "support interface", "support-interface",
        "support transition", "skirt/brim", "skirt", "brim", "custom", "wipe tower", "prime tower", "prime-tower",
        "wipe", "unknown", "none"}
_num = re.compile(r"([XYZEFIJR])(-?[\d.]+)")


def _role(s):
    return s.strip().lower()


def parse(path, filament_d=1.75, default_w=0.45):
    """-> list of dict(role, z, w, h, pts[(x, y), ...])"""
    x = y = z = 0.0; e_abs = 0.0; e_rel = False; role = None; w = None; h = None
    area = math.pi * (filament_d / 2) ** 2
    paths = []; cur = None; zs_seen = []
    with open(path, errors="replace") as f:
        for ln in f:
            if ln[:1] == ';':
                if ln.startswith(';TYPE:'):
                    role = _role(ln[6:]); cur = None
                elif ln.startswith(';WIDTH:'):
                    w = float(ln[7:]); cur = None
                elif ln.startswith(';HEIGHT:'):
                    h = float(ln[8:]); cur = None
                elif ln.startswith((';LAYER_CHANGE', ';LAYER:')):
                    cur = None
                continue
            code = ln.split(';', 1)[0].strip()
            if not code:
                continue
            g = code.split()[0].upper()
            if g == 'M83':
                e_rel = True; continue
            if g == 'M82':
                e_rel = False; continue
            if g == 'G92':
                d = dict((k, float(v)) for k, v in _num.findall(code))
                if 'E' in d:
                    e_abs = d['E']
                continue
            if g not in ('G0', 'G1', 'G2', 'G3'):
                continue
            d = dict((k, float(v)) for k, v in _num.findall(code))
            nx, ny, nz = d.get('X', x), d.get('Y', y), d.get('Z', z)
            de = 0.0
            if 'E' in d:
                de = d['E'] if e_rel else d['E'] - e_abs
                if not e_rel:
                    e_abs = d['E']
            if nz != z:
                cur = None
                z = nz
                if not zs_seen or abs(zs_seen[-1] - z) > 1e-4:
                    zs_seen.append(z)
            moved = nx != x or ny != y
            if de > 0 and moved and g != 'G0' and role not in SKIP:
                pts = [(nx, ny)]
                if g in ('G2', 'G3') and ('I' in d or 'J' in d):   # arc: interpolate
                    cx, cy = x + d.get('I', 0.0), y + d.get('J', 0.0)
                    a0 = math.atan2(y - cy, x - cx); a1 = math.atan2(ny - cy, nx - cx); r = math.hypot(x - cx, y - cy)
                    if g == 'G2' and a1 >= a0:
                        a1 -= 2 * math.pi
                    if g == 'G3' and a1 <= a0:
                        a1 += 2 * math.pi
                    n = max(2, int(abs(a1 - a0) * r / 0.2))
                    pts = [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(1, n + 1)]
                L = math.hypot(nx - x, ny - y) if g == 'G1' else max(1e-6, sum(
                    math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip([(x, y)] + pts[:-1], pts)))
                hh = h or (z - zs_seen[-2] if len(zs_seen) > 1 else z) or 0.2
                ww = w or max(0.2, min(1.2, de * area / (L * hh))) if L > 1e-6 else (w or default_w)
                if cur is None or abs(cur["w"] - ww) > 0.05:
                    cur = dict(role=role, z=z, w=ww, h=hh, pts=[(x, y)]); paths.append(cur)
                cur["pts"].extend(pts)
            else:
                cur = None
            x, y = nx, ny
    return paths


CELL = 0.2


def _cells(p, step=0.1):
    out = set(); w = p["w"]; pts = p["pts"]
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1e-9:
            continue
        nx_, ny_ = -(y1 - y0) / L, (x1 - x0) / L
        for k in range(int(L / step) + 1):
            t = min(1.0, k * step / L); cx = x0 + (x1 - x0) * t; cy = y0 + (y1 - y0) * t
            for o in (-0.35 * w, 0.0, 0.35 * w):
                out.add((int(math.floor((cx + nx_ * o) / CELL)), int(math.floor((cy + ny_ * o) / CELL))))
    return out


def visible(paths):
    """outer walls always; other beads only where the next layer doesn't cover them (tops, wall tops)"""
    zs = sorted({round(p["z"], 4) for p in paths})
    occ = {z: set() for z in zs}
    for p in paths:
        occ[round(p["z"], 4)] |= _cells(p)
    nxt = {zs[i]: (zs[i + 1] if i + 1 < len(zs) else None) for i in range(len(zs))}
    out = []
    for p in paths:
        if p["role"] in OUTER:
            out.append(p); continue
        nz = nxt[round(p["z"], 4)]
        above = occ.get(nz) if nz is not None else None
        pts = p["pts"]; run = None
        for i in range(len(pts) - 1):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            cov = above is not None and all((int(math.floor(sx / CELL)), int(math.floor(sy / CELL))) in above
                                            for sx, sy in ((x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2), (x1, y1)))
            if not cov:
                if run is None:
                    run = dict(p, pts=[pts[i]]); out.append(run)
                run["pts"].append(pts[i + 1])
            else:
                run = None
    return out


def build(paths, K=10, seed=11, wobble=0.012, flow=0.03, foot=1.18):
    """sweep a squashed-stadium profile along every path (G-code coordinates, mm)"""
    rnd = random.Random(seed)
    zs = sorted({round(p["z"], 4) for p in paths}); z0 = zs[0]
    lay = {z: dict(dx=rnd.gauss(0, wobble), dy=rnd.gauss(0, wobble), fw=1 + rnd.gauss(0, flow), r=rnd.random()) for z in zs}
    NA = K // 2

    def profile(w, h):
        # bead pressed into the layer below: flat top/bottom, side arcs R = h spanning +-0.575 h so
        # neighbouring layers overlap (visible cusp ~27 um). Bead height must be >= layer height,
        # or gaps between layers render as dark grooves.
        R = h; al = math.asin(min(1.0, 0.575 * h / R))
        t = np.linspace(-al, al, NA)
        xr = (w / 2 - R) + R * np.cos(t); zr = R * np.sin(t)
        return np.concatenate([xr, -xr[::-1]]), np.concatenate([zr, zr[::-1]])

    V, F, LR, RO = [], [], [], []; nv = 0
    for p in paths:
        pts = np.array(p["pts"], dtype=np.float64)
        if len(pts) < 2:
            continue
        d = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        pts = np.vstack([pts[:1], pts[1:][d > 1e-6]])
        if len(pts) < 2:
            continue
        closed = np.linalg.norm(pts[0] - pts[-1]) < 0.05 and len(pts) > 3
        zk = round(p["z"], 4); L = lay[zk]
        w = p["w"] * L["fw"] * (foot if zk == z0 else 1.0)
        h = p["h"]
        seg = np.diff(pts, axis=0); seg /= np.linalg.norm(seg, axis=1)[:, None]
        tan = np.zeros_like(pts); tan[1:-1] = seg[:-1] + seg[1:]; tan[0] = seg[0]; tan[-1] = seg[-1]
        if closed:
            tan[0] = tan[-1] = seg[0] + seg[-1]
        nr = np.linalg.norm(tan, axis=1); nr[nr < 1e-9] = 1; tan /= nr[:, None]
        side = np.stack([-tan[:, 1], tan[:, 0]], axis=1)
        sc = np.ones(len(pts))
        if closed and p["role"] in OUTER:          # seam blob at the loop start/end
            arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
            dist = np.minimum(arc, arc[-1] - arc)
            sc = 1 + 0.22 * np.exp(-(dist / 0.35) ** 2)
        cx = pts[:, 0] + L["dx"]; cy = pts[:, 1] + L["dy"]; zc = p["z"] - h / 2
        pa, pu = profile(w, h)
        rx = cx[:, None] + side[:, 0:1] * sc[:, None] * pa[None, :]
        ry = cy[:, None] + side[:, 1:2] * sc[:, None] * pa[None, :]
        rz = zc + (1.0 + 0.5 * (sc[:, None] - 1)) * pu[None, :] + 0 * rx
        n = len(pts)
        V.append(np.stack([rx.ravel(), ry.ravel(), rz.ravel()], axis=1))
        i = np.arange(n - 1)[:, None]; k = np.arange(K)[None, :]
        a = nv + i * K + k; b = nv + i * K + (k + 1) % K
        F.append(np.stack([a, b, b + K, a + K], axis=-1).reshape(-1, 4))
        extra = 0
        if not closed:                             # end caps
            V.append(np.array([[cx[0], cy[0], zc], [cx[-1], cy[-1], zc]]))
            c0 = nv + n * K; kk = np.arange(K)
            F.append(np.stack([np.full(K, c0), nv + (kk + 1) % K, nv + kk, np.full(K, c0)], axis=1))
            F.append(np.stack([np.full(K, c0 + 1), nv + (n - 1) * K + kk, nv + (n - 1) * K + (kk + 1) % K, np.full(K, c0 + 1)], axis=1))
            extra = 2
        cnt = n * K + extra
        LR.append(np.full(cnt, L["r"], dtype=np.float32))
        RO.append(np.full(cnt, 1.0 if p["role"] in OUTER else 0.0, dtype=np.float32))
        nv += cnt
    return (np.concatenate(V).astype(np.float32), np.concatenate(F).astype(np.int32),
            np.concatenate(LR), np.concatenate(RO))


def load_or_build(gcode, cache, **kw):
    """cached bead arrays; rebuilt when the G-code or this module is newer than the cache"""
    if os.path.exists(cache) and os.path.getmtime(cache) > max(os.path.getmtime(gcode), os.path.getmtime(__file__)):
        d = np.load(cache)
        return d["V"], d["F"], d["LR"], d["RO"]
    paths = parse(gcode, kw.get("filament_d", 1.75))
    if not paths:
        raise SystemExit("gcode: no extrusion moves found in " + gcode)
    vis = visible(paths)
    V, F, LR, RO = build(vis, wobble=kw.get("wobble", 0.012), flow=kw.get("flow", 0.03), foot=kw.get("elephant_foot", 1.18))
    np.savez_compressed(cache, V=V, F=F, LR=LR, RO=RO)
    print("[pcbrender] gcode: %d paths, %d visible, %d verts" % (len(paths), len(vis), len(V)))
    return V, F, LR, RO


def to_blender(V, F, LR, RO, mat, name="PrintedBeads"):
    import bpy
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel())
    nl = len(F)
    me.loops.add(nl * 4); me.loops.foreach_set("vertex_index", F.ravel())
    me.polygons.add(nl); me.polygons.foreach_set("loop_start", np.arange(0, nl * 4, 4, dtype=np.int32))
    me.update(calc_edges=True); me.validate(clean_customdata=False)
    me.shade_smooth()
    # smooth over the side arc but sharp at the arc-to-flat corner, or every bead shades like a tube
    me.set_sharp_from_angle(angle=math.radians(40))
    for nm, arr in (("layer_rand", LR), ("outer", RO)):
        a = me.attributes.new(nm, 'FLOAT', 'POINT'); a.data.foreach_set("value", arr)
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o


def place(beads, target_mesh, print_rotate_deg=(0, 0, 0)):
    """align the bead object (G-code / print orientation) to the part mesh already placed in the scene.
    print_rotate_deg: rotation that turns the part from its scene orientation into its print orientation
    (e.g. [180, 0, 0] when the open side faces up in the scene but the part was printed floor-down).
    Bounding-box centres are matched; returns the bbox size difference (mm) as a sanity check."""
    from mathutils import Matrix, Vector
    r = [math.radians(a) for a in print_rotate_deg]
    R = Matrix.Rotation(r[2], 4, 'Z') @ Matrix.Rotation(r[1], 4, 'Y') @ Matrix.Rotation(r[0], 4, 'X')
    beads.matrix_world = R.inverted()

    def bbox(o):
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        mn = Vector([min(p[i] for p in pts) for i in range(3)]); mx = Vector([max(p[i] for p in pts) for i in range(3)])
        return mn, mx
    import bpy
    bpy.context.view_layer.update()
    bmn, bmx = bbox(beads); tmn, tmx = bbox(target_mesh)
    beads.matrix_world = Matrix.Translation((tmn + tmx) / 2 - (bmn + bmx) / 2) @ beads.matrix_world
    return [round(abs((bmx - bmn)[i] - (tmx - tmn)[i]), 3) for i in range(3)]
