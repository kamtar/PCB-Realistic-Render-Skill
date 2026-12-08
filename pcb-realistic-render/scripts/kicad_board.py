"""Read a .kicad_pcb (KiCad 7-10) into a plain JSON description for the renderer.

No pcbnew needed: a small s-expression parser is enough for what the render uses.

    python kicad_board.py board.kicad_pcb board.json

Output keys:
  name, thickness, copper_finish, stackup{layer: {type, color, material}},
  tenting{front, back}, footprints[{ref, value, lib_id, x, y, rot, side, dnp,
  exclude_from_bom, has_model, pads[...]}], vias[{x, y, size, drill, tent_front, tent_back}]
Coordinates are KiCad millimetres (y points down). Pad x/y are absolute (footprint
rotation applied); pad 'rot' is the absolute pad angle as stored in the file.
"""
import json
import math
import os
import sys


# ---------------------------------------------------------------- s-expression parser
def parse_sexpr(text):
    i, n = 0, len(text)
    stack = [[]]
    while i < n:
        c = text[i]
        if c == '(':
            stack.append([]); i += 1
        elif c == ')':
            node = stack.pop(); stack[-1].append(node); i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j = i + 1; buf = []
            while j < n and text[j] != '"':
                if text[j] == '\\' and j + 1 < n:
                    nxt = text[j + 1]
                    buf.append({'n': '\n', 't': '\t'}.get(nxt, nxt)); j += 2
                else:
                    buf.append(text[j]); j += 1
            stack[-1].append(Str(''.join(buf))); i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()':
                j += 1
            stack[-1].append(text[i:j]); i = j
    return stack[0][0]


class Str(str):
    """quoted string token (kept apart from bare symbols)"""


def kids(node, name):
    return [x for x in node if isinstance(x, list) and x and x[0] == name]


def kid(node, name):
    k = kids(node, name)
    return k[0] if k else None


