"""Enclosure import, backdrop, lighting, cameras and render settings."""
import math
import os

import bpy
from mathutils import Matrix, Vector

import materials as M
import presets as P
from board import k2b
from util import log, set_active


def xform(spec):
    """{'translate': [x,y,z], 'rotate_deg': [rx,ry,rz], 'scale': s} -> Matrix (rotation XYZ, then translate)"""
    spec = spec or {}
    r = [math.radians(a) for a in spec.get("rotate_deg", (0, 0, 0))]
    R = Matrix.Rotation(r[2], 4, 'Z') @ Matrix.Rotation(r[1], 4, 'Y') @ Matrix.Rotation(r[0], 4, 'X')
    return Matrix.Translation(spec.get("translate", (0, 0, 0))) @ R @ Matrix.Scale(spec.get("scale", 1.0), 4)


# ---------------------------------------------------------------- enclosure (optional, basic)
def import_enclosure(cfg, base):
    """parts: [{"file": "case.stl", "translate": [...], "rotate_deg": [...], "scale": 1, "material": "fdm" | {...},
    "color": [r,g,b]}]. STL/OBJ/PLY/GLB in mm. Returns the objects (for the fit check)."""
    enc = cfg.get("enclosure") or {}
    out = []
    for i, part in enumerate(enc.get("parts", [])):
        path = part["file"] if os.path.isabs(part["file"]) else os.path.join(base, part["file"])
        before = set(bpy.data.objects)
        ext = os.path.splitext(path)[1].lower()
        if ext == ".stl":
            bpy.ops.wm.stl_import(filepath=path)
        elif ext == ".obj":
            bpy.ops.wm.obj_import(filepath=path)
        elif ext == ".ply":
            bpy.ops.wm.ply_import(filepath=path)
        elif ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        else:
            raise SystemExit("enclosure: unsupported file type " + path)
        objs = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
        mat_spec = part.get("material", enc.get("material", "fdm"))
        e = dict(P.pick(mat_spec, P.ENCLOSURE, "enclosure material"))
        if "color" in part:
            e["color"] = tuple(part["color"])
        mat = M.enclosure_material("Enclosure_%d" % i, e) if part.get("keep_materials") is not True else None
        T = xform(part)
        for o in objs:
            o.name = part.get("name", "Enclosure_%d" % i)
            if ext in (".glb", ".gltf"):
                o.matrix_world = T @ Matrix.Scale(1000, 4) @ o.matrix_world
            else:
                o.data.transform(T); o.data.update()
            if mat:
                o.data.materials.clear(); o.data.materials.append(mat)
            set_active(o)
            bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
            bv = o.modifiers.new("bevel", 'BEVEL'); bv.width = part.get("bevel_mm", 0.2); bv.segments = 2
            bv.limit_method = 'ANGLE'; bv.angle_limit = math.radians(50); bv.use_clamp_overlap = True
            if mat:
                M.add_imperfections(mat, cfg.get("realism", {}).get("imperfections", 1.0), dust=0.03)
        if part.get("gcode"):
            _printed_from_gcode(cfg, base, part, objs, e, i)
        out += objs
    if out:
        log("enclosure parts", [o.name for o in out])
    return out


def _printed_from_gcode(cfg, base, part, objs, e, i):
    """render the part as real extrusion beads from the user's G-code; the mesh stays (hidden) for fitcheck"""
    import gcode_beads
    path = part["gcode"] if os.path.isabs(part["gcode"]) else os.path.join(base, part["gcode"])
    cache = os.path.join(cfg["_build"], "beads_%d.npz" % i)
    V, F, LR, RO = gcode_beads.load_or_build(path, cache, filament_d=part.get("filament_diameter", 1.75),
                                             wobble=part.get("layer_wobble_mm", 0.012), flow=part.get("flow_variation", 0.03),
                                             elephant_foot=part.get("elephant_foot", 1.18))
    fil = P.pick(part.get("filament", "pla"), P.FILAMENT, "filament")
    mat = M.filament_material("Filament_%d" % i, tuple(part.get("color", e["color"])), fil,
                              cfg.get("realism", {}).get("imperfections", 1.0))
    beads = gcode_beads.to_blender(V, F, LR, RO, mat, name=(part.get("name") or "Enclosure_%d" % i) + "_beads")
    target = max(objs, key=lambda o: len(o.data.vertices))
    diff = gcode_beads.place(beads, target, part.get("print_rotate_deg", (0, 0, 0)))
    log("printed beads placed; bbox size difference vs mesh (mm):", diff,
        "- more than ~0.2 mm means a wrong print_rotate_deg or a different model was sliced")
    for o in objs:
        o.hide_render = True


# ---------------------------------------------------------------- bounds
def scene_bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type in ('MESH', 'CURVE', 'FONT') for c in o.bound_box]
    mn = Vector([min(p[i] for p in pts) for i in range(3)]); mx = Vector([max(p[i] for p in pts) for i in range(3)])
    return mn, mx


