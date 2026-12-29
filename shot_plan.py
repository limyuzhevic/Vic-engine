#!/usr/bin/env python3
"""Shot plan: tie every narrated event to a concrete on-screen beat, then compile it into plan.json.

Made for the automatic "In this town" Shorts (2026-12-26): the narration kept saying things the picture never showed.
Now an orchestrator (director) plans the whole video first as a SHOT PLAN, a checker rejects any narrated event with
no matching beat, any beat the engine can't do and any prop the sets agent couldn't supply, and only then is the
plan compiled for the render. The render follows the beats, so the visuals land on the words that narrate them.

    python shot_plan.py caps [--out capabilities.json]     what the engine can really do (read from its own code)
    python shot_plan.py check <shot.json> [--report <sets_report.json>] [--strict]
                                                             problems as JSON (empty list = passes);
                                                             --strict exits 2 when problems remain
    python shot_plan.py compile <shot.json> <clip> [--fit] [--strict] [--report <sets_report.json>]
                                                             -> <clip>/plan.json + <clip>/sets_need.json
                                                             (--fit: run make_video check and fall back to the
                                                              automatic camera on beats whose planned shots fail;
                                                              --strict refuses to compile/write a renderable
                                                              plan when problems remain, and on success also
                                                              writes <clip>/shot.json + hash-bound <clip>/gate.json)
    python shot_plan.py fit <clip> [--strict]              camera fit only (after the sets agent placed its props);
                                                             --strict exits 2 if camera problems are left over
    python shot_plan.py verify <shot.json> <clip> [--strict] after the sets agent: beats whose prop could not be
                                                             fetched -> problems (<clip>/shot_verify.json);
                                                             --strict exits 2 when problems remain
    python shot_plan.py gate <clip> [--shot <shot.json>] [--gate <gate.json>] [--require]
                                                             re-verify gate.json hashes + shot problems;
                                                             exit 4 on a hash mismatch / stale gate
    python shot_plan.py frames <shot.json> <clip> <mp4> <outdir> [--n 5]   keyframes at planned beats (vision check)

Exit codes: 0 = pass, 2 = blocking shot-plan problems, 3 = invalid input, 4 = gate/hash mismatch.
Without --strict, check/verify/compile are ADVISORY ONLY and must not be used to authorize a render.

SHOT PLAN (the director writes it; one entry in "lines" per narration sentence, same order as the script)
{"cast": {"leo": "red", "mia": "mia"},
 "needs": [{"name": "trophy", "query": "gold trophy", "height": 4}],       objects only the sets agent can supply
 "lines": [
  {"arc": "start", "text": "In this town, if you sneeze, you get a trophy.", "set": "park",
   "place": {"leo": [-3, 1, 30], "mia": [3, 1, -30]},
   "events": ["Leo sneezes", "a trophy falls next to Leo"],              every concrete thing the line says happens
   "beats": [
     {"event": 0, "covers": "sneeze", "who": "leo", "do": "shock", "camera": "close"},
     {"event": 1, "covers": "trophy", "prop": "trophy", "anim": "drop", "pos": [4, -2], "camera": "wide"},
     {"event": 1, "covers": "get", "who": "mia", "do": "point", "xy": [4, -2]}]}]}

Beat kinds: an actor verb ({"who", "do": <verb>, args}), a prop ({"prop": <placed prop or a needs name>, "anim":
appear|vanish|move|hop|spin|bob|drop|rise|grow|shake, "pos": [x, y]}), {"do": "sign", "text", "over": role},
{"do": "bus"} (school_front), {"do": "crowd"} (6+ extras), {"do": "sfx", "name"}. "covers" = the exact words of the
line this beat shows (its first word is where the action lands), "camera" = wide | medium | close, "on" = who the
camera frames (default: the beat's actor).
"""
import argparse
import datetime
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(ROOT, "bounce")
sys.path[:0] = [ROOT, os.path.join(B, "core"), os.path.join(B, "moves"), os.path.join(B, "camera"), os.path.join(B, "tools")]
import propinfo  # noqa: E402

ARC = ["start", "problem", "loophole", "solution", "ending"]
CAMERAS = ["wide", "medium", "close"]
PROP_ANIMS = ["appear", "vanish", "move", "hop", "spin", "bob", "drop", "rise", "grow", "shake"]
SPECIAL = ["sign", "bus", "crowd", "sfx"]
WALKERS = ("walk", "run", "scurry", "carry", "ride")
HOOK_VERBS = ("run", "scurry", "fall", "fall_back", "drop", "jump", "pop", "fly", "sink", "walk", "turkey", "vanish",
              "hop", "ride")
# what the director may say for a verb (only verbs that plan_story.py really implements are offered, see caps())
VERB_ARGS = {
    "walk": "to [x,y]", "run": "to [x,y]", "scurry": "to [x,y]", "carry": "to [x,y] (walks with arms full)",
    "fall": "face, direction 1|-1 (the impact lands on the covered word)", "fall_back": "(falls flat on their back)", "get_up": "(gets up after a fall)",
    "help_up": "target role", "drop": "height (the PERSON falls out of the sky; not dropping an object)", "pop": "(the PERSON pops up out of the floor)",
    "sink": "to depth 1-3 (the person sinks into the floor)", "slide": "dist (the person skids along the floor after a fall; not a playground slide)", "backwards": "dist (steps back in surprise)",
    "jump": "height, dx, dy", "hop": "(small happy hop)", "fly": "h 3-6 (hovers up)", "land": "(lands after fly)", "pose": "pose, face (body pose)",
    "face": "face (changes expression)", "look": "turn (looks left/right)", "nod": "(nods yes)", "shock": "(gasp, arms up)", "wave": "(waves hello)", "point": "xy [x,y]",
    "turn": "yaw (turns to face a way)", "hide": "(the person disappears; show brings them back)", "show": "(reappears after hide)", "vanish": "(poof of sparkles, gone)", "sit": "on chair1-5|bench1-4|bed|floor",
    "stand": "(stands up after sit)", "sleep": "(bedroom bed)", "lie": "(lies down)", "eat": "item cookie|pizza_slice|cake_slice|cupcake|sandwich|ice_cream|donut|apple", "hold": "item (hand item)",
    "give": "to role, item", "hug": "to role", "high_five": "to role", "selfie": "(holds up a phone)",
    "photo": "target role", "ride": "to [x,y] (bike)", "turkey": "(the person poofs into a turkey)",
    "unturkey": "(turns back from a turkey)", "bug": "to 1 spots|2 antennae|3 wings", "cure": "(bug spots/antennae/wings go away)", "draw": "on role",
    "scoop": "target role (lifts them up)", "clap": "n 1-5 (claps hands in front of the chest)",
}
NOT_FOR_AGENTS = {"alive", "sfx", "loop", "rock_race"}       # internal / needs special set-up
ARG_KEYS = ("to", "face", "direction", "height", "dx", "dy", "h", "pose", "turn", "xy", "yaw", "on", "item", "target",
            "dist", "dur", "until", "side", "stop")
ROLE_ARGS = {"give": "to", "hug": "to", "high_five": "to", "help_up": "target", "photo": "target", "scoop": "target",
             "draw": "on"}
SIGN_OK = re.compile(r"\b(say|says|said|rule|rules|sign|read|reads|call|called|name|named|declare|declares|declared|"
                     r"word|words|label|count|counts|score|number|spell|spells|spelled|write|writes|wrote)\b", re.I)
BANNED_NEEDS = re.compile(r"\b(gun|guns|rifle|pistol|sword|knife|knives|bomb|weapon|grenade|dog|cat|horse|cow|pig|"
                          r"bird|fish|shark|lion|tiger|bear|dinosaur|dragon|person|people|man|woman|kid|baby|water|"
                          r"pool|lake|ocean|river|fire|flame|flames|explosion|smoke)\b", re.I)

