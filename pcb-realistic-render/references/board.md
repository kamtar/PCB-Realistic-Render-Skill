# Bare board: mask, vias, pads, silk, laminate

## Coordinates

- `kicad-cli pcb export glb` writes **metres**, x = KiCad x, y = -KiCad y. The scripts put the GLB under an
  empty scaled x1000 so the scene is 1 BU = 1 mm, centred on the board, bottom laminate face at z = 0.
- Pad world position from a footprint at (fx, fy, θ) and pad (px, py):
  `x = fx + px·cosθ + py·sinθ`, `y = fy − px·sinθ + py·cosθ` (KiCad, y down). The pad's own `(at … rot)`
  angle is already absolute. A counter-clockwise rotation in KiCad stays counter-clockwise in the y-up frame.
- Bottom-side footprints are stored already mirrored; the same formula applies.

## Solder mask (the biggest single factor)

The mask's look comes from what is under it. A flat colour looks like CAD.

- **Copper raster**: render the outer copper (tracks, pours, pads, vias) of one side top-down with an
  orthographic camera, flat white, transparent film, clip range so only that copper layer is visible
  (inner layers are hidden by the near clip distance). Alpha = copper. 4096 px is enough for ~100 mm;
  scale up for larger boards with fine tracks.
- Mask base colour = mix(`bare`, `over_copper`) by the raster alpha × a low-frequency noise (0.86-1.0)
  so copper under the mask is not perfectly even.
- Bump from the alpha (strength 0.5, distance ~0.035 mm): tracks stand out with lit edges.
- Glossy masks: roughness ~0.6 (a bit lower over copper), clear coat ~0.4 with coat roughness ~0.15,
  metallic 0. Matte masks: roughness 0.75-0.8, little or no coat. A plain low-roughness mask without
  coat looks like plastic; a metallic mask looks like car paint.
- Colours are tuned for soft studio light. Typical sRGB swatches for green under daylight are far too
  bright when used directly as linear base colour; darken roughly by half. Black masks hide traces
  almost completely (that is realistic). White mask over copper turns slightly yellow-grey.
- Calibrate with a photo when available: put render and photo side by side at the same scale, compare
  the bare-laminate tone and the over-copper tone separately.

## Tented vias

What a real tented via looks like: mask over the annular land stands **proud** (copper is ~35 µm thick)
and reads as a light ring in the over-copper tone; over the plated hole the mask sags into a **small
dimple**. The centre is copper-backed (plated barrel) and stays light - never a dark spot.

Build (board.py `via_tents`):
- One mesh, one radial disc per via, out to land radius + ~0.17 mm.
  `z = mask_top + 1.5 µm + 22 µm·plateau(R) − dimple(R)`; plateau = 1 up to the land radius, falling off
  quadratically over 0.17 mm; dimple = sag·(1 − (R / 1.2·r_drill)²), sag 13-20 µm (shallower than the plateau).
- Random ±0.02 mm centre offset and ±6 % outline wobble per via.
- **The whole tent stays above the exported mask sheet.** KiCad's GLB mask is flat with no hole at
  tented vias; a tent dipping below it is hidden, and the camera sees the raster's drill hole = a dark dot.
  Verify with `probe --at <via x,y>`: the hit must be `ViaTents_top`.
- Material: copy of the mask material with a per-vertex `land` attribute (1 over the land, 0 outside)
  that **mixes** the colour toward the over-copper tone. Multiplying toward a darker value gives black dots.
  Only the dimple itself gets a slightly deeper tone (×~0.72 over the drill, a `pit` attribute).
- **Clip tents at pad mask openings**: the tent skirt reaches past the land, so next to a pad it paints
  mask over the pad edge. Faces with a vertex inside any pad rectangle + ~0.12 mm (the opening plus a
  margin, so coarse faces can't straddle the edge) are removed. A via-in-pad, or one half inside a pad,
  loses everything over the opening: no part of a tent may sit on a pad.
- Tenting comes from the board file (board setting and per-via overrides). Untented vias show the finish.

## Pads (finish)

| finish | look | roughness |
|---|---|---|
| HASL / lead-free HAL | bright silver-grey, slightly uneven surface (low-frequency bump) | 0.3-0.4 |
| ENIG / hard gold | warm gold, flat | ~0.2 |
| OSP / bare | salmon copper, dulls with age | ~0.28 |
| immersion silver | white silver | ~0.2 |
| immersion tin | matte grey | ~0.4 |

A mirror finish (roughness < 0.15) looks fake on any of them.

HASL is never flat. The pad material gets a frozen-solder waviness (low-frequency bump plus fine grain,
roughness following the waves). **Pads with nothing soldered on them** (unfitted parts, test pads,
model-less footprints) get a real **tin cap**: a domed, uneven layer ~8-18 µm high, thin at the pad edges
(meniscus), thicker toward one side (the air knife), lumpy, mottled shiny/frosted with a crystalline
sparkle, open over plated holes. Geometry, not just shading, so it reads even straight from the top.
Turn off with `board.hasl_caps: false`; force caps on extra parts with `board.bare_pads`.

## Silkscreen

Screen-printed ink must look slightly imperfect, never like a vector overlay. The GLB silk mesh has
perfectly sharp edges, so the shader rebuilds them:
- **Ragged, slightly soft edge**: a top-down coverage raster of the silk layer (like the copper raster),
  blurred ~0.1 mm, plus fine noise (scale ~30/mm, ±0.3), through a narrow threshold window (0.56-0.64).
  The edge wanders by 10-30 µm and is a little soft, like real ink that spread on the mask.
- **Thickness variation inside strokes**: broad mottling (coverage 0.62-1) and sparse thin spots (mesh
  marks / ink starvation, down to ~0.8).
- **No ink on the extruded side walls** of the silk mesh (fade alpha out where |normal.z| < 0.5-0.9).
- **Colour**: real "white" legend ink is a warm off-white, mottled ≈(0.50, 0.50, 0.42) ↔ (0.80, 0.79, 0.70)
  linear, never pure white. Roughness ~0.72, light grain bump. Black and yellow inks get the same treatment
  (`presets.SILK[...]["tones"]`).
All noise is in world mm (Geometry Position): the GLB meshes sit under a ×1000 parent, so their Object
coordinates are in metres and any texture mapped there is invisible.

## Laminate edge

A uniform texture reads as CAD. A routed glass-epoxy edge shows, from the faces inward:
- a thin **mask lip** (~25 µm) at top and bottom in the mask colour, glossier than the laminate;
- **whitish fibre break-out** just inside the lip (sparse fuzz);
- **glass-cloth plies**, about one per 0.2 mm of thickness (≈8 on 1.6 mm), slightly irregular, with thin
  darker resin lines between them;
- **woven yarn bundles** as short horizontal dashes (noise stretched along the edge, squashed in z), pale
  tan to whitish where the glass is cut;
- faint **vertical router marks**;
- a matte (roughness ~0.7-0.95), slightly translucent finish.
Map by the edge mesh's normalised height (Generated z) so it survives any board transform. Top/bottom
faces of the body mesh stay plain (they are under the mask anyway). Keep a ~35 µm bevel. Edges in an
enclosure often sit in shadow and look darker than in hand; light them, don't brighten the material.

## Ideas not implemented (good extensions)

- Real displacement from the layer rasters (copper ~30 µm, mask ~30 µm, silk ~14 µm) instead of bump.
- Mask thickness variation: thinner over track edges, pooling in the gaps.
- Board-edge details: mouse bites or V-score texture on panelised boards.
