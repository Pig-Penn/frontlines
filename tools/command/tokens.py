"""tokens.py [SEEDS] | tokens.py --games NAME...  (in the scratch folder, like play.py)

Briefing tokens with command on, by the Ollama leader's estimate (characters / 2.75, rounded up, as
tools/naval/tokens.py and tests/test_command_briefing_budget.py count; the leader's own estimate adds
TEMPLATE_TOKENS, 64, which is shown where it matters).

SEEDS (default 1-60): turn 1 of the default game (30 regions, every rule on, 1918), both nations:
  - a leader's static + situation + tool definitions (memory on: the tool loop's), with command on
    (generals free, and paid) against --no-command; contracts 17.9 budget 1 allows 600 more;
  - a general's prompt, static + situation, with 6 units in two front regions as the budget test
    builds it (17.9 budget 3: static 3,500, prompt 4,000), with a short directive and with one of
    300 characters; and its need with the 4,000-token reply cap.

--games NAME...: from data/NAME.jsonl written by play.py --tokens (whole 60-turn games), per arm:
  - every leader nation-turn's loop need: static + situation + tool definitions + 1,024 reply +
    2,048 headroom (local.DEFAULT_LOOP_OUTPUT_TOKENS, LOOP_HEADROOM_TOKENS); the largest, its game
    and turn, and how many pass 16,384 (also counting the 64 template tokens);
  - every general's prompt: static + situation, the largest, and its need with the 4,000 cap.
"""
import sys, json, math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
common.use_pkg()

from dataclasses import replace
from frontlines import mapgen
from frontlines.briefing import build_briefing, build_general_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders.local import (CHARS_PER_TOKEN, TEMPLATE_TOKENS, DEFAULT_LOOP_OUTPUT_TOKENS,
                                      LOOP_HEADROOM_TOKENS, _functions)
from frontlines.leaders.tools import specs_for
from frontlines.model import General, Settings, load_default_catalog, COMMAND_RULE_DEFAULTS
from frontlines.setup import initial_state

CAT = load_default_catalog()
LIMIT = 16384
LOOP = DEFAULT_LOOP_OUTPUT_TOKENS + LOOP_HEADROOM_TOKENS
GENERAL_MAX_TOKENS = 4000


def tok(*texts):
    return math.ceil(sum(len(t) for t in texts) / CHARS_PER_TOKEN)


def chars_tok(n):
    return math.ceil(n / CHARS_PER_TOKEN)


def settings(seed, gm, command, paid=False):
    st = Settings(seed=seed, fog=True, memory=True, economy=True, supply=True, tech=True, navy=True)
    if not command:
        return st
    ids = tuple(sorted(n.id for n in gm.nations))
    return replace(st, command=True, command_nations=ids, command_paid=ids if paid else ())


def leader_tokens(gm, st, nation, state=None, last=None):
    state = state or initial_state(gm, CAT, st)
    beliefs = update_beliefs(None, state, gm, CAT, st, [])
    b = build_briefing(state, gm, CAT, st, nation, last, beliefs=beliefs)
    tools = json.dumps(_functions(specs_for(b.static)))
    return tok(b.static_text()), tok(b.situation_text()), tok(tools), tok(b.static_text(), b.situation_text(), tools)


def with_general(gm, st, nation, directive=None):
    """As tests/test_command_briefing_budget.with_general: six units in two front regions under g1."""
    state = initial_state(gm, CAT, st)
    enemy = gm.enemy_of(nation)
    front = sorted(r for r, o in state.owners.items() if o == nation and any(
        state.owners[n] == enemy for n in gm.regions[r].neighbors))
    two = (front + [n for n in gm.regions[front[0]].neighbors if state.owners[n] == nation and n not in front])[:2]
    target = next(n for n in gm.regions[two[0]].neighbors if state.owners[n] == enemy)
    for i, u in enumerate(state.units_of(nation)[:6]):
        u.region = two[i % 2]; u.general = "g1"
    state.nations[nation].generals = {"g1": General("Voss", directive or f"Take {target}, then hold it.", 0, 0)}
    state.next_general_seq = 2
    return state


def long_text(n):
    return ("Directive holds the line and reports what the enemy brings up. " * 20)[:n - 1] + "."


def rng(v):
    v = sorted(v)
    return f"{v[0][0]} to {v[-1][0]}, median {v[len(v) // 2][0]}, largest seed {v[-1][1]} {v[-1][2]}"


