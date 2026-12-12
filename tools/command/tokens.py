"""tokens.py [SEEDS] | tokens.py --games NAME... [--base=BASE]  (in the scratch folder, like play.py)

Briefing tokens with command on, by the Ollama leader's estimate (characters / 2.75, rounded up, as
tools/naval/tokens.py and tests/test_command_briefing_budget.py count; the leader's own estimate adds
TEMPLATE_TOKENS, 64, which is shown where it matters).

SEEDS (default 1-60): turn 1 of the default game (30 regions, every rule on, 1918), both nations:
  - a leader's static + situation + tool definitions (memory on: the tool loop's), with command on
    (generals free, and paid) against --no-command; contracts 17.9 budget 1 allows 600 more;
  - a general's prompt, static + situation, with 6 units in two front regions as the budget test
    builds it (17.9 budget 3: static 3,500, prompt 4,000), with a short directive and with one of
    300 characters; and its need with the 4,000-token reply cap;
  - stage B (contracts 17.25): what an adviser seat with no adviser adds to the leader's turn 1,
    free and paying (budget 1: 160 / 185), and the adviser's static (budget 3: 5,600) and prompt
    with the scripted question and no paper, free and paying.

--games NAME...: from data/NAME.jsonl written by play.py --tokens (whole 60-turn games), per arm:
  - every leader nation-turn's loop need: static + situation + tool definitions + 64 template +
    1,024 reply + 2,048 headroom (local.DEFAULT_LOOP_OUTPUT_TOKENS, LOOP_HEADROOM_TOKENS), the
    need as contracts 17.31 counts it; the largest, its game and turn, how many pass 16,384 and how
    many are within 1,000 of it; and (phase 7, contracts 18.14's second table) the nation-turns
    whose situation has an ENDINGS block, the largest block in tokens (its heading and blank line
    included) and the lapse lines the leaders read (the lines play.py wrote before
    phase 7 have neither, and print nothing); and (phase 7 stage B, contracts 19.7, 19.14 point 15)
    the nation-turns whose situation has a design section, the largest sections in tokens (YOUR
    DESIGNS and ENEMY DESIGNS [SEEN] with their blank lines), and the largest DESIGNS section of a
    general;
  - with --base=BASE (an arm on the same seeds, e.g. the stage A arm): what each leader seat-turn
    needs more than the same seat-turn of BASE (paired by game, turn and nation; with free
    scripted advisers the games are the same, otherwise only roughly);
  - with an adviser seat: the YOUR ADVISER section and the papers the leader read, and the need
    had every question and paper been at its limit (160 and 800 characters, the longer question
    line);
  - every adviser's prompt (static + situation + 64 template), as played and at the limits, and
    the context Ollama's single call would pick for it (local.pick_context over 8,192 / 16,384 /
    32,768) with the default 1,536-token reply and with the 4,000 cap (ADVISER_MAX_TOKENS, what a
    thinking model gets); and how often that need passes the leader's own that turn (the context
    size is shared by host and model, and only grows);
  - every general's prompt: static + situation, the largest, and its need with the 4,000 cap.
"""
import sys, json, math
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
common.use_pkg()

from dataclasses import replace
from frontlines import mapgen
from frontlines.briefing import build_briefing, build_general_briefing, build_adviser_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders.local import (CHARS_PER_TOKEN, TEMPLATE_TOKENS, DEFAULT_LOOP_OUTPUT_TOKENS,
                                      LOOP_HEADROOM_TOKENS, _functions, CONTEXT_SIZES,
                                      DEFAULT_OUTPUT_TOKENS, ADVISER_MAX_TOKENS)
from frontlines.leaders.tools import specs_for
from frontlines.model import (Adviser, General, Settings, load_default_catalog, COMMAND_RULE_DEFAULTS,
                              ADVISER_RULE_DEFAULTS)
from frontlines.setup import initial_state
from frontlines.leaders.scripted import SCRIPTED_QUESTION

