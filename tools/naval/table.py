"""Tables over the games that play.py wrote to data/NAME.jsonl (see this folder's README)."""
import json, sys, math
from collections import Counter, defaultdict
STR=("aggressor","balanced","turtle")
ERRORS={}
def load(n):
    """The games of data/n.jsonl; lines of games that crashed are left out and counted in ERRORS[n]."""
    G=[json.loads(l) for l in open(f"data/{n}.jsonl")]
    ERRORS[n]=[m for m in G if "error" in m]
    return [m for m in G if "error" not in m]
def S(m,k): return sum(m["spend"][n].get(k,0) for n in m["sides"])
def C(m,k): return sum(m["cnt"][n].get(k,0) for n in m["sides"])
def med(x): x=sorted(x); return x[len(x)//2] if x else None
# Outcome types (contracts 3.4 and, phase 7, 18.5), in the order the tables print them.
TYPES=("capital_capture","collapse","surrender","peace","mutual_capture","mutual_collapse","era_end")
SHORT={"capital_capture":"cap","collapse":"coll","surrender":"surr","peace":"peace","mutual_capture":"mcap",
       "mutual_collapse":"mcoll","era_end":"era"}
def outcomes(G):
    """Games by outcome type: every type of TYPES (0 when absent), then any other type seen."""
    c=Counter(m["type"] for m in G)
    return {**{t:c.get(t,0) for t in TYPES},**{t:n for t,n in sorted(c.items(),key=str) if t not in TYPES}}
def outcome_line(G):
    """'cap/coll/surr/peace/mcap/mcoll/era' counts, the phase 7 types included."""
    return "/".join(str(v) for v in outcomes(G).values())
def summary(G):
    N=len(G); r={}
    dec=[m for m in G if m["winner"]]
    r["games"]=N; r["decided"]=len(dec); r["draws"]=N-len(dec)
    r["mutual"]=sum(m["type"]=="mutual_capture" for m in G)
    r["outcomes "+"/".join(SHORT.get(t,t) for t in outcomes(G))]=outcome_line(G)
    r["turns played"]=sum(m["turns"] for m in G)
    r["median end, all games"]=med([m["turns"] for m in G])
    by=[m for m in G if m.get("by")]
    if by:
        r["ended by (collapsed/surrendered/offered) aggr/bal/turtle"]="/".join(str(sum(m.get("by_strat")==s for m in by)) for s in STR)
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
        types=sorted({k.split("_",1)[1] for m in G for n in m["sides"] for k in m["cnt"][n] if k.startswith(("built_","sunk_"))} | {"destroyer","battleship","transport"})
        for t in types: r[f"{t} built/sunk"]=f'{sum(C(m,"built_"+t) for m in G)}/{sum(C(m,"sunk_"+t) for m in G)}'
        r["sunk causes"]=dict(Counter(x[3] for m in G for x in m["sunk"]))
        r["sea battles"]=sum(len(m["sea"]) for m in G); r["games with a sea battle"]=sum(bool(m["sea"]) for m in G)
        for k in ("pocket_region_turns","pocket_unit_turns","beach_region_turns","beach_unit_turns","unfed_region_turns","unfed_unit_turns"):
            r["sea supply "+k if "unfed" not in k else k]=sum(m["sup"][n].get(k,0) for m in G for n in m["sides"])
        r["ports built"]=sum(C(m,"done_port") for m in G)
    if G[0]["navy"] and "sb" in G[0]: r.update(stage_b(G))
    cap=[m["capital"] for m in dec if m.get("capital")]
    if G[0]["navy"] and cap:
        r["wins with units landed <=5 turns before"]=sum(c["landed5"]>0 for c in cap); r["wins attack came from overseas group"]=sum(c["from_overseas"]>0 for c in cap)
        r["wins with a won landing <=2 steps, <=5 turns"]=sum(c["landing_near_5"] for c in cap)
    else: r["wins attack came from pocket"]=sum(c["from_overseas"]>0 for c in cap)
    return r
def stage_b(G):
    """Rows for contracts 16.9's stage B metrics (metrics.stage_b)."""
    N=len(G); r={}; B=[m["sb"] for m in G]; X=lambda k: sum(b[k] for b in B)
    ops=[o for m in G for o in m["ops"] if o["kind"]=="assault" and o["went"]]
    r["islands a game"]=round(X("islands")/N,2)
    r["islands taken by aggr/bal/turtle"]="/".join(str(sum(b["isl_taken"][s] for b in B)) for s in STR)
    r["  taken, held 3 turns later"]=f'{X("isl_taken_held3")}/{X("isl_taken_n3")}'
    r["  games with an island taken"]=sum(sum(b["isl_taken"].values())>0 for b in B)
    r["  first taken, median turn"]=med([b["isl_first_taken"][0] for b in B if b["isl_first_taken"]])
    r["  island landings went/won"]=f'{sum(o.get("island",False) for o in ops)}/{sum(o.get("island",False) and o.get("won",False) for o in ops)}'
    r["own islands retaken"]=X("isl_retaken")
    r["islands held by the enemy at the end"]=X("isl_foe_end")
    r["units on islands at the end, a game"]=round(X("isl_units_end")/N,2)
    if "isl_sit" in B[0]:
        sit=[v for b in B for v in b["isl_sit"].values()]
        r["  unit-turns on islands a game / most at once"]=f'{sum(v[0] for v in sit)/N:.1f} / {max((v[1] for v in sit),default=0)}'
        r["  sides with 3+ units on islands for 10+ turns"]=sum(v[2]>=10 for v in sit)
    dec=[m for m in G if m["winner"]]
    r["decided: winner held more enemy islands"]=f'{sum(m["sb"]["isl_gain_end"][m["winner"]]>max(v for k,v in m["sb"]["isl_gain_end"].items() if k!=m["winner"]) for m in dec)}/{len(dec)}'
    r["blockaded port-turns (end of turn)"]=X("blk_turns")
    r["  by aggr/bal/turtle"]="/".join(str(sum(b["blk_by"][s] for b in B)) for s in STR)
    r["  games with a blockade"]=sum(b["blk_turns"]>0 for b in B)
    runs=[x for b in B for x in b["blk_runs"]]
    r["  blockades / mean / longest, turns"]=f'{len(runs)} / {sum(runs)/max(1,len(runs)):.1f} / {max(runs,default=0)}'
    r["  ports blockaded at the end"]=X("blk_end")
    inc=sum(S(m,"income") for m in G)
    r["port income points a game"]=round(X("port_points")/N,1)
    r["% income from ports"]=round(100*X("port_points")/max(1,inc),1)
    r["income denied by blockade a game"]=round(X("blk_denied")/N,1)
    r["bombarded battles (ships att/def)"]=f'{X("bomb_battles")} ({X("bomb_att")}/{X("bomb_def")})'
    r["  games with a bombardment"]=sum(b["bomb_battles"]>0 for b in B)
    r["  bombarding side won (side-battles)"]=f'{X("bomb_won")}/{X("bomb_sides")}'
    r["  result flipped: for attacker/defender"]=f'{X("bomb_flip_att")}/{X("bomb_flip_def")} of {X("bomb_cf_n")}'
    L=[v for b in B for v in b["naval"].values()]
    for k in ("1","2","3"):
        t=[v["reached"][k] for v in L if k in v["reached"]]
        r[f"naval L{k} reached (nation-games), median turn"]=f'{len(t)}, {med(t)}'
    for s in STR:
        r[f"  naval level at end, {s} (mean)"]=round(sum(v["level"] for v in L if v["strat"]==s)/max(1,sum(v["strat"]==s for v in L)),2)
    l3=[o for o in ops if o.get("naval_lv",0)>=3]
    r["assault landings at naval L3 went/won"]=f'{len(l3)}/{sum(o.get("won",False) for o in l3)}'
    return r

def pairs(name):
    """Decided games and the median turn of decision, by leader pair (first named is map side A),
    then the games by outcome type (TYPES; a column only for a type some game of the arm has)."""
    G=load(name); print(name)
    ts=[t for t,n in outcomes(G).items() if n]
    print(f'{"pair":24}{"games":>7}{"decided":>9}{"A/B wins":>10}{"med end":>9}{"<=10":>6}'+"".join(f'{SHORT.get(t,t):>7}' for t in ts))
    for a in STR:
        for b in STR:
            x=[m for m in G if m["a"]==a and m["b"]==b]; d=[m for m in x if m["winner"]]; o=outcomes(x)
            print(f'{a+"-"+b:24}{len(x):>7}{len(d):>9}{str(sum(m["win_side"]=="A" for m in d))+"/"+str(sum(m["win_side"]=="B" for m in d)):>10}{str(med([m["turns"] for m in d])):>9}{sum(m["turns"]<=10 for m in d):>6}'+"".join(f'{o.get(t,0):>7}' for t in ts))

def paired(base,other):
    """Decided games of two arms on the same games (seed and pair), with McNemar's z on the games
    decided in only one of them. The pairing is weak where the arms' maps differ (islands, regions)."""
    key=lambda m:(m["seed"],m["a"],m["b"])
    A={key(m):bool(m["winner"]) for m in load(base)}; B={key(m):bool(m["winner"]) for m in load(other)}
    k=A.keys()&B.keys(); oa=sum(A[x] and not B[x] for x in k); ob=sum(B[x] and not A[x] for x in k)
    z=(ob-oa)/math.sqrt(max(1,oa+ob))
    print(f"{other}: {sum(B[x] for x in k)} decided vs {base} {sum(A[x] for x in k)} of {len(k)}; "
          f"only {base} {oa}, only {other} {ob}, McNemar z {z:+.1f}")

def show(names,filt=lambda m:True):
    R=[summary([m for m in load(n) if filt(m)]) for n in names]
    keys=[]; [keys.append(k) for r in R[::-1] for k in r if k not in keys]
    print(f'{"":46}'+"".join(f"{n[:24]:>26}" for n in names))
    for k in keys: print(f"{k:46}"+"".join(f"{str(r.get(k,'')):>26}" for r in R))
if __name__=="__main__":
    a=[x for x in sys.argv[1:] if not x.startswith("--")]
    if "--pairs" in sys.argv:
        for n in a: pairs(n)
    elif "--paired" in sys.argv:
        for n in a[1:]: paired(a[0],n)
    else: show(a)
    bad={n:len(v) for n,v in ERRORS.items() if v}
    if bad: print("crashed games (left out):",bad)
