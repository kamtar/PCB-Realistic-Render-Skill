"""Shader builders. Lengths are in millimetres (the scene uses 1 BU = 1 mm)."""
import math

import bpy

from util import new_mat, principled, bsdf


def _math(n, l, op, a, b=None, val=None):
    m = n.new("ShaderNodeMath"); m.operation = op
    l.new(a, m.inputs[0]) if not isinstance(a, (int, float)) else setattr(m.inputs[0], "default_value", a)
    if b is not None:
        l.new(b, m.inputs[1]) if not isinstance(b, (int, float)) else setattr(m.inputs[1], "default_value", b)
    return m.outputs[0]


def _maprange(n, l, src, a, b, c, d, smooth=False):
    m = n.new("ShaderNodeMapRange")
    if smooth:
        m.interpolation_type = 'SMOOTHSTEP'
    m.inputs[1].default_value, m.inputs[2].default_value = a, b
    m.inputs[3].default_value, m.inputs[4].default_value = c, d
    l.new(src, m.inputs[0])
    return m.outputs[0]


def _noise(n, l, vec, scale, detail=3, rough=0.5):
    z = n.new("ShaderNodeTexNoise")
    z.inputs["Scale"].default_value = scale; z.inputs["Detail"].default_value = detail
    z.inputs["Roughness"].default_value = rough
    l.new(vec, z.inputs["Vector"])
    return z.outputs["Fac"]


def _bump(n, l, height, strength, dist, b):
    bp = n.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength; bp.inputs["Distance"].default_value = dist
    l.new(height, bp.inputs["Height"])
    if b.inputs["Normal"].is_linked:   # chain onto an existing bump
        l.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    l.new(bp.outputs[0], b.inputs["Normal"])


def _mix_rgb(n, l, fac, a, b):
    m = n.new("ShaderNodeMix"); m.data_type = 'RGBA'
    for sock, v in ((m.inputs[0], fac), (m.inputs[6], a), (m.inputs[7], b)):
        if isinstance(v, (tuple, list)):
            sock.default_value = (*v[:3], 1)
        elif isinstance(v, (int, float)):
            sock.default_value = v
        else:
            l.new(v, sock)
    return m.outputs[2]


# ---------------------------------------------------------------- solder mask
def mask_material(name, preset, raster, uv="board", bump=0.5):
    """mask colour/height driven by a top-down copper raster (alpha = copper under the mask)"""
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    uvn = n.new("ShaderNodeUVMap"); uvn.uv_map = uv
    img = n.new("ShaderNodeTexImage"); img.image = bpy.data.images.load(raster, check_existing=True)
    img.image.colorspace_settings.name = "Non-Color"; img.interpolation = 'Cubic'; img.extension = 'CLIP'
    l.new(uvn.outputs[0], img.inputs[0])
    cu = img.outputs["Alpha"]
    geo = n.new("ShaderNodeNewGeometry")
    # slight non-uniformity of the copper under the mask
    var = _maprange(n, l, _noise(n, l, geo.outputs["Position"], 0.6, 3), 0.3, 0.7, 0.86, 1.0)
    fac = _math(n, l, 'MULTIPLY', cu, var)
    l.new(_mix_rgb(n, l, fac, preset["bare"], preset["over_copper"]), b.inputs["Base Color"])
    _bump(n, l, cu, bump, 0.035, b)
    b.inputs["Metallic"].default_value = 0.0
    b.inputs["Coat Weight"].default_value = preset["coat"]
    b.inputs["Coat Roughness"].default_value = preset["coat_roughness"]
    r = preset["roughness"]
    rough = _maprange(n, l, cu, 0, 1, r, max(0.05, r - 0.1))
    l.new(rough, b.inputs["Roughness"])
    return m


