"""Starting values for materials and scenes. All colours are LINEAR RGB (what Blender's
Principled BSDF takes), not sRGB hex. They are tuned for the 'soft_studio' rig with the AgX view
transform; under other light, calibrate against a photo of the real board (see references/materials.md).
A config may give any preset by name or as a dict with the same keys."""

# ---------------------------------------------------------------- solder mask
# bare        : mask over bare laminate (no copper under it)
# over_copper : mask over copper (tracks, pours): lighter, this is what makes traces visible
# roughness / coat / coat_roughness : Principled values; 'matte' masks drop the coat
MASK = {
    "green":        dict(bare=(0.0035, 0.042, 0.004), over_copper=(0.010, 0.135, 0.011), roughness=0.6, coat=0.4, coat_roughness=0.15),
    "green_matte":  dict(bare=(0.004, 0.036, 0.005), over_copper=(0.011, 0.110, 0.012), roughness=0.75, coat=0.05, coat_roughness=0.4),
    "dark_green":   dict(bare=(0.002, 0.020, 0.004), over_copper=(0.006, 0.060, 0.009), roughness=0.55, coat=0.45, coat_roughness=0.12),
    "black":        dict(bare=(0.006, 0.006, 0.007), over_copper=(0.013, 0.013, 0.014), roughness=0.5, coat=0.45, coat_roughness=0.12),
    "black_matte":  dict(bare=(0.007, 0.007, 0.008), over_copper=(0.011, 0.011, 0.012), roughness=0.8, coat=0.0, coat_roughness=0.5),
    "blue":         dict(bare=(0.003, 0.016, 0.085), over_copper=(0.010, 0.050, 0.190), roughness=0.55, coat=0.4, coat_roughness=0.15),
    "red":          dict(bare=(0.180, 0.007, 0.006), over_copper=(0.360, 0.030, 0.015), roughness=0.55, coat=0.4, coat_roughness=0.15),
    "white":        dict(bare=(0.680, 0.680, 0.660), over_copper=(0.640, 0.620, 0.540), roughness=0.5, coat=0.35, coat_roughness=0.15),
    "yellow":       dict(bare=(0.520, 0.380, 0.010), over_copper=(0.600, 0.440, 0.030), roughness=0.55, coat=0.4, coat_roughness=0.15),
    "purple":       dict(bare=(0.070, 0.010, 0.110), over_copper=(0.170, 0.030, 0.240), roughness=0.55, coat=0.4, coat_roughness=0.15),
    "none":         None,   # no mask: bare laminate + exposed copper
}
# KiCad stackup colour names -> preset
KICAD_MASK_COLOR = {
    "green": "green", "light green": "green", "saturated green": "green", "dark green": "dark_green",
    "black": "black", "matte black": "black_matte", "blue": "blue", "light blue": "blue", "dark blue": "blue",
    "red": "red", "white": "white", "yellow": "yellow", "purple": "purple", "transparent": "none",
}

# ---------------------------------------------------------------- copper finish (exposed pads)
FINISH = {
    "hasl":   dict(color=(0.81, 0.83, 0.88), roughness=0.35, lumpy=1.0, caps=True),   # levelled solder: wavy, grainy; bare pads get tin caps
    "enig":   dict(color=(1.00, 0.77, 0.34), roughness=0.22, lumpy=0.0),   # immersion gold: flat, warm
    "osp":    dict(color=(0.95, 0.60, 0.45), roughness=0.28, lumpy=0.0),   # bare copper under organic coat
    "silver": dict(color=(0.94, 0.92, 0.88), roughness=0.22, lumpy=0.0),
    "tin":    dict(color=(0.75, 0.75, 0.73), roughness=0.40, lumpy=0.2),
}
KICAD_FINISH = {
    "hal lead-free": "hasl", "hal snpb": "hasl", "hasl": "hasl", "enig": "enig", "enepig": "enig",
    "hard gold": "enig", "immersion gold": "enig", "immersion silver": "silver", "immersion tin": "tin",
    "osp": "osp", "ht_osp": "osp", "none": "osp",
}

