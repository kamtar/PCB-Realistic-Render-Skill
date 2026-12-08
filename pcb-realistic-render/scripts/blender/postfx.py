"""Optional photographic finish in the compositor: soft glow on highlights, a trace of lens dispersion,
vignette, fine grain, slightly lower saturation. Subtle on purpose - it should read as "photo", not "filter".

Blender 4.5+/5.x compositor API (node group on scene.compositing_node_group). On older versions it logs and
does nothing.
"""
import bpy

from util import log

DEFAULT = dict(glow=0.12, glow_threshold=0.9, glow_size=0.55, dispersion=0.008, vignette=0.70,
               grain=0.10, saturation=0.86)


def post_process(sc, res, image=None, opts=None):
    """install the chain on scene `sc`. res = output width (blur sizes scale with it).
    image: a bpy image to process instead of the render layers (post-processing an existing PNG)."""
    o = dict(DEFAULT); o.update(opts or {})
    if not hasattr(sc, "compositing_node_group"):
        log("postfx: this Blender has the old compositor API - skipped")
        return False
    t = bpy.data.node_groups.new("Post", "CompositorNodeTree")
    t.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    sc.compositing_node_group = t
    N, L = t.nodes, t.links
    if image is None:
        src = N.new("CompositorNodeRLayers"); src.scene = sc
    else:
        src = N.new("CompositorNodeImage"); src.image = image
    gl = N.new("CompositorNodeGlare")
    for v in ("Fog Glow", "FOG_GLOW"):
        try:
            gl.inputs["Type"].default_value = v; break
        except Exception:
            pass
    gl.inputs["Threshold"].default_value = o["glow_threshold"]; gl.inputs["Strength"].default_value = o["glow"]
    try:
        gl.inputs["Size"].default_value = o["glow_size"]
    except Exception:
        pass
    L.new(src.outputs["Image"], gl.inputs["Image"])
    ld = N.new("CompositorNodeLensdist"); ld.inputs["Dispersion"].default_value = o["dispersion"]
    L.new(gl.outputs["Image"], ld.inputs["Image"])
    em = N.new("CompositorNodeEllipseMask"); em.inputs["Size"].default_value = (0.95, 0.85)
    bl = N.new("CompositorNodeBlur"); bl.inputs["Size"].default_value = (int(res * 0.18), int(res * 0.18))
    L.new(em.outputs["Mask"], bl.inputs["Image"])
    vr = N.new("ShaderNodeMapRange"); vr.inputs[3].default_value = o["vignette"]; vr.inputs[4].default_value = 1.0
    L.new(bl.outputs["Image"], vr.inputs[0])
    vm = N.new("ShaderNodeMix"); vm.data_type = 'RGBA'; vm.blend_type = 'MULTIPLY'; vm.inputs[0].default_value = 1.0
    L.new(ld.outputs["Image"], vm.inputs[6]); L.new(vr.outputs[0], vm.inputs[7])
    ic = N.new("CompositorNodeImageCoordinates"); L.new(src.outputs["Image"], ic.inputs["Image"])
    wn = N.new("ShaderNodeTexWhiteNoise"); L.new(ic.outputs["Pixel"], wn.inputs["Vector"])
    gm = N.new("ShaderNodeMix"); gm.data_type = 'RGBA'; gm.blend_type = 'SOFT_LIGHT'; gm.inputs[0].default_value = o["grain"]
    L.new(vm.outputs[2], gm.inputs[6]); L.new(wn.outputs["Value"], gm.inputs[7])
    hs = N.new("CompositorNodeHueSat"); hs.inputs["Saturation"].default_value = o["saturation"]
    L.new(gm.outputs[2], hs.inputs["Image"])
    go = N.new("NodeGroupOutput"); L.new(hs.outputs["Image"], go.inputs[0])
    log("postfx on")
    return True


def off(sc):
    if hasattr(sc, "compositing_node_group"):
        sc.compositing_node_group = None


def process_file(src, dst, opts=None):
    """apply the finish to an existing (display-referred) PNG"""
    img = bpy.data.images.load(src)
    w, h = img.size
    sc = bpy.context.scene
    for ob in list(sc.objects):
        bpy.data.objects.remove(ob)
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 1
    sc.render.resolution_x, sc.render.resolution_y = w, h; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'   # pass the PNG through unchanged
    sc.render.image_settings.file_format = 'PNG'
    if post_process(sc, w, image=img, opts=opts):
        sc.render.filepath = dst
        bpy.ops.render.render(write_still=True)
        log("saved", dst)
