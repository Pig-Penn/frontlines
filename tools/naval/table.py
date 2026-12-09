import json, sys, math
from collections import Counter, defaultdict
STR=("aggressor","balanced","turtle")
def load(n): return [json.loads(l) for l in open(f"data/{n}.jsonl")]
def S(m,k): return sum(m["spend"][n].get(k,0) for n in m["sides"])
def C(m,k): return sum(m["cnt"][n].get(k,0) for n in m["sides"])
def med(x): x=sorted(x); return x[len(x)//2] if x else None
def summary(G):
    N=len(G); r={}
    dec=[m for m in G if m["winner"]]
    r["games"]=N; r["decided"]=len(dec); r["draws"]=N-len(dec)
    r["mutual"]=sum(m["type"]=="mutual_capture" for m in G)
    r["side A/B wins"]=f'{sum(m["win_side"]=="A" for m in G)}/{sum(m["win_side"]=="B" for m in G)}'
    for s in STR:
        r["wins "+s]=sum(m["win_strat"]==s for m in G)
    for s in STR:
        x=[m for m in G if (m["a"]==s)!=(m["b"]==s)]
        w=sum(m["win_strat"]==s for m in x); l=sum(bool(m["winner"]) and m["win_strat"]!=s for m in x)
        r[f"  {s} non-mirror W-L-D"]=f"{w}-{l}-{len(x)-w-l}"
    e=sorted(m["turns"] for m in dec)
    r["end turn (decided) min/med/mean"]=f'{e[0]}/{med(e)}/{sum(e)/len(e):.1f}' if e else '-'
    r["end turns<=10 / <=15 / <=20"]=f'{sum(x<=10 for x in e)}/{sum(x<=15 for x in e)}/{sum(x<=20 for x in e)}'
    r["mean length all"]=round(sum(m["turns"] for m in G)/N,1)
    tt=sum(m["turns"] for m in G)
    for lab,f in (("captures",lambda m:C(m,"captures")),("units built",lambda m:C(m,"units_built")),("lead flips",lambda m:m["flips"]),("longest quiet",lambda m:m["quiet"]),("|end lead| draws",None)):
        if f: r[lab+"/game"]=round(sum(map(f,G))/N,1)
        else:
            d=[abs(m["end_lead"]) for m in G if not m["winner"]]; r[lab]=round(sum(d)/max(1,len(d)),1)
    r["captures/turn"]=round(sum(C(m,"captures") for m in G)/tt,2); r["units built/turn"]=round(sum(C(m,"units_built") for m in G)/tt,2)
    inc=sum(S(m,"income") for m in G)
    for k in ("units","ships","port","other_buildings","research","recon"): r["% income "+k]=round(100*sum(S(m,k) for m in G)/inc,1)
    r["rejected"]=sum(len(m["rej"]) for m in G); r["missed"]=sum(C(m,"missed") for m in G)
    if G[0]["navy"]:
        ops=[o for m in G for o in m["ops"]]; A=[o for o in ops if o["kind"]=="assault"]; F=[o for o in ops if o["kind"]=="ferry"]
        W=[o for o in A if o["went"]]; V=[o for o in W if o["won"]]
        r["games with an assault"]=sum(any(o["kind"]=="assault" for o in m["ops"]) for m in G)
        r["assault landings tried/went/won"]=f"{len(A)}/{len(W)}/{len(V)}"
        r["  cancelled reasons"]=dict(Counter(x for o in A for x in o["reasons"]))
        r["  met a defender (won)"]=f'{sum(o["defended"] for o in W)} ({sum(o["defended"] and o["won"] for o in W)})'
        r["  with land attackers too"]=sum(o["joint"] for o in W)
        for h in (1,3,6):
            x=[o for o in V if o[f"held{h}"] is not None]; r[f"  held {h} later (of those still playing)"]=f'{sum(o[f"held{h}"] for o in x)}/{len(x)}'
        r["  won, game over within 3 turns"]=sum(o["end_in3"] for o in V)
        r["  true foothold (no land link)"]=sum(o["foothold"] for o in V)
        r["  further captures by landed units, 8 turns"]=round(sum(o["more_caps"] for o in V)/max(1,len(V)),2)
        r["ferries tried/went"]=f'{len(F)}/{sum(o["went"] for o in F)}'; r["  ferry cancels"]=dict(Counter(x for o in F for x in o["reasons"]))
        for s in STR: r[f"assaults by {s}"]=sum(o["strat"]==s for o in W)
        for t in ("destroyer","battleship","transport"): r[f"{t} built/sunk"]=f'{sum(C(m,"built_"+t) for m in G)}/{sum(C(m,"sunk_"+t) for m in G)}'
        r["sunk causes"]=dict(Counter(x[3] for m in G for x in m["sunk"]))
        r["sea battles"]=sum(len(m["sea"]) for m in G); r["games with a sea battle"]=sum(bool(m["sea"]) for m in G)
        for k in ("pocket_region_turns","pocket_unit_turns","beach_region_turns","beach_unit_turns","unfed_region_turns","unfed_unit_turns"):
            r["sea supply "+k if "unfed" not in k else k]=sum(m["sup"][n].get(k,0) for m in G for n in m["sides"])
        r["ports built"]=sum(C(m,"done_port") for m in G)
    cap=[m["capital"] for m in dec]
    if G[0]["navy"] and cap:
        r["wins with units landed <=5 turns before"]=sum(c["landed5"]>0 for c in cap); r["wins attack came from overseas group"]=sum(c["from_overseas"]>0 for c in cap)
        r["wins with a won landing <=2 steps, <=5 turns"]=sum(c["landing_near_5"] for c in cap)
    else: r["wins attack came from pocket"]=sum(c["from_overseas"]>0 for c in cap)
    return r
def show(names,filt=lambda m:True):
    R=[summary([m for m in load(n) if filt(m)]) for n in names]
    keys=[]; [keys.append(k) for r in R[::-1] for k in r if k not in keys]
    print(f'{"":46}'+"".join(f"{n[:24]:>26}" for n in names))
    for k in keys: print(f"{k:46}"+"".join(f"{str(r.get(k,'')):>26}" for r in R))
if __name__=="__main__": show(sys.argv[1:])