CAT = load_default_catalog()
LIMIT = 16384
LOOP = DEFAULT_LOOP_OUTPUT_TOKENS + LOOP_HEADROOM_TOKENS
GENERAL_MAX_TOKENS = 4000
QUESTION_CHARS = ADVISER_RULE_DEFAULTS["question_max_chars"]
PAPER_CHARS = ADVISER_RULE_DEFAULTS["paper_max_chars"]


def tok(*texts):
    return math.ceil(sum(len(t) for t in texts) / CHARS_PER_TOKEN)


def chars_tok(n):
    return math.ceil(n / CHARS_PER_TOKEN)


def settings(seed, gm, command, paid=False, adviser=False):
    st = Settings(seed=seed, fog=True, memory=True, economy=True, supply=True, tech=True, navy=True)
    if not command:
        return st
    ids = tuple(sorted(n.id for n in gm.nations))
    return replace(st, command=True, command_nations=ids, command_paid=ids if paid else (),
                   adviser_nations=ids if adviser else (), adviser_paid=ids if adviser and paid else ())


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
    seat_free, seat_paid, astatic, aprompt = [], [], {False: [], True: []}, {False: [], True: []}
    for s in seeds:
        gm = mapgen.generate_map(s, 30, geography=True, economy=True, navy=True)
        for paid in (False, True):
            on, seat = settings(s, gm, True, paid), settings(s, gm, True, paid, adviser=True)
            for n in gm.nations:
                (seat_paid if paid else seat_free).append(
                    (leader_tokens(gm, seat, n.id)[3] - leader_tokens(gm, on, n.id)[3], s, n.id))
                state = initial_state(gm, CAT, seat)
                state.nations[n.id].adviser = Adviser(SCRIPTED_QUESTION, 0, 0)
                beliefs = update_beliefs(None, state, gm, CAT, seat, [])
                a = build_adviser_briefing(state, gm, CAT, seat, n.id, None, beliefs=beliefs)
                astatic[paid].append((tok(a.static_text()), s, n.id))
                aprompt[paid].append((tok(a.static_text(), a.situation_text()), s, n.id))
    print(f"  stage B: an adviser seat with no adviser adds, free: {rng(seat_free)}; over 160: "
          f"{sum(x[0] > 160 for x in seat_free)}; paying: {rng(seat_paid)}; over 185: {sum(x[0] > 185 for x in seat_paid)}")
    for paid in (False, True):
        w = "paying (generals too, as --command-cost all)" if paid else "free"
        print(f"  adviser static, {w}: {rng(astatic[paid])}; over 5,600: {sum(x[0] > 5600 for x in astatic[paid])}")
        print(f"  adviser prompt, {w}, scripted question, no paper (+{TEMPLATE_TOKENS} template on Ollama): "
              f"{rng(aprompt[paid])}")


def _med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else None


def _ctx(need):
    """The context Ollama's single call picks for a need (local.pick_context), or "none"."""
    return next((c for c in CONTEXT_SIZES if c >= need), "none")


def _ctx_line(needs):
    c = Counter(_ctx(x) for x in needs)
    return " / ".join(f"{c.get(k, 0)}" for k in (*CONTEXT_SIZES, "none"))


