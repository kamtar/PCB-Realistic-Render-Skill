"""Example hook: an insulated wire coming down into a through-hole pad, hand-soldered.

List it in render.json:  "hooks": ["hook_wire_to_pad.py"]
Globals provided by the renderer: bpy, B, cfg, k2b, assembly, materials, board, scene, Vector, math.
Everything is built in the board frame (mm, origin = board centre, z = 0 on the bottom laminate face)
and parented to B.root, so board_transform applies to it.
"""
WIRES = [
    # (ref, pad, wire path in board-frame mm relative to the pad: list of (dx, dy, dz) from far end to pad)
    ("J9", "1", [(-12, 18, 6), (-6, 10, 5), (-1.5, 3, 3.2), (0, 0.5, 2.6)]),
]
WIRE_R = 0.42          # insulated outer radius
CORE_R = 0.36          # tinned bare end radius = joint neck radius (seamless transition)
INSULATION = materials.principled("WireInsulation", (0.55, 0.06, 0.04), 0.5, **{"Coat Weight": 0.3})


def curve(name, pts, radius, mat):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = radius; cu.bevel_resolution = 3; cu.use_fill_caps = True
    sp = cu.splines.new('NURBS'); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (*p, 1)
    sp.use_endpoint_u = True; sp.order_u = min(4, len(pts)); sp.resolution_u = 10
    o = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(o)
    cu.materials.append(mat); o.parent = B.root
    return o


fps = {f["ref"]: f for f in B.info["footprints"]}
for i, (ref, padname, path) in enumerate(WIRES):
    pad = next(p for p in fps[ref]["pads"] if p["pad"] == padname)
    x, y = k2b(pad["x"], pad["y"])
    z = B.side["top"]["pad_z"]
    pts = [(x + dx, y + dy, z + dz) for dx, dy, dz in path]
    curve("Wire_%s_%s" % (ref, padname), pts, WIRE_R, INSULATION)
    # joint first (creates the hand-solder material), then the tinned end in the SAME material and radius
    joint = assembly.tht_joint(B, x, y, "top", pad_r=min(pad["w"], pad["h"]) / 2 * 0.97, lead_r=CORE_R,
                               hand=True, seed=40 + i, defect="sidelump" if i % 2 == 0 else "offcentre")
    end = pts[-1]
    curve("WireTinned_%s_%s" % (ref, padname),
          [end, (x, y + 0.03, z + 1.6), (x, y, z + 0.8), (x, y, z - 1.0)], CORE_R, joint.data.materials[0])