EXIT_OK, EXIT_BLOCKING, EXIT_INVALID, EXIT_GATE = 0, 2, 3, 4
GATE_SCHEMA = "vic.gate/1"
# Beat verb -> narration/event words that mean the OPPOSITE action. A beat that stages the
# opposite of what the line says is blocking (owner: director), never a silent substitution.
OPPOSITE_WORDS = {
    "show": {"hide", "hides", "hidden", "hiding", "vanish", "vanishes", "disappear", "disappears", "gone"},
    "hide": {"show", "shows", "appear", "appears", "reappear", "reappears", "visible"},
    "vanish": {"show", "shows", "appear", "appears", "reappear", "reappears"},
    "stand": {"sit", "sits", "sitting", "sat", "lie", "lies", "lying", "sleep", "sleeps", "asleep"},
    "sit": {"stand", "stands", "standing", "stood"},
    "lie": {"stand", "stands", "standing", "stood"},
    "sleep": {"wake", "wakes", "woke", "awake", "stand", "stands"},
    "get_up": {"fall", "falls", "fell", "falling", "knocked", "trip", "trips", "slip", "slips"},
    "fall": {"stand", "stands", "standing", "stood", "get_up", "gets_up"},
    "fall_back": {"stand", "stands", "standing", "stood", "get_up", "gets_up"},
    "fly": {"land", "lands", "landed"},
    "land": {"fly", "flies", "flying", "hover", "hovers"},
    "sink": {"rise", "rises", "rose", "pop", "pops"},
    "pop": {"sink", "sinks", "sank"},
}
_KIND_CODES = {
    "arc": "ARC_BREAK", "empty": "EMPTY_SHOT_PLAN", "text": "LINE_TEXT", "set": "UNKNOWN_SET",
    "unshown": "UNSHOWN_EVENT", "events": "UNSHOWN_EVENT", "covers": "TIMING_ANCHOR_MISSING",
    "prop": "UNKNOWN_PROP", "prop_unavailable": "SETS_SKIPPED_PROP", "anim": "UNKNOWN_PROP_ANIM",
    "who": "CAST_MISSING", "cast": "CAST_MISSING", "action": "UNKNOWN_VERB", "arg": "ACTION_INCOMPLETE",
    "camera": "CAMERA_SUBJECT_NOT_VISIBLE", "sign_only": "UNSHOWN_EVENT", "hook": "HOOK_NO_MOTION",
    "loophole": "ARC_BREAK", "picture": "UNCOVERED_PICTURE_WORD", "compile": "COMPILE_FAILED",
    "length": "LINE_LENGTH", "needs": "NEEDS_OVER_LIMIT", "opposite": "OPPOSITE_ACTION",
    "gate": "GATE_FAILED", "gate_missing": "GATE_MISSING", "gate_hash": "GATE_HASH_MISMATCH",
}


def _words(text):
    return [w for w in str(text or "").split() if w.strip()]


def _norm(w):
    return re.sub(r"[^a-z0-9']", "", str(w).lower())


# ------------------------------------------------------------------ capabilities (from the engine's own code)
def caps():
    """Everything a shot plan may use, read from the code that renders it (never a hand-kept list)."""
    import propinfo
    import setinfo
    import act
    src = open(os.path.join(B, "tools", "plan_story.py"), encoding="utf8").read()
    body = src[src.index("def build_beat"):]
    verbs = set(re.findall(r'verb == "([a-z_]+)"', body))
    for grp in re.findall(r"verb in \(([^)]*)\)", body):
        verbs |= set(re.findall(r'"([a-z_]+)"', grp))
    verbs -= NOT_FOR_AGENTS
    internal = set(getattr(propinfo, "INTERNAL", ()))          # placeholder stand-ins: the engine's own, never planned
    hand = sorted(k for k in getattr(propinfo, "HAND", []) if k not in internal)
    placed = sorted(k for k in propinfo.PROPS if k not in hand and k not in internal)
    faces_dir = os.path.join(ROOT, "assets", "generated", "faces_classic")
    faces = sorted(os.path.splitext(f)[0] for f in os.listdir(faces_dir) if f.endswith(".png")) if os.path.isdir(faces_dir) else []
    avatars = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "assets", "avatars_classic", "*")) if os.path.isdir(p))
    sfx_src = open(os.path.join(ROOT, "audio_tools", "mix.py"), encoding="utf8").read()
    sfx = sorted(set(re.findall(r"^    '([a-z_]+)': lambda", sfx_src, re.M)) |
                 {os.path.basename(f).rsplit(".", 1)[0] for f in glob.glob(os.path.join(ROOT, "assets", "sfx", "*.wav"))
                  if not re.search(r"_\d+\.wav$", f)})
    sa = open(os.path.join(ROOT, "sets_agent.py"), encoding="utf8").read()
    anims = ["appear", "vanish"] + [a for a in re.findall(r't == "([a-z]+)"', sa) if a in PROP_ANIMS]
    try:
        import creatures  # noqa: F401  (needs bpy-free import)
        cre = list(creatures.STYLES)
    except Exception:  # noqa: BLE001
        m = re.search(r"STYLES = \(([^)]*)\)", open(os.path.join(B, "render", "creatures.py"), encoding="utf8").read())
        cre = re.findall(r'"([a-z_]+)"', m.group(1)) if m else []
    return {
        "verbs": {v: VERB_ARGS.get(v, "") for v in sorted(verbs)},
        "hook_verbs": sorted(v for v in HOOK_VERBS if v in verbs),
        "sets": {k: list(v.get("stage") or ()) for k, v in setinfo.SETS.items()},
        "placed_props": placed, "hand_items": hand, "faces": faces, "poses": sorted(act.POSES),
        "avatars": avatars, "sfx": sfx, "prop_anims": sorted(set(anims), key=PROP_ANIMS.index),
        "creatures": ["turkey", "pigeon"] + cre, "specials": SPECIAL, "cameras": CAMERAS,
        "picture_words": [[e["words"], e["need"]] for e in json.load(open(os.path.join(B, "core", "picture_words.json"),
                                                                                encoding="utf8"))["entries"]],
        "sets_agent": {"max_items": 3, "never": "weapons, people, animals, water, fire, explosions",
                       "anims": [a for a in anims if a not in ("appear", "vanish")]},
        "story_format": _story_catalog(),
    }


def _story_catalog():
    """Story formats, story sets, events and their trigger words (story_format.py) for the story agent / checker."""
    try:
        sys.path.insert(0, ROOT)
        import story_format
        return json.loads(json.dumps(story_format.catalog(), default=list))
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:200]}


def load_capabilities():
    """The committed capabilities.json is the inventory the director planned against (and the one
    gate.json hashes). Prefer it over regenerating from code, so a fresh clone without fetched
    face/sfx assets still checks against the same inventory. `caps` regenerates it."""
    p = os.path.join(ROOT, "capabilities.json")
    if os.path.exists(p):
        try:
            cp = json.load(open(p, encoding="utf8"))
            if isinstance(cp, dict) and cp.get("verbs") and cp.get("sets"):
                return cp
        except Exception:  # noqa: BLE001 - fall back to reading the code
            pass
    return caps()


# ------------------------------------------------------------------ gate hashing / IO helpers
def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _canonical_json(obj):
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def _narration_text(shot):
    return "\n".join(str(L.get("text", "")) for L in lines_of(shot))


def _write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf8") as f:
        f.write(_canonical_json(obj))
    os.replace(tmp, path)


def _quarantine(clip, names=("plan.json", "gate.json")):
    """Move a stale renderable plan/gate aside so a failed strict compile cannot be rendered
    by mistake. The blocked copies stay for debugging; they are not named plan.json/gate.json."""
    moved = []
    for name in names:
        src = os.path.join(clip, name)
        if os.path.exists(src):
            dst = os.path.join(clip, name + ".blocked")
            os.replace(src, dst)
            moved.append(dst)
    return moved


def _problem(line, beat, kind, owner, msg):
    p = {"line": line, "beat": beat, "kind": kind, "owner": owner, "msg": msg,
         "code": _KIND_CODES.get(kind, kind.upper()), "severity": "blocking", "blocking": True}
    p["fingerprint"] = "sha256:" + _sha256_bytes(
        json.dumps([p["code"], line, beat, msg], sort_keys=True).encode("utf8"))
    return p


def _repo_commit():
    try:
        r = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ helpers
def cue_index(words, covers):
    """0-based index of the first word of `covers` inside the line (exact run first, then any content word)."""
    w = [_norm(x) for x in words]
    c = [_norm(x) for x in _words(covers)]
    c = [x for x in c if x]
    if not c:
        return -1
    for i in range(len(w) - len(c) + 1):
        if w[i:i + len(c)] == c:
            return i
    for x in c:                                     # loose: covers paraphrased a little
        for i, y in enumerate(w):
            if y == x or (len(x) > 3 and (y.startswith(x) or x.startswith(y)) and len(y) > 3):
                return i
    return -1


def _num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _xy(v, d=(0.0, 0.0)):
    if isinstance(v, (list, tuple)) and len(v) >= 2:
        return [_num(v[0], d[0]), _num(v[1], d[1])]
    return list(d)


def _clamp_stage(st, x, y, margin=1.0):
    if not st:
        return x, y
    return (max(st[0] + margin, min(st[2] - margin, x)), max(st[1] + 0.5, min(st[3] - 0.5, y)))


def lines_of(shot):
    ls = shot.get("lines") if isinstance(shot, dict) else None
    return [l for l in (ls or []) if isinstance(l, dict)]


def need_names(shot):
    return {str(n.get("name", "")).lower(): n for n in (shot.get("needs") or []) if isinstance(n, dict) and n.get("name")}


def beat_prop(sb):
    p = sb.get("prop")
    if not p and sb.get("do") == "prop":
        p = sb.get("name")
    return str(p).lower() if p else ""