def tent_material(mask_mat, preset):
    """copy of the mask with a per-vertex 'land' attribute that pulls colour toward the
    over-copper tone (mask over the via land and plated barrel is copper-backed: never dark)"""
    t = mask_mat.copy(); t.name = mask_mat.name + "_tent"
    n, l = t.node_tree.nodes, t.node_tree.links
    b = n["Principled BSDF"]
    src = b.inputs["Base Color"].links[0].from_socket
    at = n.new("ShaderNodeAttribute"); at.attribute_name = "land"
    land = tuple(c * 0.83 for c in preset["over_copper"])
    col = _mix_rgb(n, l, at.outputs["Fac"], src, land)
    pit = n.new("ShaderNodeAttribute"); pit.attribute_name = "pit"   # slightly deeper tone in the dimple
    pm = n.new("ShaderNodeMix"); pm.data_type = 'RGBA'; pm.blend_type = 'MULTIPLY'
    l.new(pit.outputs["Fac"], pm.inputs[0]); l.new(col, pm.inputs[6]); pm.inputs[7].default_value = (0.72, 0.74, 0.72, 1)
    l.new(pm.outputs[2], b.inputs["Base Color"])
    return t


def bare_laminate_material(name, substrate):
    return principled(name, substrate["edge_dark"], 0.6)


# ---------------------------------------------------------------- pads / finish
def finish_material(name, f):
    m = principled(name, f["color"], f["roughness"], 1.0)
    if f.get("lumpy"):   # frozen-solder waviness + grain; roughness follows the waves
        n, l = m.node_tree.nodes, m.node_tree.links
        geo = n.new("ShaderNodeNewGeometry")
        wave = _noise(n, l, geo.outputs["Position"], 2.2, 3)
        h = _math(n, l, 'ADD', wave, _math(n, l, 'MULTIPLY', _noise(n, l, geo.outputs["Position"], 45, 5), 0.25))
        _bump(n, l, h, 0.32 * f["lumpy"], 0.01, bsdf(m))
        r = f["roughness"]
        l.new(_maprange(n, l, wave, 0, 1, r - 0.11, r + 0.05), bsdf(m).inputs["Roughness"])
    return m


def tin_texture(m, t):
    """lead-free tin surface: mottled tone, satin/shiny patches, fine crystalline facets (world mm)"""
    n, l = m.node_tree.nodes, m.node_tree.links; b = bsdf(m)
    g = n.new("ShaderNodeNewGeometry"); P = g.outputs["Position"]
    cr = n.new("ShaderNodeValToRGB"); l.new(_noise(n, l, P, 2.5, 4), cr.inputs[0])
    e0, e1 = cr.color_ramp.elements
    e0.position, e0.color = 0.25, (*t["tone"][0], 1)
    e1.position, e1.color = 0.75, (*t["tone"][1], 1)
    l.new(cr.outputs[0], b.inputs["Base Color"])
    l.new(_maprange(n, l, _noise(n, l, P, t.get("patch_scale", 5.0), 3), 0.3, 0.7, *t["roughness"]), b.inputs["Roughness"])
    vo = n.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = t.get("facet_scale", 110); vo.feature = 'F1'
    l.new(P, vo.inputs["Vector"])
    h = _math(n, l, 'ADD', vo.outputs["Distance"], _math(n, l, 'MULTIPLY', _noise(n, l, P, 320, 2), 0.4))
    _bump(n, l, h, t["bump"], 0.003, b)   # each cell tilts a little -> glints from any angle
    return m