# ---------------------------------------------------------------- silkscreen ink
# tones = mottling range (dark, light); real "white" legend ink is a warm off-white, never pure white
SILK = {
    "white":  dict(color=(0.86, 0.86, 0.82), tones=((0.50, 0.50, 0.42), (0.80, 0.79, 0.70)), roughness=0.72),
    "black":  dict(color=(0.025, 0.025, 0.025), tones=((0.018, 0.018, 0.018), (0.035, 0.035, 0.033)), roughness=0.75),
    "yellow": dict(color=(0.80, 0.62, 0.05), tones=((0.58, 0.44, 0.04), (0.80, 0.62, 0.07)), roughness=0.75),
}
DEFAULT_SILK_FOR_MASK = {"white": "black", "yellow": "black"}   # everything else: white

# ---------------------------------------------------------------- laminate edge
SUBSTRATE = {
    # glass-epoxy: resin / glass = yarn colour range on the cut edge, ply_tint darkens the resin lines between
    # glass-cloth plies (~ply_mm each), fuzz = fibre break-out next to the mask lip (lip_mm thick)
    "fr4":       dict(edge_dark=(0.30, 0.29, 0.15), resin=(0.42, 0.42, 0.27), glass=(0.80, 0.76, 0.58),
                      ply_tint=(0.50, 0.55, 0.36), fuzz=(0.70, 0.70, 0.60), ply_mm=0.2, lip_mm=0.025,
                      roughness=0.8, transmission=0.1, metallic=0.0),
    "fr4_black": dict(edge_dark=(0.03, 0.03, 0.03), edge_light=(0.07, 0.07, 0.06), roughness=0.7, transmission=0.0, metallic=0.0),
    "aluminium": dict(edge_dark=(0.55, 0.56, 0.58), edge_light=(0.70, 0.71, 0.73), roughness=0.35, transmission=0.0, metallic=1.0),
    "polyimide": dict(edge_dark=(0.45, 0.20, 0.03), edge_light=(0.65, 0.33, 0.06), roughness=0.3, transmission=0.4, metallic=0.0),
}

# ---------------------------------------------------------------- solder & marks
# solder: 'tin' = lead-free tin texture (mottled tone range, satin/shiny roughness range, crystalline bump)
SOLDER = dict(color=(0.40, 0.40, 0.38), roughness=0.25,             # reflowed / machine joints: smooth satin
              tin=dict(bump=0.07, roughness=(0.17, 0.30), tone=((0.37, 0.37, 0.36), (0.44, 0.44, 0.42))))
SOLDER_HAND = dict(color=(0.55, 0.55, 0.53), roughness=0.3,         # hand joints: grainier, thin flux film as coat
                   coat=0.45, coat_roughness=0.2, coat_tint=(0.92, 0.80, 0.55),
                   tin=dict(bump=0.2, roughness=(0.24, 0.42), tone=((0.47, 0.47, 0.46), (0.60, 0.60, 0.58))))
# dried rosin flux residue (hand-soldered joints): colour ramp over film thickness 0..1 (thin -> thick)
FLUX = dict(ramp=((0.0, (0.90, 0.76, 0.48)), (0.35, (0.78, 0.55, 0.26)), (1.0, (0.50, 0.24, 0.06))),
            ior=1.54, roughness=0.04, scatter=(0.66, 0.54, 0.30),
            thick=0.04,                      # mm, film thickness scale (pools to ~1.5x near the joint)
            droplets=(3, 5), droplet_r=(0.10, 0.32), droplet_dist=(1.0, 2.2))   # spatter around the pad, mm
# bare HASL pads (nothing soldered on them): domed uneven tin cap, height range in mm
HASL_CAP = dict(height=(0.008, 0.018), tone=((0.70, 0.71, 0.72), (0.80, 0.81, 0.83)), roughness=(0.20, 0.34))
LASER_MARK = dict(color=(0.105, 0.103, 0.098), roughness=0.95)     # low contrast on black epoxy
# screen-printed resistor codes: greyish, patchy, grainy, pinholes; narrow plain font, slight letter spacing
RESISTOR_INK = dict(color=(0.56, 0.56, 0.53), roughness=0.85, coarse=2.6, fine=26, cover=(0.30, 0.92), speck=0.75,
                    cover_range=(0.40, 0.60), speck_range=(0.40, 0.47), size=(0.56, 0.48), spacing=1.08)

