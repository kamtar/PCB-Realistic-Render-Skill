# Light, backdrop, camera, render

## Lighting: soft, never dramatic

Product-photo PCBs are lit softly from large sources. Hard single lights, dark moody setups and strong
coloured light make it read as CGI.

`soft_studio` (default): low-strength HDRI (~0.6) plus four disk area lights aimed at the board, for a
~60 mm board (positions scale with size, power with size²):

| light | position (x, y, z) mm | disk size | power | colour |
|---|---|---|---|---|
| key | (−90, −60, 150) | 90 | ~220 W | slightly warm |
| fill | (120, −30, 70) | 120 | ~60 W | slightly cool |
| rim | (20, 140, 90) | 60 | ~140 W | neutral |
| back | (−110, 90, 60) | 80 | ~70 W | neutral |

The back/rim lights matter: without them small parts drown in their own shadow. Other rigs:
`overhead_soft` (flat, catalogue-like), `window_daylight` (one big cool side source), `hdri_only`
(with a user HDRI). Adjust overall exposure with `scene.light_scale`, not the view transform.

`product_hero` (for the `hero` / `hero_wide` views): a large rectangular softbox (160 × 70) in the
camera's **mirror direction**, so mask, solder and part tops carry long soft highlights; a top light; a
cool back rim that draws bevelled edges; a small warm kick; a weak cool fill; the low bounce card on the
camera side; HDRI 0.5, exposure +0.5. The rig is laid out for a camera at azimuth 26° and turns with the
view (`follow_camera`), so the highlights stay where they belong whatever azimuth you pick.

Colour management: AgX with a medium-high-contrast look. Filmic/Standard clip highlights on solder.

## Backdrop

Pick by use: `wood_dark` (desk photo, makes green/blue boards pop), `wood_light`, `neutral_grey`,
`white_sweep` (catalogue), `black`, `transparent` (shadow catcher, for compositing). Rotate textures a few
degrees off the board axes so patterns don't line up with the board.

## Cameras

- A near-top-down view (elevation ~75-80°, slight azimuth) reads like a phone photo. An exact 90° top view
  reads like CAD.
- Oblique hero view: elevation ~45-55°, lens 50-70 mm. Longer lenses flatten; very short lenses distort.
- Close-ups: lens 85-120 mm, span 6-15 mm, f/16 so the depth of field doesn't hide the detail you are
  checking. Full views: f/8, focus on the board centre.
- **Product shot** (`hero`): elevation ~30°, 100 mm lens, ~45 mm field, 16:9, f/28 focused on one area
  (`target_ref` the most interesting part). At this near-macro scale even f/28-40 leaves only a few mm
  sharp; that falloff is what makes it read as a photo. `hero_wide`: same angle pulled back to the whole
  product, f/22. Use with `"lighting": "product_hero"`.
- Keep the view list in the config so the user can re-render the same shots after board changes.

## Render settings

- Cycles, denoiser on, max bounces 8. **Caustics off, indirect clamp 10, glossy blur 0.5**: glossy
  case walls and bright screws otherwise splash noisy reflected light that the denoiser smears into soft
  halos around screws and along edges ("it glows"). 48 spp at 900 px for checks (~tens of seconds); 128-200 spp at
  2000 px for finals (minutes; GPU is used when available).
- Unit scale 0.001 (1 BU = 1 mm) is set only after importing; the glTF importer honours the unit scale
  and would import 1000× too large.
- Output paths must be absolute; Blender resolves relative ones against its own working directory.

## Photo finish (optional)

`"post": true` on a view (default on `hero` presets) or in `render` adds a subtle compositor chain: fog
glow on highlights (threshold 0.9, strength 0.12), a trace of lens dispersion, a soft elliptical vignette
(edges to ~70 %), fine grain (soft light 0.10) and saturation ×0.86. A dict instead of `true` overrides
values (`glow`, `dispersion`, `vignette`, `grain`, `saturation`). `pcbrender.py post IMG` applies the same
to an existing PNG. Needs the Blender 4.5+/5 compositor API; older versions skip it. Keep it subtle: it
should read as "photo", not "filter".
