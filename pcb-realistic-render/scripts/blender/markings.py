"""Part markings: EIA codes on chip resistors, laser codes on ICs/transistors/diodes, pin-1 dimples,
cathode bands. Every mark is parented to its part, so placement jitter moves it along.

Config (assembly.markings):
  enabled         : true
  resistor_codes  : true            EIA code from the Value field (0402 and smaller stay blank)
  auto            : "value" | "none"  parts without explicit lines: Value + date code, or blank
  date_code       : "2547"          YYWW used by 'auto'
  skip            : ["J*", ...]     designator patterns never marked
  parts           : {"U3": {"lines": ["LM358", "2547"], "layout": "center|left_block|logo_left",
                            "pin1": true, "logo": false, "e3": false, "text_rot": 0, "size": 1.0}}
"""
import math
import random
import re

import bpy
from mathutils import Matrix, Vector

import materials as M
import presets as P
from assembly import body_box, footprints
from board import k2b
from util import log, font, matches, prefix, principled

SKIP_DEFAULT = ["J*", "P*", "SW*", "BT*", "LED*", "TP*", "H*", "MH*", "FID*", "Y*", "X*", "K*", "CN*", "C*", "L*", "FB*"]


# ---------------------------------------------------------------- resistor codes
def parse_ohm(v):
    s = v.strip().split()[0].replace(",", ".").replace("Ω", "").replace("ohm", "").replace("Ohm", "")
    s = re.split(r"[/_]", s)[0]
    for suf, mul in (("k", 1e3), ("K", 1e3), ("M", 1e6), ("m", 1e-3), ("R", 1.0), ("r", 1.0)):
        if suf in s:
            a, b = s.split(suf, 1)
            b = re.match(r"\d*", b).group(0)
            return (float(a) if "." in a else float((a or "0") + "." + (b or "0"))) * mul
    return float(re.match(r"[\d.]+", s).group(0))


def res_code(value):
    """EIA-96 is not used; 3-digit for E24 values, 4-digit when 3 significant digits are needed or 1 % is stated"""
    ohm = parse_ohm(value)
    if ohm == 0:
        return "0"
    if ohm < 1:
        return "R" + ("%.3f" % ohm)[2:]
    e = int(math.floor(math.log10(ohm) + 1e-9))
    three = abs(round(ohm / 10 ** (e - 2)) - ohm / 10 ** (e - 2)) < 1e-6 and round(ohm / 10 ** (e - 2)) % 10 != 0
    precise = "1%" in value or "0.5%" in value or "0,5%" in value or "0.1%" in value or three
    if precise:
        digs, exp = round(ohm / 10 ** (e - 2)), e - 2
        if exp < 0:
            return ("%g" % ohm).replace(".", "R") if "." in "%g" % ohm else "%gR0" % ohm
        return "%03d%d" % (digs, exp)
    digs, exp = round(ohm / 10 ** (e - 1)), e - 1
    if exp < 0:
        return ("%g" % ohm).replace(".", "R")
    return "%02d%d" % (digs, exp)


# ---------------------------------------------------------------- helpers
def _text(name, text, fnt, size, loc, rot, mat, parent, flip, align='CENTER', jitter=True):
    if jitter:   # print misregistration
        loc = (loc[0] + random.uniform(-0.03, 0.03), loc[1] + random.uniform(-0.03, 0.03), loc[2])
        rot += math.radians(random.uniform(-2.0, 2.0))
    cu = bpy.data.curves.new(name, 'FONT'); cu.body = text; cu.font = fnt; cu.size = size
    cu.align_x = align; cu.align_y = 'CENTER'; cu.space_line = 0.95
    o = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (math.pi if flip else 0, 0, rot)
    cu.materials.append(mat)
    _adopt(o, parent)
    return o


def _disc(name, loc, r, mat, parent):
    bpy.ops.mesh.primitive_circle_add(vertices=24, radius=r, fill_type='NGON', location=loc)
    o = bpy.context.object; o.name = name; o.data.materials.append(mat)
    _adopt(o, parent)
    return o


def _ring(name, loc, r, rot, mat, parent):
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.1 * r, major_segments=40, minor_segments=6,
                                     location=loc, rotation=(0, 0, rot))
    o = bpy.context.object; o.name = name; o.scale.z = 0.05; o.data.materials.append(mat)
    _adopt(o, parent)
    return o


