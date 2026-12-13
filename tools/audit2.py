import sys,os,collections,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from subnet import *
s=Sub(sys.argv[1])
def rect(e): return [int(float(x)) for x in e.get('rect').split(',')]
hulls=[e for e in s.root if e.tag=='Hull']
def hull_of(x,y):
    for h in hulls:
        hx,hy,hw,hh=rect(h)
        if hx<=x<=hx+hw and hy-hh<=y<=hy: return h
def center(e):
    x,y,w,h=rect(e); return x+w/2,y-h/2
print('== hulls')
per=collections.defaultdict(collections.Counter)
for e in s.items:
    if e.get('identifier') in('vent','waterdetector','oxygendetector','smokedetector','oxygenerator','emergencylight','extinguisherbracket'):
        if e.get('identifier')=='emergencylight': continue
        h=hull_of(*center(e)); per[h.get('ID') if h is not None else None][e.get('identifier')]+=1
for h in hulls:
    print(h.get('ID'),rect(h),{k:v for k,v in h.attrib.items() if k not in('ID','rect','backgroundsections','WaterVolume','OxygenPercentage') and len(v)<40},dict(per[h.get('ID')]))
print('outside hull',dict(per[None]))
print('== vents / oxygen links')
for e in s.items:
    if e.get('identifier') in('oxygenerator','vent'):
        print(s.name(e),'linked=',e.get('linked'),[ (c.tag,{k:v for k,v in c.attrib.items() if 'ink' in k or 'Amount' in k}) for c in e if c.tag in('Vent','OxygenGenerator')])
print('== waypoints')
wps=[e for e in s.root if e.tag=='WayPoint']
links=collections.defaultdict(set)
for w in wps:
    for k,v in w.attrib.items():
        if k.startswith('linkedto'): links[w.get('ID')].add(v)
for a,ls in links.items():
    for b in ls:
        if a not in links.get(b,()): print(' one-way',a,'->',b)
iso=[w.get('ID') for w in wps if not links[w.get('ID')] and w.get('spawn','Path')=='Path']
print(' isolated path wps',iso)
print(' spawn',collections.Counter((w.get('spawn'),w.get('job'),w.get('idcardtags')) for w in wps if w.get('spawn','Path')!='Path'))
gapwp={w.get('gap') for w in wps if w.get('gap')}
for e in s.root:
    if e.tag=='Gap':
        print(' gap',e.get('ID'),rect(e),'horizontal' if e.get('horizontal')=='true' else 'vertical','wp' if e.get('ID') in gapwp else 'NO WAYPOINT', 'linked',e.get('linked'))
print(' ladder wps',sum(1 for w in wps if w.get('ladders')))
# connectivity
seen=set(); 
start=next(iter(links))
st=[start]
while st:
    a=st.pop()
    if a in seen: continue
    seen.add(a); st+=list(links[a])
print(' path wps',sum(1 for w in wps if w.get('spawn','Path')=='Path'),'reachable from first',len(seen))
print('== doors')
for e in s.items:
    d=e.find('Door')
    if d is not None: print(s.name(e),rect(e),'linked',e.get('linked'),{k:v for k,v in d.attrib.items() if k in('IsOpen','HasIntegratedButtons','Window','Impassable','BotsShouldKeepOpen')})
print('== key attrs')
for idf,tag in (('reactor1','Reactor'),('supercapacitor','PowerContainer'),('navterminal','CustomInterface'),('statusmonitor','MiniMap'),('largeengine','Engine'),('oxygenerator','OxygenGenerator'),('switch','Controller'),('lever','Controller'),('button','Controller'),('dockinghatch','DockingPort'),('oscillator','OscillatorComponent'),('notcomponent','NotComponent')):
    for e in s.items:
        if e.get('identifier')==idf:
            c=e.find(tag); print(s.name(e),ET.tostring(c,encoding='unicode')[:1500].strip()); 
            if idf in('supercapacitor','notcomponent','button'): break
