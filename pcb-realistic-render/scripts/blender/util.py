"""Small Blender helpers shared by the render modules."""
import fnmatch
import os
import sys

import bpy


def log(*a):
    print("[pcbrender]", *a, flush=True)


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links


def principled(name, color, rough=0.5, metal=0.0, **inputs):
    m, n, _ = new_mat(name)
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color[:3], 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    for k, v in inputs.items():
        b.inputs[k].default_value = (*v, 1) if isinstance(v, (tuple, list)) and len(v) == 3 else v
    return m


def bsdf(mat):
    return mat.node_tree.nodes.get("Principled BSDF") if mat and mat.node_tree else None


def mesh_obj(name, bm, mat=None, smooth=False, parent=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    if mat:
        me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if parent:
        o.parent = parent
    return o


def set_active(o):
    for x in bpy.context.selected_objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def descendants(o):
    out = []
    for c in o.children:
        out.append(c)
        out += descendants(c)
    return out


def lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def sat(c):
    mx, mn = max(c[:3]), min(c[:3])
    return 0.0 if mx <= 0 else (mx - mn) / mx


def matches(ref, patterns):
    return any(fnmatch.fnmatchcase(ref, p) for p in patterns or ())


def prefix(ref):
    """designator letters: 'RT12' -> 'RT', 'LED3' -> 'LED'"""
    out = ""
    for ch in ref:
        if ch.isalpha():
            out += ch
        else:
            break
    return out.upper()


def pick(name_or_dict, table, what):
    if isinstance(name_or_dict, dict):
        return name_or_dict
    if name_or_dict not in table:
        raise SystemExit("unknown %s preset '%s' (have: %s)" % (what, name_or_dict, ", ".join(table)))
    return table[name_or_dict]


# fonts: first hit wins; falls back to Blender's built-in font
FONT_CANDIDATES = {
    "mono": ["consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc", "LiberationMono-Regular.ttf", "cour.ttf"],
    "bold": ["arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf", "Helvetica.ttc"],
    "ink":  ["bahnschrift.ttf", "DINPro.otf", "DIN Alternate Bold.ttf", "arialn.ttf", "LiberationSansNarrow-Regular.ttf",
             "DejaVuSansCondensed.ttf", "Arial Narrow.ttf"],
    "logo": ["segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf"],
}
FONT_DIRS = [os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"), "/Library/Fonts", "/System/Library/Fonts",
             "/System/Library/Fonts/Supplemental", os.path.expanduser("~/Library/Fonts"), "/usr/share/fonts",
             os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")]
_font_cache = {}


def font(kind, override=None):
    key = override or kind
    if key in _font_cache:
        return _font_cache[key]
    path = override if override and os.path.isfile(override) else None
    if not path:
        names = [override] if override else FONT_CANDIDATES[kind]
        for d in FONT_DIRS:
            if not os.path.isdir(d):
                continue
            for root, _, files in os.walk(d):
                lower = {f.lower(): f for f in files}
                for nm in names:
                    if nm and nm.lower() in lower:
                        path = os.path.join(root, lower[nm.lower()])
                        break
                if path:
                    break
            if path:
                break
    f = bpy.data.fonts.load(path) if path else bpy.data.fonts.get("Bfont") or bpy.data.curves.new("tmp", 'FONT').font
    if not path:
        log("font '%s' not found, using Blender's built-in font" % kind)
    _font_cache[key] = f
    return f


def script_args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