# ---------------------------------------------------------------- backdrop, world, lights
def backdrop(cfg, floor_z, size):
    kind = cfg.get("scene", {}).get("background", "wood_dark")
    sc = bpy.context.scene
    if kind == "transparent":
        sc.render.film_transparent = True
        bpy.ops.mesh.primitive_plane_add(size=size * 12, location=(0, 0, floor_z))
        bpy.context.object.is_shadow_catcher = True
        return
    if kind == "white_sweep":   # floor curving up behind the board
        import bmesh
        bm = bmesh.new(); W = size * 12; R = size * 2.5
        prof = [(-W, 0)] + [(R * math.sin(a), R - R * math.cos(a)) for a in [i * math.pi / 2 / 12 for i in range(13)]] + [(R, W)]
        rows = [[bm.verts.new((x, y + W * 0.15, floor_z + z)) for (y, z) in prof] for x in (-W, W)]
        for i in range(len(prof) - 1):
            bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
        me = bpy.data.meshes.new("Sweep"); bm.to_mesh(me); o = bpy.data.objects.new("Sweep", me)
        sc.collection.objects.link(o); [setattr(p, "use_smooth", True) for p in me.polygons]
        me.materials.append(M.background_material(kind))
        return
    bpy.ops.mesh.primitive_plane_add(size=size * 12, location=(0, 0, floor_z))
    t = bpy.context.object; t.name = "Backdrop"; t.rotation_euler.z = math.radians(8)
    t.data.materials.append(M.background_material(kind))


def world_and_lights(cfg, center, size):
    s = cfg.get("scene", {})
    rig = P.pick(s.get("lighting", "soft_studio"), P.LIGHTING, "lighting")
    sc = bpy.context.scene
    wd = bpy.data.worlds.new("World"); sc.world = wd; wd.use_nodes = True
    wn, wl = wd.node_tree.nodes, wd.node_tree.links
    hdri = s.get("hdri") or os.path.join(bpy.utils.system_resource('DATAFILES', path="studiolights/world"), "interior.exr")
    if os.path.exists(hdri):
        env = wn.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(hdri)
        mp = wn.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, math.radians(s.get("hdri_rotation_deg", 140)))
        tc = wn.new("ShaderNodeTexCoord"); wl.new(tc.outputs["Generated"], mp.inputs[0]); wl.new(mp.outputs[0], env.inputs[0])
        wl.new(env.outputs[0], wn["Background"].inputs[0])
    else:
        wn["Background"].inputs[0].default_value = (0.6, 0.6, 0.6, 1)
    wn["Background"].inputs[1].default_value = s.get("hdri_strength", rig["hdri"])
    target = bpy.data.objects.new("light_target", None); sc.collection.objects.link(target); target.location = center
    k = size / 60.0
    power = s.get("light_scale", 1.0)
    if s.get("bounce_card", rig.get("bounce_card", False)):
        # long, low white card on the camera side: glossy surfaces (printed beads, mask, solder) need something
        # bright to reflect, or a shinier material changes nothing. Standard product-photo trick.
        ld = bpy.data.lights.new("Bounce", 'AREA'); ld.shape = 'RECTANGLE'; ld.size = 200 * k; ld.size_y = 40 * k
        ld.energy = float(s.get("bounce_power", 450)) * power * k * k; ld.color = (1.0, 0.98, 0.95)
        o = bpy.data.objects.new("Bounce", ld); sc.collection.objects.link(o)
        o.location = center + Vector((55, -165, 18)) * k
        tr = o.constraints.new('TRACK_TO'); tr.target = target; tr.track_axis = 'TRACK_NEGATIVE_Z'; tr.up_axis = 'UP_Y'
    # all lights hang on a pivot at the subject; a rig with follow_camera is turned with each view (see aim_rig)
    pivot = bpy.data.objects.new("light_rig", None); sc.collection.objects.link(pivot); pivot.location = center
    pivot["follow_camera"] = rig.get("follow_camera", -1)
    bc = bpy.data.objects.get("Bounce")
    if bc:
        bc.parent = pivot; bc.location = bc.location - center
    for spec in rig["lights"]:
        name, loc, dsize, watt, col = spec[:5]
        ex = spec[5] if len(spec) > 5 else {}
        ld = bpy.data.lights.new(name, 'AREA'); ld.shape = ex.get("shape", 'DISK'); ld.size = dsize * k
        if "size_y" in ex:
            ld.size_y = ex["size_y"] * k
        ld.energy = watt * power * k * k; ld.color = col
        o = bpy.data.objects.new(name, ld); sc.collection.objects.link(o)
        o.parent = pivot; o.location = Vector(loc) * k
        tr = o.constraints.new('TRACK_TO'); tr.target = target; tr.track_axis = 'TRACK_NEGATIVE_Z'; tr.up_axis = 'UP_Y'
    sc.view_settings.exposure = s.get("exposure", rig.get("exposure", 0.0))


def aim_rig(cam_loc, target_loc):
    """turn a follow_camera rig so its key/softbox keeps the same angle to the camera as designed"""
    pivot = bpy.data.objects.get("light_rig")
    if not pivot or pivot.get("follow_camera", -1) < 0:
        return
    d = Vector(cam_loc) - Vector(target_loc)
    az = math.degrees(math.atan2(d.x, -d.y))
    pivot.rotation_euler.z = math.radians(az - pivot["follow_camera"])


