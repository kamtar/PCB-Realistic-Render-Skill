# Light, backdrop, camera, render

## Lighting: soft, never dramatic

Product-photo PCBs are lit softly from large sources. Hard single lights, dark moody setups and strong
coloured light make it read as CGI.

`soft_studio` (default): low-strength HDRI (~0.6) plus four disk area lights aimed at the board, for a
~60 mm board (positions scale with size, power with size²):

| light | position (x, y, z) mm | disk size | power | colour |
|---|---|---|---|---|
| key | (−90, −60, 150) | 90 | ~220 W | neutral white |
| fill | (120, −30, 70) | 120 | ~60 W | slightly cool |
| rim | (20, 140, 90) | 60 | ~140 W | neutral |
| back | (−110, 90, 60) | 80 | ~70 W | neutral |

The back/rim lights matter: without them small parts drown in their own shadow. Other rigs:
`overhead_soft` (flat, catalogue-like), `window_daylight` (one big cool side source), `hdri_only`
(with a user HDRI). Adjust overall exposure with `scene.light_scale`, not the view transform.

**Neutral colour by default.** A technical product photo should be bright and neutral; a yellow cast
creeps in from three defaults that look harmless one by one:
- warm-tinted lights (the "warm key, cool fill" cinema habit): keep key/back neutral white
  (≈1.0, 0.995, 0.985), at most the fill and rim faintly cool;
- a warm environment image: Blender's bundled studio HDRIs are warm interiors. The world desaturates the
  HDRI to 25 % (`scene.hdri_saturation`, 1 = as shot);
- a brown table bouncing light onto everything near it: the wood shader shows wood to camera rays only and
  bounces a 20 %-saturation copy (`scene.backdrop_bounce_saturation`).
Ask before giving the scene any colour mood (warm, cinematic, moody), and say so when a user setting
(coloured HDRI, wood) will tint the board.

Colour management: AgX with a medium-high-contrast look. Filmic/Standard clip highlights on solder.

## Backdrop

Default `light_grey`: a seamless light-grey sweep (floor curving up behind the subject), neutral, no
props - the board is the only thing in the picture and nothing tints it. Others by use: `white_sweep`
(catalogue, high key), `neutral_grey` (darker, for light-coloured boards), `wood_dark` / `wood_light`
(desk photo; only when asked - the wood is a prop and a colour source), `black`, `transparent` (shadow
catcher, for compositing). Rotate textured backdrops a few degrees off the board axes so patterns don't
line up with the board.

## Cameras

- A near-top-down view (elevation ~75-80°, slight azimuth) reads like a phone photo. An exact 90° top view
  reads like CAD.
- Main oblique view: elevation ~45-55°, lens 50-70 mm. Longer lenses flatten; very short lenses distort.
- Close-ups: lens 85-120 mm, span 6-15 mm, f/16 so the depth of field doesn't hide the detail you are
  checking. Full views: f/8, focus on the board centre.
- Keep the view list in the config so the user can re-render the same shots after board changes.

## Render settings

- Cycles, denoiser on, max bounces 8. **Caustics off, indirect clamp 10, glossy blur 0.5**: glossy
  case walls and bright screws otherwise splash noisy reflected light that the denoiser smears into soft
  halos around screws and along edges ("it glows"). 48 spp at 900 px for checks (~tens of seconds); 128-200 spp at
  2000 px for finals (minutes; GPU is used when available).
- Unit scale 0.001 (1 BU = 1 mm) is set only after importing; the glTF importer honours the unit scale
  and would import 1000× too large.
- Output paths must be absolute; Blender resolves relative ones against its own working directory.

