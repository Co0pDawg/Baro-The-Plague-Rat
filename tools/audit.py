import sys,os,collections,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from subnet import *
s=Sub(sys.argv[1]); P=prefabs(os.environ.get('PREFABS_CACHE') or os.path.join(os.path.dirname(os.path.abspath(__file__)),'prefabs.json'))
print('== integrity'); print('dup ids',s.dups)
ids=set(s.byid)
for e in s.root:
    for a in ('linked',):
        for x in (e.get(a) or '').split(','):
            if x and x not in ids: print('bad linked',s.name(e),x)
    if e.tag=='WayPoint':
        for k,v in e.attrib.items():
            if (k.startswith('linkedto') or k in('ladders','gap')) and v not in ids and v!='0': print('bad wp ref',e.get('ID'),k,v)
    for c in e:
        if c.get('contained') is not None:
            for x in re.split('[,;]',c.get('contained')):
                if x and x not in ids: print('bad contained',s.name(e),x)
contained=collections.Counter()
for e in s.items:
    for c in e:
        for x in re.split('[,;]',c.get('contained') or ''):
            if x: contained[x]+=1
print('multi-contained',[k for k,v in contained.items() if v>1])
print('== wires')
for w,e in s.wires.items():
    n=len(s.wend[w])
    if n!=2: print(' wire',w,e.get('identifier'),'ends',n,[(s.name(o),p) for o,p,k in s.wend[w]], 'contained' if w in contained else 'loose', 'nodes',len((e.find('Wire').get('nodes') or '').split(';'))//2)
for w in s.wend:
    if w not in s.wires: print(' link to non-wire',w,[(s.name(o),p) for o,p,k in s.wend[w]])
print('== identifiers / pins')
unk=collections.Counter()
for e in s.items:
    idf=(e.get('identifier') or '').lower()
    if idf not in P: unk[idf]+=1; continue
    cp=e.find('ConnectionPanel')
    if cp is None: continue
    pp=P[idf]['pins']
    q=idf
    while not pp and P[q].get('variantof'):
        q=P[q]['variantof'].lower(); pp=P.get(q,{}).get('pins',{})
        if q not in P: break
    for p in cp:
        if p.tag not in('input','output'): continue
        n=len(p.findall('link'))
        if p.get('name') not in pp:
            if n: print(' pin not in prefab',s.name(e),p.get('name'),'wires',n)
        else:
            if pp[p.get('name')][0]!=p.tag: print(' pin kind differs',s.name(e),p.get('name'))
            if n>pp[p.get('name')][1]: print(' OVER maxwires',s.name(e),p.get('name'),n,'>',pp[p.get('name')][1])
print(' unknown identifiers',dict(unk))
print('== power links')
def ispower(pin): return pin in('power','power_in','power_out')
for w,ends in s.wend.items():
    if len(ends)!=2: continue
    (a,ap,ak),(b,bp,bk)=ends
    if ispower(ap) or ispower(bp):
        if not(ispower(ap) and ispower(bp)): print(' power<->signal',w,s.name(a),ap,s.name(b),bp); continue
        def jb(e): 
            t=(e.get('Tags') or '').lower().split(',')
            return 'junctionbox' in t or 'dock' in t
        if ak==bk and not (jb(a) or jb(b)): print(' invalid power link',w,s.name(a),ap,ak,'<->',s.name(b),bp,bk)
        if ak==bk and (jb(a) or jb(b)) and not (jb(a) and jb(b)): print('  (jb/dock link same-kind ok)',w,s.name(a),ap,s.name(b),bp)