# ---------------------------------------------------------------- cameras
VIEW_PRESETS = {
    "oblique":  dict(azimuth=-26, elevation=50, lens=62),
    "top":      dict(azimuth=-10, elevation=78, lens=72, aspect=1.0),
    "flat_top": dict(azimuth=0, elevation=90, lens=85, aspect=1.0),
    "low":      dict(azimuth=-35, elevation=22, lens=70),
    "front":    dict(azimuth=0, elevation=35, lens=62),
    "closeup":  dict(azimuth=-25, elevation=55, lens=100, span=12, fstop=16),
    "bottom":   dict(azimuth=-26, elevation=-50, lens=62),
    # product shots: low, long lens, 16:9, shallow focus on one area (give target or target_ref), photo finish.
    # At near-macro scale even f/28-40 leaves only a few mm sharp - that is the look.
    "hero":      dict(azimuth=26, elevation=30, lens=100, span=45, aspect=16 / 9, fstop=28, post=True),
    "hero_wide": dict(azimuth=26, elevation=37, lens=98, aspect=16 / 9, fstop=22, post=True),
}


def camera(B, cfg, view, center_world, size, objs_for_framing):
    sc = bpy.context.scene
    v = dict(VIEW_PRESETS.get(view.get("preset", "oblique"), {})); v.update(view)
    T = B.root.matrix_world
    tgt = Vector(center_world)
    if "target_ref" in v and v["target_ref"] in B.refs:
        bb = [B.refs[v["target_ref"]].matrix_world.translation]
        tgt = bb[0].copy()
    elif "target" in v:   # KiCad mm
        x, y = k2b(B, *v["target"][:2]); tgt = T @ Vector((x, y, B.z_top))
    elif "target_world" in v:
        tgt = Vector(v["target_world"])
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = v.get("lens", 62)
    aspect = v.get("aspect", cfg.get("render", {}).get("aspect", 1.25))
    sw = 36.0; cam.data.sensor_fit = 'HORIZONTAL' if aspect >= 1 else 'VERTICAL'; cam.data.sensor_width = sw
    fov_short = 2 * math.atan((sw / (aspect if aspect >= 1 else 1)) / 2 / cam.data.lens)
    span = v.get("span", size * v.get("margin", 1.25))
    dist = v.get("distance", span / 2 / math.tan(fov_short / 2))
    if "location" in v:
        cam.location = v["location"]
    else:
        az, el = math.radians(v["azimuth"]), math.radians(v["elevation"])
        d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
        cam.location = tgt + d * dist
    t = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(t); t.location = tgt
    tr = cam.constraints.new('TRACK_TO'); tr.target = t; tr.track_axis = 'TRACK_NEGATIVE_Z'
    tr.up_axis = 'UP_Y'
    cam.data.dof.use_dof = v.get("dof", True); cam.data.dof.focus_object = t
    cam.data.dof.aperture_fstop = v.get("fstop", cfg.get("render", {}).get("fstop", 8))
    cam.data.clip_start = max(0.1, dist / 500); cam.data.clip_end = dist * 50
    aim_rig(cam.location, tgt)
    return aspect


def render_settings(cfg, aspect, res=None, samples=None):
    r = cfg.get("render", {})
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.unit_settings.system = 'METRIC'; sc.unit_settings.scale_length = 0.001   # only AFTER all imports
    dev = r.get("device", "auto")
    if dev != "cpu":
        try:
            pr = bpy.context.preferences.addons["cycles"].preferences
            for dt in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
                if dev not in ("auto", dt):
                    continue
                try:
                    pr.compute_device_type = dt; pr.get_devices()
                    if any(d.type == dt for d in pr.devices):
                        for d in pr.devices:
                            d.use = True
                        sc.cycles.device = 'GPU'; log("GPU", dt); break
                except Exception:
                    pass
        except Exception as e:
            log("no GPU:", e)
    sc.cycles.samples = int(samples or r.get("samples", 160)); sc.cycles.use_denoising = r.get("denoise", True)
    sc.cycles.max_bounces = 8
    # no caustics + clamp: glossy case walls and bright screws otherwise splash noisy reflected light that the
    # denoiser smears into soft halos ("it glows")
    sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.cycles.sample_clamp_indirect = r.get("clamp_indirect", 10.0); sc.cycles.blur_glossy = 0.5
    s = cfg.get("scene", {})
    sc.view_settings.view_transform = s.get("view_transform", "AgX")
    look = s.get("look", "AgX - Medium High Contrast")
    try:
        sc.view_settings.look = look
    except TypeError:
        log("look not available:", look)
    res = int(res or r.get("res", 2000))
    if aspect >= 1:
        sc.render.resolution_x, sc.render.resolution_y = res, int(round(res / aspect))
    else:
        sc.render.resolution_x, sc.render.resolution_y = int(round(res * aspect)), res
