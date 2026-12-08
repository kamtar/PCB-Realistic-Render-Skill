"""Does every 3D model sit on its pads the right way round?

Footprints converted from other EDA tools often carry a wrong model rotation (KiCad applies the model's
`(rotate (xyz 0 0 a))` clockwise, so a converted "90" may need to be "-90"). For a package with unequal pins
per side (SOT-23-5/6, SOT-223, DPAK, many diodes and power packages) the render then shows a lead-less pad
with solder on it and a lead hanging over bare mask. The KiCad 3D viewer shows the same thing: the error is
in the board file, not in the renderer.

Check: in the footprint's own frame, count the model's lead groups on each side of its dark body and compare
with the pad count on that side. Heuristic - read the report, then look at a close-up before changing anything.
"""
import math

import bpy
from mathutils import Vector

from board import k2b
from util import bsdf, descendants, lum


def _local(B, f):
    th = math.radians(f.get("rot", 0.0))
    cx, cy = k2b(B, f["x"], f["y"])
    mirror = f.get("side") == "bottom"
    inv = B.root.matrix_world.inverted()

    def to_local(x, y):
        dx, dy = x - cx, y - cy
        lx = dx * math.cos(-th) - dy * math.sin(-th)
        ly = dx * math.sin(-th) + dy * math.cos(-th)
        return (-lx if mirror else lx), ly
    return to_local, inv


def _side(x, y, ex, ey):
    if abs(x) / max(ex, 1e-6) >= abs(y) / max(ey, 1e-6):
        return "+x" if x > 0 else "-x"
    return "+y" if y > 0 else "-y"


def _groups(vals, gap=0.12):
    vals = sorted(vals); n = 0; last = None
    for v in vals:
        if last is None or v - last > gap:
            n += 1
        last = v
    return n


def check(B, refs=None):
    out = []
    for f in B.info.get("footprints", []):
        o = B.refs.get(f["ref"])
        if not o or not f.get("has_model") or (refs and f["ref"] not in refs):
            continue
        pads = [p for p in f["pads"] if p.get("w", 0) > 0]
        if len(pads) < 3:
            continue
        to_local, inv = _local(B, f)
        pl = [to_local(*k2b(B, p["x"], p["y"])) for p in pads]
        ex = max(abs(x) for x, _ in pl); ey = max(abs(y) for _, y in pl)
        pc = {}
        for x, y in pl:
            if abs(x) < 0.3 * ex and abs(y) < 0.3 * ey:
                continue                                    # centre / thermal pad
            s = _side(x, y, ex, ey); pc[s] = pc.get(s, 0) + 1
        if len(set(pc.values())) <= 1 and len(pc) in (2, 4):
            continue                                        # symmetric: a 180 deg error would not show
        meshes = [d for d in descendants(o) if d.type == 'MESH']
        dark = [d for d in meshes if any(bsdf(m) and lum(bsdf(m).inputs["Base Color"].default_value) < 0.15
                                         for m in d.data.materials)]
        if not dark:
            continue
        pts = []
        for d in meshes:
            mw = inv @ d.matrix_world
            pts += [((mw @ v.co), d in dark) for v in d.data.vertices]
        loc = [(to_local(p.x, p.y), p.z, isd) for p, isd in pts]
        bx = max(abs(x) for (x, _), _, isd in loc if isd); by = max(abs(y) for (_, y), _, isd in loc if isd)
        surf = B.z_top if f.get("side", "top") == "top" else B.z_bot
        lead = {}
        for (x, y), z, isd in loc:
            if isd or abs(z - surf) > 1.0 or (abs(x) <= bx + 0.05 and abs(y) <= by + 0.05):
                continue
            s = _side(x, y, ex, ey)
            lead.setdefault(s, []).append(y if s in ("+x", "-x") else x)
        mc = {s: _groups(v) for s, v in lead.items()}
        if mc == pc:
            continue
        hint = ""
        flip = {"+x": "-x", "-x": "+x", "+y": "-y", "-y": "+y"}
        turn = {"+x": "+y", "+y": "-x", "-x": "-y", "-y": "+x"}
        if {flip[s]: c for s, c in mc.items()} == pc:
            hint = "model looks rotated 180 deg"
        elif {turn[s]: c for s, c in mc.items()} == pc or {flip[turn[s]]: c for s, c in mc.items()} == pc:
            hint = "model looks rotated 90 deg (sign of the model rotation?)"
        out.append((f["ref"], f.get("value", ""), pc, mc, hint))
    return out


def report(B, refs=None):
    rows = check(B, refs)
    if not rows:
        print("MODELCHECK ok: every asymmetric package has its leads on the padded sides")
    for ref, val, pc, mc, hint in rows:
        print("MODELCHECK %s (%s): pads per side %s, model leads per side %s %s" % (
            ref, val, dict(sorted(pc.items())), dict(sorted(mc.items())), ("-> " + hint) if hint else ""))
    return rows
