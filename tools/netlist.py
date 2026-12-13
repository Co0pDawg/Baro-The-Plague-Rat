import sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from subnet import *
s=Sub(sys.argv[1])
SKIP={'PickingTime','CanBePicked','AllowInGameEditing','Msg','MaxOutputLength','HoldPos','HoldAngle','SwingAmount','SwingSpeed','SwingWhenHolding','SwingWhenAiming','SwingWhenUsing','DisableHeadRotation','SpriteDepthWhenDropped','Attached','Locked'}
SKIPC={'Holdable','ConnectionPanel','requireditem','Upgrade','upgrade','LightComponent','Repairable','ItemContainer'}
for e in s.items:
    cp=e.find('ConnectionPanel')
    if cp is None: continue
    r=e.get('rect').split(',')
    comps=[]
    for c in e:
        if c.tag in SKIPC and not(c.tag=='LightComponent' and e.get('identifier') in('lamp','emergencylight','alienlightcomponent','lightleds01')): continue
        a={k:v for k,v in c.attrib.items() if k not in SKIP and len(v)<60}
        comps.append(c.tag+str(a) if c.tag!='LightComponent' else 'Light'+str({k:c.get(k) for k in('IsOn','Flicker','BlinkFrequency','LightColor','Range','PowerConsumption')}))
    extra=''
    if e.get('HiddenInGame')=='True': extra+=' HIDDEN'
    if e.get('NonInteractable')=='True': extra+=' NONINT'
    print(f"\n#{e.get('ID')} {e.get('identifier')} @{r[0]},{r[1]}{extra} tags={e.get('Tags')} {' | '.join(comps)[:900]}")
    for p in cp:
        if p.tag not in('input','output'): continue
        ps=s.peers(e,p.get('name'))
        if ps: print(f"   {p.tag[:3]} {p.get('name')}: "+'; '.join(f"#{o.get('ID')} {o.get('identifier')}.{op}" if o is not None else f'DANGLING(w{w})' for o,op,ok,w in ps))
