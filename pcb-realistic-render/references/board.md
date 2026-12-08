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
  `z = mask_top + 1.5 µm + 16 µm·plateau(R) − dimple(R)`; plateau = 1 up to the land radius, falling off
  quadratically over 0.17 mm; dimple = sag·(1 − (R / 1.2·r_drill)²), sag 9-16 µm (shallower than the plateau).
- Random ±0.02 mm centre offset and ±6 % outline wobble per via.
- **The whole tent stays above the exported mask sheet.** KiCad's GLB mask is flat with no hole at
  tented vias; a tent dipping below it is hidden, and the camera sees the raster's drill hole = a dark dot.
  Verify with `probe --at <via x,y>`: the hit must be `ViaTents_top`.
- Material: copy of the mask material with a per-vertex `land` attribute (1 over the land, 0 outside)
  that **mixes** the colour toward the over-copper tone. Multiplying toward a darker value gives black dots.
- **Clip tents at pad mask openings**: the tent skirt reaches past the land, so next to a pad it paints
  mask over the pad edge. Faces with a vertex inside any pad rectangle + 0.06 mm are removed.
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

## Silkscreen

Off-white (or the chosen colour), roughness ~0.9, screen-printed look: coverage = coarse patchy noise ×
fine speckle mixed with transparency, slight colour variation. It must look slightly imperfect, never
like a vector overlay.

## Laminate edge

Roughness ~0.8, some transmission (~0.3) for FR4. Glass-fibre layers as wave bands along Z in desaturated
browns, fine noise bump. Top/bottom faces of the body mesh stay dark (they are under the mask anyway).
A perfectly crisp edge reads as CAD: keep a ~35 µm bevel.

## Ideas not implemented (good extensions)

- Real displacement from the layer rasters (copper ~30 µm, mask ~30 µm, silk ~14 µm) instead of bump.
- Mask thickness variation: thinner over track edges, pooling in the gaps.
- Board-edge details: mouse bites or V-score texture on panelised boards.
