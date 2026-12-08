# render.json reference

`prepare` writes a template next to `board.json`. Paths are relative to the config file. Any preset
name can be replaced by a dict with the same keys as in `scripts/blender/presets.py`
(colours are **linear** RGB 0..1).

```jsonc
{
  "board_json": "board.json", "glb": "board.glb",
  "build_dir": ".",                 // copper rasters, .blend files
  "out_dir": "renders",
  "name_prefix": "",                // output file = <name_prefix><view>.png

  "board": {
    "mask": "auto",                 // auto = KiCad stackup F.Mask colour, else "green".
                                    // green | green_matte | dark_green | black | black_matte | blue | red |
                                    // white | yellow | purple | none | {bare, over_copper, roughness, coat, coat_roughness}
    "mask_bottom": "same",          // same | auto | <preset>
    "silk": "auto",                 // white | black | yellow | {color, tones: [dark, light], roughness}
    "finish": "auto",               // auto = stackup copper_finish. hasl | enig | osp | silver | tin | {color, roughness, lumpy}
    "substrate": "fr4",             // fr4 | fr4_black | aluminium | polyimide | {...}
    "tented_vias": "auto",          // auto = board + per-via tenting from the .kicad_pcb | true | false
    "copper_raster_px": 4096,       // raise for big boards with fine tracks (8192 for > 150 mm)
    "hasl_caps": true,              // domed tin caps on pads with nothing soldered (HASL finishes only)
    "bare_pads": ["TP*"]            // extra designators whose pads get caps even though fitted
  },

  "assembly": {
    "populate": true,               // false = bare board
    "dnp": ["R12", "C7"],           // extra not-fitted parts (KiCad DNP attribute is always honoured)
    "fit": [],                      // force-fit despite DNP
    "solder_fillets": true,
    "fillet_height": {"U": 0.13},   // mm, per designator prefix; see presets.FILLET_HEIGHT
    "placement_jitter": 1.0,        // 0 = perfect CAD placement; 1 = typical reflow
    "fixed_parts": ["J*", "LED*"],  // never jittered (located by the case, mechanically fixed). Default list in assembly.py
    "hand_soldered": ["J3", "P*"],  // THT parts that get irregular joints + rosin flux residue
    "chip_resistor_prefixes": ["R", "RT", "RN"],
    "surface_textures": true,
    "component_materials": {        // fix the automatic plastic/metal split per designator pattern
      "J1": "plastic",              // plastic | metal | {color, metallic, roughness}
      "SW*": {"color": [0.02, 0.02, 0.02], "metallic": 0, "roughness": 0.5}
    },
    "markings": {
      "enabled": true, "resistor_codes": true,
      "auto": "value",              // parts without explicit lines: Value + date code | "none"
      "date_code": "2547",
      "skip": ["J*", "C*"],         // never marked unless listed in parts. Default list in markings.py
      "font_laser": null, "font_ink": null,   // font file path or name; defaults: a monospace / a bold sans
      "parts": {
        "U3": {"lines": ["LM2596", "S-5.0", "2547A"], "layout": "left_block", "pin1": true, "logo": false, "e3": false},
        "Q1": {"lines": ["4435", "2547"], "layout": "logo_left"},
        "U7": {"lines": ["AB12"], "text_rot": 90, "size": 0.8}
      }
    }
  },

  "realism": {
    "imperfections": 1.0,           // scales fingerprints, smudge, dust, scratches (0 = pristine)
    "wear": 1.0,                    // handling wear on component surfaces (default = imperfections)
    "fingerprints": 2,              // count on each mask side
    "bevel_um": 25                  // micro-bevel on component edges (0 = off)
  },

  "board_transform": {"translate": [0, 0, 0], "rotate_deg": [0, 0, 0]},
                                    // board frame -> world. Board frame: mm, origin = board centre,
                                    // x right, y up (KiCad y flipped), z = 0 on the bottom laminate face.

  "enclosure": {
    "material": "fdm",              // fdm | sla | molded | aluminium | {...}
    "parts": [
      {"file": "case_bottom.stl", "translate": [0, 0, -3], "rotate_deg": [180, 0, 0],
       "material": "fdm", "color": [0.016, 0.016, 0.018], "bevel_mm": 0.2,
       // optional, only when the user provides their own sliced G-code (references/enclosure.md):
       "gcode": "case_bottom.gcode", "print_rotate_deg": [180, 0, 0], "filament": "pla",
       "filament_diameter": 1.75, "layer_wobble_mm": 0.012, "flow_variation": 0.03, "elephant_foot": 1.18}
    ]
  },
  "fitcheck": {"lift_mm": 0.02, "lid_z": 12.0},

  "hooks": ["my_extras.py"],        // Python run inside Blender after the build (see below)

  "scene": {
    "background": "wood_dark",      // wood_dark | wood_light | neutral_grey | white_sweep | black | transparent
    "lighting": "soft_studio",      // soft_studio | overhead_soft | window_daylight | hdri_only | product_hero |
                                    // {hdri, exposure, follow_camera, bounce_card, lights: [[name, [x,y,z], size, W, [r,g,b], {shape, size_y}]]}
    "exposure": null,               // view exposure (EV); default from the rig (product_hero: +0.5)
    "hdri": null,                   // .exr/.hdr path; default: Blender's bundled interior studio light
    "hdri_strength": 0.6, "hdri_rotation_deg": 140,
    "light_scale": 1.0,             // multiplies all area-light power
    "bounce_card": false,           // low white card on the camera side: glossy surfaces get something to reflect (on in product_hero)
    "bounce_power": 450,
    "floor_z": null,                // default: just under the lowest object
    "view_transform": "AgX", "look": "AgX - Medium High Contrast"
  },

  "views": {
    "persp": {"preset": "oblique"},
    "top":   {"preset": "top"},
    "u3":    {"preset": "closeup", "target_ref": "U3", "span": 8},
    "edge":  {"preset": "low", "azimuth": 30, "lens": 85, "margin": 1.1},
    "exact": {"location": [40, -80, 100], "target": [120.5, 85.0], "lens": 62},
    "hero":  {"preset": "hero", "target_ref": "U3"}          // product shot; pair with "lighting": "product_hero"
  },

  "render": {"res": 2000, "aspect": 1.25, "samples": 160, "fstop": 8, "device": "auto", "denoise": true,
             "post": false,           // photo finish on every view (views can set "post" too; hero presets do)
             "clamp_indirect": 10}
}
```

