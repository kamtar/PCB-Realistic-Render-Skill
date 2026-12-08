# Board in an enclosure (basic support)

Modelling, repairing or redesigning the enclosure is out of scope. The skill imports the user's mesh
(STL/OBJ/PLY/GLB, millimetres), places it, gives it a plausible surface and checks the fit numerically.

## Placement

- Get the board-to-enclosure mapping from **datum features**: mounting holes vs bosses, connector
  cut-outs, locating pins. Measure them in the enclosure CAD or by ray-casting the mesh; never align by eye.
- Express it once as `board_transform` (and/or a transform per enclosure part) and verify with `fitcheck`:
  every mounting hole should report its boss right under the board (gap ≈ 0) and the bore centred.
- The board rests with its lowest face (bottom mask) on the boss tops.
- A board mounted upside-down in the enclosure's frame is common: rotate the enclosure 180° about an axis in
  the board plane so the component side faces the camera, rather than rendering from below.
- Show the open enclosure (lid off or as a separate view) if the point is to see the board.

## Fit check (always run with an enclosure, report the numbers)

`pcbrender.py fitcheck CFG` reports:
- meshes overlapping the enclosure (want none); the board is lifted 0.02 mm so the face resting on bosses
  doesn't count;
- clearances under the threshold (default 0.3 mm) with world positions - say which are intended
  (e.g. a connector shell in its wall opening);
- per mounting hole (drill ≥ 2 mm): gap between board bottom and boss top, and whether the bore is under the hole;
- headroom to the lid plane if `fitcheck.lid_z` is set.

Downward ray-cast grids over the enclosure (`probe`) are a quick way to map recesses, slots and ribs when
deciding where cables or extra parts can go.

## Surface by manufacturing process (don't assume)

| process | look | preset |
|---|---|---|
| FDM print | visible layer lines on walls (~0.1-0.3 mm), diagonal infill/skin lines on top faces, slight grain, satin | `fdm` |
| resin (SLA/DLP) | very fine layer lines, smoother, slightly waxy | `sla` |
| injection moulded | uniform fine texture (spark-eroded), no lines, draft angles | `molded` |
| machined / extruded aluminium | brushed or bead-blasted, anodised colour | `aluminium` |

Any colour: set `color` per part (linear RGB). Bevel hard edges (~0.2 mm), a little dust.

The presets above are shader-only: good at product distance, but they can only fake layer lines.

## 3D-printed part from G-code (when the user wants a real printed look)

Use this only when the user asks for a 3D-printed look or it is clearly what they want (they mention the
print, the slicer, layer lines, a close-up of the case). It builds every visible extrusion bead as real
geometry from **the user's own sliced G-code**, so perimeters, the seam, top-skin direction, overhangs and the
elephant foot are the real ones and the gloss runs along each bead.

**Getting the G-code - ask, don't assume.** The skill never runs a slicer or CAD program itself and must not
assume one (no particular slicer, CAD tool, printer or profile). Ask the user:
- to slice the part with their own slicer and print settings, **in the orientation it is printed**, and give
  the `.gcode` (plain text, not binary `.bgcode`; arc fitting may stay on);
- which rotation turns the part from its orientation in the render into its print orientation
  (`print_rotate_deg`, e.g. `[180, 0, 0]` for a case printed floor-down whose open side faces up in the scene);
- filament type and colour.
If they can't provide G-code, tell them, and ask how to proceed: shader-only `fdm` preset, or wait for the file.
If a tool is needed for some step (converting a CAD file to STL/OBJ, slicing), say which step and ask which
tool they use; don't install or run one unasked.

**Config** (per enclosure part): `"gcode": "case.gcode"`, `"print_rotate_deg": [...]`, `"filament": "pla" |
"petg" | "asa" | "pla_matte"`, `"color": [...]`, optional `"filament_diameter"` (1.75), `"layer_wobble_mm"`
(0.012), `"flow_variation"` (0.03), `"elephant_foot"` (1.18). The part's mesh is still imported: it stays in
the scene hidden from render, for `fitcheck` and probes.

How it works (`scripts/blender/gcode_beads.py`) and what matters:
- Parse extrusion moves into paths split at every role change and travel; keep role, layer z, width, height.
  Role comments of the common slicer families are understood; widths fall back to extruded volume.