def turn_one(seeds):
    added, added_paid, on_all, off_all, gs, gp, gp_long, gneed = [], [], [], [], [], [], [], []
    for s in seeds:
        gm = mapgen.generate_map(s, 30, geography=True, economy=True, navy=True)
        off, on, paid = settings(s, gm, False), settings(s, gm, True), settings(s, gm, True, True)
        for n in gm.nations:
            a = leader_tokens(gm, off, n.id); b = leader_tokens(gm, on, n.id); c = leader_tokens(gm, paid, n.id)
            added.append((b[3] - a[3], s, n.id)); added_paid.append((c[3] - a[3], s, n.id))
            on_all.append((b[3], s, n.id)); off_all.append((a[3], s, n.id))
            for d, out in ((None, gp), (long_text(COMMAND_RULE_DEFAULTS["directive_max_chars"]), gp_long)):
                state = with_general(gm, on, n.id, d)
                beliefs = update_beliefs(None, state, gm, CAT, on, [])
                g = build_general_briefing(state, gm, CAT, on, n.id, "g1", None, beliefs=beliefs)
                out.append((tok(g.static_text(), g.situation_text()), s, n.id))
                if d is None: gs.append((tok(g.static_text()), s, n.id))
                gneed.append((tok(g.static_text(), g.situation_text()) + GENERAL_MAX_TOKENS, s, n.id))
    print(f"turn 1, seeds {seeds[0]}-{seeds[-1]}, both nations ({len(added)} nation-seeds):")
    print(f"  leader static+situation+tools, --no-command: {rng(off_all)}")
    print(f"  leader static+situation+tools, command on:   {rng(on_all)}")
    print(f"  command adds (generals free): {rng(added)}; over 600: {sum(x[0] > 600 for x in added)}")
    print(f"  command adds (generals paid): {rng(added_paid)}; over 600: {sum(x[0] > 600 for x in added_paid)}")
    print(f"  loop need, command on (+{LOOP}): {max(on_all)[0] + LOOP} at most")
    print(f"  general (6 units) static: {rng(gs)}; over 3,500: {sum(x[0] > 3500 for x in gs)}")
    print(f"  general prompt, short directive: {rng(gp)}; over 4,000: {sum(x[0] > 4000 for x in gp)}")
    print(f"  general prompt, 300-char directive: {rng(gp_long)}; over 4,000: {sum(x[0] > 4000 for x in gp_long)}")
    print(f"  general need with the {GENERAL_MAX_TOKENS} reply cap: at most {max(gneed)[0]}")


def games(names):
    for name in names:
        lines = [json.loads(l) for l in open(f"data/{name}.jsonl")]
        lines = [m for m in lines if "tok" in m]
        lead, gen = [], []
        for m in lines:
            g = f"s{m['seed']} {m['a']}-{m['b']}"
            for turn, nat, gid, sc, uc, tc, nu, nd in m["tok"]:
                if gid:
                    gen.append((chars_tok(sc + uc), chars_tok(sc), chars_tok(uc), nu, g, turn, nat, gid))
                else:
                    need = math.ceil((sc + uc + tc) / CHARS_PER_TOKEN) + LOOP
                    lead.append((need, chars_tok(sc), chars_tok(uc), chars_tok(tc), nu, nd, g, turn, nat))
        if not lead:
            print(f"{name}: no token records (play.py --tokens)"); continue
        lead.sort(); top = lead[-1]
        sit = sorted(x[2] for x in lead)
        print(f"{name}: {len(lines)} games, {len(lead)} leader nation-turns, {len(gen)} general-turns")
        print(f"  leader loop need (static+situation+tools+{LOOP}): median {lead[len(lead) // 2][0]}, "
              f"largest {top[0]} ({top[6]} turn {top[7]} {top[8]}: static {top[1]}, situation {top[2]}, "
              f"tools {top[3]}, {top[4]} units, {top[5]} direct)")
        print(f"  over {LIMIT}: {sum(x[0] > LIMIT for x in lead)}; with the {TEMPLATE_TOKENS} template tokens: "
              f"{sum(x[0] + TEMPLATE_TOKENS > LIMIT for x in lead)}; within 1,000 of it: {sum(x[0] > LIMIT - 1000 for x in lead)}")
        print(f"  leader situation: median {sit[len(sit) // 2]}, largest {sit[-1]}; static "
              f"{min(x[1] for x in lead)} to {max(x[1] for x in lead)}; tools {min(x[3] for x in lead)} to {max(x[3] for x in lead)}")
        if gen:
            gen.sort(); g = gen[-1]
            p = [x[0] for x in gen]
            print(f"  general prompt (static+situation): median {p[len(p) // 2]}, largest {g[0]} ({g[4]} turn {g[5]} "
                  f"{g[6]} {g[7]}: static {g[1]}, situation {g[2]}, {g[3]} units); with the {GENERAL_MAX_TOKENS} "
                  f"reply cap {g[0] + GENERAL_MAX_TOKENS}; over 4,000: {sum(x > 4000 for x in p)}, units at most "
                  f"{max(x[3] for x in gen)}")


def main():
    if "--games" in sys.argv:
        games([a for a in sys.argv[1:] if not a.startswith("--")])
    else:
        args = [a for a in sys.argv[1:] if not a.startswith("--")]
        turn_one(common.seeds_of(args[0] if args else "1-60"))


if __name__ == "__main__":
    main()