## Views

Presets (`scene.py: VIEW_PRESETS`): `oblique`, `top` (near-top-down, like a phone photo), `flat_top`
(exactly orthogonal, looks like CAD - avoid for "realistic"), `low`, `front`, `closeup`, `bottom`,
`hero` and `hero_wide` (16:9 product shots, shallow focus, photo finish).
Any key overrides the preset:

| key | meaning |
|---|---|
| `azimuth`, `elevation` | degrees; azimuth 0 = camera in front (-y), elevation 90 = straight down |
| `lens` | mm (36 mm sensor) |
| `target` / `target_ref` / `target_world` | look-at point: KiCad mm, a designator, or world mm. Default: board/enclosure centre |
| `span` | field of view across the short image side, mm (default: size x `margin`) |
| `margin` | framing margin around board/enclosure, default 1.25 |
| `distance`, `location` | explicit camera distance or world position |
| `aspect` | width/height, default `render.aspect` |
| `fstop`, `dof` | depth of field; close-ups default to f/16 so detail stays sharp |
| `post` | photo finish for this view: true/false or a dict of overrides (references/scene.md) |

## Hooks

A hook is plain Python executed in Blender with these globals: `bpy`, `B` (board: `B.root`, `B.refs`
designator -> empty, `B.info` = board.json, `B.side["top"]["pad_z"|"mask_z"]`, `B.size`), `k2b(kx, ky)`
(KiCad -> board frame), `assembly` (`tht_joint`, `flux_residue`, `flux_blob`, `spin_profile`), `materials`, `board`,
`scene`, `cfg`, `Vector`, `math`. Build in the board frame and parent new objects to `B.root` so
`board_transform` applies to them. Example: `examples/hook_wire_to_pad.py`.
