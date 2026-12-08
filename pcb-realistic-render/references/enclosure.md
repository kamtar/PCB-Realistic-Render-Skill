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
Screws, inserts, gaskets, light pipes and labels are board/product specific: add them with a hook.

## Screws

`examples/hook_pan_head_screws.py` puts Phillips pan-head screws in the mounting holes. What makes them read real:
- **Head shape**: a pan head is a short cylinder with a rounded corner and a nearly flat dome - not a tall
  dome. M3 (ISO 7045 / DIN 7985): head Ø 5.6, height ~2.3-2.4, cylindrical side ~1.4-1.6 mm.
- **Recess**: big - a PH1 is ~3 mm across (half the head) and ~1.5 mm deep. Four tapered wings with sloping
  floors plus a centre cone (the star look), slightly worn entry edges, dark grime inside. A small sharp
  notch looks wrong. Build the cutters as convex hulls and keep the wings from meeting exactly on the
  axis, or the boolean leaves a stray disc on top of the head.
- **Surface**: heads are cold-forged, not turned - **no concentric lathe rings**. Satin, slightly mottled
  zinc plating with a faint blue/yellow cast, fine grain, a few small dents, light scratches and smudges.
  Never polished chrome. Black-oxide or stainless screws: change the colour, keep the rest.