def games(names, base=None):
    """The in-play measurements of each arm (see the module docstring)."""
    base_need = load_needs(base) if base else None
    for name in names:
        lines = [json.loads(l) for l in open(f"data/{name}.jsonl")]
        lines = [m for m in lines if "tok" in m]
        lead, gen, adv = [], [], []
        for m in lines:
            g = f"s{m['seed']} {m['a']}-{m['b']}"
            for row in m["tok"]:
                turn, nat, gid, sc, uc, tc, nu, nd = row[:8]
                sec, lim, paper = (row[8:11] if len(row) > 8 else (0, 0, 0))
                end_chars, lapses = (row[11:13] if len(row) > 12 else (None, None))
                des = row[13] if len(row) > 13 else None
                if gid == "adviser":
                    adv.append((chars_tok(sc + uc) + TEMPLATE_TOKENS, chars_tok(sc), chars_tok(uc),
                                chars_tok(sc + lim) + TEMPLATE_TOKENS, paper, g, turn, nat))
                elif gid:
                    gen.append((chars_tok(sc + uc), chars_tok(sc), chars_tok(uc), nu, g, turn, nat, gid,
                                None if des is None else chars_tok(des)))
                else:
                    need = chars_tok(sc + uc + tc) + LOOP
                    need_lim = chars_tok(sc + uc - sec + lim + tc) + LOOP
                    lead.append((need, chars_tok(sc), chars_tok(uc), chars_tok(tc), nu, nd, g, turn, nat,
                                 chars_tok(sec), chars_tok(lim), paper, need_lim,
                                 None if end_chars is None else chars_tok(end_chars), lapses,
                                 None if des is None else chars_tok(des)))
        if not lead:
            print(f"{name}: no token records (play.py --tokens)"); continue
        lead.sort(); top = lead[-1]
        sit = sorted(x[2] for x in lead)
        T = TEMPLATE_TOKENS
        print(f"{name}: {len(lines)} games, {len(lead)} leader nation-turns, {len(gen)} general-turns, "
              f"{len(adv)} adviser-turns")
        print(f"  leader loop need (static+situation+tools+{LOOP}, then +{T} template): median "
              f"{lead[len(lead) // 2][0] + T}, largest {top[0] + T} ({top[6]} turn {top[7]} {top[8]}: static "
              f"{top[1]}, situation {top[2]}, tools {top[3]}, {top[4]} units, {top[5]} direct)")
        print(f"  over {LIMIT}: {sum(x[0] + T > LIMIT for x in lead)} (without the template: "
              f"{sum(x[0] > LIMIT for x in lead)}); within 1,000 of it: {sum(x[0] + T > LIMIT - 1000 for x in lead)}")
        print(f"  leader situation: median {sit[len(sit) // 2]}, largest {sit[-1]}; static "
              f"{min(x[1] for x in lead)} to {max(x[1] for x in lead)}; tools {min(x[3] for x in lead)} to {max(x[3] for x in lead)}")
        ends = [x for x in lead if x[13] is not None]
        if ends:
            blocks = [x for x in ends if x[13]]
            big = max(blocks, key=lambda x: x[13]) if blocks else None
            print(f"  ENDINGS (phase 7): {len(blocks)} of {len(ends)} nation-turns with the block; largest "
                  + (f"{big[13]} tokens ({big[6]} turn {big[7]} {big[8]})" if big else "-")
                  + f"; lapse lines {sum(x[14] for x in ends)}")
        des = [x for x in lead if x[15] is not None]
        if des:
            with_des = [x for x in des if x[15]]
            big = max(with_des, key=lambda x: x[15]) if with_des else None
            over = [x for x in lead if x[0] + T > LIMIT]
            print(f"  DESIGNS (stage B): {len(with_des)} of {len(des)} nation-turns with a design section; largest "
                  + (f"{big[15]} tokens ({big[6]} turn {big[7]} {big[8]})" if big else "-")
                  + f"; of the {len(over)} over {LIMIT}, "
                  f"{sum(x[0] + T - x[15] > LIMIT for x in over)} would be over without their sections")
            gdes = [x for x in gen if x[8]]
            if gdes:
                gb = max(gdes, key=lambda x: x[8])
                print(f"  general DESIGNS section: {len(gdes)} of {len(gen)} general-turns; largest {gb[8]} tokens "
                      f"({gb[4]} turn {gb[5]} {gb[6]} {gb[7]})")
        if base_need is not None:
            added = sorted(x[0] - base_need[(x[6], x[7], x[8])] for x in lead if (x[6], x[7], x[8]) in base_need)
            if added:
                print(f"  added against {base} on the same seat-turns ({len(added)} of {len(lead)}): "
                      f"{added[0]} to {added[-1]}, median {_med(added)}")
        seat = [x for x in lead if x[9]]
        if seat:
            withp = [x for x in seat if x[11]]
            secs = sorted(x[9] for x in seat)
            print(f"  YOUR ADVISER section: median {_med(secs)}, largest {secs[-1]} tokens; with a paper "
                  f"{len(withp)} nation-turns, paper chars median {_med([x[11] for x in withp])}, longest "
                  f"{max((x[11] for x in withp), default=0)}")
            lim = sorted(seat, key=lambda x: x[12]); lt = lim[-1]
            print(f"  at the limits (question {QUESTION_CHARS}, paper {PAPER_CHARS} characters, the longer question "
                  f"line): section {max(x[10] for x in seat)} tokens; need largest {lt[12] + T} ({lt[6]} turn {lt[7]} "
                  f"{lt[8]}), over {LIMIT}: {sum(x[12] + T > LIMIT for x in seat)}, within 1,000: "
                  f"{sum(x[12] + T > LIMIT - 1000 for x in seat)}")
        if adv:
            adv.sort(); a = adv[-1]
            p = [x[0] for x in adv]; pl = sorted(x[3] for x in adv)
            st = sorted({x[1] for x in adv})
            print(f"  adviser prompt (static+situation+{T}): static {st[0]} to {st[-1]}; prompt median {_med(p)}, "
                  f"largest {a[0]} ({a[5]} turn {a[6]} {a[7]}: situation {a[2]}); at the limits median "
                  f"{_med(pl)}, largest {pl[-1]}")
            for reply in (DEFAULT_OUTPUT_TOKENS, ADVISER_MAX_TOKENS):
                print(f"  adviser context with a {reply}-token reply, turns at {' / '.join(map(str, CONTEXT_SIZES))} "
                      f"/ none: {_ctx_line(x + reply for x in p)}; at the limits: {_ctx_line(x + reply for x in pl)}; "
                      f"largest need {p[-1] + reply} ({pl[-1] + reply} at the limits)")
            lmax = {}
            for x in lead: lmax[(x[6], x[7], x[8])] = x[0] + T
            past = sum(x[0] + ADVISER_MAX_TOKENS > lmax.get((x[5], x[6], x[7]), 0) for x in adv)
            print(f"  adviser-turns whose need at the 4,000 cap passes the leader's loop need that turn: {past}")
        if gen:
            gen.sort(); g = gen[-1]
            p = [x[0] for x in gen]
            print(f"  general prompt (static+situation): median {p[len(p) // 2]}, largest {g[0]} ({g[4]} turn {g[5]} "
                  f"{g[6]} {g[7]}: static {g[1]}, situation {g[2]}, {g[3]} units); with the {GENERAL_MAX_TOKENS} "
                  f"reply cap {g[0] + GENERAL_MAX_TOKENS}; over 4,000: {sum(x > 4000 for x in p)}, units at most "
                  f"{max(x[3] for x in gen)}")


def load_needs(name):
    """(game, turn, nation) -> a leader's loop need without the template, from data/name.jsonl."""
    out = {}
    for l in open(f"data/{name}.jsonl"):
        m = json.loads(l)
        for row in m.get("tok") or []:
            if not row[2]:
                out[(f"s{m['seed']} {m['a']}-{m['b']}", row[0], row[1])] = chars_tok(sum(row[3:6])) + LOOP
    return out


def main():
    if "--games" in sys.argv:
        base = next((a[7:] for a in sys.argv if a.startswith("--base=")), None)
        games([a for a in sys.argv[1:] if not a.startswith("--")], base)
    else:
        args = [a for a in sys.argv[1:] if not a.startswith("--")]
        turn_one(common.seeds_of(args[0] if args else "1-60"))


if __name__ == "__main__":
    main()
