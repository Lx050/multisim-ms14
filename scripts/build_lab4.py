#!/usr/bin/env python3
"""Expand the documented native Lab 4 baseline into decimal/octal MS14."""
import argparse
import collections
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_lib import attr, comp_cid, first_tag, fmt, html_un, item, remap_ids
from check_lab4 import run as check_profile
from edit_lib import Edit
from ms14 import ms14_to_xml, xml_to_ms14
from validate import check_portids, validate


def read_ms14(path):
    return ms14_to_xml(path.read_bytes()).decode("utf-8-sig").replace("\r\n", "\n")


class Layout(Edit):
    def node(self, ref, pin):
        found = self.port_nodes(self.port(ref, pin))
        if len(found) != 1:
            raise ValueError(f"{ref}.{pin}: expected one connected node")
        return found[0]

    def locate(self, ref, pin, xy):
        conn, pos = self.pin(ref, pin)
        if pos != xy:
            raise ValueError(f"{ref}.{pin}: expected layout at {xy}, found {pos}")
        return conn

    def link_between(self, a, b):
        for m in re.finditer(r'<Item ID="(\d+)" Class="CIITLinkComp">\s*(<CIITLinkComp\b[^>]*>)', self.x):
            tag = m.group(2)
            endpoints = []
            for name in ("Connect1", "Connect2"):
                targets = self._cl_targets(attr(tag, name))
                endpoints.append(targets[0][0] if len(targets) == 1 else "")
            if set(endpoints) == {a, b}:
                return m.group(1)
        raise ValueError(f"cannot locate direct schematic link {a}–{b}")

    def cut(self, lid):
        stub = f'<Item ID="{lid}" Class="CIITLinkComp"/>'
        if stub not in self.x[self.x.index("<ReferencedComponents>"):]:
            self.add_refcomps(stub + "\n")
        self.delete_link(lid)

    def branch(self, a, b, first, second, name):
        self.cut(self.link_between(self.locate(*a, first[0]), self.locate(*b, second[-1])))
        j = ("junc", self.new_junction(first[-1]))
        node = self.node(*a)
        self.connect(first, ("pin", *a), j, node, name)
        self.connect(second, j, ("pin", *b), node, name)
        return node, j

    def put_on_new_net(self, ref, port, net):
        pid = self.port(ref, port)
        if self.port_nodes(pid):
            raise ValueError(f"{ref}.{port}: must be disconnected first")
        self._edit_item("CiID", pid, lambda s: s.replace(
            "<Nodes/>", f'<Nodes>\n<Item CiID="{net["node"]}"/>\n</Nodes>', 1))
        self.net_add_port(net, pid)
        stub = (self.pin(ref, port)[0], "CIITPinConnectorComp")
        if f'<Item ID="{stub[0]}" Class="{stub[1]}"/>' not in self.x[self.x.index("<ReferencedComponents>"):]:
            self.stubs.append(stub)
        self.lastnet(ref, port, net["name"])
        return ("xpin", stub[0])

    def lastnet(self, ref, port, net):
        cid, _ = self.comp(ref)
        guid = attr(first_tag(item(self.x, "CiID", cid)), "InstanceID")
        key = f'GUID="{guid}" PinName="&amp;ASC{port}" lastnet="'
        if key in self.x:
            self.set_lastnet(ref, port, net)
        else:
            value = "" if net in ("0", "VCC", "") else "&amp;ASC" + net
            self.insert_before("</Items>\n</Item>\n</ComponentPins>",
                f'<CSCH_CAPVirtualComponentPin Class="CSCH_CAPVirtualComponentPin" {key}{value}"/>\n')

    def junction_at(self, ref, pin, xy):
        node = self.node(ref, pin)
        for m in re.finditer(r'<Item ID="(\d+)" Class="CODPinComp">\s*(<CODPinComp\b[^>]*Mobility="0"[^>]*>)', self.x):
            tag = m.group(2)
            if tuple(float(attr(tag, k)) for k in ("CenterX", "CenterY")) != xy:
                continue
            jid = m.group(1)
            # Require the branch point belongs to this particular named net.
            ends = {eid for eid, _ in self._cl_targets(jid)}
            for w in re.findall(r"<CIITLinkComp\b[^>]*>", self.x):
                if attr(w, "Node") == node and any(attr(w,k) in ends for k in ("Connect1","Connect2")):
                    return ("junc", jid)
        raise ValueError(f"baseline latch junction not found at {xy}")

    def straight(self, points, a, b, net):
        pts = [p for i, p in enumerate(points) if not i or p != points[i-1]]
        if any(x[0] != y[0] and x[1] != y[1] for x,y in zip(pts,pts[1:])):
            raise ValueError(f"non-orthogonal wire: {pts}")
        return self.wire(pts, a, b, net)


