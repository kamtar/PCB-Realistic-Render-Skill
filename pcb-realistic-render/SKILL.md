---
name: pcb-realistic-render
description: Photorealistic Blender (Cycles) renders of a KiCad PCB that look like a product photo of the real, assembled board - solder mask with traces showing through, tented vias, finish-correct pads, concave solder fillets, low-contrast laser markings and resistor codes, slight placement imprecision, subtle fingerprints/dust, soft studio light - optionally inside an enclosure with a numeric fit check. Use whenever the user asks for a realistic/photoreal/3D/product render, beauty shot, marketing image or "photo" of a KiCad board (.kicad_pcb), wants to see the board in its case, or wants an existing board render to look less CAD-like - even if they just say "render the board" or "make it look real".
---

# Realistic PCB render (KiCad -> Blender Cycles)

You turn a `.kicad_pcb` into renders that read as photographs of a real, assembled board. KiCad's own
3D export is the geometry source; everything that makes it look real (mask over copper, vias, solder,
markings, imperfections, light) is added in Blender by the scripts in `scripts/`.

Requirements: KiCad 9+ (`kicad-cli pcb export glb` with soldermask/silkscreen), Blender 4.2+ (tested on 5.x),
Python 3.8+ for the host-side script. Run `python scripts/pcbrender.py tools` to see what was found
(override with the `KICAD_CLI` / `BLENDER` environment variables).

## 1. Ask first, briefly (defaults in brackets)

Realism is judged against what the user's real board looks like, so settle these before rendering.
Read what you can from the board file first (`prepare` prints it) and ask only about the rest:

- **Mask colour and gloss** [from the KiCad stackup, else green glossy]. Silk colour [white; black on white/yellow mask].
- **Pad finish** [from the stackup `copper_finish`, else HASL]. Vias tented? [from the board's tenting setting].
- **Populated?** Which parts are not fitted (KiCad DNP attribute, a BOM column, or a list) [all fitted].
- **Views** [an oblique view and a near-top-down view]. Background [plain light-grey sweep, no table] and light [soft studio, neutral white].
- **Enclosure?** Only if they want it; it needs a mesh file (STL/OBJ/GLB) and the board-to-case
  placement (section 5). How is it made (printed, moulded, machined), and what colour?
- **A reference photo** of a real board or part, if they have one. It beats every default here.
- Anything **hand-soldered** (wires, coils, THT parts) - these get irregular joints and rosin flux residue.

Never invent facts about the user's hardware: part markings, case geometry, wire routing. If you must
approximate something (a coil, a cable), say so in your reply.

## 2. Pipeline

```bash
python scripts/pcbrender.py prepare path/board.kicad_pcb --out render_build    # GLB + board.json + render.json
#   optional: --bom BOM.csv --dnp-column Assembly --dnp-values DNP,NF
# edit render_build/render.json (references/config.md)
python scripts/pcbrender.py render render_build/render.json --view persp --quick   # 900 px / 48 spp check
python scripts/pcbrender.py render render_build/render.json                         # all views, full quality
python scripts/pcbrender.py fitcheck render_build/render.json                       # only with an enclosure
python scripts/pcbrender.py modelcheck render_build/render.json                     # models vs pads, once per board
```

- `render` re-exports the board when the `.kicad_pcb` is newer than the GLB, so it **always shows the
  current board**. It builds the scene once and renders every requested view from it.
- Renders land in `out_dir` (default `render_build/renders/`). `--save-blend` keeps a `.blend` per view
  for the user to open.
- Full quality (2000 px, 160 spp, denoised) takes minutes per view; run it in the background and keep
  working. **Stop a running render before editing the scripts or config** (`pcbrender.py stop render_build`),
  or one run mixes old and new code.
- Don't start a new render while the user says one of theirs is running; CPU/GPU are shared.

Run `modelcheck` once on a new board: footprints converted from other tools often carry a wrong 3D-model
rotation (a lead over bare mask, a soldered pad with no lead). It's an error in the user's board file, not
the render: tell them which parts, and change the `.kicad_pcb` only with their OK and a backup.

What the build does, in order: import GLB in mm -> copper and silk rasters per side (drive the mask and silk shaders) ->
mask, finish, silk, laminate materials -> remove DNP parts -> component materials (plastic vs metal,
epoxy/ceramic/tin textures) -> markings -> placement jitter -> SMD fillets -> THT joints -> tented vias
-> micro-bevels -> board transform -> enclosure -> user hooks -> backdrop, light, camera.

## 3. How to iterate (this is most of the work)

1. **Close-ups first.** Add `closeup` views on the interesting areas (`"target_ref": "U3"`, `"span": 8`)
   and render them with `--quick` (~half a minute). Most problems only show close up.
2. **Look at every render** you produce. For detail checks, crop: `pcbrender.py crop IMG --box x0,y0,x1,y1 --scale 2`.
   It writes a new file name every time: image viewers cache by file name and will show you the old
   picture if you overwrite.
3. **Compare against the reference photo** (or the descriptions in the references) explicitly: fillet shape,
   mask tone over copper vs bare laminate, mark contrast, flux extent.
4. **Debug geometry by probing, not by staring at renders.** `pcbrender.py probe CFG --at KX,KY` ray-casts
   from above at KiCad coordinates and prints which object the camera would hit; `--list "mark_U3*"`
   prints object positions. If a fix "still" doesn't show, assume the new geometry isn't what the camera
   hits and probe.
5. Only then the full-quality views.

**Keep imperfections subtle.** Fingerprints, dust, flux, misregistration and placement error should be
barely visible at full-board scale; anything a viewer notices first reads as fake or as a defect.
Turn them down (`realism.imperfections`, `realism.wear`, `assembly.placement_jitter`) rather than up. If
the user wants a pristine "marketing" look, set them to 0. Noise-driven effects need **narrow windows**
(noise output clusters around 0.5) and soft edges; a hard threshold looks like camouflage. Map textures in
world mm (Geometry Position), never on the GLB meshes' Object coordinates (metres).

## 4. What makes it read as real (rules; values in references)

- **Traces visible through the mask**: mask is lighter over copper, darker over bare laminate, with a
  slight edge bump. Driven by a top-down copper raster. (references/board.md)
- **Tented vias**: mask stands proud over the land and dips into a small dimple over the hole; the centre
  is copper-backed (light), never a dark dot. Tents are clipped at pad mask openings. Exposed vias when
  untented. (references/board.md)
- **Pads** match the finish: HASL slightly uneven and satin, ENIG warm and smooth; never mirror-chrome.
- **Silkscreen** is ink, not a vector overlay: ragged slightly soft edges, thickness mottling, warm
  off-white. (references/board.md)
- **Solder**: SMD fillets are **concave menisci** from the pad edge up the terminal, not domes.
  Hand joints are concave cones up the lead, each slightly different; flux only around hand joints, as a
  thin glossy rosin film that grades out from the joint plus a few droplets, never under reflowed parts.
  (references/assembly.md)
- **Markings**: first look at what the 3D model already shows (many carry bands, dots, text) and add only
  what's missing. Resistor codes from the Value field, laser marks on ICs that are **low contrast** (show
  mostly through matte vs satin), text **follows the footprint rotation**, pin-1 dimples. Use real
  marking text and layout when the user can give it or a datasheet shows it. (references/markings.md)
