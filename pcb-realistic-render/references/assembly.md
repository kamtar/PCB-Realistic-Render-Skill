# Assembled board: parts, solder, flux, imprecision

## Not-fitted parts

DNP sources, all merged: the KiCad footprint DNP attribute, `prepare --bom ... --dnp-column ... --dnp-values ...`,
and `assembly.dnp`. Their models are deleted and they get no solder; their pads stay bare finish
(that is what an unpopulated footprint looks like).

## Component materials

KiCad's GLB export marks **every** component material metallic. The automatic split (assembly.py):
- luminance < 0.15 -> dielectric (epoxy, black plastic, dark ceramics)
- luminance > 0.80 -> dielectric (white/ivory plastic housings, LED lenses)
- clearly coloured (saturation > 0.35) and not gold-like -> dielectric
- otherwise metal (leads, terminations, shields, gold contacts)

Surface textures added on top:
- black moulded epoxy: fine sandblasted noise on bump and roughness 0.48-0.68 (satin, not glossy)
- chip resistors: black overcoat on top, **white alumina on the sides** (switch on |normal z|)
- MLCC: grainy sintered ceramic, blotchy tone, per-part brightness variation, roughness 0.5-0.8
- terminations and leads of passives/semis: matte plated tin ~0.72 grey, roughness 0.25-0.5, micro bump
- other metal parts: light scratches and smudges

Check connectors, LEDs, crystals, inductors and switches in a close-up; fix wrong guesses with
`assembly.component_materials`.

## Micro-bevels

Real parts have no razor edges. A bevel of 10-50 µm (25 µm default, 35 µm on the board) at 40° on every
component mesh catches highlights along edges. Bevel widths must be given in the mesh's own units (the
GLB meshes are in metres under a ×1000 parent).

## Placement imprecision

Reflowed parts sit a hair rotated and shifted on their pads. Defaults per part:
rotation gauss(0, 0.7°) for 2-3 pad passives/discretes, gauss(0, 0.25°) for ICs, clamped to ±1.6°;
offset gauss(0, 25 µm) and gauss(0, 12 µm). Rotate about the body centre. Markings are parented to their
part so they move with it. Skip mechanically located parts (connectors, LEDs in light pipes, anything
the case positions) and THT parts. Apply before the fillets (pads stay where they are, the part moves).
Should be barely visible on a full-board view.

## SMD fillets: concave, not domes

Domed blobs look like failed joints. A good fillet is a **concave meniscus** from the pad's outer edge up
the terminal end face.
- Fillet axis = the pad's local axis that points away from the component centre. The body's end face along
  that axis comes from the part's bounding box.
- Height over a grid on the pad: flat `h` under the terminal, `h·(1−d)^2.4` beyond the end face
  (d = 0 at the face, 1 at the pad edge), falling off toward the pad sides.
- h = min(0.42, 0.45 × body height) for chip R/C/L, 0.22 for diodes, 0.13 for leaded ICs, 0.06 toe for pads
  hidden under QFN/DFN bodies. Random ×0.85-1.08 per pad.
- Solder material: grey (0.40, 0.40, 0.38) metallic, roughness ~0.25, slight smudge.
- **Every joint gets a lead-free tin texture**: mottled tone, satin and shiny patches, fine crystalline
  facets (small Voronoi cells, each tilting the normal a little, so it glints from any angle). Weak on
  reflowed/machine joints (smooth satin, bump ~0.07, roughness 0.17-0.30), stronger on hand joints
  (grainier, bump ~0.2, roughness 0.24-0.42, lighter tone). Uniform chrome-like solder looks fake.

## Through-hole and hand-soldered joints

- Shape: a **concave cone** from the pad ring up the lead, `r(t) = r_lead + (r_pad − r_lead)·(1 − t)^p`,
  z = h·t, p 2.0-2.6. A convex mound looks like a cap on a pot.
- Machine joints: uniform, h ~0.55 mm on the solder side, a small fillet (~0.25 mm) on the component side,
  plus a clipped lead stub.
- Hand joints (`assembly.hand_soldered`, or `assembly.tht_joint(..., hand=True)` from a hook):
  - each joint different: height 0.95-1.3 mm, exponent and small lumpy displacement vary;
  - one small defect on some joints: a frozen side lump, or the fillet slightly off-centre with a sliver
    of bare ring. Keep the joint upright (a tilted joint looks wrong). Don't carve dimples with a boolean
    sphere (it leaves artefacts);
  - satin grey, grainier tin texture than reflowed joints, with a thin amber flux film as clear coat
    (coat ~0.45, coat tint warm amber);
  - **flux = dried rosin as a real thin layer**, not a decal: an irregular puddle around the pad (wobbly
    outline, radius ≈ pad + 0.6-0.85 mm) whose thickness grades out from the joint (~60 µm pooled at the
    centre down to nothing at the rim) with noise lumps (×0.25-1.75), plus 3-5 small domed spatter droplets
    (r 0.1-0.3 mm) 1-2 mm out from the pad. Shading:
    - clear amber resin: transmission 1, IOR ~1.54, roughness ~0.04, a slight ripple bump; refraction and
      Fresnel draw the outline and highlights, so no alpha tricks;
    - colour from the film thickness (vertex attribute): nearly clear where thin → amber → brown where it
      pooled ((0.90, 0.76, 0.48) → (0.78, 0.55, 0.26) → (0.50, 0.24, 0.06) linear); a little honey colour
      scattered back where thick so the mask turns yellowish, not just darker;
    - **shadow rays see it as a light amber filter** (Light Path "Is Shadow Ray" → Transparent with the same
      colour); as a glass-like solid it would cast a dark "stain" on the mask;
    - open bottom (no glass/air interface against the mask, which hazes it); sharp edges from angle 45°.
    Values in `presets.FLUX`. It should read as a faint glossy film. Never a coloured disc.
- **No flux under reflowed SMD parts.** On a real reflowed and cleaned board it is invisible.
- Wires into pads: strip and tin the end. The bare tinned end must have **the same radius as the joint's
  neck and the same material**, or the solder-to-wire transition shows a step. Insulation ends a couple of
  millimetres above the pad. See `examples/hook_wire_to_pad.py`.

## Imperfections (all subtle; `realism.imperfections` scales them)

- **Handling wear on component surfaces** (`materials.wear`, scaled by `realism.wear`, default =
  `imperfections`), each material seeded differently so no two parts wear alike:
  - moulded epoxy and chip-resistor overcoat: a few thin straight scratches (slightly shinier) and soft
    smudges (+0.06 roughness);
  - MLCC ceramic: smudges only;
  - plated tin terminations and leads: ±8 % tone mottling, tiny pits, smudges;
  - stamped connector shells: faint rolling streaks, smudges, a few scratches, slight tone variation.

- Fingerprints on the mask as roughness change only (ring texture in a soft elliptical falloff), +0.28 roughness at most.
- Smudge: low-frequency roughness noise (+0.05 on mask, more on solder and metal).
- Dust: sparse small specks.
- Print misregistration of marks: ±0.03 mm, ±2°.
- Things that look wrong when overdone: flux discs, coloured lacquer, crumpled solder, lime-bright mask,
  visible part tilt. If in doubt, less.