def attrs(block):
    return re.search(r"<Attributes>.*?</Attributes>", block, re.S).group()


def model_of(x, name):
    return attr(first_tag(item(x,"CiID",comp_cid(x,name))),"Model")


def position(e, clone, pin):
    return tuple(int(n) for n in e.pins(clone)[pin][1])


def replace_counter(e, sample_xml, sample_name, target, old_value, new_value):
    cid, sid = e.comp(target)
    sample = item(sample_xml,"CiID",comp_cid(sample_xml,sample_name))
    e._edit_item("CiID",cid,lambda c:c.replace(attrs(c),attrs(sample)))
    e._edit_item("ID",sid,lambda c:c.replace(old_value,new_value))
    for p in ("QA","QB","QC","QD","RCO","A","B","C","D","ENP","ENT","~LOAD","~CLR","CLK","GND","VCC"):
        e._edit_item("CiID",e.port(target,p),lambda c:c.replace(old_value,new_value).replace(old_value[:-1],new_value[:-1]))


def build_decimal(b, donor):
    e = Layout(b)
    mid = model_of(b,"U3")
    dmid = model_of(donor,"U4")
    block = item(donor,"CiID",dmid)
    if "74LS160" not in first_tag(block):
        raise ValueError("donor U4 must be the repository 74LS160D")
    scope = attr(first_tag(block),"Scope")
    e._edit_item("CiID",mid,lambda _:remap_ids(block,{dmid:mid,scope:e.circuit}))
    replace_counter(e,donor,"U4","U3","74LS161D","74LS160D")
    g,v = e.node("U3","A"),e.node("U3","ENP")
    clk,jclk = e.branch(("U2","1Q"),("U3","CLK"),[(333,243),(306,243),(306,306),(396,306)],[(396,306),(486,306)],"5")
    clr,jclr = e.branch(("U8","2Y"),("U3","~CLR"),[(234,450),(207,450),(207,342),(432,342)],[(432,342),(459,342),(459,288),(486,288)],"19")
    le = e.node("U5","1LE")
    jle = e.junction_at("U5","1LE",(819,306))
    e.finish()
    e.model_map[("donor",dmid)] = mid
    t = e.clone(donor,"U4","U9",pos=(522,486),src_tag="donor",sym_text="U9")
    l1 = e.clone(b,"U5","U10",delta=(0,333),sym_text="U10")
    l2 = e.clone(b,"U6","U11",delta=(0,306),sym_text="U11")
    disp = e.clone(b,"U4","U12",delta=(0,360),sym_text="U12")
    pin = lambda c,p: ("pin",c,p)
    rail_symbols = []

    def rail(c,p,name,dest):
        sym=e.clone(b,name,name,pos=dest)
        rail_symbols.append(sym)
        net=e.new_net(name,v if name=="VCC" else g)
        if isinstance(c,str):
            endpoint = e.put_on_new_net(c,p,net)
            start = tuple(map(int,e.pin(c,p)[1]))
        else:
            endpoint, start = pin(c,p),position(e,c,p)
        e.straight([start,(dest[0],start[1]),dest],endpoint,pin(sym,"VCC" if name=="VCC" else "1"),net)

    for c in (t,l1,l2):
        for p,name,delta in (("GND","0",18),("VCC","VCC",-18)):
            x,y=position(e,c,p)
            rail(c,p,name,(x,y+delta))
    for i,p in enumerate("ABCD"):
        x,y=position(e,t,p)
        rail(t,p,"0",(x-54-i*18,y+9))
    for i,p in enumerate(("ENP","~LOAD")):
        x,y=position(e,t,p)
        rail(t,p,"VCC",(x-45-i*27,y-9))
    rail("U3","GND","0",(432,144))
    rail("U3","VCC","VCC",(486,144))
    # Map donor input/output bridges to the matching native bridges in the baseline.
    old_map={}
    for p in ("QA","A"):
        native = attr(first_tag(item(e.x,"CiID",e.port("U3",p))),"Model")
        donor_port = next(x for x in t.pblks if html_un(attr(first_tag(x),"LocalName"))==p)
        old_map[attr(first_tag(donor_port),"Model")] = native
    t.pblks=[remap_ids(p,old_map) for p in t.pblks]

    def to_j(c,p,x,y,j,jpos,net):
        u=position(e,c,p)
        e.straight([u,(x,u[1]),(x,y),(jpos[0],y),jpos],pin(c,p),j,net)

    to_j(t,"CLK",369,306,jclk,(396,306),e.existing_net(clk,"5"))
    to_j(t,"~CLR",405,342,jclr,(432,342),e.existing_net(clr,"19"))
    for l in (l1,l2):
        to_j(l,"1LE",846,306,jle,(819,306),e.existing_net(le,"6"))
    carry=e.new_net("20",clk)
    start=tuple(map(int,e.pin("U3","RCO")[1]))
    end=position(e,t,"ENT")
    e.straight([start,(630,start[1]),(630,378),(441,378),(441,end[1]),end],
               e.put_on_new_net("U3","RCO",carry),pin(t,"ENT"),carry)

    def pair(c,p,d,q,x,net):
        a,z=position(e,c,p),position(e,d,q)
        e.straight([a,(x,a[1]),(x,z[1]),z],pin(c,p),pin(d,q),net)

    for i,p in enumerate(("QA","QB","QC","QD")):
        l=(l1,l2)[i//2]; k=str(i%2+1)
        pair(t,p,l,"1D"+k,648+i*9,e.new_net(str(21+i),clk))
        pair(l,"1Q"+k,disp,str(i+1),855+i*9,e.new_net(str(25+i),clk))
    for c in (t,l1,l2,disp):
        e.commit(c,c.name,None,"U",int(c.name[1:]))
    for c in rail_symbols:
        e.commit(c)
    e.finish_nets()
    return e.x


def build_octal(b, dec):
    e=Layout(dec)
    mid=model_of(b,"U3")
    e._edit_item("CiID",mid,lambda _:item(b,"CiID",mid))
    for c in ("U3","U9"):
        replace_counter(e,b,"U3",c,"74LS160D","74LS161D")

    def pos(c,p):
        return tuple(map(int,e.pin(c,p)[1]))

    def cut(a,p,z,q):
        e.cut(e.link_between(e.pin(a,p)[0],e.pin(z,q)[0]))
        e.port_move(e.port(z,q),None)

    cut("U6","1Q2","U4","4")
    for a,p,q in (("U10","1Q1","1"),("U10","1Q2","2"),("U11","1Q1","3"),("U11","1Q2","4")):
        cut(a,p,"U12",q)

    for c,p,d,q,name,x,y in (
        ("U6","1Q2","U12","1","17",837,540),("U10","1Q1","U12","2","25",855,558),("U10","1Q2","U12","3","26",864,576)):
        a,z=pos(c,p),pos(d,q)
        e.connect([a,(x,a[1]),(x,y),(z[0],y),z],("pin",c,p),("pin",d,q),e.node(c,p),name)
        e.lastnet(d,q,name)
    e.finish()

    for c,dest in (("U4",(873,198)),("U12",(891,603))):
        start=pos(c,"4")
        sym=e.clone(b,"0","0",pos=dest)
        net=e.new_net("0",e.node("U6","GND"))
        e.straight([start,(dest[0],start[1]),dest],
                   e.put_on_new_net(c,"4",net),("pin",sym,"1"),net)
        e.commit(sym)
    e.finish_nets()
    return e.x


def diagnostics(path):
    findings,_=validate(path)
    return collections.Counter(findings+check_portids(path.read_text(encoding="utf-8")))


def build_all(baseline, donor, output_dir, mode):
    b=read_ms14(baseline)
    d=read_ms14(donor)
    names = ("decimal","octal") if mode=="both" else (mode,)
    destinations = {n:output_dir/f"lab4-{n}.ms14" for n in names}
    if any(path.exists() or path.is_symlink() for path in destinations.values()):
        raise ValueError("output file exists; choose a different --output-dir")
    output_dir.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output_dir) as work:
        work=Path(work)
        base_path=work/"baseline.xml"
        base_path.write_text(b,encoding="utf-8")
        check_profile(str(base_path),"hex")
        validation_base=diagnostics(base_path)
        # Only tolerate the known placeholder found in the documented baseline.
        unknown=validation_base-collections.Counter({"unresolved refs ['0']":1})
        if unknown:
            raise ValueError(f"baseline has unexpected diagnostics: {list(unknown)}")
        decimal=build_decimal(b,d)
        payloads={"decimal":decimal}
        if "octal" in names:
            payloads["octal"]=build_octal(b,decimal)
        built={}
        for n in names:
            xml=payloads[n]
            ET.fromstring(xml)
            xp=work/(n+".xml")
            xp.write_text(xml,encoding="utf-8")
            check_profile(str(xp),n)
            added=diagnostics(xp)-validation_base
            if added:
                raise ValueError(f"{n} has new diagnostics: {list(added)}")
            for xfg in ("XFG1","XFG2"):
                original=item(b,"CiID",comp_cid(b,xfg))
                current=item(xml,"CiID",comp_cid(xml,xfg))
                if original!=current or item(b,"CiID",model_of(b,xfg))!=item(xml,"CiID",model_of(xml,xfg)):
                    raise ValueError(f"{n} changed {xfg} component or model")
            instrument_state = r"<InstrumentsData\b[^>]*>.*?</InstrumentsData>"
            if re.findall(instrument_state, b, re.S) != re.findall(instrument_state, xml, re.S):
                raise ValueError(f"{n}: instrument panel state changed")
            raw=xml.encode("utf-8")
            binary=xml_to_ms14(raw)
            if ms14_to_xml(binary)!=raw:
                raise ValueError(f"{n}: round-trip mismatch")
            built[n]=work/destinations[n].name
            built[n].write_bytes(binary)
        for n in names:
            # Hard-link atomically without overwriting an existing result.
            os.link(built[n],destinations[n])
            print(destinations[n])
    print("Static checks passed. Verify instrument units and run in Windows Multisim.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",type=Path,required=True,help="native three-terminal XFG Lab 4 hex baseline")
    p.add_argument("--donor",type=Path,default=Path(__file__).resolve().parents[1]/"library"/"实验4--元件.ms14")
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--mode",choices=("decimal","octal","both"),default="both")
    a=p.parse_args()
    try:
        build_all(a.baseline,a.donor,a.output_dir,a.mode)
    except (OSError,ValueError,IndexError,AttributeError,AssertionError,KeyError,ET.ParseError,struct.error) as exc:
        p.exit(1,f"Build failed: {str(exc) or type(exc).__name__}\n")


if __name__=="__main__":
    main()