- **Visibility filter**: outer and overhang walls always; other beads only where the next layer does not cover
  them (top surfaces, wall tops) - typically 20 k paths down to 4 k; support, skirt, brim, wipe/prime tower dropped.
- **Bead profile**: a squashed stadium, flat top and bottom, side arcs of radius = layer height spanning
  ±0.575 h, so neighbouring layers overlap (≈27 µm cusp). **Bead height must be ≥ layer height**: a gap between
  layers renders as dark "stacked tubes" grooves.
- **Shading**: smooth, then mark sharp edges above 40°, or the normals bend across the arc-to-flat corner and
  every bead shades like a tube.
- **Subtle print artefacts**: per-layer XY wobble σ ≈ 12 µm, width ±3 %, first-layer elephant foot ×1.18,
  a small seam blob (+22 % over 0.35 mm) where closed outer loops start.
- **Placement**: beads are rotated back from print orientation and their bounding box centred on the part's
  mesh. The log prints the bbox size difference: more than ~0.2 mm means a wrong rotation or a different model.
- **Material** per filament: PLA satin (roughness 0.18-0.28 per layer, coat 0.25), PETG glossy (0.08-0.14,
  coat 0.55), ASA/ABS matte; ±4 % brightness per layer; very fine grain; a little dust.
- **Gloss needs something to reflect.** A dark glossy wall seen from above mirrors the table and looks matte.
  Turn on `scene.bounce_card` (a long, low white card on the camera side): the upper flank of each bead
  catches it as a glossy streak per layer.
- Macro close-ups show strong per-layer ridges (physically right); at product distance it reads as a real print.
- The bead mesh is cached (`beads_N.npz` in the build folder) and rebuilt when the G-code changes.
Screws, inserts, gaskets, light pipes and labels are board/product specific: add them with a hook.

## Screws

`examples/hook_pan_head_screws.py` puts Phillips pan-head screws in the mounting holes. What makes them read real:
- **Head shape**: a pan head is a short cylinder with a rounded corner and a nearly flat dome - not a tall
  dome. M3 (ISO 7045 / DIN 7985): head Ø 5.6, height ~2.3-2.4, cylindrical side ~1.4-1.6 mm.
- **Recess**: big - a PH1 is ~3 mm across (half the head) and ~1.5 mm deep. Four tapered wings with sloping
  floors plus a centre cone (the star look), slightly worn entry edges, dark grime inside. A small sharp
  notch looks wrong. Build the cutters as convex hulls, cut the cone first, and make the wing cutters
  **overlap through the axis** - meeting exactly at the centre leaves the head non-manifold and the next
  cutter's cap stays as a floating disc. Verify with a downward ray-cast on the axis: the first hit must be
  the recess floor, not a cap above the head.
- **Surface**: heads are cold-forged, not turned - **no concentric lathe rings**. Clear zinc:
  - fairly shiny but **visibly imperfect**: roughness ~0.20-0.38 mottled by low-frequency noise. A clean
    low-roughness head reflects the scene like a mirror and looks CG; a rough one looks like grey plastic.
    What sells it is the imperfection, not the gloss level;
  - grey with a faint blue/yellow passivation cast, ≈(0.62, 0.65, 0.70) ↔ (0.80, 0.79, 0.75) linear;
  - **coarse forging waviness and tumbling dents** (0.3-1 mm features: low-frequency noise plus a Voronoi
    dent field) as a weak bump that breaks reflections into blotches. Fade it out inside the recess (smooth
    forged walls) using the same AO factor as the grime. The example exposes the strength as `WAVE`;
  - sparse **plating stains**: a narrow noise window darkens the colour (×≈0.6) and adds ~+0.14 roughness;
  - fine forging/plating grain plus sparse small nicks as a second, finer bump chained on top;
  - ambient-occlusion-driven grime: darker (≈0.20, 0.19, 0.17) and rougher inside the recess and at the
    bearing crease;
  - light scratches and smudges.
  Never polished chrome. Black-oxide or stainless screws: change the colour, keep the rest. If the user has
  a photo of the real screw, match its highlight shape (how broken up the reflections are), not its colour.
- Ideas beyond the example: thin-film iridescence for the passivation, radial forging flow lines on the
  dome, bright driver scuffs on the recess wing edges, a 0.2-0.6° tilt per screw. If exact geometry matters,
  ask the user for the screw's manufacturer CAD model and how they want it converted.