# ------------------------------------------------------------------ the checker (rules only; the LLM checker adds judgement)
def check(shot, cp=None, unavailable=()):
    """-> list of blocking problems {"line", "beat", "kind", "code", "severity", "owner", "msg"}.
    Empty = passes. Owner is writer|director|sets: fixes bounce back to that agent."""
    cp = cp or load_capabilities()
    P = []

    def add(li, bi, kind, owner, msg):
        P.append(_problem(li, bi, kind, owner, msg))

    cast = shot.get("cast") or {}
    if not isinstance(cast, dict):
        cast = {}
    for role, av in cast.items():
        if av not in cp["avatars"]:
            add(None, None, "cast", "director", "cast %s uses unknown avatar %r (use one of the avatars)" % (role, av))
    needs = need_names(shot)
    unavailable = {str(u).lower() for u in unavailable}
    if len(needs) > cp["sets_agent"]["max_items"]:
        add(None, None, "needs", "director", "%d sets-agent objects; at most %d" % (len(needs), cp["sets_agent"]["max_items"]))
    for nm, n in needs.items():
        if BANNED_NEEDS.search(nm + " " + str(n.get("query", ""))):
            add(None, None, "needs", "director", "the sets agent never fetches %r (no weapons, people, animals, water, fire)" % nm)
        if nm in unavailable:
            add(None, None, "prop_unavailable", "sets", "the sets agent could not find a free model for %r" % nm)
    lines = lines_of(shot)
    if not lines:
        add(None, None, "empty", "director", "the shot plan has no lines")
        return P
    arcs = []
    for li, L in enumerate(lines):
        text = str(L.get("text", ""))
        words = _words(text)
        if not words:
            add(li, None, "text", "writer", "line %d has no text" % li)
            continue
        a = str(L.get("arc", "")).lower()
        arcs.append(ARC.index(a) if a in ARC else -1)
        st = cp["sets"].get(L.get("set"))
        if st is None:
            add(li, None, "set", "director", "line %d: unknown set %r" % (li, L.get("set")))
        events = [e for e in (L.get("events") or []) if str(e).strip()]
        beats = [b for b in (L.get("beats") or []) if isinstance(b, dict)]
        if not beats:
            add(li, None, "unshown", "director", "line %d (%r) has no beats: nothing on screen shows it" % (li, text))
        if not events:
            add(li, None, "events", "director", "line %d lists no events: list every concrete thing the line says happens" % li)
        shown = set()
        roles = set((L.get("place") or {}).keys()) if isinstance(L.get("place"), dict) else set()
        for bi, sb in enumerate(beats):
            cv = sb.get("covers")
            if cue_index(words, cv) < 0:
                add(li, bi, "covers", "director", "line %d beat %d covers %r, which is not in the line %r" % (li, bi, cv, text))
            ev = sb.get("event")
            if isinstance(ev, list):
                for e in ev:
                    shown.add(int(_num(e, -1)))
            elif ev is not None:
                shown.add(int(_num(ev, -1)))
            v = sb.get("do")
            p = beat_prop(sb)
            if p:
                if p in cp["placed_props"] or p in needs or p in cp["hand_items"]:   # hand items can lie in the scene too
                    if p in unavailable:
                        add(li, bi, "prop_unavailable", "sets", "line %d beat %d needs %r but the sets agent could not supply it" % (li, bi, p))
                    if sb.get("who") and sb["who"] not in cast:
                        add(li, bi, "who", "director", "line %d beat %d: %r is not in the cast" % (li, bi, sb["who"]))
                else:
                    add(li, bi, "prop", "director", "line %d beat %d uses prop %r: not a placed prop, hand item or a "
                        "needs object (add it to needs if the sets agent can fetch it)" % (li, bi, p))
                an = sb.get("anim")
                if an and an not in cp["prop_anims"]:
                    add(li, bi, "anim", "director", "line %d beat %d: prop animation %r is not supported (%s)" % (li, bi, an, ", ".join(cp["prop_anims"])))
                continue
            if v in SPECIAL:
                if v == "bus" and L.get("set") != "school_front":
                    add(li, bi, "action", "director", "line %d beat %d: the bus only drives past on school_front" % (li, bi))
                if v == "sign" and not str(sb.get("text", "")).strip():
                    add(li, bi, "action", "director", "line %d beat %d: a sign needs 1-4 words of text" % (li, bi))
                if v == "sfx" and sb.get("name") not in cp["sfx"]:
                    add(li, bi, "action", "director", "line %d beat %d: unknown sfx %r" % (li, bi, sb.get("name")))
                continue
            if v not in cp["verbs"]:
                add(li, bi, "action", "director", "line %d beat %d: %r is not something the engine can animate (verbs: %s)"
                    % (li, bi, v, ", ".join(cp["verbs"])))
                continue
            who = sb.get("who")
            if who not in cast:
                add(li, bi, "who", "director", "line %d beat %d: %r is not in the cast" % (li, bi, who))
            roles.add(who)
            # Opposite staging: the beat shows the reverse of the event it claims to cover
            # (e.g. narration/event says "falls" but the beat is get_up), or a give with the
            # giver/receiver swapped. Semantic judgement stays with the checker agent; these
            # deterministic cases must never slip through as a silent substitution.
            ev_idx = sb.get("event") if isinstance(sb.get("event"), list) else [sb.get("event")]
            for ei in ev_idx:
                if not isinstance(ei, int) or not (0 <= ei < len(events)):
                    continue
                ev_words = {_norm(w) for w in _words(events[ei])}
                own = {v, v + "s", v + "ed", v + "ing"}
                if v == "fall":
                    own |= {"fell", "falls", "falling"}
                if v == "get_up":
                    own |= {"get", "gets", "got", "up"}
                opp = OPPOSITE_WORDS.get(v, set()) & ev_words
                if opp and not (own & ev_words):
                    add(li, bi, "opposite", "director",
                        "line %d beat %d stages %r but the event it covers says %r (opposite action: %s)"
                        % (li, bi, v, events[ei], ", ".join(sorted(opp))))
                if v == "give":
                    named = [r for r in cast if r.lower() in ev_words]
                    # cast order is not mention order; use word positions in the event text
                    pos = {r: min((k for k, w in enumerate(_words(events[ei]))
                                   if _norm(w) == r.lower()), default=999) for r in named}
                    named.sort(key=lambda r: pos[r])
                    if len(named) >= 2 and (who != named[0] or sb.get("to") != named[1]):
                        add(li, bi, "opposite", "director",
                            "line %d beat %d stages %r giving to %r but the event says %r "
                            "(giver/receiver reversed)" % (li, bi, who, sb.get("to"), events[ei]))
            if v in ROLE_ARGS:
                tg = sb.get(ROLE_ARGS[v])
                if v != "draw" and tg not in cast:
                    add(li, bi, "arg", "director", "line %d beat %d: %s needs %s = a cast role" % (li, bi, v, ROLE_ARGS[v]))
                elif tg:
                    roles.add(tg)
            if v in ("eat", "hold", "give") and sb.get("item") and sb["item"] not in cp["hand_items"] and \
                    propinfo.canon(sb["item"], hand=True) not in cp["hand_items"]:
                add(li, bi, "arg", "director", "line %d beat %d: %r is not a hand item (%s)" % (li, bi, sb["item"], ", ".join(cp["hand_items"])))
            if v == "sleep" and L.get("set") != "bedroom":
                add(li, bi, "arg", "director", "line %d beat %d: sleep needs the bedroom set (use lie elsewhere)" % (li, bi))
            if v == "unturkey" and not any(b2.get("do") == "turkey" and b2.get("who") == who for b2 in beats[:bi]):
                add(li, bi, "arg", "director", "line %d beat %d: unturkey needs a turkey beat for %s earlier in the same line" % (li, bi, who))
            if sb.get("pose") and sb["pose"] not in cp["poses"]:
                add(li, bi, "arg", "director", "line %d beat %d: unknown pose %r" % (li, bi, sb["pose"]))
            if sb.get("camera") and sb["camera"] not in CAMERAS:
                add(li, bi, "camera", "director", "line %d beat %d: camera must be wide, medium or close" % (li, bi))
        for k in range(len(events)):
            if k not in shown:
                add(li, None, "unshown", "director", "line %d says %r but no beat shows it (event %d)" % (li, events[k], k))
            elif str(L.get("arc", "")).lower() != "loophole" and not SIGN_OK.search(str(events[k])):
                bs = [b for b in beats if k in (b.get("event") if isinstance(b.get("event"), list) else [b.get("event")])]
                if bs and all(b.get("do") == "sign" for b in bs):
                    add(li, None, "sign_only", "director", "line %d: %r is only shown by a sign; signs are for words, rules "
                        "and numbers, so show the thing itself (an action or a prop)" % (li, events[k]))
        nsig = sum(1 for b in beats if b.get("do") == "sign")
        if nsig > 1:
            add(li, None, "action", "director", "line %d: at most one sign per line" % li)
        if li == 0:
            hook = [b for b in beats if b.get("do") in cp["hook_verbs"] and cue_index(words, b.get("covers")) in (0, 1, 2, 3)]
            hook += [b for b in beats if beat_prop(b) and b.get("anim") in ("drop", "move", "hop", "rise", "appear")
                     and cue_index(words, b.get("covers")) in (0, 1, 2, 3)]
            if not hook:
                add(0, None, "hook", "director", "line 0 is the hook: a big move (%s) must land on its first 4 words"
                    % "/".join(cp["hook_verbs"][:8]))
    # story shape
    if arcs:
        miss = [a for i, a in enumerate(ARC) if i not in arcs]
        if -1 in arcs:
            add(None, None, "arc", "writer", "every line needs arc = start|problem|loophole|solution|ending")
        if miss:
            add(None, None, "arc", "writer", "the story is missing the %s part(s)" % ", ".join(miss))
        if any(b < a for a, b in zip(arcs, arcs[1:]) if a >= 0 and b >= 0):
            add(None, None, "arc", "writer", "parts out of order: start -> problem -> loophole -> solution -> ending")
        if not str(lines[0].get("text", "")).lower().startswith("in this town"):
            add(0, None, "text", "writer", 'line 0 must start with "In this town,"')
        lh = [L for L in lines if str(L.get("arc", "")).lower() == "loophole"]
        rule = set(_norm(w) for w in _words(lines[0].get("text", "")) if len(_norm(w)) > 3) - {"this", "town", "every", "when", "your", "they", "with", "that"}
        if lh and rule and not any(rule & {_norm(w) for w in _words(L.get("text", ""))} for L in lh):
            add(None, None, "loophole", "writer", "the loophole line never refers to the rule's own words (%s): the gap "
                "must come from the exact wording of the rule" % ", ".join(sorted(rule)[:6]))
    if not any(p["kind"] in ("empty", "text") for p in P):    # the engine's own picture vocabulary on the compiled plan
        try:
            import picture_check
            plan, _need, _n = compile_shot(shot, None, cp)
            for li2, b in enumerate(plan["beats"]):        # a sets-agent object counts (verify catches one that fails)
                for nm, n in needs.items():
                    if any(u["beat"] == li2 for u in (_need_uses(_need, nm))):
                        b.setdefault("props", []).append({"model": 1, "name": nm, "anims": [a["type"] for u in _need_uses(_need, nm) if u["beat"] == li2 for a in u.get("anim", [])]})
            for li2, missing, _w, _x in picture_check.check_plan(plan):
                for word, need in missing:
                    add(li2, None, "picture", "director", "line %d says %r but no beat shows it (needs %s)" % (li2, word, need))
        except Exception as e:  # noqa: BLE001
            add(None, None, "compile", "director", "the shot plan does not compile: %s" % str(e)[:160])
    nwords = sum(len(_words(L.get("text", ""))) for L in lines)
    if nwords < 62 or nwords > 105:
        add(None, None, "length", "writer", "the script has %d words; it needs 70-95 (22-32 s)" % nwords)
    return P


