#!/usr/bin/env python3
"""Check the documented lab-4 wiring profile. This is not a simulator."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ms14 import ms14_to_xml
from edit_lib import Edit
from build_lib import attr, first_tag, item

def run(path, mode, aliases=None):
    aliases = aliases or {}
    raw = Path(path).read_bytes()
    if path.lower().endswith(".ms14"):
        raw = ms14_to_xml(raw)
    e = Edit(raw.decode("utf-8-sig").replace("\r\n", "\n"))
    def node(component, pin):
        nodes = e.port_nodes(e.port(aliases.get(component, component), pin))
        if len(nodes) != 1:
            raise ValueError(f"{component}.{pin}: expected one node, got {nodes}")
        return nodes[0]
    def same(*ports):
        if len({node(*p) for p in ports}) != 1:
            raise ValueError(f"not on the same net: {ports}")
    def ground(c, p):
        if attr(first_tag(item(e.x, "CiID", node(c, p))), "LocalName") != "&amp;ASC0":
            raise ValueError(f"{c}.{p}: expected ground")
    def high(c, p):
        if attr(first_tag(item(e.x, "CiID", node(c, p))), "LocalName") != "&amp;ASCVCC":
            raise ValueError(f"{c}.{p}: expected connection to VCC")
    def model(c, part):
        cid, _ = e.comp(aliases.get(c, c))
        mid = attr(first_tag(item(e.x, "CiID", cid)), "Model")
        label = attr(first_tag(item(e.x, "CiID", mid)), "LocalName", "")
        if part not in label:
            raise ValueError(f"{c}: expected {part}, got {label}")
    same(("XFG1","1"),("U1","1CLK"))
    ground("XFG1","3")
    ground("XFG2","3")
    for c in ("XFG1", "XFG2"):
        if e.port_nodes(e.port(aliases.get(c, c),"2")):
            raise ValueError(f"{c}: COM should float for this profile")
    for c in ("U1","U2"):
        same((c,"1D"),(c,"~1Q"))
    same(("U1","1Q"),("U2","1CLK"))
    same(("U2","1Q"),("U3","CLK"), *((("U9","CLK"),) if mode != "hex" else ()))
    model("U3","74LS160" if mode == "decimal" else "74LS161")
    for c in (("U3",) if mode == "hex" else ("U3", "U9")):
        for p in ("ENP", "~LOAD"):
            high(c, p)
        for p in "ABCD":
            ground(c, p)
        # Binary hex donor uses implicit counter supplies; extended boards wire them.
        if mode != "hex":
            high(c, "VCC")
            ground(c, "GND")
    high("U3", "ENT")
    same(("U3","~CLR"),("U8","2Y"))
    same(("U7","1Q"),("U8","2A"))
    latches = ["U5","U6"]
    if mode != "hex":
        model("U9","74LS160" if mode == "decimal" else "74LS161")
        same(("U3","RCO"),("U9","ENT"))
        same(("U3","~CLR"),("U9","~CLR"))
        latches.extend(("U10","U11"))
    same(("XFG2","1"), *((c,"1LE") for c in latches))
    for c in latches:
        high(c, "VCC")
        ground(c, "GND")
    def bit(c, q, latch, k, disp, pin):
        same((c,q),(latch,f"1D{k}"))
        same((latch,f"1Q{k}"),(disp,str(pin)))
    if mode == "octal":
        for args in [
            ("U3","QA","U5",1,"U4",1),("U3","QB","U5",2,"U4",2),
            ("U3","QC","U6",1,"U4",3),("U3","QD","U6",2,"U12",1),
            ("U9","QA","U10",1,"U12",2),("U9","QB","U10",2,"U12",3)]:
            bit(*args)
        for c in ("U4","U12"):
            ground(c,"4")
    else:
        groups=[("U3","U5","U6","U4")]
        if mode == "decimal":
            groups.append(("U9","U10","U11","U12"))
        for c, a, b, disp in groups:
            for i, q in enumerate(("QA","QB","QC","QD")):
                bit(c,q,(a,b)[i//2],i%2+1,disp,i+1)
    print(f"PASS: {mode} wiring profile (not a Multisim run)")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", help="MS14 or its decoded XML")
    p.add_argument("--mode", required=True, choices=["hex","decimal","octal"])
    p.add_argument("--map", action="append", default=[], metavar="ROLE=REFDES",
                   help="map a tutorial role to a different designator; repeatable")
    a = p.parse_args()
    aliases = {}
    for mapping in a.map:
        role, sep, ref = mapping.partition("=")
        if not sep or not role or not ref or role in aliases:
            p.error(f"invalid or duplicate mapping: {mapping}")
        aliases[role] = ref
    roles = {"XFG1", "XFG2"} | {f"U{i}" for i in range(1, 13)}
    if set(aliases) - roles:
        p.error("unknown tutorial role")
    if len({aliases.get(role, role) for role in roles}) != len(roles):
        p.error("each tutorial role must map to a distinct designator")
    try:
        run(a.file,a.mode,aliases)
    except (ValueError, KeyError, AssertionError, AttributeError) as exc:
        p.exit(1,f"FAIL: {exc}\n")