def num(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def yes(node, name, default=False):
    k = kid(node, name)
    if k is None:
        return default
    return len(k) < 2 or k[1] in ('yes', 'true')


# ---------------------------------------------------------------- board
def read_board(path):
    root = parse_sexpr(open(path, encoding='utf-8').read())
    out = dict(pcb=os.path.abspath(path), name=os.path.splitext(os.path.basename(path))[0])
    gen = kid(root, 'general')
    out['thickness'] = num(kid(gen, 'thickness')[1], 1.6) if gen is not None and kid(gen, 'thickness') else 1.6

    setup = kid(root, 'setup') or []
    stack = kid(setup, 'stackup')
    out['stackup'] = {}
    out['copper_finish'] = None
    if stack is not None:
        for lay in kids(stack, 'layer'):
            d = {}
            for key in ('type', 'color', 'material'):
                k = kid(lay, key)
                if k is not None and len(k) > 1:
                    d[key] = str(k[1])
            out['stackup'][str(lay[1])] = d
        cf = kid(stack, 'copper_finish')
        if cf is not None:
            out['copper_finish'] = str(cf[1])

    # board-level via tenting: KiCad 9+ (tenting (front yes) (back yes)); older: (tenting front back)
    ten = kid(setup, 'tenting')
    tf = tb = True
    if ten is not None:
        if any(isinstance(x, list) for x in ten[1:]):
            tf, tb = yes(ten, 'front', True), yes(ten, 'back', True)
        else:
            tf, tb = 'front' in ten[1:], 'back' in ten[1:]
    out['tenting'] = dict(front=tf, back=tb)

    fps = []
    for fp in kids(root, 'footprint'):
        at = kid(fp, 'at') or ['at', 0, 0]
        fx, fy = num(at[1]), num(at[2]); fr = num(at[3]) if len(at) > 3 else 0.0
        layer = str((kid(fp, 'layer') or ['layer', 'F.Cu'])[1])
        props = {str(p[1]): str(p[2]) for p in kids(fp, 'property') if len(p) > 2}
        ref = props.get('Reference', '')
        if not ref:  # KiCad 7: (fp_text reference "R1")
            for t in kids(fp, 'fp_text'):
                if len(t) > 2 and t[1] == 'reference':
                    ref = str(t[2])
        attr = kid(fp, 'attr') or []
        dnp = 'dnp' in attr[1:] or yes(fp, 'dnp')
        excl = 'exclude_from_bom' in attr[1:] or yes(fp, 'exclude_from_bom')
        th = math.radians(fr)
        pads = []
        for pd in kids(fp, 'pad'):
            pa = kid(pd, 'at') or ['at', 0, 0]
            px, py = num(pa[1]), num(pa[2]); pr = num(pa[3]) if len(pa) > 3 else 0.0
            sz = kid(pd, 'size') or ['size', 0, 0]
            dr = kid(pd, 'drill')
            drill = 0.0
            if dr is not None:
                vals = [num(v) for v in dr[1:] if not isinstance(v, list) and v != 'oval']
                drill = vals[0] if vals else 0.0
            lay = kid(pd, 'layers') or ['layers']
            pads.append(dict(
                pad=str(pd[1]), kind=str(pd[2]), shape=str(pd[3]),
                x=fx + px * math.cos(th) + py * math.sin(th),
                y=fy - px * math.sin(th) + py * math.cos(th),
                rot=pr, w=num(sz[1]), h=num(sz[2]), drill=drill,
                layers=[str(x) for x in lay[1:]]))
        fps.append(dict(ref=ref, value=props.get('Value', ''), lib_id=str(fp[1]), x=fx, y=fy, rot=fr,
                        side='bottom' if layer.startswith('B.') else 'top', dnp=dnp,
                        exclude_from_bom=excl, has_model=kid(fp, 'model') is not None,
                        props={k: v for k, v in props.items() if k not in ('Reference', 'Value', 'Footprint')},
                        pads=pads))
    out['footprints'] = fps

    vias = []
    for v in kids(root, 'via'):
        at = kid(v, 'at'); sz = kid(v, 'size'); dr = kid(v, 'drill')
        if at is None:
            continue
        size = num(sz[1]) if sz is not None else 0.0
        if not size:  # KiCad 9+ padstack
            ps = kid(v, 'padstack')
            lay = kid(ps, 'layer') if ps is not None else None
            if lay is not None and kid(lay, 'size') is not None:
                size = num(kid(lay, 'size')[1])
        t = kid(v, 'tenting')
        vt_f, vt_b = tf, tb
        if t is not None and any(isinstance(x, list) for x in t[1:]):
            vt_f, vt_b = yes(t, 'front', tf), yes(t, 'back', tb)
        vias.append(dict(x=num(at[1]), y=num(at[2]), size=size, drill=num(dr[1]) if dr is not None else 0.0,
                         tent_front=vt_f, tent_back=vt_b))
    out['vias'] = vias
    return out


def apply_bom_dnp(board, bom_csv, column, values):
    """mark footprints DNP from a BOM column (e.g. Assembly == DNP); returns the refs marked"""
    import csv
    vals = {v.strip().upper() for v in values}
    marked = set()
    with open(bom_csv, encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            if row.get(column, '').strip().upper() in vals:
                for r in row.get('Reference', row.get('Designator', '')).replace(';', ',').split(','):
                    marked.add(r.strip())
    for fp in board['footprints']:
        if fp['ref'] in marked:
            fp['dnp'] = True
    return sorted(marked)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    b = read_board(sys.argv[1])
    json.dump(b, open(sys.argv[2], 'w'), indent=1)
    print('footprints %d  pads %d  vias %d  finish %s  tenting %s' % (
        len(b['footprints']), sum(len(f['pads']) for f in b['footprints']), len(b['vias']),
        b['copper_finish'], b['tenting']))