def _need_uses(need, nm):
    return [u for n in need if str(n.get("name", "")).lower() == nm for u in n.get("uses", [])]


# ------------------------------------------------------------------ compile -> plan.json (+ the sets agent's shopping list)
def _place_roles(L, st, cast, beats):
    place = {}
    for r, v in (L.get("place") or {}).items() if isinstance(L.get("place"), dict) else []:
        if r in cast and isinstance(v, (list, tuple)) and len(v) >= 2:
            x, y = _clamp_stage(st, _num(v[0]), _num(v[1], 0.5))
            place[r] = [round(x, 2), round(y, 2), max(-60.0, min(60.0, _num(v[2] if len(v) > 2 else 0)))]
    need = []
    for sb in beats:
        for r in [sb.get("who")] + [sb.get(ROLE_ARGS.get(sb.get("do"), "_"))]:
            if r in cast and r not in place and r not in need:
                need.append(r)
    spots = [-4.0, 4.0, 0.0, -8.0, 8.0]
    for r in need:
        for x in spots:
            if all(math.hypot(x - p[0], 0.5 - p[1]) >= 4.0 for p in place.values()):
                place[r] = [x, 0.5, 30.0 if x < 0 else (-30.0 if x > 0 else 0.0)]
                break
        else:
            place[r] = [0.0, 2.5, 0.0]
    # keep people 4+ studs apart (push the later one sideways)
    rs = list(place)
    for i in range(len(rs)):
        for j in range(i):
            p, q = place[rs[i]], place[rs[j]]
            if math.hypot(p[0] - q[0], p[1] - q[1]) < 4.0:
                nx = q[0] + (4.2 if p[0] >= q[0] else -4.2)
                p[0] = round(_clamp_stage(st, nx, p[1])[0], 2)
    return place


def _word_times(text, timings, start_idx):
    n = len(_words(text))
    if timings and timings.get("times") and start_idx + n <= len(timings["times"]):
        return [timings["times"][start_idx + k][0] for k in range(n)]
    return None


