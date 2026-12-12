"""Generate a Multisim 14 design from scratch: blank sheet + parts copied from real files + auto-routed wires.

Usage (Python):
    from gen_lib import Gen
    G = Gen()                                   # loads ../library
    G.part('RES_V', 'R1', at=(180, 200), value='40k')     # 'at' = position of the part's first pin (grid 9)
    G.net('in', ['XFG1.1', 'C1.1', 'XSC1.1'])            # pins joined by wires (+ junctions)
    G.gnd('R1.2'); G.vcc('R2.1')                          # power symbols drawn next to the pin
    x = G.build(fgen=(0.5e-3, 10e3), supplies={'VCC': 12}, pots={'R5': 0})
Or from a JSON spec:  python3 -I gen_lib.py spec.json out.ms14   (see ../examples/gen_design1.json)
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from msx import *
from build_lib import Design, comp_cid, sym_item_of, fmt
import ms14
import edit_lib

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, '..', 'library')
GRID = 9
STUB = 18
TAG = re.compile(r'<Item\b((?:[^>"]|"[^"]*")*?)(/?)>|</Item>')


# ---------------------------------------------------------------- blank sheet
def _toplevel(x, a, b):
    out, d, st = [], 0, None
    for t in TAG.finditer(x, a, b):
        if t.group(0) == '</Item>':
            d -= 1
            if d == 0:
                out.append((st, t.end()))
        elif t.group(2) != '/':
            if d == 0:
                st = t.start()
            d += 1
        elif d == 0:
            out.append((t.start(), t.end()))
    return out


def _cut(x, spans):
    for s, e in sorted(spans, reverse=True):
        if x[e:e + 1] == '\n':
            e += 1
        x = x[:s] + x[e:]
    return x


def _empty_between(x, open_tag, close_tag, start=0):
    i = x.index(open_tag, start) + len(open_tag)
    j = x.index(close_tag, i)
    return x[:i] + '\n' + x[j:]


def make_blank(x):
    """Remove every part, wire, junction, net and model from a real design, keeping all sheet settings.
    Returns (blank_text, templates)."""
    T = {}
    T['junction'] = re.sub(r'<ConnectList>.*?</ConnectList>', '<ConnectList/>',
                           item(x, 'ID', re.search(r'<Item ID="(\d+)" Class="CODPinComp">\s*<CODPinComp\b[^>]*Mobility="0"', x).group(1)), flags=re.S)
    T['refdes_guid'] = re.search(r'<Item TreeInstancePath="[^"]*" TreeInstanceGuidPath="[^"]*" CiCompGUID="[^"]*" InstanceGUID="[^"]*"[^>]*/>', x).group(0)
    m = re.search(r'RefDes="&amp;ASC!0!0!0[^!]*!0([^!]*)!01!0([^!]*)!0"', x)
    T['refdes_parts'] = (m.group(1), m.group(2))
    circuit = re.search(r'<Item CiID="(\d+)" Class="CiCircuit">', x).group(1)
    T['circuit'] = circuit
    # 1. drawing objects of the main sheet
    rc = x.index('<ReferencedComponents>\n')
    o1 = x.rindex('</Objects>\n', 0, rc)
    o0 = x.rindex('<CODComposite', 0, o1)
    o0 = x.index('<Objects>', o0) + len('<Objects>')
    kill = []
    for s, e in _toplevel(x, o0, o1):
        cls = re.match(r'<Item[^>]*Class="(\w+)"', x[s:e]).group(1)
        if cls in ('CIITLinkComp', 'CODPinComp', 'CODNodeTextComp') or cls.endswith('SymbolComp'):
            kill.append((s, e))
    x = _cut(x, kill)
    x = _empty_between(x, '<ReferencedComponents>', '</ReferencedComponents>\n</CODComposite>\n</Components>')
    # 2. circuit level
    e0 = x.index('<Elements>')
    e1 = x.index('</Elements>', e0)
    kill = []
    for s, e in _toplevel(x, e0, e1):
        cls = re.match(r'<Item[^>]*Class="(\w+)"', x[s:e]).group(1)
        if cls in ('CiComponent', 'CiPort', 'CiNode', 'CiModel'):
            kill.append((s, e))
    x = _cut(x, kill)
    cs, ce = item_span(x, 'CiID', circuit)
    cb = x[cs:ce]
    for lst in ('Models', 'Nodes', 'Components'):
        cb = re.sub(r'<%s>.*?</%s>|<%s/>' % (lst, lst, lst), '<%s>\n</%s>' % (lst, lst), cb, count=1, flags=re.S)
    x = x[:cs] + cb + x[ce:]
    # 3. book-keeping tables
    x = _fix_items_wrapper(x, 'NetLabels')
    x = _fix_items_wrapper(x, 'ComponentPins')
    x = _empty_between(x, '<CIRToInfoMap>', '</CIRToInfoMap>')
    x = _empty_between(x, '<RefDesPrefixUsageMap>', '</RefDesPrefixUsageMap>')
    x = _empty_between(x, '<RefDesGUIDsForSave>', '</RefDesGUIDsForSave>')
    # net property map: keep only the global nets 0 / VCC / VEE
    h0 = x.index('<CNetPropertyHandler')
    i = x.index('<MapData>', h0) + len('<MapData>')
    j = x.index('</MapData>\n</CDataElementMap>\n</CNetPropertyHandler>', h0)
    keep = ''.join(m.group(0) for m in re.finditer(r'<Element Key="&amp;ASC(?:0|VCC|VEE)">.*?</CDataElement>\n</Element>\n', x[i:j], re.S))
    x = x[:i] + '\n' + keep + x[j:]
    return x, T


def _fix_items_wrapper(x, tag):
    """<tag><Item TreeInstanceProxy=..><Items> ... </Items></Item></tag>  ->  keep wrapper, empty Items."""
    a = x.index('<%s>' % tag)
    i = x.index('<Items>', a) + len('<Items>')
    j = x.index('</Items>\n</Item>\n</%s>' % tag, a)
    return x[:i] + '\n' + x[j:]


# ---------------------------------------------------------------- generator
def _crosses(s1, s2):
    """True if a horizontal and a vertical segment cross strictly inside both."""
    for h, v in ((s1, s2), (s2, s1)):
        (hx0, hy0), (hx1, hy1) = h
        (vx0, vy0), (vx1, vy1) = v
        if hy0 == hy1 and vx0 == vx1 and min(hx0, hx1) < vx0 < max(hx0, hx1) and min(vy0, vy1) < hy0 < max(vy0, vy1):
            return True
    return False


class Part:
    pass


class Gen(Design):
    def __init__(self, lib=LIB, base='exp1_design1'):
        self.lib = json.load(open(os.path.join(lib, 'parts.json'), encoding='utf-8'))
        self.donors = {}
        for f in os.listdir(lib):
            if f.endswith('.ms14'):
                self.donors[f[:-5]] = ms14.ms14_to_xml(open(os.path.join(lib, f), 'rb').read()).decode('utf-8')
        blank, T = make_blank(self.donors[base])
        super().__init__(blank, list(self.donors.values()))
        self.T = T
        self.refdes_parts = T['refdes_parts']
        self.refdes_guid_tmpl = T['refdes_guid']
        self.node_tmpl = {}
        for kind, (donor, name) in {'signal': (base, None), 'VCC': (base, 'VCC'), '0': (base, '0'), 'VEE': ('exp1_design3', 'VEE')}.items():
            dx = self.donors[donor]
            if name is None:
                m = [mm for mm in re.finditer(r'<Item CiID="(\d+)" Class="CiNode">\s*<CiNode[^>]*LocalName="&amp;ASC(\d+)"', dx)][0]
            else:
                m = re.search(r'<Item CiID="(\d+)" Class="CiNode">\s*<CiNode[^>]*LocalName="&amp;ASC%s"' % re.escape(name), dx)
            nb = item(dx, 'CiID', m.group(1))
            nb = re.sub(r'\bCircuit="\d+"', 'Circuit="%s"' % self.circuit, nb)
            self.node_tmpl[kind] = (m.group(1), nb)
        self.parts = {}
        self.order = []
        self.nets = []          # (name, [pinrefs])
        self.power = []         # (kind, pinref)
        self.counter = {}
        self.segs = []
        self.jpts = []

    # ----- placement -----
    def part(self, ptype, name, at, value=None, pin=None):
        """Place part `ptype` so that its pin `pin` (default: first pin) lands on `at`."""
        d = self.lib[ptype]
        src = self.donors[d['donor']]
        sb = item(src, 'ID', sym_item_of(src, comp_cid(src, d['comp'])))
        pins = {}
        for pn, _, p in pins_of_symbol(sb):
            pins.setdefault(pn, p)
        ref = pin or d['pins'][0]
        delta = (at[0] - pins[ref][0], at[1] - pins[ref][1])
        assert all(v % GRID == 0 for v in at), ('not on grid', name, at)
        shown = name + d.get('section', '') if 'prefix' in d else None
        c = self.clone(src, d['comp'], name, delta=delta, src_tag=d['donor'], sym_text=shown)
        c.src_refdes_key = d.get('refdes', d['comp'])
        P = Part()
        P.name, P.type, P.c, P.d = name, ptype, c, d
        if value is not None:
            self._set_value(c, d.get('value'), value)
        self.parts[name] = P
        self.order.append(name)
        return P

    def _set_value(self, c, old, new):
        enc = lambda v: v.replace('u', '_uc100b5')
        n = 0
        for attrname in ('cblk', 'sblk'):
            b = getattr(c, attrname)
            n += b.count('&amp;ASC%s"' % old)
            b = b.replace('&amp;ASC%s"' % old, '&amp;ASC%s"' % new)
            b = re.sub(r'&amp;UNI%s(?=_uc103a9|F)' % re.escape(enc(old)), lambda m: '&amp;UNI' + enc(new), b)
            setattr(c, attrname, b)
        assert n, ('value not found', c.name, old)

    def pinpos(self, ref):
        name, pn = ref.rsplit('.', 1)
        return self.pins(self.parts[name].c)[pn][1]

    def pindir(self, ref):
        """Outward direction of a pin. Two-pin parts: away from the other pin. Others: nearest side of the border box."""
        name, pn = ref.rsplit('.', 1)
        P = self.parts[name]
        px, py = self.pinpos(ref)
        pins = self.pins(P.c)
        if len(pins) == 2 and not name.startswith('X'):
            ox, oy = [v[1] for k, v in pins.items() if k != pn][0]
            dx, dy = px - ox, py - oy
            return ((1 if dx > 0 else -1), 0) if abs(dx) >= abs(dy) else (0, (1 if dy > 0 else -1))
        x0, y0, x1, y1 = bbox_of_symbol(P.c.sblk)
        cands = [(px - x0, (-1, 0)), (x1 - px, (1, 0)), (py - y0, (0, -1)), (y1 - py, (0, 1))]
        return min(cands)[1]

    # ----- obstacle model for routing -----
    def _obstacles(self):
        boxes, pts = [], []
        for name, P in self.parts.items():
            boxes.append(bbox_of_symbol(P.c.sblk))
            for pn, (cid, p) in self.pins(P.c).items():
                pts.append((p[0], p[1]))
        return boxes, pts

    def _score(self, path, ends, boxes_pts=None):
        boxes, pts = boxes_pts or self._obstacles()
        segs = list(zip(path, path[1:]))
        sc = 0
        for (ax, ay), (bx, by) in segs:
            lo_x, hi_x, lo_y, hi_y = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
            for x0, y0, x1, y1 in boxes:          # crossing a part body
                if lo_x < x1 - 1 and hi_x > x0 + 1 and lo_y < y1 - 1 and hi_y > y0 + 1:
                    sc += 100
            for p in pts + [j for j in self.jpts]:  # running over a foreign pin or junction
                if p in ends:
                    continue
                if lo_x <= p[0] <= hi_x and lo_y <= p[1] <= hi_y:
                    sc += 1000
            for (cx, cy), (dx, dy) in self.segs:     # lying on top of an existing wire
                if ax == bx == cx == dx and min(ay, by) < max(cy, dy) and max(ay, by) > min(cy, dy):
                    sc += 500
                if ay == by == cy == dy and min(ax, bx) < max(cx, dx) and max(ax, bx) > min(cx, dx):
                    sc += 500
                if _crosses(((ax, ay), (bx, by)), ((cx, cy), (dx, dy))):
                    sc += 30                                # plain crossing: allowed, avoided when cheap
            sc += (hi_x - lo_x + hi_y - lo_y) / 1000.0
        return sc

    # ----- connections (recorded, drawn in build) -----
    def net(self, name, pins):
        self.nets.append((name, list(pins)))

    def gnd(self, *refs):
        self.power += [('GND', r) for r in refs]

    def vcc(self, *refs):
        self.power += [('VCC', r) for r in refs]

    def vee(self, *refs):
        self.power += [('VEE', r) for r in refs]

    # ----- drawing helpers -----
    def new_junction(self, pos):
        jid = self.ids.new()
        tj = re.match(r'<Item ID="(\d+)"', self.T['junction']).group(1)
        b = remap_ids(self.T['junction'], {tj: jid})
        b = re.sub(r'CenterX="[^"]*" CenterY="[^"]*"', 'CenterX="%s" CenterY="%s"' % (fmt(pos[0]), fmt(pos[1])), b, count=1)
        self.add_objects(b + '\n')
        self.stubs.append((jid, 'CODPinComp'))
        return jid

    def new_net(self, name, kind='signal'):
        tid, nb = self.node_tmpl[kind]
        nid = self.ids.new()
        nb = remap_ids(nb, {tid: nid})
        nb = set_attr_first(nb, 'CiNode', 'LocalName', '&amp;ASC' + name)
        nb = re.sub(r'<Ports>.*?</Ports>', '<Ports/>', nb, flags=re.S)
        net = {'name': name, 'node': nid, 'nodetext': self.ids.new(), 'links': [], 'textpos': None, 'new': True, 'nblk': nb}
        self.new_nets.append(net)
        if name not in ('VCC', '0', 'VEE'):
            blob = new_guid().strip('{}').replace('-', '')
            s = ('<Element Key="&amp;ASC%s">\n<CDataElement Class="CDataElement" Type="6" Data="0">\n<CDataElementMap Class="CDataElementMap">\n'
                 '<MapData>\n<Element Key="&amp;ASCNI_EWB_NET_GUID">\n<CDataElement Class="CDataElement" Type="7" Data="16" BlobData="%s"/>\n'
                 '</Element>\n</MapData>\n</CDataElementMap>\n</CDataElement>\n</Element>\n') % (name, blob)
            self.insert_before('</MapData>\n</CDataElementMap>\n</CNetPropertyHandler>', s)
        return net

    @staticmethod
    def _clean(pts):
        out = []
        for p in pts:
            p = (int(p[0]), int(p[1]))
            if out and out[-1] == p:
                continue
            out.append(p)
        changed = True
        while changed:
            changed = False
            for i in range(1, len(out) - 1):
                a, b, c = out[i - 1], out[i], out[i + 1]
                if (a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1]):
                    del out[i]
                    changed = True
                    break
        return out

    def route(self, a, da, b, db):
        """Orthogonal path a -> b leaving a along da and entering b against db, choosing among L/Z shapes
        (with stubs extended 2-8 grid steps) the one that avoids part bodies, foreign pins, junctions
        and existing wires."""
        boxes_pts = self._obstacles()
        ends = {tuple(a), tuple(b)}
        best = None
        for ka in ((2, 4, 6, 8) if da else (0,)):
            a2 = (a[0] + ka * GRID * da[0], a[1] + ka * GRID * da[1]) if da else a
            for kb in ((2, 4, 6, 8) if db else (0,)):
                b2 = (b[0] + kb * GRID * db[0], b[1] + kb * GRID * db[1]) if db else b
                xs = set([a2[0], b2[0], (a2[0] + b2[0]) // 2 // GRID * GRID] + [a2[0] + k * GRID * sg for k in (3, 6, 12) for sg in (-1, 1)])
                ys = set([a2[1], b2[1], (a2[1] + b2[1]) // 2 // GRID * GRID] + [a2[1] + k * GRID * sg for k in (3, 6, 12) for sg in (-1, 1)])
                cands = [[(b2[0], a2[1])], [(a2[0], b2[1])]]
                cands += [[(mx, a2[1]), (mx, b2[1])] for mx in xs] + [[(a2[0], my), (b2[0], my)] for my in ys]
                for mid in cands:
                    path = self._clean([a, a2] + mid + [b2, b])
                    if any(p[0] != q[0] and p[1] != q[1] for p, q in zip(path, path[1:])):
                        continue
                    sc = self._score(path, ends, boxes_pts) + (ka + kb) * 0.001
                    if best is None or sc < best[0]:
                        best = (sc, path)
        path = best[1]
        self.segs += list(zip(path, path[1:]))
        return path

    def _place_free(self, ptype, name, at, d, kind):
        """Place a power symbol at `at`, or the nearest spot that does not overlap another part."""
        others = [bbox_of_symbol(Q.c.sblk) for Q in self.parts.values()]
        away = 1 if kind in ('GND', 'VEE') else -1          # GND/VEE hang below their pin, VCC stands above
        tries = [(0, 0)] + [(dx, dy * away) for dy in (0, 18, 36) for dx in (-27, 27, -54, 54, -81, 81)]
        for dx, dy in tries:
            pos = (at[0] + dx, at[1] + dy)
            P = self.part(ptype, name, pos)
            b = bbox_of_symbol(P.c.sblk)
            hit = any(b[0] < o[2] + 4 and b[2] > o[0] - 4 and b[1] < o[3] + 4 and b[3] > o[1] - 4 for o in others)
            if not hit:
                return P
            self.pending.remove(P.c)                        # undo and try the next spot
            del self.parts[name]
            self.order.pop()
        return self.part(ptype, name, at)

    def _end(self, ref):
        name, pn = ref.rsplit('.', 1)
        return ('pin', self.parts[name].c, pn)

    # ----- build -----
    def build(self, fgen=None, supplies=None, pots=None):
        # power symbols
        cnt = {}
        for kind, ref in self.power:
            p, d = self.pinpos(ref), self.pindir(ref)
            q = (p[0] + STUB * d[0], p[1] + STUB * d[1])
            ptype = {'GND': 'GND', 'VCC': 'VCC', 'VEE': 'VEE'}[kind]
            if kind in ('GND', 'VEE'):
                at = (q[0], q[1] + STUB) if d != (0, -1) else (q[0] + 3 * GRID, q[1])
                if d == (0, -1):
                    at = (at[0], at[1] + STUB)
            else:
                at = (q[0], q[1] - STUB) if d != (0, 1) else (q[0] + 3 * GRID, q[1])
                if d == (0, 1):
                    at = (at[0], at[1] - STUB)
            cnt[kind] = cnt.get(kind, 0) + 1
            pname = '_%s%d' % (kind, cnt[kind])
            P = self._place_free(ptype, {'GND': '0', 'VCC': 'VCC', 'VEE': 'VEE'}[kind], at, d, kind)
            self.parts[pname] = self.parts.pop(P.name)
            self.order[-1] = pname
            net = self.new_net({'GND': '0', 'VCC': 'VCC', 'VEE': 'VEE'}[kind], {'GND': '0', 'VCC': 'VCC', 'VEE': 'VEE'}[kind])
            at = self.pins(P.c)[P.d['pins'][0]][1]
            at = (int(at[0]), int(at[1]))
            self.wire(self.route(p, d, at, None), self._end(ref), ('pin', P.c, P.d['pins'][0]), net)
        nodes = {}
        n = 0
        for name, pins in self.nets:
            n += 1
            net = self.new_net(str(n))
            nodes[name] = str(n)
            pts = [(r, self.pinpos(r), self.pindir(r)) for r in pins]
            # chain order: nearest neighbour from the left-most pin
            pts.sort(key=lambda t: (t[1][0], t[1][1]))
            chain = [pts.pop(0)]
            while pts:
                last = chain[-1][1]
                k = min(range(len(pts)), key=lambda i: abs(pts[i][1][0] - last[0]) + abs(pts[i][1][1] - last[1]))
                chain.append(pts.pop(k))
            if len(chain) == 2:
                (r1, p1, d1), (r2, p2, d2) = chain
                self.wire(self.route(p1, d1, p2, d2), self._end(r1), self._end(r2), net)
                continue
            # interior pins get a junction on their stub; ends connect straight to the neighbouring junction
            js = {}
            for i, (r, p, d) in enumerate(chain):
                if 0 < i < len(chain) - 1:
                    jp = (p[0] + STUB * d[0], p[1] + STUB * d[1])
                    js[i] = (self.new_junction(jp), jp)
                    self.wire([p, jp], self._end(r), ('junc', js[i][0]), net)
                    self.segs.append((p, jp))
            for i in js:
                self.jpts.append(js[i][1])
            for i in range(len(chain) - 1):
                r1, p1, d1 = chain[i]
                r2, p2, d2 = chain[i + 1]
                if i in js:
                    a_end, a_pt, a_dir = ('junc', js[i][0]), js[i][1], None
                else:
                    a_end, a_pt, a_dir = self._end(r1), p1, d1
                if i + 1 in js:
                    b_end, b_pt, b_dir = ('junc', js[i + 1][0]), js[i + 1][1], None
                else:
                    b_end, b_pt, b_dir = self._end(r2), p2, d2
                self.wire(self.route(a_pt, a_dir, b_pt, b_dir), a_end, b_end, net)
        # commit parts
        for name in self.order:
            P = self.parts[name]
            d = P.d
            if 'prefix' in d:
                num = int(re.search(r'(\d+)$', P.name).group(1))
                self.commit(P.c, P.name + d.get('section', ''), d.get('section'), d['prefix'], num)
            else:
                self.commit(P.c)
        self.finish_nets()
        assert not self.pending, [c.name for c in self.pending]
        x = self.x
        for supply, volts in (supplies or {}).items():
            x = set_supply(x, supply, volts)
        for name, pct in (pots or {}).items():
            x = edit_lib.set_pot(x, name, pct)
        if fgen:
            E = edit_lib.Edit.__new__(edit_lib.Edit)
            E.x = x
            E.set_fgen(*fgen)
            x = E.x
        self.x = x
        self.node_names = nodes
        return x


def set_supply(x, name, volts):
    """Set the voltage of every VCC / VEE symbol (all symbols of one supply must agree)."""
    v = '%g' % volts
    for m in list(re.finditer(r'<Item CiID="(\d+)" Class="CiComponent">\s*<CiComponent Class="CiComponent" LocalName="&amp;ASC%s"' % name, x)):
        cid = m.group(1)
        s, e = item_span(x, 'CiID', cid)
        b = re.sub(r'<Item Value="&amp;ASC-?[\d.]+"/>', '<Item Value="&amp;ASC%s"/>' % v, x[s:e], count=1)
        x = x[:s] + b + x[e:]
        sid = sym_item_of(x, cid)
        s, e = item_span(x, 'ID', sid)
        b = re.sub(r'Output="&amp;ASC-?[\d.]+V"', 'Output="&amp;ASC%sV"' % v, x[s:e], count=1)
        x = x[:s] + b + x[e:]
    return x


def build_from_spec(spec):
    G = Gen()
    for p in spec['parts']:
        G.part(p['type'], p['name'], tuple(p['at']), value=p.get('value'), pin=p.get('pin'))
    for name, pins in spec.get('nets', {}).items():
        G.net(name, pins)
    G.gnd(*spec.get('gnd', []))
    G.vcc(*spec.get('vcc', []))
    G.vee(*spec.get('vee', []))
    x = G.build(fgen=tuple(spec['fgen']) if spec.get('fgen') else None, supplies=spec.get('supplies'), pots=spec.get('pots'))
    return x, G


if __name__ == '__main__':
    spec = json.load(open(sys.argv[1], encoding='utf-8'))
    x, G = build_from_spec(spec)
    out = sys.argv[2]
    if out.endswith('.xml'):
        open(out, 'w', encoding='utf-8', newline='').write(x)
    else:
        open(out, 'wb').write(ms14.xml_to_ms14(x.encode('utf-8')))
    print('nets:', G.node_names)
