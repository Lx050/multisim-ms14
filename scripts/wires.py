import re,sys
import os as _os; sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from msx import *
x=open(sys.argv[1]).read()
# connector -> comp.pin
own={}
for m in re.finditer(r'<Item ID="(\d+)" Class="(CIIT(?!Pin)\w*SymbolComp)">',x):
    sb=item(x,'ID',m.group(1)); ci=attr(first_tag(sb),'CiComponent')
    name=html_un(attr(first_tag(item(x,'CiID',ci)),'LocalName'))
    for pn,cid,p in pins_of_symbol(sb): own[cid]='%s.%s@(%g,%g)'%(name,pn,p[0],p[1])
juncs={}
for m in re.finditer(r'<Item ID="(\d+)" Class="CODPinComp">\s*(<CODPinComp\b[^>]*Mobility="0"[^>]*>)',x):
    juncs[m.group(1)]='J%s@(%s,%s)'%(m.group(1),attr(m.group(2),'CenterX'),attr(m.group(2),'CenterY'))
def target(ep):
    b=item(x,'ID',ep); t=re.findall(r'<Item ID="(\d+)" Class="(\w+)"/>',b.split('<ConnectList>')[1]) if '<ConnectList>' in b else []
    return [own.get(i) or juncs.get(i) or ('?'+i) for i,_ in t]
nodes={}
for m in re.finditer(r'<Item CiID="(\d+)" Class="CiNode">\s*<CiNode[^>]*LocalName="([^"]*)"',x): nodes[m.group(1)]=html_un(m.group(2))
for m in re.finditer(r'<Item ID="(\d+)" Class="CIITLinkComp">\s*(<CIITLinkComp\b[^>]*>)\s*<Points>(.*?)</Points>',x,re.S):
    t=m.group(2); pts=re.findall(r'X="(-?[\d.]+)" Y="(-?[\d.]+)"',m.group(3))
    print(m.group(1),'net',nodes.get(attr(t,'Node')),attr(t,'Node'),target(attr(t,'Connect1')),'->',target(attr(t,'Connect2')),' '.join('(%s,%s)'%p for p in pts))