def compile_shot(shot, timings=None, cp=None):
    """-> (plan, sets_need, notes). Each line = one engine beat; each shot-plan beat = an action/prop/sign at the cue
    of the first word it covers; its camera becomes a shot at that cue (gaps over 2.2 s are filled)."""
    cp = cp or load_capabilities()
    from sets_agent import compile_anim
    cast = {r: (a if a in cp["avatars"] else "milo") for r, a in (shot.get("cast") or {}).items()}
    needs = need_names(shot)
    need_out = {}
    plan = {"cast": cast, "beats": [], "shot_plan": True}
    notes = []
    widx = 0
    for li, L in enumerate(lines_of(shot)):
        text = re.sub(r"\s+", " ", str(L.get("text", ""))).strip()
        words = _words(text)
        nw = max(1, len(words))
        setn = L.get("set") if L.get("set") in cp["sets"] else "park"
        st = cp["sets"].get(setn)
        beats = [b for b in (L.get("beats") or []) if isinstance(b, dict)]
        b = {"arc": L.get("arc"), "text": text, "set": setn, "place": _place_roles(L, st, cast, beats), "do": [],
             "life": L.get("life") or ([0, 0] if setn == "bedroom" else [3, 1])}
        if L.get("look"):
            b["look"] = L["look"]
        if isinstance(L.get("not_shown"), dict) and L["not_shown"]:      # e.g. {"falls": "negated: nobody falls"}
            b["not_shown"] = {str(k): str(v)[:80] for k, v in L["not_shown"].items()}
        wt = _word_times(text, timings, widx)
        widx += len(words)
        shots, turk, trace = [], {}, []
        for bi, sb in enumerate(beats):
            wi = cue_index(words, sb.get("covers"))
            if wi < 0:
                notes.append("line %d beat %d: covers not found, placed at the line start" % (li, bi))
                wi = 0
            off = max(-0.5, min(1.5, _num(sb.get("offset"), 0.0)))
            at = "w%d" % wi + ("%+.2f" % off if abs(off) > 1e-3 else "")
            v, p, who = sb.get("do"), beat_prop(sb), sb.get("who")
            trace.append({"beat": bi, "covers": sb.get("covers"), "w": wi, "event": sb.get("event"),
                          "what": (who or "") + " " + (v or ("prop " + p if p else "?"))})
            if p and p in cp["hand_items"] and who in cast and not sb.get("anim") and p not in needs:
                v, sb = "hold", dict(sb, item=p)         # a hand item with a person = they hold it
                p = ""
            if p:
                x, y = _xy(sb.get("pos"), (4.0, -2.0))
                x, y = _clamp_stage(st, x, y)
                an = sb.get("anim")
                anims = [] if an in (None, "appear", "vanish") else [dict({"type": an, "at": at}, **{k: sb[k] for k in ("height", "dur", "turns") if k in sb})]
                if an == "move":
                    anims[0]["to"] = _xy(sb.get("to"), (x - 4, y))
                if an == "grow":
                    anims[0]["to"] = _num(sb.get("scale_to"), 2.0)
                if p in needs and p not in cp["placed_props"]:
                    n = needs[p]
                    item = need_out.setdefault(p, {"name": n.get("name"), "query": n.get("query") or n.get("name"),
                                                  "height": _num(n.get("height"), 5.0), "model_id": n.get("model_id"),
                                                  "uses": []})
                    use = {"beat": li, "pos": [x, y], "yaw": _num(sb.get("yaw"), 0), "anim": anims}
                    if an == "appear":
                        use["show"] = at
                    if an == "vanish":
                        use["hide"] = at
                    if not any(u["beat"] == li for u in item["uses"]):
                        item["uses"].append(use)
                    else:                                     # one placement per line: merge the animations
                        u0 = next(u for u in item["uses"] if u["beat"] == li)
                        u0["anim"] += anims
                        u0.update({k: use[k] for k in ("show", "hide") if k in use})
                elif p in cp["placed_props"] or p in cp["hand_items"]:
                    same = [q for q in b.get("props", []) if q.get("prop") == p]
                    if same:                                  # several of one thing: side by side, not stacked
                        x, y = _clamp_stage(st, x + 1.6 * len(same) * (1 if x <= 4 else -1), y)
                    cw = next((w for w in _words(sb.get("covers")) if _norm(w).startswith(p.split("_")[0])), None)
                    pr = {"prop": p, "name": sb.get("name") or (_norm(cw) if cw else p), "pos": [x, y, 0], "yaw": _num(sb.get("yaw"), 0)}
                    if an == "appear":
                        pr["show"] = at
                    if an == "vanish":
                        pr["hide"] = at
                    path = compile_anim([x, y, pr["yaw"], 0.0, 0.0, 1.0], anims, nw) if anims else None
                    if path:
                        pr["path"] = path
                        pr["anims"] = [a["type"] for a in anims]
                    b.setdefault("props", []).append(pr)
                    if sb.get("camera") in CAMERAS:
                        shots.append((wi, off, "prop:" + pr["name"], sb["camera"], None))
                    continue
                if sb.get("camera") in CAMERAS:               # framed on the model once the sets agent placed it (fit)
                    shots.append((wi, off, "?prop:" + p, sb["camera"], None))
                continue
            if v == "sign":
                sg = {"text": str(sb.get("text", ""))[:28], "show": at}
                if sb.get("over") in cast:
                    sg["over"] = sb["over"]
                    if sb["over"] not in b["place"]:
                        b["place"].update(_place_roles({"place": {}}, st, cast, [{"who": sb["over"]}]) if not b["place"] else
                                          {sb["over"]: [0.0, 0.5, 0.0]})
                else:
                    sg["pos"] = [0, 0, 6]
                if sb.get("hide"):
                    hi = cue_index(words, sb["hide"])
                    if hi > wi:
                        sg["hide"] = "w%d" % hi
                b.setdefault("signs", [])
                if not b["signs"]:
                    b["signs"].append(sg)
                if sb.get("camera") in CAMERAS:
                    shots.append((wi, off, sg.get("over"), sb["camera"], None))
                continue
            if v == "bus":
                if setn == "school_front":
                    b["bus"] = at
                continue
            if v == "crowd":
                b["life"] = [max(6, int(_num(sb.get("n"), 6))), 2]
                continue
            if v == "sfx":
                if sb.get("name") in cp["sfx"]:
                    b.setdefault("sfx", []).append([sb["name"], at, max(0.3, min(0.8, _num(sb.get("gain"), 0.6)))])
                continue
            if v not in cp["verbs"] or who not in cast:
                notes.append("line %d beat %d: dropped %r for %r (not supported)" % (li, bi, v, who))
                continue
            d = {"who": who, "do": v, "at": at}
            for k in ARG_KEYS:
                if k in sb and sb[k] not in (None, ""):
                    d[k] = sb[k]
            if d.get("face") and d["face"] not in cp["faces"]:
                d["face"] = "shock" if "shock" in cp["faces"] else cp["faces"][0]
            if d.get("pose") and d["pose"] not in cp["poses"]:
                d["pose"] = "both_arms_up"
            if v in WALKERS:
                p0 = _pos_now(b, who)
                tx, ty = _xy(d.get("to"), (p0[0] + (6 if p0[0] <= 0 else -6), p0[1]))
                d["to"] = [round(c, 2) for c in _clear_path(b, who, p0, _clamp_stage(st, tx, ty), st)]
            if v == "point":
                d["xy"] = _xy(d.get("xy"), (0.0, -2.0))
            if v in ROLE_ARGS and v != "draw" and d.get(ROLE_ARGS[v]) not in cast:
                notes.append("line %d beat %d: %s without a valid %s dropped" % (li, bi, v, ROLE_ARGS[v]))
                continue
            if v == "fall":
                d.setdefault("face", "shock")
                d["direction"] = _fall_dir(b, who, 1 if _num(d.get("direction"), 1) >= 0 else -1)
            if v == "sit":
                d.setdefault("on", "floor")
            if v == "sleep" and setn != "bedroom":
                d["do"] = "lie"
            if v == "sleep":
                d.setdefault("on", "bed")
            if v in ("eat", "hold"):
                d["item"] = d.get("item") if d.get("item") in cp["hand_items"] else ("cookie" if v == "eat" else "phone")
                if v == "eat" and d["item"] not in ("cookie", "pizza_slice", "cake_slice", "cupcake", "sandwich", "ice_cream",
                                                    "donut", "apple"):
                    d["item"] = "cookie"
                if v == "eat":
                    b["do"].append({"who": who, "do": "hold", "item": d["item"], "at": at})
            if v == "give":
                d["item"] = d.get("item") if d.get("item") in cp["hand_items"] else "cookie"
            if v == "turkey":
                tid = "%s_t%d" % (who, li)
                d["id"] = tid
                turk[who] = tid
                b.setdefault("turkeys", []).append({"id": tid, "style": "turkey"})
            if v == "unturkey":
                if who not in turk:
                    notes.append("line %d beat %d: unturkey without turkey dropped" % (li, bi))
                    continue
                d["id"] = turk[who]
            if v == "bug":
                d["to"] = max(1, min(3, int(_num(d.get("to"), 1))))
            b["do"].append(d)
            cam = sb.get("camera")
            if cam in CAMERAS or li == 0 and bi == 0:
                on = sb.get("on") if sb.get("on") in cast else who
                shots.append((wi, off, on, cam if cam in CAMERAS else "medium", v))
        b["shot"] = trace                                     # traceability: which words each beat covers (engine ignores it)
        if shots:
            b["shots"] = _shots(shots, wt, nw, b, li)
        plan["beats"].append(b)
    return plan, [n for n in need_out.values() if n["uses"]], notes


def _pos_now(b, who):
    """Where `who` stands after the moves already compiled in this beat."""
    p = list(b["place"].get(who, [0.0, 0.5, 0.0]))[:2]
    for d in b["do"]:
        if d.get("who") == who and d.get("do") in WALKERS and d.get("to"):
            p = list(d["to"][:2])
    return p


def _others(b, who):
    return {r: _pos_now(b, r) for r in b["place"] if r != who}


def _seg_dist(p, a, c):
    ax, ay = c[0] - a[0], c[1] - a[1]
    L2 = ax * ax + ay * ay or 1e-9
    u = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / L2))
    return math.hypot(a[0] + u * ax - p[0], a[1] + u * ay - p[1])


def _clear_path(b, who, p0, to, st):
    """A walk target whose path keeps 4+ studs from everyone else (try shifting it in depth, then stopping short)."""
    oth = list(_others(b, who).values())
    if not oth:
        return to
    def ok(t):
        return all(_seg_dist(o, p0, t) >= 4.2 for o in oth)
    if ok(to):
        return to
    for dy in (3, -3, 5, -5, 7, -7):
        t = _clamp_stage(st, to[0], to[1] + dy)
        if ok(t):
            return t
    for k in range(1, 9):                                  # stop short of the first person in the way
        f = 1 - k / 9.0
        t = (p0[0] + (to[0] - p0[0]) * f, p0[1] + (to[1] - p0[1]) * f)
        if ok(t):
            return t
    return p0


def _fall_dir(b, who, want):
    """Fall away from the nearest person (falls need 5 studs clear)."""
    p = _pos_now(b, who)
    near = [o for o in _others(b, who).values() if abs(o[1] - p[1]) < 4 and abs(o[0] - p[0]) < 7]
    if not near:
        return want
    o = min(near, key=lambda q: abs(q[0] - p[0]))
    return -1 if o[0] > p[0] else 1


AZ = [20, -35, 10, 55, -50, 35, -20]


def _shots(shots, wt, nw, b, li):
    """Planned camera -> engine shots: one per beat cue, first at the line start, gaps > 2.2 s filled."""
    tw = wt or [k / 2.6 for k in range(nw)]
    t0 = tw[0]
    dur = (tw[-1] - t0) + 0.6
    tl = lambda wi, off: max(0.0, tw[min(wi, nw - 1)] - t0 + off)  # noqa: E731
    falls = {d["who"]: d["at"] for d in b["do"] if d["do"] in ("fall", "drop", "fall_back")}
    react = {d["who"]: d["at"] for d in b["do"] if d["do"] in ("shock", "face", "pose")}
    evs = sorted(((tl(w, o) - 0.12, w, o, on, size, v) for w, o, on, size, v in shots), key=lambda e: e[0])
    out = []
    if not evs or evs[0][0] > 0.3:                         # the line opens on the first planned subject
        f = evs[0] if evs else (0.0, 0, 0.0, None, "medium", None)
        evs.insert(0, (0.0, 0, 0.0, f[3], "wide" if f[4] == "close" else f[4], f[5]))
    for t, w, o, on, size, v in evs:
        t = 0.0 if not out else max(0.0, t)              # the first shot always opens the line
        if out and t - out[-1]["_t"] < 0.5:
            continue
        sh = {"_t": t, "at": "w0" if t <= 0.05 else "w%d" % w + ("%+.2f" % (o - 0.12)), "size": size,
              "height": "chest", "az": AZ[(li * 3 + len(out)) % len(AZ)]}
        if on and str(on).startswith("?prop:"):         # a sets-agent model: fit_camera frames it if it arrived
            sh["prop_target"] = on[6:]
        elif on:
            sh["on"] = on
        if v in WALKERS:
            sh["follow"] = True
        if v in ("fall", "drop", "fall_back") and on in falls:
            sh.update(size="wide", height="ground", move="hold", kick=falls[on])
        elif on in react and v in ("shock", "face", "pose"):
            sh["punch"] = react[on]
        out.append(sh)
    filled = []
    for k, sh in enumerate(out):
        filled.append(sh)
        nxt = out[k + 1]["_t"] if k + 1 < len(out) else dur
        t = sh["_t"]
        while nxt - t > 2.2:                               # fill: a new angle on the same subject at a word boundary
            want = t + min(2.0, (nxt - t) / 2)
            wi = min(range(nw), key=lambda j: abs((tw[j] - t0) - want))
            tt = tw[wi] - t0
            if tt <= t + 0.5:
                tt, cue = want, None
            else:
                cue = "w%d" % wi
            if cue is None:
                base = max(j for j in range(nw) if tw[j] - t0 <= want)
                cue = "w%d%+.2f" % (base, want - (tw[base] - t0))
            f = {"_t": tt, "at": cue, "size": "medium" if sh["size"] != "medium" else "wide", "height": "chest",
                 "az": AZ[(li * 3 + len(filled) + 3) % len(AZ)]}
            if sh.get("on") and not str(sh["on"]).startswith("prop:"):
                f["on"] = sh["on"]
            elif sh.get("prop_target"):
                f["prop_target"] = sh["prop_target"]
            if sh.get("follow"):
                f["follow"] = True
            filled.append(f)
            t = tt
    for sh in filled:
        sh.pop("_t", None)
    return filled