# ---------------------------------------------------------------- laminate edge
def substrate_material(name, s, thickness=1.6, mm_per_unit=1.0, lip_color=None):
    """routed board edge. Glass-epoxy presets (with 'glass'): mask lip at top and bottom, whitish fibre
    break-out just inside it, glass-cloth plies (~0.2 mm each) with thin resin lines, woven yarn bundles
    as short horizontal dashes, faint vertical router marks, matte and slightly translucent.
    Other presets: simple layered edge. Faces with |Nz| > 0.5 (under the mask) stay plain.
    Uses Generated z (0 bottom .. 1 top) and Object coords x mm_per_unit, so any board transform works."""
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    geo = n.new("ShaderNodeNewGeometry"); tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ"); l.new(geo.outputs["Normal"], sep.inputs[0])
    edge = _math(n, l, 'LESS_THAN', _math(n, l, 'ABSOLUTE', sep.outputs[2]), 0.5)
    pos = n.new("ShaderNodeVectorMath"); pos.operation = 'SCALE'; pos.inputs["Scale"].default_value = mm_per_unit
    l.new(tc.outputs["Object"], pos.inputs[0]); P = pos.outputs[0]
    gsep = n.new("ShaderNodeSeparateXYZ"); l.new(tc.outputs["Generated"], gsep.inputs[0]); tz = gsep.outputs[2]
    b.inputs["Metallic"].default_value = s.get("metallic", 0.0)
    if "glass" not in s:
        wave = n.new("ShaderNodeTexWave"); wave.bands_direction = 'Z'
        wave.inputs["Scale"].default_value = 9; wave.inputs["Distortion"].default_value = 2
        l.new(P, wave.inputs["Vector"])
        layers = _mix_rgb(n, l, wave.outputs["Fac"], s["edge_dark"], s["edge_light"])
        l.new(_mix_rgb(n, l, edge, s["edge_dark"], layers), b.inputs["Base Color"])
        _bump(n, l, _noise(n, l, P, 25), 0.4, 0.01, b)
        b.inputs["Roughness"].default_value = s["roughness"]
        b.inputs["Transmission Weight"].default_value = s.get("transmission", 0.0)
        return m
    plies = max(2, round(thickness / s.get("ply_mm", 0.2)))
    tzw = _math(n, l, 'ADD', tz, _math(n, l, 'MULTIPLY', _math(n, l, 'SUBTRACT', _noise(n, l, P, 0.8, 2), 0.5), 0.05 * 8 / plies))
    ply = _math(n, l, 'POWER', _math(n, l, 'ABSOLUTE', _math(n, l, 'SINE', _math(n, l, 'MULTIPLY', tzw, plies * math.pi))), 0.9)
    mp1 = n.new("ShaderNodeMapping"); mp1.inputs["Scale"].default_value = (9, 9, 70); l.new(P, mp1.inputs["Vector"])
    yarn = _noise(n, l, mp1.outputs[0], 1.0, 3, 0.55)                       # short horizontal dashes
    mp2 = n.new("ShaderNodeMapping"); mp2.inputs["Scale"].default_value = (22, 22, 0.6); l.new(P, mp2.inputs["Vector"])
    scal = _noise(n, l, mp2.outputs[0], 1.0, 1.5)                           # vertical router marks
    fine = _noise(n, l, P, 180, 4)
    ycol = n.new("ShaderNodeValToRGB"); l.new(yarn, ycol.inputs[0])
    e0, e1 = ycol.color_ramp.elements
    e0.position, e0.color = 0.32, (*s["resin"], 1)
    e1.position, e1.color = 0.70, (*s["glass"], 1)
    plym = n.new("ShaderNodeMix"); plym.data_type = 'RGBA'; plym.blend_type = 'MULTIPLY'
    l.new(_math(n, l, 'SUBTRACT', 1.0, ply), plym.inputs[0]); l.new(ycol.outputs[0], plym.inputs[6])
    plym.inputs[7].default_value = (*s["ply_tint"], 1)
    lipd = _math(n, l, 'MINIMUM', tz, _math(n, l, 'SUBTRACT', 1.0, tz))       # 0 at the faces
    lip_w = s.get("lip_mm", 0.025) / thickness
    lip = _math(n, l, 'LESS_THAN', lipd, lip_w) if lip_color else None
    fuzz = _math(n, l, 'MULTIPLY', _math(n, l, 'LESS_THAN', lipd, lip_w * 2.8),
                 _math(n, l, 'GREATER_THAN', _noise(n, l, P, 60, 3), 0.55))
    col = _mix_rgb(n, l, fuzz, plym.outputs[2], s["fuzz"])
    if lip:
        col = _mix_rgb(n, l, lip, col, lip_color)
    l.new(_mix_rgb(n, l, edge, s["edge_dark"], col), b.inputs["Base Color"])
    h = _math(n, l, 'ADD', _math(n, l, 'MULTIPLY', scal, 0.6), _math(n, l, 'MULTIPLY', yarn, 0.5))
    h = _math(n, l, 'ADD', h, _math(n, l, 'MULTIPLY', fine, 0.35))
    h = _math(n, l, 'MULTIPLY', _math(n, l, 'ADD', h, _math(n, l, 'MULTIPLY', ply, 0.25)), edge)
    _bump(n, l, h, 0.6, 0.012, b)
    rgh = _math(n, l, 'ADD', s["roughness"] - 0.08, _math(n, l, 'MULTIPLY', fine, 0.25))
    trans = _math(n, l, 'MULTIPLY', edge, s.get("transmission", 0.1))
    if lip:
        rgh = _math(n, l, 'ADD', _math(n, l, 'MULTIPLY', rgh, _math(n, l, 'SUBTRACT', 1.0, lip)), _math(n, l, 'MULTIPLY', lip, 0.45))
        trans = _math(n, l, 'MULTIPLY', trans, _math(n, l, 'SUBTRACT', 1.0, lip))
    l.new(rgh, b.inputs["Roughness"]); l.new(trans, b.inputs["Transmission Weight"])
    return m


