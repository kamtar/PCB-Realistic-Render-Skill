# Part markings

Unmarked black parts are the fastest giveaway of a CAD render. Marked parts with clean bright text are
the second fastest.

## Sources of text, best first

1. The user: a photo of the actual parts, or the marking codes they know.
2. The part's datasheet "package marking" section (top-mark code, line layout, pin-1 indicator).
3. A photo of the same package from the same maker.
4. Automatic (`markings.auto = "value"`): the Value field shortened to fit, plus a date code. Fine for
   wide views; replace with real codes for close-ups.

Small parts often carry only a short code (2-4 characters) instead of the part number. 0402 and smaller
passives and most MLCCs are unmarked.

## Resistor codes (automatic, from Value)

- 3-digit code for E24-style values (`4k7` -> `472`, `10k` -> `103`, `47` -> `470`).
- 4-digit code when 3 significant digits are needed or the value states 1 % (`20k 1%` -> `2002`, `4.99k` -> `4991`).
- `R` as decimal point below 10 Ω (`2R2`), `R050` below 1 Ω, `0` for zero-ohm links.
- Screen-printed, and it shows: greyish off-white ink (not bright white), matte, **patchy and grainy with
  pinholes**, letters partly thin or broken. A clean solid white code looks like a sticker.
- **Narrow plain font** (DIN-like or a condensed sans, not bold), digits ~40 % of the body width
  (font size ≈ 0.56 × body width for 3 digits, 0.48 for 4), slight letter spacing (~1.08), along the long axis.

## Laser marks

- **Low contrast.** Laser marking on black epoxy is a slightly lighter, matte grey (≈0.10 linear on
  ≈0.03-0.05 epoxy), roughness ~0.95 against the satin body. It shows mostly through the matte/satin
  difference and changes with viewing angle. Bright grey text looks fake.
- Patchy coverage and speckle (the same worn-print shader as the silk), per-part random offset.
- Monospace font (laser markers use simple stroke/mono fonts).
- **Text follows the footprint rotation**, never the body's longer axis (square packages would turn 90°).
  Add `text_rot` per part when the library footprint's zero orientation differs from the marking.

## Layouts (`markings.parts.<REF>.layout`)

Copy the real layout when known. Generic patterns that cover most packages:
- `center`: lines centred on the body (SOT, SOIC, small parts).
- `left_block`: lines left-aligned starting ~17 % in from the left edge, font ≈ body/7.5, line pitch
  1.15 × size; optional generic logo glyph top-right (`logo`) and a circled "e3" after line 2 (`e3`,
  lead-free mark). Typical of QFN/QFP microcontrollers.
- `logo_left`: a generic glyph on the left, two lines to its right (second line ~0.9 size), text block
  shifted away from the pin side. Typical of power MOSFETs in DFN/SO-8.
- Diodes: short code beside the cathode end. **No added cathode band by default**: most KiCad diode models
  already carry one in their texture, and a second band (or one floating past the body) looks wrong. Add
  one (`markings.diode_bands`, or `"band": true` per part, at pad 1 = cathode) only where a close-up shows
  the model has none.

**Check what the 3D model already shows before adding any marking**: render one close-up of each package
type and fill in only what's missing (band, pin-1 dot, text). Measure a part's body from the **faces** that
use the body material, not from whole meshes: leads often share a mesh with the body, and a whole-mesh box
runs out over them, so marks end up off-centre, oversized, or hanging in the air.

Use a **generic glyph**, not a real manufacturer logo.

## Pin 1

- Moulded packages: a round dimple (dark, glossy) in the pin-1 corner, radius ≈ 0.075 × body + 0.02 mm.
- Many library 3D models already have one - set `"pin1": false` for those, or there will be two.
- Large power packages often use a bigger, more visible dimple.

## Practical

- Marks are parented to their part (they follow placement jitter). Probe with `--list "mark_U3*"` if a
  mark seems missing - stale transforms put marks at the origin.
- Text objects sit ~3 µm above the body; zoomed-in renders at grazing angles may need 5 µm.