# ------------------------------------------------------------------ after the sets agent: what it could not supply
def verify_problems(shot, clip):
    """Sets-agent shortfalls as blocking problems, without writing anything."""
    rep_p = os.path.join(clip, "sets_report.json")
    rep = json.load(open(rep_p)) if os.path.exists(rep_p) else {}
    skipped = {str(s.get("name", "")).lower() for s in rep.get("skipped", []) if isinstance(s, dict)}
    fetched = {str(f.get("name", "")).lower() for f in rep.get("fetched", [])
               if isinstance(f, dict) and f.get("asset_id")}
    plan_p = os.path.join(clip, "plan.json")
    plan = json.load(open(plan_p)) if os.path.exists(plan_p) else {"beats": []}
    P = []
    for li, L in enumerate(lines_of(shot)):
        for bi, sb in enumerate(L.get("beats") or []):
            p = beat_prop(sb) if isinstance(sb, dict) else ""
            if not p or p not in need_names(shot):
                continue
            have = li < len(plan.get("beats", [])) and any(
                pr.get("sets_agent") and str(pr.get("name", "")).lower() == p
                for pr in plan["beats"][li].get("props", []))
            if p in skipped or (not have and p not in fetched):
                P.append(_problem(li, bi, "prop_unavailable", "sets",
                                  "line %d (%r) needs %r but the sets agent could not supply it: show it another "
                                  "way or rewrite the line" % (li, L.get("text"), p)))
    return P


def verify(shot, clip):
    P = verify_problems(shot, clip)
    json.dump(P, open(os.path.join(clip, "shot_verify.json"), "w"), indent=1)
    return P


# ------------------------------------------------------------------ hard gate (hash-bound; nothing renders until it matches)
class GateError(Exception):
    """Render blocked by the shot-plan gate. `problems` are structured blocking problems."""

    def __init__(self, problems):
        self.problems = problems
        super().__init__("; ".join(p["msg"] for p in problems) or "shot-plan gate failed")


def _gate_required(require=False):
    if require:
        return True
    return str(os.environ.get("VIC_REQUIRE_SHOT_GATE", "")).strip().lower() in ("1", "true", "yes", "on")


def _resolve_in_clip(clip, path, default_name):
    if not path:
        return os.path.join(clip, default_name)
    if os.path.isabs(path) or os.path.exists(path):
        return path
    return os.path.join(clip, path)