# ---------------------------------------------------------------- silkscreen
def silk_material(name, silk, raster, uv="board"):
    """screen-printed legend: alpha = blurred coverage raster thresholded with fine noise (ragged, slightly
    soft edge), thin spots and thickness mottling inside strokes, side walls invisible, warm mottled tone,
    light grain. All noise in world mm (Geometry Position): Object coords of GLB meshes are in metres."""
    m, n, l = new_mat(name)
    out = n["Material Output"]; b = n["Principled BSDF"]
    geo = n.new("ShaderNodeNewGeometry"); pos = geo.outputs["Position"]
    uvn = n.new("ShaderNodeUVMap"); uvn.uv_map = uv
    tx = n.new("ShaderNodeTexImage"); tx.image = bpy.data.images.load(raster, check_existing=True)
    tx.image.colorspace_settings.name = "Non-Color"; tx.interpolation = 'Cubic'; tx.extension = 'CLIP'
    l.new(uvn.outputs["UV"], tx.inputs["Vector"])
    # edge: coverage + noise (+-0.3) through a narrow window -> ragged edge, ~10-30 um wander
    edge = _maprange(n, l, _noise(n, l, pos, 30, 8, 0.75), 0.40, 0.60, -0.30, 0.30)
    cov = _maprange(n, l, _math(n, l, 'ADD', tx.outputs["Color"], edge), 0.56, 0.64, 0.0, 1.0)
    # sparse thin spots (mesh marks, ink starvation) and broad thickness mottling
    thin = _maprange(n, l, _noise(n, l, pos, 6, 4), 0.60, 0.72, 1.0, 0.80)
    thick = _maprange(n, l, _noise(n, l, pos, 2.2, 4), 0.42, 0.60, 0.62, 1.0)
    cov = _math(n, l, 'MULTIPLY', cov, _math(n, l, 'MULTIPLY', thin, thick))
    # no ink on the extruded side walls of the GLB silk mesh
    nz = n.new("ShaderNodeSeparateXYZ"); l.new(geo.outputs["Normal"], nz.inputs[0])
    up = _maprange(n, l, _math(n, l, 'ABSOLUTE', nz.outputs["Z"]), 0.5, 0.9, 0.0, 1.0)
    cov = _math(n, l, 'MULTIPLY', cov, up)
    lo, hi = silk.get("tones") or (tuple(c * 0.60 for c in silk["color"]), tuple(c * 0.93 for c in silk["color"]))
    ramp = n.new("ShaderNodeValToRGB"); e0, e1 = ramp.color_ramp.elements
    e0.position, e0.color = 0.40, (*lo, 1); e1.position, e1.color = 0.60, (*hi, 1)
    l.new(_noise(n, l, pos, 7, 5), ramp.inputs[0]); l.new(ramp.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = silk["roughness"]
    _bump(n, l, _noise(n, l, pos, 18, 6, 0.7), 0.6, 0.012, b)
    tr = n.new("ShaderNodeBsdfTransparent"); mix = n.new("ShaderNodeMixShader")
    l.new(cov, mix.inputs[0]); l.new(tr.outputs[0], mix.inputs[1]); l.new(b.outputs[0], mix.inputs[2])
    l.new(mix.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- printed ink / laser marks
def worn_material(name, color, rough, scale_coarse=2.0, scale_fine=40, cover=(0.5, 1.0), speck=0.5,
                  cover_range=(0.30, 0.62), speck_range=(0.28, 0.42)):
    """screen print or laser mark that is not perfectly clean: patchy coverage x fine speckle,
    per-object random offset so no two parts look alike"""
    m, n, l = new_mat(name)
    out = n["Material Output"]; b = n["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    tc = n.new("ShaderNodeTexCoord"); oi = n.new("ShaderNodeObjectInfo")
    sv = n.new("ShaderNodeCombineXYZ"); l.new(oi.outputs["Random"], sv.inputs[0]); l.new(oi.outputs["Random"], sv.inputs[1])
    off = n.new("ShaderNodeVectorMath"); off.operation = 'MULTIPLY_ADD'
    off.inputs[1].default_value = (100, 100, 100)
    l.new(tc.outputs["Object"], off.inputs[2]); l.new(sv.outputs[0], off.inputs[0])
    coarse = _noise(n, l, off.outputs[0], scale_coarse, 3)
    fine = _noise(n, l, off.outputs[0], scale_fine, 2)
    cov = _maprange(n, l, coarse, cover_range[0], cover_range[1], cover[0], cover[1])
    spk = _maprange(n, l, fine, speck_range[0], speck_range[1], 1 - speck, 1.0)
    fac = _math(n, l, 'MULTIPLY', cov, spk)
    l.new(_mix_rgb(n, l, fine, tuple(c * 0.8 for c in color), color), b.inputs["Base Color"])
    _bump(n, l, fine, 0.25, 0.003, b)
    tr = n.new("ShaderNodeBsdfTransparent"); mix = n.new("ShaderNodeMixShader")
    l.new(fac, mix.inputs[0]); l.new(tr.outputs[0], mix.inputs[1]); l.new(b.outputs[0], mix.inputs[2])
    l.new(mix.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- imperfections
def add_imperfections(mat, level=1.0, prints=(), dust=0.0, smudge=0.0, scratch=0.0):
    """adds roughness variation (smudge, fingerprints, scratches) and dust specks.
    prints: [(x, y, radius, angle)] in world mm. Everything scales with 'level' (0 = off)."""
    if level <= 0:
        return
    nt = mat.node_tree; n, l = nt.nodes, nt.links; b = bsdf(mat)
    geo = n.new("ShaderNodeNewGeometry")
    if b.inputs["Roughness"].is_linked:
        acc = b.inputs["Roughness"].links[0].from_socket
    else:
        v = n.new("ShaderNodeValue"); v.outputs[0].default_value = b.inputs["Roughness"].default_value
        acc = v.outputs[0]
    if smudge:
        acc = _math(n, l, 'ADD', acc, _maprange(n, l, _noise(n, l, geo.outputs["Position"], 0.08, 3), 0.45, 0.75, 0, smudge * level))
    for (px, py, rad, ang) in prints:
        mp = n.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-px, -py, 0)
        l.new(geo.outputs["Position"], mp.inputs[0])
        mp2 = n.new("ShaderNodeMapping"); mp2.inputs["Rotation"].default_value = (0, 0, ang)
        mp2.inputs["Scale"].default_value = (1 / rad, 1.35 / rad, 1)
        l.new(mp.outputs[0], mp2.inputs[0])
        rings = n.new("ShaderNodeTexWave"); rings.wave_type = 'RINGS'
        rings.inputs["Scale"].default_value = 6.5; rings.inputs["Distortion"].default_value = 3.0
        rings.inputs["Detail"].default_value = 2; rings.inputs["Detail Scale"].default_value = 1.2
        l.new(mp2.outputs[0], rings.inputs["Vector"])
        gr = n.new("ShaderNodeTexGradient"); gr.gradient_type = 'SPHERICAL'; l.new(mp2.outputs[0], gr.inputs["Vector"])
        r = _math(n, l, 'MULTIPLY', rings.outputs["Fac"], _math(n, l, 'POWER', gr.outputs["Fac"], 0.6))
        acc = _math(n, l, 'ADD', acc, _math(n, l, 'MULTIPLY', r, 0.28 * level))
    if scratch:
        for ang in (0.3, 1.9, 2.7):
            mp = n.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, ang)
            mp.inputs["Scale"].default_value = (2, 90, 2)               # world mm (Object coords of GLB meshes are metres)
            l.new(geo.outputs["Position"], mp.inputs[0])
            acc = _math(n, l, 'ADD', acc, _maprange(n, l, _noise(n, l, mp.outputs[0], 1.2, 1), 0.72, 0.8, 0, scratch * level))
    cl = n.new("ShaderNodeClamp"); l.new(acc, cl.inputs[0]); l.new(cl.outputs[0], b.inputs["Roughness"])
    if dust:
        vo = n.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 3.0
        l.new(geo.outputs["Position"], vo.inputs["Vector"])
        sep = n.new("ShaderNodeSeparateColor"); l.new(vo.outputs["Color"], sep.inputs[0])
        speck = _math(n, l, 'MULTIPLY', _math(n, l, 'GREATER_THAN', sep.outputs[0], 1 - dust * level),
                      _math(n, l, 'LESS_THAN', vo.outputs["Distance"], 0.035))
        src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].is_linked \
            else tuple(b.inputs["Base Color"].default_value)
        l.new(_mix_rgb(n, l, speck, src, (0.55, 0.53, 0.5)), b.inputs["Base Color"])


def wear(mat, level=1.0, scratches=0.0, smudge=0.0, tone=0.0, pits=0.0, streaks=0.0, seed=0.0):
    """light handling wear on component surfaces, on top of whatever drives Roughness / Base Color / Normal.
    scratches: few thin straight lines, slightly shinier; smudge: soft duller patches; tone: +-brightness
    mottling; pits: tiny dents (bump); streaks: stamping/rolling lines on sheet metal. World mm coords.
    Keep it subtle (0.05-0.2): visible on a close-up, invisible on the whole-board shot."""
    if level <= 0:
        return
    nt = mat.node_tree; n, l = nt.nodes, nt.links; b = bsdf(mat)
    if not b:
        return
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    sk = b.inputs["Roughness"]
    if sk.is_linked:
        acc = sk.links[0].from_socket
    else:
        v = n.new("ShaderNodeValue"); v.outputs[0].default_value = sk.default_value; acc = v.outputs[0]

    def lines(ang, sx, sy, lo, hi):
        mp = n.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, ang)
        mp.inputs["Location"].default_value = (seed * 3.1, seed * 1.7, 0); mp.inputs["Scale"].default_value = (sx, sy, 1)
        l.new(pos, mp.inputs[0])
        return _maprange(n, l, _noise(n, l, mp.outputs[0], 1.0, 1), lo, hi, 0.0, 1.0)
    for ang in ((0.35 + seed, 1.75 + seed, 2.6 + seed) if scratches else ()):
        acc = _math(n, l, 'ADD', acc, _math(n, l, 'MULTIPLY', lines(ang, 0.25, 14.0, 0.735, 0.745), -scratches * level))
    if streaks:
        acc = _math(n, l, 'ADD', acc, _math(n, l, 'MULTIPLY', lines(0.0, 0.4, 60.0, 0.55, 0.70), streaks * level))
    if smudge:
        acc = _math(n, l, 'ADD', acc, _maprange(n, l, _noise(n, l, pos, 0.9, 3), 0.52, 0.64, 0.0, smudge * level))
    cl = n.new("ShaderNodeClamp"); l.new(acc, cl.inputs[0]); l.new(cl.outputs[0], sk)
    if tone:
        t = _maprange(n, l, _noise(n, l, pos, 3.0, 4), 0.40, 0.60, 1 - tone * level, 1 + tone * level)
        bc = b.inputs["Base Color"]
        src = bc.links[0].from_socket if bc.is_linked else tuple(bc.default_value)
        mx = n.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1.0
        l.new(src, mx.inputs[6]) if not isinstance(src, tuple) else setattr(mx.inputs[6], "default_value", src)
        cc = n.new("ShaderNodeCombineColor")
        for i in range(3):
            l.new(t, cc.inputs[i])
        l.new(cc.outputs[0], mx.inputs[7]); l.new(mx.outputs[2], bc)
    if pits:
        vo = n.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 14.0; l.new(pos, vo.inputs["Vector"])
        _bump(n, l, _maprange(n, l, vo.outputs["Distance"], 0.0, 0.06, -1.0, 0.0), pits * level, 0.004, b)


