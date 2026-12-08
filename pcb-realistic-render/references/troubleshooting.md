# Troubleshooting

## Symptom -> likely cause

| symptom | cause / fix |
|---|---|
| board 1000× too large or tiny | unit scale set before the glTF import, or the GLB parent scale missing |
| black ICs look like chrome | GLB marks everything metallic; component material fix didn't match - override in `component_materials` |
| white connector looks metallic | auto split guessed metal - `"J1": "plastic"` |
| dark dots at vias | tents hidden below the exported mask sheet, or tent material multiplies instead of mixing. `probe --at` a via: must hit `ViaTents_*` |
| green mask creeping onto pad edges near vias | tents not clipped at pad openings (check pads in board.json have the right layers) |
| traces not visible | copper raster empty or misaligned: open `copper_top.png`; check clip depth vs board thickness; mask preset `bare` vs `over_copper` too close (normal for black) |
| raster shows inner layers | clip depth too large for a thin board |
| marks at the board origin / missing | objects read `matrix_world` before `view_layer.update()`; probe with `--list "mark_*"` |
| marks rotated 90° on square parts | text derived from body shape instead of footprint rotation; add `text_rot` if the library orientation differs |
| two pin-1 dots | the 3D model already has one: `"pin1": false` |
| solder looks like blobs | fillet height too high for the part; set `fillet_height` per prefix |
| stray disc / artefact after a boolean cut | cutters meeting exactly on an axis or coplanar faces; overlap them slightly, use convex-hull cutters, `use_hole_tolerant` |
| board edge looks like plastic or CAD | edge shader missing plies/yarn/lip, or the edge is in shadow - see board.md "Laminate edge" |
| everything looks like CAD | exact top view, hard light, no imperfections, no marks. Revisit SKILL.md §4 |
| render from a "fixed" config shows the old problem | an older render process was still running, or the image viewer shows a cached file - stop runs, use new file names (`crop` does) |
| output landed in a strange folder | relative output path resolved by Blender; the CLI passes absolute paths |
| GPU not used | Cycles device setup failed; `render.device` = `OPTIX`/`CUDA`/`HIP`/`METAL`/`ONEAPI` or `cpu`. CPU works, just slower |
| kicad-cli refuses `--include-soldermask` | KiCad older than 9; upgrade, or export without mask/silk (the look suffers) |

## Habits

- Re-export on every run (the CLI does it when the board file is newer) so renders never show a stale board.
- Iterate with `--quick` close-ups; full renders only when the close-ups are right.
- Stop a running render before editing scripts or config: `pcbrender.py stop <build dir>`.
- Look at each render. If the user says something "still" looks wrong after a fix, assume the change isn't
  what the camera sees and probe.
- Leave the user's design files untouched: all output goes to the build folder.