- **Component surfaces**: KiCad's GLB marks every material metallic: plastics/epoxy must be made
  dielectric or black ICs look like chrome. Check connectors and LEDs in close-ups and override with
  `assembly.component_materials` when the automatic split is wrong. Light handling wear (a few
  scratches, smudges, dull spots on tin) keeps parts from looking freshly rendered.
- **Micro-bevels** (10-50 um) on every hard edge to catch highlights.
- **Light**: soft and even, never dramatic; a back/rim light so small parts don't drown in shadow.
  **Neutral colour by default**: white lights, desaturated HDRI, a table that doesn't bounce brown. Ask
  before adding any warm or "cinematic" mood. (references/scene.md)

## 5. Enclosure (optional; basic support only)

The skill places an enclosure mesh and checks the fit numerically; modelling or fixing the enclosure is
out of scope. Rules (references/enclosure.md):
- Derive the board-to-case transform from **mounting holes and bosses** (or other datum features) - never by eye.
  The lowest board face sits exactly on the boss tops.
- Always run `fitcheck` and report the numbers: overlaps (want none), clearances under 0.3 mm with
  positions, each mounting hole's gap to its boss and bore alignment, headroom to the lid.
- Case look follows how it is made (`fdm`, `sla`, `molded`, `aluminium` presets, any colour). Don't
  assume a 3D-printed or black case.
- **Real 3D-printed look**: when the user wants it (or clearly means a printed case), the case can be built
  from their own sliced G-code as real extrusion beads. Ask them for the G-code, the print orientation and
  the filament; never assume or run a particular slicer or CAD tool - if a step needs one, say so and ask
  how to proceed (references/enclosure.md).

## 6. Extending: hooks

Anything board-specific (a wire to a pad, a coil, a cable, screws, a battery) goes in a hook file listed
in `hooks`; it runs inside Blender after the board is built, with `B`, `k2b`, `assembly`, `materials`
available. See `examples/hook_wire_to_pad.py` and references/config.md. Don't edit the library scripts for
one board.

## Files

- `scripts/pcbrender.py` - host CLI: tools, prepare, render, fitcheck, probe, modelcheck, crop, stop.
- `scripts/kicad_board.py` - `.kicad_pcb` -> board.json (footprints, pads, vias, stackup, finish, tenting, DNP); no pcbnew needed.
- `scripts/blender/` - the Blender side: `board.py` (import, raster, mask/finish/silk/laminate, tents),
  `assembly.py` (DNP, component materials, jitter, fillets, THT/hand joints), `markings.py`, `scene.py`
  (enclosure, backdrop, light, camera, render settings), `gcode_beads.py` (printed part from G-code),
  `modelcheck.py` (3D model vs pads),
  `materials.py`, `presets.py` (all default values), `main.py`.
- `references/config.md` - every config key. **Read before editing render.json.**
- `references/board.md`, `assembly.md`, `markings.md`, `scene.md`, `enclosure.md` - rules and values per topic.
- `references/troubleshooting.md` - Blender/KiCad traps and symptoms -> causes.
- `examples/` - configs for a few common board looks ; hook examples: a wire hand-soldered into a pad,
  pan-head screws in the mounting holes.
