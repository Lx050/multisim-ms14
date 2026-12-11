import re,sys
import os as _os; sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from msx import *
x=open(sys.argv[1]).read()
for m in re.finditer(r'<Item ID="(\d+)" Class="CIITSymbolComp">',x):
    b=item(x,'ID',m.group(1)); t=first_tag(b)
    name=re.search(r'CIITSymTextCompName"[^>]*Output="([^"]*)"',b)
    print('SYM',m.group(1),html_un(name.group(1)) if name else '?', 'Ci=',attr(t,'CiComponent'),'xf=',[round(v,2) for v in xf(t)])
    for p in pins_of_symbol(b): print('    pin',p)
# wires
for m in re.finditer(r'<CIITLinkComp\b[^>]*>\s*<Points>(.*?)</Points>',x,re.S):
    pts=re.findall(r'X="(-?[\d.]+)" Y="(-?[\d.]+)"',m.group(1))
    print('WIRE',attr(m.group(0),'Connect1'),attr(m.group(0),'Connect2'),'node',attr(m.group(0),'Node'),pts)
for m in re.finditer(r'<Item ID="(\d+)" Class="CODPinComp">\s*<CODPinComp\b[^>]*>\s*<ElectricalObject[^>]*>\s*<ModifierInfo/>\s*</ElectricalObject>\s*<ConnectList>(.*?)</ConnectList>',x,re.S):
    t=re.search(r'<CODPinComp\b[^>]*>',m.group(0)).group(0)
    print('PINCOMP',m.group(1),'mob',attr(t,'Mobility'),(attr(t,'CenterX'),attr(t,'CenterY')),re.findall(r'ID="(\d+)" Class="(\w+)"',m.group(2)))
