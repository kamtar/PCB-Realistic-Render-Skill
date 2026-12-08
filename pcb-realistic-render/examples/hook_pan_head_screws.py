"""Example hook: Phillips pan-head screws (ISO 7045 / DIN 7985 style) in the board's mounting holes.

List it in render.json:  "hooks": ["hook_pan_head_screws.py"]
Globals provided by the renderer: bpy, B, cfg, k2b, assembly, materials, board, scene, Vector, math.

Geometry (M3 values, other sizes scaled by d/3 - close enough for a render, check a datasheet for close-ups):
  head diameter 5.6, height ~2.3, short cylindrical side ~1.35 with a rounded corner, nearly flat dome on top.
  PH1 recess ~3 mm across (about half the head), ~1.5 mm deep: four tapered wings with sloping floors and
  a cone in the centre (the star look); slightly worn entry edges.
Finish: heads are cold-forged, not turned - no lathe rings. Satin, slightly mottled zinc plating with a
faint blue/yellow cast, fine grain, a few small dents, grime inside the recess.
"""
import random

import bmesh

SCREW_D = 3.0                      # nominal thread diameter, mm
REFS = ["H*", "MH*"]               # designator patterns of mounting holes; or set HOLES explicitly
HOLES = None                       # [(kicad_x, kicad_y), ...] overrides REFS
SIDE = "top"

from util import matches, set_active, mesh_obj  # noqa: E402  (scripts/blender is on sys.path)


def zinc_material():
    m, n, l = materials.new_mat("ZincScrew")
    b = n["Principled BSDF"]; b.inputs["Metallic"].default_value = 1.0
    tc = n.new("ShaderNodeTexCoord")
    mot = materials._noise(n, l, tc.outputs["Object"], 1.6, 4, 0.6)            # mottled plating
    tint = n.new("ShaderNodeValToRGB"); l.new(mot, tint.inputs[0])
    e0, e1 = tint.color_ramp.elements
    e0.position, e0.color = 0.3, (0.50, 0.54, 0.60, 1)
    e1.position, e1.color = 0.75, (0.66, 0.65, 0.60, 1)
    ao = n.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.9; ao.samples = 12
    shade = materials._maprange(n, l, ao.outputs["AO"], 0.35, 1.0, 0.30, 1.0)
    dirt = n.new("ShaderNodeMix"); dirt.data_type = 'RGBA'; dirt.blend_type = 'MULTIPLY'; dirt.inputs[0].default_value = 1.0
    l.new(tint.outputs[0], dirt.inputs[6]); l.new(shade, dirt.inputs[7])
    grime = materials._maprange(n, l, ao.outputs["AO"], 0.25, 0.75, 0.8, 0.0)  # grime in the recess
    l.new(materials._mix_rgb(n, l, grime, dirt.outputs[2], (0.20, 0.19, 0.17)), b.inputs["Base Color"])
    rough = materials._math(n, l, 'ADD', materials._maprange(n, l, mot, 0, 1, 0.30, 0.46), grime)
    l.new(rough, b.inputs["Roughness"])
    grain = materials._noise(n, l, tc.outputs["Object"], 90, 6)
    vo = n.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 7.0; l.new(tc.outputs["Object"], vo.inputs["Vector"])
    nick = materials._maprange(n, l, vo.outputs["Distance"], 0.0, 0.07, -1.0, 0.0)  # sparse small dents
    materials._bump(n, l, materials._math(n, l, 'ADD', materials._math(n, l, 'MULTIPLY', grain, 0.25), nick), 0.35, 0.006, b)
    materials.add_imperfections(m, cfg.get("realism", {}).get("imperfections", 1.0), scratch=0.2, smudge=0.2)
    return m


def hull(pts):
    bm = bmesh.new()
    for p in pts:
        bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts)
    return mesh_obj("cut", bm)


def screw(x, y, z0, k, mat, rnd):
    dk, kk, side, rf, fr = 5.6 * k, 2.3 * k, 1.35 * k, 4.6 * k, 0.45 * k
    R0 = dk / 2
    prof = [(0.0, 0.0), (R0 - 0.06 * k, 0.0), (R0, 0.06 * k), (R0 - 0.02 * k, side)]
    zc = kk - (rf - math.sqrt(rf ** 2 - (R0 - fr) ** 2))
    for i in range(1, 7):                       # rounded corner
        a = i / 6 * math.pi / 2
        prof.append((R0 - fr + fr * math.cos(a), side + (zc - side) * math.sin(a)))
    for i in range(1, 13):                      # flat dome
        r = (R0 - fr) * (1 - i / 12)
        prof.append((r, kk - (rf - math.sqrt(rf ** 2 - r ** 2))))
    head = assembly.spin_profile("ScrewHead", prof, (0, 0, 0), mat, segs=96)
    surf = lambda r: kk - (rf - math.sqrt(rf ** 2 - r ** 2))  # noqa: E731
    Rw, dep, top = 1.55 * k, 1.55 * k, kk + 0.4 * k
    rot = rnd.uniform(0, math.pi / 2)
    # cone first, then four wings that stop short of the axis (cutters meeting exactly on the axis leave a stray disc)
    cut = [hull([(1.0 * k * math.cos(2 * math.pi * i / 48), 1.0 * k * math.sin(2 * math.pi * i / 48), surf(0) + 0.35 * k) for i in range(48)]
                + [(0.05 * k * math.cos(2 * math.pi * i / 8), 0.05 * k * math.sin(2 * math.pi * i / 8), surf(0) - dep - 0.05 * k) for i in range(8)])]
    for q in range(4):
        a = rot + q * math.pi / 2; ca, sa = math.cos(a), math.sin(a)
        W = lambda u, v, z: (u * ca - v * sa, u * sa + v * ca, z)  # noqa: E731
        pts = [W(-0.25 * k, w * k, top) for w in (-0.33, 0.33)] + [W(Rw + 0.05 * k, w * k, top) for w in (-0.33, 0.33)]
        pts += [W(-0.25 * k, w * k, surf(0) - dep + 0.27 * k) for w in (-0.20, 0.20)] + [W(0, w * k, surf(0) - dep) for w in (-0.20, 0.20)]
        pts += [W(Rw, w * k, surf(Rw) - 0.02 * k) for w in (-0.31, 0.31)]
        cut.append(hull(pts))
    for c in cut:
        mod = head.modifiers.new("cut", 'BOOLEAN'); mod.object = c; mod.operation = 'DIFFERENCE'; mod.solver = 'EXACT'
        mod.use_hole_tolerant = True
        set_active(head); bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(c)
    bv = head.modifiers.new("bevel", 'BEVEL'); bv.width = 0.04 * k; bv.segments = 2
    bv.limit_method = 'ANGLE'; bv.angle_limit = math.radians(35)     # driver-worn entry edges, forged edges
    set_active(head); bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    head.location = (x, y, z0)
    if SIDE == "bottom":
        head.rotation_euler.x = math.pi
    head.parent = B.root
    return head


holes = HOLES
if holes is None:
    holes = []
    for f in B.info["footprints"]:
        if matches(f["ref"], REFS):
            big = [p for p in f["pads"] if p["drill"] >= SCREW_D]
            if big:
                holes.append((big[0]["x"], big[0]["y"]))
mat = zinc_material()
rnd = random.Random(23)
z0 = B.side[SIDE]["mask_z"]
for kx, ky in holes:
    x, y = k2b(kx, ky)
    screw(x, y, z0, SCREW_D / 3.0, mat, rnd)
print("[pcbrender] screws", len(holes))
