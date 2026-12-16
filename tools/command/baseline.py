"""Stage A byte identity (phase 6). usage: baseline.py ROOT OUT.json [CLI FLAG ...] (every argument after OUT goes to `run`)
A copy of tools/naval/baseline.py that keys each briefing by seat (turn, nation, and the general's id,
`adviser` for an adviser's briefing, or ""), so no seat's briefing overwrites another's. Plays scripted
games through the CLI and hashes map, catalog, turn files (without latency_s in record.leaders,
record.generals and record.advisers) and every briefing (`briefings`: texts and dicts; `views`: the
static text and the dicts, so a change of situation wording alone moves only `briefings`) and schema.
With FRONTLINES_BASELINE_IGNORE=briefings a comparison leaves that key out.
The stage A game (contracts 17.29): baseline.py . tools/command/stagea_baseline_c20.json --a-adviser none --b-adviser none
--no-collapse --no-peace --no-designs"""
import sys, os, json, hashlib, tempfile, io, contextlib, inspect
from concurrent.futures import ProcessPoolExecutor
ROOT,OUT=sys.argv[1:3]; EXTRA=sys.argv[3:]
sys.path.insert(0,ROOT)
MODES={'full':[],'late':['--start-date','1934-01','--months-per-turn','6'],'notech':['--no-tech'],'nosupply':['--no-supply'],
 'noeco':['--no-economy'],'nofog':['--no-fog'],'plain':['--no-fog','--no-memory','--no-economy'],'flat':['--flat']}
def play(job):
    mode,seed,a,b=job
    from frontlines import cli
    from frontlines.leaders import scripted
    h=hashlib.sha256()
    orig=scripted.ScriptedLeader.take_turn
    blobs={}
    def spy(self,br,dl):
        blobs[(br.situation.get('turn'),self.nation_id if hasattr(self,'nation_id') else str(br.static.get('you')),('adviser' if getattr(br,'role',None)=='adviser' else str(getattr(br,'general_id',None) or '')))]=(br.static_text()+json.dumps([br.static,br.situation],sort_keys=True,default=str),br.static_text()+br.situation_text()+json.dumps([br.static,br.situation],sort_keys=True,default=str))
        return orig(self,br,dl)
    scripted.ScriptedLeader.take_turn=spy
    try:
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            rc=cli.main(['run','--seed',str(seed),'--a','scripted:'+a,'--b','scripted:'+b,'--turns','40','--runs-dir',d,'--run-id','x','--quiet',*MODES[mode],*EXTRA])
            assert rc==0
            p=os.path.join(d,'x'); files={}
            for n in ['map.json','catalog.json']+['turns/'+f for f in sorted(os.listdir(p+'/turns'))]:
                t=json.load(open(os.path.join(p,n),encoding='utf-8'))
                for l in ((t.get('record') or {}).get('leaders') or {}).values(): l.pop('latency_s',None)
                for g in ((t.get('record') or {}).get('generals') or {}).values():
                    for e in g.values(): e.pop('latency_s',None)
                for e in ((t.get('record') or {}).get('advisers') or {}).values():
                    if isinstance(e,dict): e.pop('latency_s',None)
                h.update(json.dumps(t,sort_keys=True).encode())
                if n in('map.json','catalog.json'): files[n]=hashlib.sha256(open(os.path.join(p,n),'rb').read()).hexdigest()
    finally: scripted.ScriptedLeader.take_turn=orig
    hv,hb=hashlib.sha256(),hashlib.sha256()
    for k in sorted(blobs,key=str): hv.update(blobs[k][0].encode()); hb.update(blobs[k][1].encode())
    return '-'.join(map(str,job)),{'run':h.hexdigest(),'views':hv.hexdigest(),'briefings':hb.hexdigest(),'n':len(blobs),**files}
if __name__=='__main__':
    jobs=[(m,s,a,b) for m in MODES for s in (42,7,3) for a,b in (('aggressor','balanced'),('balanced','turtle'),('balanced','balanced'))]
    with ProcessPoolExecutor(6) as ex: res=dict(ex.map(play,jobs))
    sys.path.insert(0,ROOT)
    from frontlines.orders import orders_schema
    from frontlines.leaders.tools import tool_specs
    F=('armor','artillery','aviation','industry','infantry')
    res['schemas']={f'{f}{e}{bool(t)}':hashlib.sha256(json.dumps([orders_schema(f,e,t),tool_specs(f,e,t)],sort_keys=True).encode()).hexdigest() for f in(0,1) for e in(0,1) for t in((),F) if e or not t}
    if os.path.exists(OUT):
        old=json.load(open(OUT)); skip=os.environ.get('FRONTLINES_BASELINE_IGNORE','').split(',')
        less=lambda v:{k:x for k,x in (v or {}).items() if k not in skip}; bad=[k for k in old if less(old[k])!=less(res.get(k))]
        print('compared',len(old),'entries; different:',bad or 'none'); sys.exit(bool(bad))
    json.dump(res,open(OUT,'w'),indent=1); print('wrote',len(res),'n briefings',sum(v.get('n',0) for v in res.values()))
