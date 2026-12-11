import sys,re,glob; import os as _os; sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from msx import *
def slots(b):
    a0=b.index('<Attributes>')+len('<Attributes>\n'); out=[];depth=0;st=None
    for m in re.finditer(r'<Item\b[^>]*?/>|<Item\b[^>]*>|</Item>|</Attributes>',b[a0:]):
        t=m.group(0)
        if t=='</Attributes>' and depth==0: break
        if depth==0 and t.endswith('/>'): out.append(t); continue
        if depth==0: st=m.start()
        if t=='</Item>':
            depth-=1
            if depth==0: out.append(b[a0+st:a0+m.end()])
        else: depth+=1
    return out
for f in sorted(glob.glob('ref/*.xml'))+['work/orig.xml']:
    x=open(f).read()
    for m in re.finditer(r'<Item Key="CiID"',x):
        pass
    for m in re.finditer(r'<CiComponent\b',x):
        s=x.rfind('<Item',0,m.start())
        e=x.find('</CiComponent>',m.start())
        b=x[m.start():e]
        if 'VARIABLE' not in b and 'POTENTIOMETER' not in b.upper(): continue
        nm=re.search(r'LocalName="([^"]*)"',b)
        try: sl=slots(b)
        except Exception as ex: print(f,'err',ex); continue
        pick=lambda i: re.sub(r'\s+',' ',sl[i]) if i<len(sl) else None
        print(f, nm.group(1) if nm else '?', len(sl), pick(36), pick(37), pick(46))
