"""Netlist + checks for a decompressed Barotrauma sub XML."""
import sys,os,glob,collections,json,xml.etree.ElementTree as ET
from tools.circuitbox import (
    FlattenedGraph,
    ParsedCircuitBox,
    flatten_graph,
    flatten_xml,
    parse_circuit_boxes,
)
GAME=os.environ.get("BAROTRAUMA_DIR","D:/Steam Library/steamapps/common/Barotrauma")
def load(path):
    return ET.fromstring(open(path,'rb').read().decode('utf-8-sig'))
def prefabs(cache=None):
    if cache and os.path.exists(cache): return json.load(open(cache))
    P={}
    for base in (GAME+"/Content", GAME+"/DLC"):
        for f in glob.glob(base+"/**/*.xml",recursive=True):
            try: r=ET.parse(f).getroot()
            except Exception: continue
            if r.tag.lower() not in ('items','item'): continue
            def visit(e):
                idf=e.get('identifier')
                if idf and (e.find('Sprite') is not None or e.find('sprite') is not None or e.get('variantof')):
                    pins={}
                    for cp in e.iter():
                        if cp.tag.lower()=='connectionpanel':
                            for p in cp:
                                if p.tag.lower() in('input','output'):
                                    pins[p.get('name')]=[p.tag.lower(),int(p.get('maxwires','5'))]
                    P[idf.lower()]={'file':os.path.relpath(f,GAME).replace('\\','/'),'tags':(e.get('tags') or e.get('Tags') or ''),'pins':pins,'variantof':e.get('variantof'),'tag':e.tag,
                        'comps':[c.tag for c in e]}
                    return
                for c in e: visit(c)
            if r.tag.lower()=='item': visit(r)
            else:
                for c in r: visit(c)
    if cache: json.dump(P,open(cache,'w'))
    return P
class Sub:
    def __init__(s,path):
        s.root=load(path); s.byid={}; s.dups=[]
        for e in s.root:
            i=e.get('ID')
            if i in s.byid: s.dups.append(i)
            s.byid[i]=e
        s.items=[e for e in s.root if e.tag=='Item']
        s.wires={e.get('ID'):e for e in s.items if e.find('Wire') is not None}
        s.wend=collections.defaultdict(list)  # wire id -> [(item,pinname,kind)]
        for e in s.items:
            cp=e.find('ConnectionPanel')
            if cp is None: continue
            for p in cp:
                if p.tag in('input','output'):
                    for l in p.findall('link'):
                        s.wend[l.get('w')].append((e,p.get('name'),p.tag))
    def name(s,e):
        return f"#{e.get('ID')} {e.get('identifier')}"
    def peers(s,e,pin):
        out=[]
        cp=e.find('ConnectionPanel')
        for p in cp:
            if p.get('name')==pin and p.tag in('input','output'):
                for l in p.findall('link'):
                    w=l.get('w')
                    for (o,opin,okind) in s.wend[w]:
                        if o is e and opin==pin: continue
                        out.append((o,opin,okind,w))
                    if len(s.wend[w])<2: out.append((None,'DANGLING',None,w))
        return out
if __name__=='__main__':
    P=prefabs(os.path.join(os.path.dirname(__file__),'prefabs.json'))
    print(len(P),'prefabs')
