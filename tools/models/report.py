"""What the models did in a run (read only). usage: report.py RUN_DIR [--turns] [--texts]

Reads the turn files of a finished or running game and prints, per nation and
seat (leader, generals, adviser): calls, misses with their reasons, time,
tokens and rejected orders; then which rules the leaders used: staff, peace,
designs, builds, constructions, research, ships, landings, documents and tools.
``--turns`` adds a line per nation and turn, ``--texts`` the directives,
reports, questions, papers, messages and commentary.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from pathlib import Path


def load(run: Path) -> tuple[dict, list[dict]]:
    def read(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))
    return read(run / "run.json"), [read(p) for p in sorted((run / "turns").glob("turn_*.json"))]


def ascii_text(value: object) -> str:
    return " ".join(str(value).split()).encode("ascii", "replace").decode("ascii")


def as_list(value: object) -> list:
    return value if isinstance(value, list) else []


def seat_line(name: str, entries: list[dict]) -> str:
    asked = [e for e in entries if e.get("miss_reason") != "unpaid"]
    if not asked:
        return f"  {name}: never asked"
    times = [e.get("latency_s") or 0.0 for e in asked]
    prompt = [(e.get("usage") or {}).get("input_tokens", 0) for e in asked]
    out = [(e.get("usage") or {}).get("output_tokens", 0) for e in asked]
    misses = Counter(e.get("miss_reason") for e in asked if e.get("missed_deadline"))
    return (f"  {name}: asked {len(asked)}, missed {sum(misses.values())} {dict(misses) or ''}; "
            f"time median {statistics.median(times):.0f}s, longest {max(times):.0f}s; "
            f"tokens in/out median {statistics.median(prompt):.0f}/{statistics.median(out):.0f}")


def used(raw: object) -> dict:
    """The non-empty parts of a leader's raw orders, with their sizes."""
    if not isinstance(raw, dict):
        return {}
    parts = {}
    for key, value in raw.items():
        if value in (None, "", [], {}, "none") or key == "commentary":
            continue
        parts[key] = len(value) if isinstance(value, (list, dict)) else value
    return parts


def report(run: Path, turns: bool, texts: bool) -> None:
    manifest, files = load(run)
    played = [f for f in files if f["turn"] > 0]
    outcome = manifest.get("outcome") or {}
    print(f"{run.name}: {len(played)} turns, {manifest['status']}, "
          f"{outcome.get('type')} winner {outcome.get('winner')}")
    for nation in manifest["nations"]:
        nid = nation["id"]
        print(f"\n{nid} ({json.dumps(nation['leader'])})")
        rows = [f["record"] for f in played]
        print(seat_line("leader", [r["leaders"][nid] for r in rows]))
        generals = [e for r in rows for e in ((r.get("generals") or {}).get(nid) or {}).values()]
        if generals:
            print(seat_line("generals", generals))
        advisers = [e for e in ((r.get("advisers") or {}).get(nid) for r in rows) if e]
        if advisers:
            print(seat_line("adviser", advisers))

        reasons: Counter = Counter()
        for r in rows:
            reasons.update("leader: " + ascii_text(x["reason"])[:110]
                           for x in r["rejections"].get(nid, []))
        for e in generals:
            reasons.update("general: " + ascii_text(x["reason"])[:110]
                           for x in e.get("rejections", []))
        print(f"  rejected orders: {sum(reasons.values())}")
        for reason, count in reasons.most_common(12):
            print(f"    {count} x {reason}")

        sections: Counter = Counter()
        staff: Counter = Counter()
        peace: Counter = Counter()
        tools: Counter = Counter()
        for r in rows:
            raw = r["orders"].get(nid)
            sections.update(used(raw).keys())
            if isinstance(raw, dict):
                staff.update(str(i.get("action")) for i in as_list(raw.get("command"))
                             if isinstance(i, dict))
                if isinstance(raw.get("peace"), str):
                    peace[raw["peace"]] += 1
            tools.update(c.get("tool") for c in r["leaders"][nid].get("tool_calls", []))
        print(f"  turns with each order section: {dict(sections)}")
        print(f"  staff actions: {dict(staff)}; peace: {dict(peace)}; tools: {dict(tools)}")
        events = Counter(e["type"] for r in rows for e in r["events"]
                         if nid in (e.get("nation"), e.get("by")))
        print(f"  events: {dict(events)}")
        built = Counter(e.get("unit_type") for r in rows for e in r["events"]
                        if e["type"] == "build_started" and e.get("nation") == nid)
        last = played[-1]["state"] if played else files[-1]["state"]
        state = last["nations"][nid]
        print(f"  built: {dict(built)}; designs: {json.dumps(state.get('designs'))}")
        tech = {k: v["level"] for k, v in (state.get("tech") or {}).items()}
        print(f"  at the end: {sum(r["owner"] == nid for r in last["regions"].values())} regions, "
              f"{state['production_points']} points unspent, men {state.get('manpower')}, "
              f"tech {tech}")

        if turns or texts:
            for f in played:
                r, raw = f["record"], f["record"]["orders"].get(nid)
                entry = r["leaders"][nid]
                print(f"  T{f['state']['turn']:>2} {entry['latency_s']:.0f}s "
                      f"steps {entry.get('steps')} miss {entry['miss_reason']} "
                      f"rejected {len(r['rejections'].get(nid, []))} {used(raw)}"[:400])
                if not texts:
                    continue
                print("      says:", ascii_text(entry.get("commentary"))[:300])
                message = (r.get("messages") or {}).get(nid)
                if message:
                    print("      to the enemy:", ascii_text(message)[:300])
                if isinstance(raw, dict):
                    for key in ("command", "design", "peace"):
                        if raw.get(key) not in (None, [], "none"):
                            print(f"      {key}:", ascii_text(json.dumps(raw[key]))[:600])
                for gid, g in ((r.get("generals") or {}).get(nid) or {}).items():
                    orders = (g.get("orders") or {}).get("unit_orders") \
                        if isinstance(g.get("orders"), dict) else None
                    print(f"      {gid} {ascii_text(g['name'])} ({len(g['units'])} units, "
                          f"{len(as_list(orders))} orders, miss {g['miss_reason']}):",
                          ascii_text(g.get("report"))[:300])
                paper = (r.get("advisers") or {}).get(nid)
                if paper:
                    print(f"      adviser (miss {paper.get('miss_reason')}):",
                          ascii_text(paper.get("question")), "->",
                          ascii_text(paper.get("paper"))[:800])


if __name__ == "__main__":
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    paths = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not paths or flags - {"--turns", "--texts"}:
        sys.exit(__doc__)
    for path in paths:
        report(Path(path), "--turns" in flags, "--texts" in flags)