# ---------------------------------------------------------------- solder & flux
def solder_material(name, s):
    extra = {}
    if s.get("coat"):
        extra = {"Coat Weight": s["coat"], "Coat Roughness": s["coat_roughness"], "Coat Tint": s["coat_tint"]}
    m = principled(name, s["color"], s["roughness"], 1.0, **extra)
    if s.get("tin"):
        tin_texture(m, s["tin"])
    return m


def flux_material(name="Rosin", f=None):
    """dried rosin residue as a real thin layer: clear amber resin (transmission, IOR ~1.54) so refraction and
    Fresnel draw its outline and highlights. Colour follows the film thickness attribute 'th' (0..1): nearly
    clear where thin, brown amber where it pooled. A little honey colour is scattered back where thick (the
    mask turns yellowish, not just darker). Shadow rays see it as a light amber filter: as a glass-like solid
    it would otherwise cast a dark 'stain' on the mask under it."""
    import presets as P
    f = f or P.FLUX
    m, n, l = new_mat(name)
    out = n["Material Output"]; b = n["Principled BSDF"]
    th = n.new("ShaderNodeAttribute"); th.attribute_name = "th"
    ramp = n.new("ShaderNodeValToRGB"); cr = ramp.color_ramp
    (p0, c0), (p1, c1), (p2, c2) = f["ramp"]
    cr.elements[0].position, cr.elements[0].color = p0, (*c0, 1)
    cr.elements[1].position, cr.elements[1].color = p2, (*c2, 1)
    e = cr.elements.new(p1); e.color = (*c1, 1)
    l.new(th.outputs["Fac"], ramp.inputs[0]); l.new(ramp.outputs[0], b.inputs["Base Color"])
    b.inputs["Transmission Weight"].default_value = 1.0; b.inputs["IOR"].default_value = f["ior"]
    b.inputs["Roughness"].default_value = f["roughness"]
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    _bump(n, l, _noise(n, l, pos, 5, 6, 0.6), 0.6, 0.03, b)              # slight ripples in the dried film
    df = n.new("ShaderNodeBsdfPrincipled"); df.inputs["Base Color"].default_value = (*f["scatter"], 1)
    df.inputs["Roughness"].default_value = 0.35
    sc_ = n.new("ShaderNodeMixShader")
    l.new(_maprange(n, l, th.outputs["Fac"], 0, 1, 0.03, 0.14), sc_.inputs[0])
    l.new(b.outputs[0], sc_.inputs[1]); l.new(df.outputs[0], sc_.inputs[2])
    lp = n.new("ShaderNodeLightPath")
    sh = n.new("ShaderNodeBsdfTransparent"); l.new(ramp.outputs[0], sh.inputs["Color"])
    mx = n.new("ShaderNodeMixShader"); l.new(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    l.new(sc_.outputs[0], mx.inputs[1]); l.new(sh.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- enclosure (basic)
def enclosure_material(name, e):
    """layer lines (fdm/sla) on walls, diagonal skin lines on up-facing faces (fdm), grain bump"""
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*e["color"], 1)
    b.inputs["Metallic"].default_value = e.get("metallic", 0.0)
    tc = n.new("ShaderNodeTexCoord"); geo = n.new("ShaderNodeNewGeometry")
    pos = tc.outputs["Object"]
    sep = n.new("ShaderNodeSeparateXYZ"); l.new(pos, sep.inputs[0])
    nsep = n.new("ShaderNodeSeparateXYZ"); l.new(geo.outputs["Normal"], nsep.inputs[0])
    height = _noise(n, l, pos, 6, 4)
    h = _math(n, l, 'MULTIPLY', height, 0.35)
    if e.get("layer_mm"):
        zj = _math(n, l, 'ADD', sep.outputs[2], _math(n, l, 'MULTIPLY', _noise(n, l, pos, 0.35, 2), 0.03))
        wall = _math(n, l, 'ABSOLUTE', _math(n, l, 'SINE', _math(n, l, 'MULTIPLY', zj, 2 * math.pi / e["layer_mm"])))
        lines = wall
        if e.get("line_mm"):
            top = _maprange(n, l, _math(n, l, 'ABSOLUTE', nsep.outputs[2]), 0.85, 0.98, 0, 1, smooth=True)
            diag = _math(n, l, 'ADD', sep.outputs[0], sep.outputs[1])
            skin = _math(n, l, 'ABSOLUTE', _math(n, l, 'SINE', _math(n, l, 'MULTIPLY', diag, 2 * math.pi / (e["line_mm"] * 1.4142))))
            mx = n.new("ShaderNodeMix"); mx.data_type = 'FLOAT'
            l.new(top, mx.inputs[0]); l.new(wall, mx.inputs[2]); l.new(skin, mx.inputs[3])
            lines = mx.outputs[0]
        h = _math(n, l, 'ADD', h, lines)
    _bump(n, l, h, 0.55, 0.04, b)
    l.new(_maprange(n, l, h, 0, 1.35, e["roughness"][0], e["roughness"][1]), b.inputs["Roughness"])
    return m


def filament_material(name, color, f, level=1.0):
    """printed beads: per-layer brightness (+-4 %) and roughness from the 'layer_rand' attribute, clear coat
    for the gloss, very fine grain. Real bead geometry makes the sheen band along each layer."""
    m, n, l = new_mat(name)
    b = n["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.5
    b.inputs["Coat Weight"].default_value = f["coat"]; b.inputs["Coat Roughness"].default_value = f["coat_roughness"]
    at = n.new("ShaderNodeAttribute"); at.attribute_name = "layer_rand"
    cm = n.new("ShaderNodeMix"); cm.data_type = 'RGBA'; cm.blend_type = 'MULTIPLY'; cm.inputs[0].default_value = 1.0
    cm.inputs[6].default_value = (*color, 1)
    v = _maprange(n, l, at.outputs["Fac"], 0, 1, 0.96, 1.04)
    cc = n.new("ShaderNodeCombineColor"); [l.new(v, cc.inputs[i]) for i in range(3)]
    l.new(cc.outputs[0], cm.inputs[7]); l.new(cm.outputs[2], b.inputs["Base Color"])
    l.new(_maprange(n, l, at.outputs["Fac"], 0, 1, *f["roughness"]), b.inputs["Roughness"])
    geo = n.new("ShaderNodeNewGeometry")
    _bump(n, l, _noise(n, l, geo.outputs["Position"], 40, 4), 0.06, 0.01, b)
    add_imperfections(m, level, dust=0.03)
    return m


# ---------------------------------------------------------------- backgrounds
def background_material(kind, bounce_saturation=0.2):
    """bounce_saturation: wood is shown as wood to the camera, but the light it bounces onto the board is a
    desaturated copy of it - otherwise a brown table tints board, case and metal yellow-brown"""
    if kind.startswith("wood"):
        m, n, l = new_mat("Wood")
        b = n["Principled BSDF"]
        tc = n.new("ShaderNodeTexCoord")
        mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.012, 0.09, 0.012)
        l.new(tc.outputs["Object"], mp.inputs[0])
        wave = n.new("ShaderNodeTexWave"); wave.wave_type = 'RINGS'
        wave.inputs["Scale"].default_value = 3.0; wave.inputs["Distortion"].default_value = 6
        wave.inputs["Detail"].default_value = 3; wave.inputs["Detail Scale"].default_value = 1.5
        l.new(mp.outputs[0], wave.inputs["Vector"])
        f = _math(n, l, 'MULTIPLY', _math(n, l, 'ADD', _math(n, l, 'MULTIPLY', wave.outputs["Fac"], 0.75),
                                            _noise(n, l, tc.outputs["Object"], 0.6)), 0.8)
        ramp = n.new("ShaderNodeValToRGB")
        dark = kind == "wood_dark"
        ramp.color_ramp.elements[0].color = (0.035, 0.022, 0.015, 1) if dark else (0.30, 0.17, 0.08, 1)
        ramp.color_ramp.elements[1].color = (0.13, 0.085, 0.055, 1) if dark else (0.55, 0.36, 0.19, 1)
        l.new(f, ramp.inputs[0]); l.new(ramp.outputs[0], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.55
        _bump(n, l, wave.outputs["Fac"], 0.15, 0.1, b)
        if bounce_saturation < 1:
            hs = n.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = bounce_saturation
            l.new(ramp.outputs[0], hs.inputs["Color"])
            b2 = n.new("ShaderNodeBsdfPrincipled"); l.new(hs.outputs[0], b2.inputs["Base Color"])
            b2.inputs["Roughness"].default_value = 0.55
            lp = n.new("ShaderNodeLightPath"); ms = n.new("ShaderNodeMixShader")
            l.new(lp.outputs["Is Camera Ray"], ms.inputs[0])
            l.new(b2.outputs[0], ms.inputs[1]); l.new(b.outputs[0], ms.inputs[2])
            l.new(ms.outputs[0], n["Material Output"].inputs["Surface"])
        return m
    col = {"light_grey": (0.45, 0.45, 0.45), "neutral_grey": (0.18, 0.18, 0.18), "white_sweep": (0.80, 0.80, 0.80), "black": (0.01, 0.01, 0.01)}[kind]
    return principled("Background", col, 0.6)
