"""Compare the electrical connectivity of two designs (ignores layout, IDs and net numbers).
usage: python3 -I compare_nets.py a.xml b.xml [--swap R2]   (--swap: treat a 2-pin part as reversed in b)"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from msx import *


def groups(x, swap=()):
    port = {}
    for m in re.finditer(r'<Item CiID="(\d+)" Class="CiPort">\s*<CiPort\b[^>]*>', x):
        t = m.group(0)
        port[m.group(1)] = (attr(t, 'Component'), html_un(attr(t, 'LocalName')))
    comp = {}
    for m in re.finditer(r'<Item CiID="(\d+)" Class="CiComponent">\s*<CiComponent Class="CiComponent" LocalName="([^"]*)"', x):
        comp[m.group(1)] = html_un(m.group(2))
    out = {}
    for m in re.finditer(r'<Item CiID="(\d+)" Class="CiNode">\s*<CiNode[^>]*LocalName="([^"]*)"', x):
        name = html_un(m.group(2))
        b = item(x, 'CiID', m.group(1))
        pm = re.search(r'<Ports>(.*?)</Ports>', b, re.S)
        pins = set()
        for p in (re.findall(r'CiID="(\d+)"', pm.group(1)) if pm else []):
            c, pn = port[p]
            cn = comp[c]
            if cn in ('0', 'VCC', 'VEE'):
                continue
            if cn in swap:
                pn = {'1': '2', '2': '1'}[pn]
            pins.add('%s.%s' % (cn, pn))
        key = name if name in ('0', 'VCC', 'VEE') else m.group(1)
        out.setdefault(key, set()).update(pins)
    return set(frozenset(v) for v in out.values() if v)


if __name__ == '__main__':
    a, b = sys.argv[1], sys.argv[2]
    swap = sys.argv[sys.argv.index('--swap') + 1:] if '--swap' in sys.argv else []
    ga, gb = groups(open(a).read()), groups(open(b).read(), swap)
    if ga == gb:
        print('SAME connectivity:', len(ga), 'nets')
    else:
        print('only in A:', [sorted(s) for s in ga - gb])
        print('only in B:', [sorted(s) for s in gb - ga])