# fillet height (mm) by designator prefix; parts not listed use 'default'.
# 'chip' means: min(value, 0.45 * body height) for 2-terminal chips.
FILLET_HEIGHT = {"R": ("chip", 0.42), "C": ("chip", 0.42), "L": ("chip", 0.42), "FB": ("chip", 0.42),
                 "D": 0.22, "LED": 0.22, "default": 0.13}

# ---------------------------------------------------------------- enclosure materials (basic)
ENCLOSURE = {
    "fdm":       dict(color=(0.016, 0.016, 0.018), roughness=(0.32, 0.55), layer_mm=0.2, line_mm=0.42),
    "sla":       dict(color=(0.30, 0.30, 0.30), roughness=(0.35, 0.45), layer_mm=0.05, line_mm=0.0),
    "molded":    dict(color=(0.02, 0.02, 0.022), roughness=(0.45, 0.6), layer_mm=0.0, line_mm=0.0),
    "aluminium": dict(color=(0.60, 0.61, 0.63), roughness=(0.3, 0.45), layer_mm=0.0, line_mm=0.0, metallic=1.0),
}

# filament look for parts built from G-code beads (roughness range is per layer)
FILAMENT = {
    "pla":  dict(roughness=(0.18, 0.28), coat=0.25, coat_roughness=0.08),   # satin
    "petg": dict(roughness=(0.08, 0.14), coat=0.55, coat_roughness=0.04),   # glossy
    "asa":  dict(roughness=(0.35, 0.50), coat=0.08, coat_roughness=0.2),    # matte (also ABS)
    "pla_matte": dict(roughness=(0.45, 0.6), coat=0.0, coat_roughness=0.3),
}

# ---------------------------------------------------------------- scene
# lights for a board of ~60 mm; positions scale with board size, power with size^2.
# (name, (x, y, z) relative to board centre, disk size, power W, colour)
LIGHTING = {
    "soft_studio": dict(hdri=0.6, lights=[
        ("Key",  (-90, -60, 150),  90, 220, (1.0, 0.96, 0.90)),
        ("Fill", (120, -30, 70),  120,  60, (0.85, 0.90, 1.0)),
        ("Rim",  (20, 140, 90),    60, 140, (1.0, 1.0, 1.0)),
        ("Back", (-110, 90, 60),   80,  70, (1.0, 0.97, 0.94)),
    ]),
    "overhead_soft": dict(hdri=0.5, lights=[
        ("Top",  (0, -20, 180),   220, 320, (1.0, 0.98, 0.95)),
        ("Back", (-60, 120, 70),   80,  60, (1.0, 1.0, 1.0)),
    ]),
    "window_daylight": dict(hdri=1.0, lights=[
        ("Window", (-200, 40, 120), 200, 500, (0.92, 0.96, 1.0)),
        ("Bounce", (150, -60, 60),  150,  40, (1.0, 0.95, 0.88)),
    ]),
    "hdri_only": dict(hdri=1.2, lights=[]),
    # product shot: big softbox in the camera's mirror direction (long soft highlights on mask and tops),
    # top light, cool back rim that draws bevelled edges, warm kick, weak fill. Laid out for a camera at
    # azimuth 26 deg; follow_camera rotates it with the view. Optional extras dict: shape / size_y.
    "product_hero": dict(hdri=0.5, exposure=0.5, follow_camera=26, bounce_card=True, lights=[
        ("Softbox", (-58, 118, 88), 160, 600, (1.0, 0.97, 0.93), dict(shape="RECTANGLE", size_y=70)),
        ("Top",     (-10, 20, 130),  90, 200, (1.0, 0.97, 0.93)),
        ("Rim",     (-75, 70, 45),   45, 220, (0.92, 0.96, 1.0)),
        ("Kick",    (70, 60, 45),    40,  90, (1.0, 0.95, 0.88)),
        ("Fill",    (90, -110, 60), 110, 110, (0.90, 0.93, 1.0)),
    ]),
}
BACKGROUND = ("wood_dark", "wood_light", "neutral_grey", "white_sweep", "black", "transparent")