def _adopt(o, parent):
    bpy.context.view_layer.update()
    mw = o.matrix_world.copy()
    o.parent = parent
    o.matrix_parent_inverse = parent.matrix_world.inverted()
    o.matrix_world = mw


# ---------------------------------------------------------------- main
def apply(B, cfg):
    mc = cfg.get("assembly", {}).get("markings", {})
    if not mc.get("enabled", True):
        return
    random.seed(7)
    laser = M.worn_material("LaserMark", P.LASER_MARK["color"], P.LASER_MARK["roughness"], 2.0, 60, (0.35, 0.85), 0.6)
    ri = P.RESISTOR_INK
    ink = M.worn_material("ResistorInk", ri["color"], ri["roughness"], ri["coarse"], ri["fine"], ri["cover"], ri["speck"],
                          ri["cover_range"], ri["speck_range"])
    band = principled("CathodeBand", (0.55, 0.55, 0.55), 0.8)
    dotm = principled("Pin1Dimple", (0.0, 0.0, 0.0), 0.25)
    f_mono = font("mono", mc.get("font_laser")); f_ink = font("ink", mc.get("font_ink")); f_logo = font("logo")
    parts = mc.get("parts", {})
    skip = mc.get("skip", SKIP_DEFAULT)
    auto = mc.get("auto", "value")
    date = str(mc.get("date_code", "2547"))
    bpy.context.view_layer.update()
    n = 0
    for ref, f in footprints(B).items():
        o = B.refs.get(ref)
        if o is None:
            continue
        spec = parts.get(ref)
        if spec is None and matches(ref, skip):
            continue
        bb = body_box(o, dark_only=True)
        if not bb:
            continue
        mn, mx = bb
        flip = f["side"] == "bottom"
        c = (mn + mx) / 2; top = (mn.z - 0.003) if flip else (mx.z + 0.003)
        dx, dy = mx.x - mn.x, mx.y - mn.y
        short, longd = min(dx, dy), max(dx, dy)
        rot = math.radians(f["rot"] + (spec or {}).get("text_rot", 0))
        if flip:
            rot = -rot
        ca, sa = math.cos(rot), math.sin(rot)

        def L(lx, ly):
            return (c.x + lx * ca - ly * sa, c.y + lx * sa + ly * ca, top)
        swap = abs(sa) > 0.7
        lw, lh = (dy, dx) if swap else (dx, dy)
        p1 = next((p for p in f["pads"] if p["pad"] in ("1", "A1")), None)
        p1l = None
        if p1:
            px, py = k2b(B, p1["x"], p1["y"]); vx, vy = px - c.x, py - c.y
            p1l = (vx * ca + vy * sa, -vx * sa + vy * ca)
        pre = prefix(ref)

        # chip resistors: EIA code in off-white ink, along the long axis
        if spec is None and pre == "R" and len(f["pads"]) == 2:
            if not mc.get("resistor_codes", True) or short < 0.6:
                continue
            try:
                code = res_code(f["value"])
            except (ValueError, AttributeError):
                continue
            # digits ~40 % of the body width, narrow plain face, a little letter spacing
            size = short * (ri["size"][0] if len(code) <= 3 else ri["size"][1])
            t = _text("mark_" + ref, code, f_ink, size, (c.x, c.y, top), 0.0 if dx >= dy else math.pi / 2, ink, o, flip)
            t.data.space_character = ri["spacing"]
            n += 1
            continue

        lines = (spec or {}).get("lines")
        if lines is None:
            if auto != "value" or not f["value"]:
                if pre != "D":
                    continue
                lines = []
            else:
                v = re.sub(r"[^A-Za-z0-9\-/]", "", f["value"])
                lines = [v[:max(2, int(longd / (short * 0.11 + 0.15)))], date] if longd > 2.2 else [v[:4]]
        layout = (spec or {}).get("layout", "center")
        k = (spec or {}).get("size", 1.0)

        if pre == "D" and len(f["pads"]) == 2 and (spec is None or layout == "center"):
            # short code beside the cathode end; a cathode band (pad 1 = cathode in KiCad) only when asked:
            # most KiCad diode models already carry their own band, and a second one looks wrong
            along = Vector((1, 0)) if dx >= dy else Vector((0, 1))
            sgn = 1 if p1 and (Vector(k2b(B, p1["x"], p1["y"])) - c.xy).dot(along) > 0 else -1
            if (spec or {}).get("band", mc.get("diode_bands", False)):
                bl = (longd * 0.5 - 0.35 * longd / 2.6) * sgn
                bpy.ops.mesh.primitive_plane_add(size=1, location=(c.x + along.x * bl, c.y + along.y * bl, top + (-0.002 if flip else 0.002)))
                bo = bpy.context.object; bo.name = "band_" + ref; bo.data.materials.append(band)
                bw = 0.28 * longd / 2.6
                bo.scale = (bw, short * 0.92, 1) if dx >= dy else (short * 0.92, bw, 1)
                _adopt(bo, o)
            if lines:
                _text("mark_" + ref, lines[0][:3], f_mono, short * 0.5 * k,
                      (c.x - along.x * 0.12 * longd * sgn, c.y - along.y * 0.12 * longd * sgn, top), 0.0 if dx >= dy else math.pi / 2, laser, o, flip)
            n += 1
            continue
        if not lines:
            continue
        maxlen = max(len(s) for s in lines)
        if layout == "left_block":
            # left-aligned block, optional generic logo glyph top-right and circled e3 after line 2
            s_ = k * min(lh / 7.5, lw / 7.5, lw * 0.66 / (maxlen * 0.6))
            x0 = -lw / 2 + 0.17 * lw; y0 = (len(lines) - 1) * 0.575 * s_ - 0.25 * s_
            for i, ln in enumerate(lines):
                _text("mark_%s_%d" % (ref, i), ln, f_mono, s_, L(x0, y0 - i * 1.15 * s_), rot, laser, o, flip, 'LEFT')
            if (spec or {}).get("e3") and len(lines) > 1:
                ex = x0 + len(lines[1]) * 0.55 * s_ + 0.45 * s_; ey = y0 - 1.15 * s_
                _ring("mark_%s_e3ring" % ref, L(ex, ey), 0.33 * s_, rot, laser, o)
                _text("mark_%s_e3" % ref, "e3", f_mono, 0.36 * s_, L(ex, ey), rot, laser, o, flip, jitter=False)
            if (spec or {}).get("logo"):
                _ring("mark_%s_logo" % ref, L(lw / 2 - 0.2 * lw, lh / 2 - 0.2 * lh), 0.45 * s_, rot, laser, o)
        elif layout == "logo_left":
            # power-package style: generic glyph left, lines to its right, away from the pin side
            pin_down = -1 if (p1l is None or p1l[1] < 0) else 1
            s_ = k * min(lh / 3.9, lw / 5.0, lw * 0.6 / (maxlen * 0.6))
            yc = -pin_down * 0.12 * lh
            tx = -lw / 2 + 0.08 * lw + 1.05 * s_
            for i, ln in enumerate(lines):
                _text("mark_%s_%d" % (ref, i), ln, f_mono, s_ * (1.0 if i == 0 else 0.9),
                      L(tx, yc + ((len(lines) - 1) * 0.6 - 1.2 * i) * s_), rot, laser, o, flip, 'LEFT')
            if (spec or {}).get("logo", True):
                gx = -lw / 2 + 0.08 * lw + 0.45 * s_
                _ring("mark_%s_logo" % ref, L(gx, yc), 0.34 * s_, rot, laser, o)
                _text("mark_%s_logo2" % ref, "/", f_mono, s_, L(gx, yc), rot, laser, o, flip, jitter=False)
        else:
            size = k * 0.72 * min(lh / (len(lines) * 1.25 + 0.4), lw / (maxlen * 0.6 + 0.6))
            _text("mark_" + ref, "\n".join(lines), f_mono, size, (c.x, c.y, top), rot, laser, o, flip)
        # pin-1 dimple (skip when the 3D model already has one: "pin1": false)
        if p1l and (spec or {}).get("pin1", len(f["pads"]) >= 3):
            r1 = max(0.08, min(0.075 * min(lw, lh) + 0.02, 0.35))
            inset = r1 + 0.12 * min(lw, lh)
            dxl = math.copysign(lw / 2 - inset, p1l[0]); dyl = math.copysign(lh / 2 - inset, p1l[1])
            _disc("pin1_" + ref, L(dxl, dyl)[:2] + (top + (-0.001 if flip else 0.001),), r1, dotm, o)
        n += 1
    log("markings on", n, "parts")
