#!/usr/bin/env python3
"""Photorealistic KiCad board renders with Blender Cycles - host-side command line.

  python pcbrender.py tools                                  # where are kicad-cli and Blender?
  python pcbrender.py prepare BOARD.kicad_pcb --out DIR       # GLB + board.json + render.json (template, kept if present)
        [--bom BOM.csv --dnp-column Assembly --dnp-values DNP,NF]
  python pcbrender.py render DIR/render.json [--view NAME ...] [--quick | --res N --samples N] [--save-blend]
  python pcbrender.py fitcheck DIR/render.json [--clearance 0.3]
  python pcbrender.py probe DIR/render.json --at KX,KY | --ref U1 | --list "ViaTents*"
  python pcbrender.py crop IMAGE --box X0,Y0,X1,Y1 [--scale 2]  # writes IMAGE_crop_NNN.png (new name every time)
  python pcbrender.py modelcheck DIR/render.json [--ref U3]   # 3D models whose leads miss their pads
  python pcbrender.py post IMAGE [--out OUT.png]              # photo finish (glow, vignette, grain) on a PNG
  python pcbrender.py stop DIR                                # kill Blender processes working on DIR

'render' re-exports the GLB first when the .kicad_pcb is newer than it, so the render always shows the
current board. Env overrides: KICAD_CLI, BLENDER.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kicad_board  # noqa: E402

GLB_FLAGS = ["--subst-models", "--include-tracks", "--include-pads", "--include-zones",
             "--include-silkscreen", "--include-soldermask"]


# ---------------------------------------------------------------- tool discovery
def _newest(paths):
    paths = [p for p in paths if os.path.isfile(p)]
    return sorted(paths)[-1] if paths else None


def find_kicad_cli():
    return os.environ.get("KICAD_CLI") or shutil.which("kicad-cli") or _newest(
        glob.glob(r"C:\Program Files\KiCad\*\bin\kicad-cli.exe")
        + ["/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli", "/usr/bin/kicad-cli", "/usr/local/bin/kicad-cli"]
        + glob.glob("/Applications/KiCad*/KiCad.app/Contents/MacOS/kicad-cli"))


def find_blender():
    return os.environ.get("BLENDER") or shutil.which("blender") or _newest(
        glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe")
        + ["/Applications/Blender.app/Contents/MacOS/Blender", "/usr/bin/blender", "/snap/bin/blender", "/usr/local/bin/blender"])


def need(path, what):
    if not path:
        sys.exit("%s not found: put it on PATH or set %s" % (what, "KICAD_CLI" if "kicad" in what else "BLENDER"))
    return path


# ---------------------------------------------------------------- prepare
def default_config(info):
    return {
        "board_json": "board.json", "glb": "board.glb", "build_dir": ".", "out_dir": "renders",
        "board": {"mask": "auto", "mask_bottom": "same", "silk": "auto", "finish": "auto",
                  "substrate": "fr4", "tented_vias": "auto", "copper_raster_px": 4096,
                  "hasl_caps": True, "bare_pads": []},
        "assembly": {"populate": True, "dnp": [], "fit": [], "solder_fillets": True, "placement_jitter": 1.0,
                     "hand_soldered": [], "component_materials": {},
                     "markings": {"enabled": True, "resistor_codes": True, "auto": "value", "date_code": "2547", "parts": {}}},
        "realism": {"imperfections": 1.0, "fingerprints": 2, "bevel_um": 25},
        "board_transform": {"translate": [0, 0, 0], "rotate_deg": [0, 0, 0]},
        "enclosure": {"parts": []},
        "hooks": [],
        "scene": {"background": "wood_dark", "lighting": "soft_studio"},
        "views": {"persp": {"preset": "oblique"}, "top": {"preset": "top"}},
        "render": {"res": 2000, "aspect": 1.25, "samples": 160, "fstop": 8, "device": "auto", "denoise": True},
    }


def prepare(pcb, out, bom=None, dnp_column="Assembly", dnp_values=("DNP",), quiet=False):
    pcb = os.path.abspath(pcb); out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    kc = need(find_kicad_cli(), "kicad-cli")
    glb = os.path.join(out, "board.glb")
    cmd = [kc, "pcb", "export", "glb", "-f"] + GLB_FLAGS + ["-o", glb, pcb]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("kicad-cli failed (KiCad 9+ needed for --include-soldermask/--include-silkscreen):\n" + r.stdout + r.stderr)
    info = kicad_board.read_board(pcb)
    if bom:
        marked = kicad_board.apply_bom_dnp(info, bom, dnp_column, dnp_values)
        info["bom_dnp"] = marked
    json.dump(info, open(os.path.join(out, "board.json"), "w"), indent=1)
    cfgp = os.path.join(out, "render.json")
    if not os.path.exists(cfgp):
        json.dump(default_config(info), open(cfgp, "w"), indent=2)
        print("wrote", cfgp)
    if not quiet:
        st = info["stackup"]
        print("board: %d footprints (%d DNP), %d vias, thickness %.2f mm" % (
            len(info["footprints"]), sum(f["dnp"] for f in info["footprints"]), len(info["vias"]), info["thickness"]))
        print("from the board file: finish=%s  F.Mask colour=%s  F.SilkS colour=%s  tenting=%s" % (
            info["copper_finish"], st.get("F.Mask", {}).get("color"), st.get("F.SilkS", {}).get("color"), info["tenting"]))
    return cfgp


def refresh_if_stale(cfgp):
    cfg = json.load(open(cfgp, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(cfgp))
    bj = os.path.join(base, cfg.get("board_json", "board.json"))
    glb = os.path.join(base, cfg.get("glb", "board.glb"))
    info = json.load(open(bj, encoding="utf-8"))
    pcb = info["pcb"]
    if os.path.exists(pcb) and (not os.path.exists(glb) or os.path.getmtime(pcb) > os.path.getmtime(glb)):
        print("board changed since last export: re-exporting")
        prepare(pcb, base, quiet=True)
        if info.get("bom_dnp"):   # keep BOM-derived DNP marks
            new = json.load(open(bj, encoding="utf-8"))
            for f in new["footprints"]:
                if f["ref"] in info["bom_dnp"]:
                    f["dnp"] = True
            new["bom_dnp"] = info["bom_dnp"]
            json.dump(new, open(bj, "w"), indent=1)


# ---------------------------------------------------------------- blender runs
def blender(args, stream=True):
    b = need(find_blender(), "Blender")
    cmd = [b, "-b", "--factory-startup", "-P", os.path.join(HERE, "blender", "main.py"), "--"] + args
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    keep = ("[pcbrender]", "Error", "Traceback", "File \"", "PROBE", "OBJ", "==", "  ", "hole", "headroom",
            "overlaps", "enclosure", "board+parts", "SystemExit", "Saved")
    for line in p.stdout:
        if stream and (line.startswith(keep) or "rror" in line):
            sys.stdout.write(line); sys.stdout.flush()
    return p.wait()


def stop(folder):
    """kill Blender processes whose command line mentions folder (a run must be stopped before editing scripts)"""
    folder = os.path.abspath(folder).lower()
    n = 0
    try:
        if os.name == "nt":
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-CimInstance Win32_Process -Filter \"Name like 'blender%'\" | "
                                  "ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }"],
                                 capture_output=True, text=True).stdout
        else:
            out = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and "blender" in parts[1].lower() and folder.replace("\\", "/") in parts[1].lower().replace("\\", "/"):
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/PID", parts[0]], capture_output=True)
                else:
                    os.kill(int(parts[0]), 9)
                n += 1
    except Exception as e:  # noqa: BLE001
        print("stop:", e)
    print("stopped", n, "Blender process(es)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tools")
    p = sub.add_parser("prepare"); p.add_argument("pcb"); p.add_argument("--out", default="render_build")
    p.add_argument("--bom"); p.add_argument("--dnp-column", default="Assembly"); p.add_argument("--dnp-values", default="DNP")
    r = sub.add_parser("render"); r.add_argument("config"); r.add_argument("--view", action="append")
    r.add_argument("--res", type=int); r.add_argument("--samples", type=int); r.add_argument("--out")
    r.add_argument("--quick", action="store_true", help="900 px, 48 spp: for iterating on close-ups")
    r.add_argument("--save-blend", action="store_true"); r.add_argument("--no-refresh", action="store_true")
    f = sub.add_parser("fitcheck"); f.add_argument("config"); f.add_argument("--clearance", type=float, default=0.3)
    pr = sub.add_parser("probe"); pr.add_argument("config")
    pr.add_argument("--at", action="append"); pr.add_argument("--ref", action="append"); pr.add_argument("--list", action="append")
    c = sub.add_parser("crop"); c.add_argument("image"); c.add_argument("--box", required=True); c.add_argument("--scale", type=int, default=1)
    po = sub.add_parser("post"); po.add_argument("image"); po.add_argument("--out")
    mc = sub.add_parser("modelcheck"); mc.add_argument("config"); mc.add_argument("--ref", action="append")
    s = sub.add_parser("stop"); s.add_argument("folder")
    a = ap.parse_args()

    if a.cmd == "tools":
        print("kicad-cli:", find_kicad_cli()); print("blender:  ", find_blender())
    elif a.cmd == "prepare":
        prepare(a.pcb, a.out, a.bom, a.dnp_column, a.dnp_values.split(","))
    elif a.cmd == "render":
        cfgp = os.path.abspath(a.config)
        if not a.no_refresh:
            refresh_if_stale(cfgp)
        args = ["render", "--config", cfgp]
        for v in a.view or []:
            args += ["--view", v]
        res, spp = (a.res or 900, a.samples or 48) if a.quick else (a.res, a.samples)
        if res:
            args += ["--res", str(res)]
        if spp:
            args += ["--samples", str(spp)]
        if a.out:
            args += ["--out", os.path.abspath(a.out)]   # Blender resolves relative paths against its own cwd
        if a.save_blend:
            args += ["--save-blend"]
        sys.exit(blender(args))
    elif a.cmd == "fitcheck":
        sys.exit(blender(["fitcheck", "--config", os.path.abspath(a.config), "--clearance", str(a.clearance)]))
    elif a.cmd == "probe":
        args = ["probe", "--config", os.path.abspath(a.config)]
        for k in ("at", "ref", "list"):
            for v in getattr(a, k) or []:
                args += ["--" + k, v]
        sys.exit(blender(args))
    elif a.cmd == "crop":
        img = os.path.abspath(a.image); stem = os.path.splitext(img)[0]
        i = 1
        while os.path.exists("%s_crop_%03d.png" % (stem, i)):
            i += 1
        out = "%s_crop_%03d.png" % (stem, i)
        rc = blender(["crop", "--image", img, "--box", a.box, "--out", out, "--scale", str(a.scale)])
        print(out)
        sys.exit(rc)
    elif a.cmd == "post":
        img = os.path.abspath(a.image)
        out = os.path.abspath(a.out) if a.out else os.path.splitext(img)[0] + "_post.png"
        rc = blender(["post", "--image", img, "--out", out])
        print(out)
        sys.exit(rc)
    elif a.cmd == "modelcheck":
        args = ["modelcheck", "--config", os.path.abspath(a.config)]
        for r in a.ref or []:
            args += ["--ref", r]
        sys.exit(blender(args))
    elif a.cmd == "stop":
        stop(a.folder)


if __name__ == "__main__":
    main()