def gate_manifest(shot, clip, problems=()):
    """gate.json contents for a strict compile that has just written plan.json + shot.json in clip.
    Hashes bind the exact shot/plan/capabilities/sets-report/narration that passed; editing any
    of them afterwards makes render_gate_problems() refuse until the gate is re-run."""
    def h(name):
        p = os.path.join(clip, name)
        return _sha256_file(p) if os.path.exists(p) else None

    caps_p = os.path.join(ROOT, "capabilities.json")
    lines = lines_of(shot)
    bad_lines = {p.get("line") for p in problems if p.get("line") is not None}
    return {
        "schema": GATE_SCHEMA,
        "passed": not problems,
        "problems_blocking": len(problems),
        "problems_warning": 0,
        "coverage": {"lines": len(lines),
                     "showable": len(lines) - len(bad_lines) if not problems else 0,
                     "waived_nonvisual": 0,
                     "unshowable": len(bad_lines) if problems else 0},
        "hashes": {
            "shot_json_sha256": h("shot.json") or _sha256_bytes(_canonical_json(shot).encode("utf8")),
            "plan_json_sha256": h("plan.json"),
            "capabilities_sha256": _sha256_file(caps_p) if os.path.exists(caps_p) else None,
            "sets_report_sha256": h("sets_report.json"),
            "narration_sha256": _sha256_bytes(_narration_text(shot).encode("utf8")),
        },
        "repo_commit": _repo_commit(),
        "shot_plan_version": 1,
        "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def render_gate_problems(clip, require=False, gate_path=None, shot_path=None):
    """Blocking problems that must stop a render of `clip`; [] means the render may proceed.

    Legacy clips with no shot.json, no gate.json and a plan.json that is not a shot plan are
    untouched unless a gate is required (--require-gate / VIC_REQUIRE_SHOT_GATE=1). A shot-plan
    plan without a passing hash-bound gate, a failed/mismatched gate, or a shot.json that still
    has check/verify problems always blocks: nothing renders until narration and shots match."""
    clip = os.path.abspath(clip)
    required = _gate_required(require)
    gate_p = _resolve_in_clip(clip, gate_path, "gate.json")
    shot_p = _resolve_in_clip(clip, shot_path, "shot.json")
    plan_p = os.path.join(clip, "plan.json")
    plan = None
    if os.path.exists(plan_p):
        try:
            plan = json.load(open(plan_p, encoding="utf8"))
        except Exception as e:  # noqa: BLE001
            return [_problem(None, None, "gate", "director", "plan.json is not valid JSON: %s" % e)]
    is_shot_plan = bool(isinstance(plan, dict) and plan.get("shot_plan"))
    have_gate, have_shot = os.path.exists(gate_p), os.path.exists(shot_p)
    problems_p = os.path.join(clip, "shot_problems.json")
    have_problems = False
    if os.path.exists(problems_p):
        try:
            have_problems = bool(json.load(open(problems_p, encoding="utf8")))
        except Exception:  # noqa: BLE001
            have_problems = True
    if not required and not have_gate and not have_shot and not is_shot_plan and not have_problems:
        return []                                    # existing non-shot-plan workflow: unchanged
    P = []
    if have_problems and not have_gate:
        P.append(_problem(None, None, "gate", "director",
                          "shot_problems.json records blocking shot-plan problems and no passing "
                          "gate.json exists: fix them and re-run compile --strict"))

    def add(kind, msg):
        P.append(_problem(None, None, kind, "director", msg))

    shot = None
    if have_shot:
        try:
            shot = json.load(open(shot_p, encoding="utf8"))
        except Exception as e:  # noqa: BLE001
            add("gate", "shot.json is not valid JSON: %s" % e)
    if required and not have_gate:
        add("gate_missing", "shot-plan gate is required but %s is missing: run "
            "python shot_plan.py compile --strict <shot.json> %s" % (gate_p, clip))
    elif is_shot_plan and not have_gate:
        add("gate_missing", "plan.json is a shot plan but gate.json is missing: nothing renders "
            "until python shot_plan.py compile --strict passes and writes gate.json")
    if have_gate:
        try:
            gate = json.load(open(gate_p, encoding="utf8"))
        except Exception as e:  # noqa: BLE001
            gate = None
            add("gate", "gate.json is not valid JSON: %s" % e)
        if isinstance(gate, dict):
            if gate.get("schema") != GATE_SCHEMA:
                add("gate", "gate.json schema %r is not %r" % (gate.get("schema"), GATE_SCHEMA))
            if gate.get("passed") is not True or gate.get("problems_blocking"):
                add("gate", "gate.json does not record a pass (passed=%r, problems_blocking=%r): "
                    "fix the shot plan and re-run compile --strict"
                    % (gate.get("passed"), gate.get("problems_blocking")))
            hashes = gate.get("hashes") or {}
            checks = [("plan_json_sha256", plan_p, "plan.json"),
                      ("shot_json_sha256", shot_p, "shot.json"),
                      ("capabilities_sha256", os.path.join(ROOT, "capabilities.json"), "capabilities.json"),
                      ("sets_report_sha256", os.path.join(clip, "sets_report.json"), "sets_report.json")]
            for key, path, label in checks:
                want = hashes.get(key)
                if want is None:
                    if key in ("plan_json_sha256", "shot_json_sha256"):
                        add("gate_hash", "gate.json has no %s: re-run compile --strict" % key)
                    continue
                if not os.path.exists(path):
                    add("gate_hash", "gate.json was approved with %s but it is now missing: "
                        "re-run compile --strict" % label)
                elif _sha256_file(path) != want:
                    add("gate_hash", "%s changed after the gate passed (hash mismatch): "
                        "re-check and re-run compile --strict before rendering" % label)
            if shot is not None and hashes.get("narration_sha256") not in (
                    None, _sha256_bytes(_narration_text(shot).encode("utf8"))):
                add("gate_hash", "narration changed after the gate passed (hash mismatch): "
                    "re-check and re-run compile --strict before rendering")
    if shot is not None:
        # Re-derive problems from the shot that would actually render, gate or no gate.
        rep_p = os.path.join(clip, "sets_report.json")
        un = []
        if os.path.exists(rep_p):
            try:
                un = [s.get("name") for s in json.load(open(rep_p)).get("skipped", [])
                      if isinstance(s, dict)]
            except Exception:  # noqa: BLE001
                un = []
        seen = {(p["kind"], p["line"], p["beat"], p["msg"]) for p in P}
        for p in check(shot, unavailable=un) + verify_problems(shot, clip):
            key = (p["kind"], p["line"], p["beat"], p["msg"])
            if key not in seen:
                seen.add(key)
                P.append(p)
    return P


def assert_render_gate(clip, require=False, gate_path=None, shot_path=None):
    """Raise GateError if the clip must not render. Render entry points call this first."""
    P = render_gate_problems(clip, require=require, gate_path=gate_path, shot_path=shot_path)
    if P:
        raise GateError(P)
    return True


def write_gate_if_clean(shot, clip):
    """Issue/refresh gate.json for the plan.json currently in clip (after the sets agent placed
    its props and camera fit ran, both of which legitimately change plan.json). Only writes a
    passing gate when check + verify are both clean; otherwise quarantines any old gate so a
    stale pass cannot authorize this plan. -> problems ([] = gate written)."""
    rep_p = os.path.join(clip, "sets_report.json")
    un = []
    if os.path.exists(rep_p):
        try:
            un = [s.get("name") for s in json.load(open(rep_p)).get("skipped", []) if isinstance(s, dict)]
        except Exception:  # noqa: BLE001
            un = []
    P = check(shot, unavailable=un) + verify_problems(shot, clip)
    # check() and verify both flag an unavailable need; report it once
    seen, uniq = set(), []
    for p in P:
        key = (p["kind"], p["line"], p["beat"])
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    if uniq:
        _quarantine(clip, names=("gate.json",))
        return uniq
    if not os.path.exists(os.path.join(clip, "shot.json")):
        _write_json_atomic(os.path.join(clip, "shot.json"), shot)
    _write_json_atomic(os.path.join(clip, "gate.json"), gate_manifest(shot, clip, problems=[]))
    if os.path.exists(os.path.join(clip, "shot_problems.json")):
        os.remove(os.path.join(clip, "shot_problems.json"))
    return []


# ------------------------------------------------------------------ camera fit (pure python, no Blender: ~0.2 s a try)
CAM_RE = re.compile(r"^shot .*(BACK|BLOCK|INSIDE|EDGE|TINY)")


def _beat_msgs(pl, i):
    import shot_check
    try:
        S = pl_build(pl, i)
    except Exception as e:  # noqa: BLE001
        return ["CRASH " + str(e)[:80]], ["CRASH"]
    ms = shot_check.check(S)
    cuts = sorted([c[0] for c in S.cuts] + [S.duration])
    ms += ["shot too long" for c0, c1 in zip(cuts, cuts[1:]) if c1 - c0 > 3.05]
    cam = [m for m in ms if CAM_RE.search(m) or m == "shot too long"]
    crowd = [m for m in ms if m.startswith("CLIP")]
    return cam, crowd


def pl_build(pl, i):
    import plan_story
    return plan_story.build_beat(pl, i)


def fit_camera(clip, name=None):
    """Planned shots that fail the camera checks: turn them (azimuth) until they pass; a beat the turns can't fix
    uses the automatic camera if that is cleaner. Extras that walk through people are thinned. -> report dict."""
    import plan_story
    pp = os.path.join(clip, "plan.json")
    pl = plan_story.Plan(clip)
    rep = {"turned": [], "auto": [], "thinned": [], "left": {}, "on_model": []}
    for i, b in enumerate(pl.p["beats"]):
        models = {str(p.get("name", "")).lower(): p.get("name") for p in b.get("props", []) if p.get("model") or p.get("prop")}
        for sh in b.get("shots") or []:                   # shots planned on a fetched object: frame it if it is here
            tg = sh.pop("prop_target", None)
            if tg and str(tg).lower() in models:
                sh["on"] = "prop:" + models[str(tg).lower()]
                rep["on_model"].append([i, sh.get("at")])
        cam, crowd = _beat_msgs(pl, i)
        if crowd:
            for lf in ([max(0, (b.get("life") or [3, 1])[0] - 2), 0], [0, 0]):
                keep = b.get("life")
                b["life"] = lf
                c2 = _beat_msgs(pl, i)[1]
                if len(c2) < len(crowd):
                    crowd = c2
                    if not c2:
                        break
                else:
                    b["life"] = keep
        if not cam or not b.get("shots"):
            if cam:
                rep["left"][i] = cam
            continue
        best = len(cam)
        for sh in b["shots"]:
            if best == 0:
                break
            az0 = sh.get("az", 0)
            for d in (-60, 60, -30, 30, -90, 90, 120, -120, 180):
                sh["az"] = az0 + d
                n = len(_beat_msgs(pl, i)[0])
                if n < best:
                    best, az0 = n, az0 + d
                    rep["turned"].append([i, sh.get("at"), sh["az"]])
                    if n == 0:
                        break
            sh["az"] = az0
        if best:
            planned = b.pop("shots")
            n_auto = len(_beat_msgs(pl, i)[0])
            if n_auto < best:
                b["shots_planned"] = planned
                rep["auto"].append(i)
                best = n_auto
            else:
                b["shots"] = planned
        if best:
            rep["left"][i] = _beat_msgs(pl, i)[0]
    rep["thinned"] = [i for i, b in enumerate(pl.p["beats"]) if b.get("life") != json.load(open(pp))["beats"][i].get("life")]
    out = json.load(open(pp))                         # write back only what we changed (no _wt/_t0 timing keys)
    for i, b in enumerate(pl.p["beats"]):
        for k in ("shots", "shots_planned", "life"):
            if k in b:
                out["beats"][i][k] = b[k]
            else:
                out["beats"][i].pop(k, None)
    json.dump(out, open(pp, "w"), indent=1)
    return rep


# ------------------------------------------------------------------ keyframes for the vision check
def frames(shot, clip, mp4, outdir, n=5):
    """One frame per chosen beat, ~0.45 s after its cue (when the action is visible). -> frames.json."""
    tp = os.path.join(clip, "timings.json")
    tm = json.load(open(tp)) if os.path.exists(tp) else None
    os.makedirs(outdir, exist_ok=True)
    cands, widx = [], 0
    for li, L in enumerate(lines_of(shot)):
        words = _words(L.get("text", ""))
        wt = _word_times(L.get("text", ""), tm, widx)
        widx += len(words)
        evs = [str(e) for e in (L.get("events") or [])]
        for bi, sb in enumerate(L.get("beats") or []):
            if not isinstance(sb, dict) or sb.get("do") in ("sfx", "face", "look", "nod", "turn"):
                continue
            wi = max(0, cue_index(words, sb.get("covers")))
            t = (wt[min(wi, len(wt) - 1)] if wt else (widx - len(words) + wi) / 2.6) + 0.45
            ev = sb.get("event")
            what = evs[ev] if isinstance(ev, int) and 0 <= ev < len(evs) else ""
            desc = " ".join(x for x in [sb.get("who") or "", sb.get("do") or "", beat_prop(sb), sb.get("anim") or "",
                                        str(sb.get("text") or "")] if x)
            cands.append({"line": li, "beat": bi, "arc": L.get("arc"), "t": round(t, 2), "narration": L.get("text"),
                          "event": what, "beat_desc": desc.strip()})
            break                                          # the first (main) beat of each line
    # spread the picks over the story: hook, then evenly
    if len(cands) > n:
        idx = sorted({0} | {round(k * (len(cands) - 1) / (n - 1)) for k in range(n)})[:n]
        cands = [cands[i] for i in idx]
    out = []
    for k, c in enumerate(cands):
        f = os.path.join(outdir, "frame_%02d.jpg" % k)
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % c["t"], "-i", mp4, "-frames:v", "1",
                            "-vf", "scale=360:-2", "-q:v", "5", f], capture_output=True)
        if r.returncode == 0 and os.path.exists(f):
            out.append(dict(c, file=os.path.basename(f)))
    json.dump(out, open(os.path.join(outdir, "frames.json"), "w"), indent=1)
    return out



