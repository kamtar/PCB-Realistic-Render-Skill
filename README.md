# PCB Realistic Render skill

An agent skill (Claude Code / Agent Skills format) that turns a KiCad board (`.kicad_pcb`) into
photorealistic Blender Cycles renders that read like a product photo of the real, assembled board:

- solder mask with traces showing through, tented vias, finish-correct pads (HASL, ENIG, OSP, ...)
- concave solder fillets, through-hole and hand-soldered joints with a thin flux rim
- resistor codes and low-contrast laser markings on ICs, pin-1 dimples, cathode bands
- slight placement imprecision, subtle fingerprints and dust (all adjustable, or off)
- soft studio lighting, several backdrops, camera presets and close-ups
- optional enclosure mesh with a numeric fit check

Mask colour, silkscreen, finish and tenting are read from the board file where KiCad stores them;
everything can be overridden in a JSON config. Board-specific extras (wires, cables, screws, ...) go
in small hook scripts instead of editing the library.

## Requirements

- KiCad 9+ (`kicad-cli pcb export glb` with solder mask and silkscreen)
- Blender 4.2+ (developed on 5.x), Cycles; GPU used when available
- Python 3.8+ for the host-side command line

## Install

Copy the `pcb-realistic-render` folder into your skills directory, e.g.

```bash
cp -R pcb-realistic-render ~/.claude/skills/
```

The agent picks it up when you ask for a realistic render of a KiCad board.

## Use without an agent

```bash
python pcb-realistic-render/scripts/pcbrender.py tools
python pcb-realistic-render/scripts/pcbrender.py prepare path/board.kicad_pcb --out render_build
python pcb-realistic-render/scripts/pcbrender.py render render_build/render.json --quick
python pcb-realistic-render/scripts/pcbrender.py render render_build/render.json
```

See `pcb-realistic-render/SKILL.md` for the workflow and `references/config.md` for every option.