def _load_shot(path):
    with open(path, encoding="utf8") as f:
        shot = json.load(f)
    if not isinstance(shot, dict) or not isinstance(shot.get("lines"), list):
        raise ValueError("shot plan must be a JSON object with a 'lines' list")
    return shot


def _unavailable(report_path, clip=None):
    for p in (report_path, os.path.join(clip, "sets_report.json") if clip else None):
        if p and os.path.exists(p):
            try:
                return [s.get("name") for s in json.load(open(p, encoding="utf8")).get("skipped", [])
                        if isinstance(s, dict)]
            except Exception:  # noqa: BLE001
                return []
    return []


def _print_problems(P, strict):
    print(json.dumps(P, indent=1))
    print("%d shot-plan problem(s)%s" % (len(P), "" if strict or not P else " (ADVISORY ONLY -- do not render)"),
          file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("caps")
    a.add_argument("--out")
    a = sp.add_parser("check")
    a.add_argument("shot")
    a.add_argument("--report")
    a.add_argument("--strict", action="store_true", help="exit 2 when blocking problems remain")
    a = sp.add_parser("compile")
    a.add_argument("shot")
    a.add_argument("clip")
    a.add_argument("--fit", action="store_true")
    a.add_argument("--report", help="sets_report.json whose skipped props count as unavailable")
    a.add_argument("--strict", action="store_true",
                   help="refuse to write a renderable plan when problems remain; on success write gate.json")
    a = sp.add_parser("fit")
    a.add_argument("clip")
    a.add_argument("--strict", action="store_true", help="exit 2 if camera problems are left over")
    a = sp.add_parser("verify")
    a.add_argument("shot")
    a.add_argument("clip")
    a.add_argument("--strict", action="store_true", help="exit 2 when blocking problems remain")
    a.add_argument("--write-gate", action="store_true",
                   help="after sets + fit: write a passing gate.json only if check+verify are clean")
    a = sp.add_parser("gate")
    a.add_argument("clip")
    a.add_argument("--shot", help="shot.json path (default <clip>/shot.json)")
    a.add_argument("--gate", help="gate.json path (default <clip>/gate.json)")
    a.add_argument("--require", action="store_true", help="a missing gate is blocking")
    a.add_argument("--write", action="store_true",
                   help="issue/refresh gate.json if check+verify are clean (needs a shot plan)")
    a = sp.add_parser("frames")
    a.add_argument("shot")
    a.add_argument("clip")
    a.add_argument("mp4")
    a.add_argument("outdir")
    a.add_argument("--n", type=int, default=5)
    a = ap.parse_args(argv)

    if a.cmd == "caps":
        s = json.dumps(caps(), indent=1, sort_keys=True)
        if a.out:
            open(a.out, "w").write(s + "\n")
        print(s if not a.out else "wrote " + a.out)
        return EXIT_OK
    if a.cmd == "fit":
        try:
            rep = fit_camera(a.clip)
        except Exception as e:  # noqa: BLE001
            print("camera fit failed: %s" % e, file=sys.stderr)
            return EXIT_INVALID
        json.dump(rep, open(os.path.join(a.clip, "camera_fit.json"), "w"), indent=1)
        print("camera fit: turned %d shot(s), auto camera on beats %s, thinned extras on %s, still flagged %s"
              % (len(rep["turned"]), rep["auto"] or "none", rep["thinned"] or "none", sorted(rep["left"]) or "none"))
        if a.strict and rep["left"]:
            print("STRICT: camera problems left on beats %s; nothing renders until they are fixed"
                  % sorted(rep["left"]), file=sys.stderr)
            return EXIT_BLOCKING
        return EXIT_OK
    if a.cmd == "gate":
        if a.write:
            shot_p = _resolve_in_clip(a.clip, a.shot, "shot.json")
            try:
                shot = _load_shot(shot_p)
            except Exception as e:  # noqa: BLE001
                print("cannot write gate: %s" % e, file=sys.stderr)
                return EXIT_INVALID
            P = write_gate_if_clean(shot, a.clip)
            _print_problems(P, strict=True)
            if P:
                print("gate NOT written: fix the problems above (owner shows who fixes each)", file=sys.stderr)
                return EXIT_BLOCKING
            print("gate passed: wrote %s" % os.path.join(a.clip, "gate.json"))
            return EXIT_OK
        P = render_gate_problems(a.clip, require=a.require, gate_path=a.gate, shot_path=a.shot)
        _print_problems(P, strict=True)
        if any(p["kind"] in ("gate_hash", "gate_missing") for p in P):
            return EXIT_GATE
        return EXIT_BLOCKING if P else EXIT_OK

    try:
        shot = _load_shot(a.shot)
    except Exception as e:  # noqa: BLE001
        print("invalid shot plan %s: %s" % (a.shot, e), file=sys.stderr)
        return EXIT_INVALID

    if a.cmd == "check":
        P = check(shot, unavailable=_unavailable(a.report))
        _print_problems(P, strict=a.strict)
        return EXIT_BLOCKING if (a.strict and P) else EXIT_OK
    if a.cmd == "verify":
        if a.write_gate:
            P = write_gate_if_clean(shot, a.clip)
            _print_problems(P, strict=True)
            if P:
                print("gate NOT written: fix the problems above (owner shows who fixes each)", file=sys.stderr)
                return EXIT_BLOCKING
            print("gate passed: wrote %s" % os.path.join(a.clip, "gate.json"))
            return EXIT_OK
        try:
            P = verify(shot, a.clip)
        except Exception as e:  # noqa: BLE001
            print("verify failed: %s" % e, file=sys.stderr)
            return EXIT_INVALID
        _print_problems(P, strict=a.strict)
        return EXIT_BLOCKING if (a.strict and P) else EXIT_OK
    if a.cmd == "frames":
        print(json.dumps(frames(shot, a.clip, a.mp4, a.outdir, a.n), indent=1))
        return EXIT_OK
    if a.cmd == "compile":
        os.makedirs(a.clip, exist_ok=True)
        if a.strict:
            P = check(shot, unavailable=_unavailable(a.report, a.clip))
            if P:
                _quarantine(a.clip)
                _write_json_atomic(os.path.join(a.clip, "shot_problems.json"), P)
                _print_problems(P, strict=True)
                print("STRICT: compile refused; no renderable plan.json/gate.json left in %s "
                      "(stale copies quarantined as *.blocked). Fix each problem (owner shows who) "
                      "and re-run." % a.clip, file=sys.stderr)
                return EXIT_BLOCKING
        tp = os.path.join(a.clip, "timings.json")
        tm = json.load(open(tp)) if os.path.exists(tp) else None
        plan, need, notes = compile_shot(shot, tm)
        _write_json_atomic(os.path.join(a.clip, "plan.json"), plan)
        _write_json_atomic(os.path.join(a.clip, "sets_need.json"), need)
        for n in notes:
            print("note: " + n)
        print("compiled %d beats, %d sets-agent item(s)" % (len(plan["beats"]), len(need)))
        if a.fit:
            rep = fit_camera(a.clip)
            json.dump(rep, open(os.path.join(a.clip, "camera_fit.json"), "w"), indent=1)
            print("camera fit: turned %d shot(s), auto camera on beats %s, thinned extras on %s, still flagged %s"
                  % (len(rep["turned"]), rep["auto"] or "none", rep["thinned"] or "none", sorted(rep["left"]) or "none"))
            if a.strict and rep["left"]:
                _quarantine(a.clip)
                print("STRICT: camera problems left on beats %s; plan quarantined, nothing renders "
                      "until they are fixed" % sorted(rep["left"]), file=sys.stderr)
                return EXIT_BLOCKING
        if a.strict:
            _write_json_atomic(os.path.join(a.clip, "shot.json"), shot)
            pending = verify_problems(shot, a.clip)
            _write_json_atomic(os.path.join(a.clip, "gate.json"),
                               gate_manifest(shot, a.clip, problems=pending))
            if not pending and os.path.exists(os.path.join(a.clip, "shot_problems.json")):
                os.remove(os.path.join(a.clip, "shot_problems.json"))
            if pending:
                print("gate pending: %d sets-agent item(s) not supplied yet. Run the sets agent, "
                      "then camera fit, then: python shot_plan.py verify --strict --write-gate "
                      "<shot.json> %s" % (len(pending), a.clip))
            else:
                print("gate passed: wrote %s" % os.path.join(a.clip, "gate.json"))
        else:
            P = check(shot, unavailable=_unavailable(a.report, a.clip))
            if P:
                print("%d shot-plan problem(s) (ADVISORY ONLY -- do not render; use compile --strict)"
                      % len(P), file=sys.stderr)
        return EXIT_OK
    return EXIT_INVALID


if __name__ == "__main__":
    sys.exit(main())
