"""Story formats: a structured story spec -> checked -> compiled into plan.json (2026-12-29).

Why (Vic, 2026-12-29): the auto Shorts narrated things that never happened on screen ("a dog steals your shoe" with no
dog and no shoe), every beat sat in one set, and the story type was weak. Now every Short is written as a SPEC: each
narration line carries the events it claims, each event is one thing the engine can stage, anchored on the very word
that says it, with a camera cut that frames it. The spec is checked (arc, locations, every claim staged) and then
compiled deterministically, so the director plan and the fallback plan are the same thing.

    python story_format.py catalog                       events, sets, formats as JSON (the story agent's menu)
    python story_format.py check spec.json               problems (exit 1 if any)
    python story_format.py compile spec.json [--out plan.json]
    python story_format.py from-script "In this town..." [--out spec.json]   best-effort spec from a bare script

Formats are pluggable: FORMATS["disney4"] is the current one (Vic, 2026-12-29: a short-Disney-movie arc: startling
opening -> clear problem -> loophole (the clever twist) -> solution + happy ending; a named hero with a want, an
emotional beat and a satisfying payoff, across 2-3 locations). Add a format = add a dict; nothing else changes.

Spec:
{"format": "disney4", "title": "In This Town, ... #shorts", "premise": "...", "teaser": "...",
 "hero": {"name": "leo", "want": "to win the school race"},
 "cast": {"leo": "red", "mia": "mia"},
 "beats": [{"arc": "opening", "set": "park", "line": "In this town, every time you laugh, you float away.",
            "events": [{"event": "laugh", "who": "leo", "word": "laugh"},
                       {"event": "fly", "who": "leo", "word": "float"}]}, ...]}
An event's "word" is a word of its line (first match after the previous event of that beat, or "word_index": N).
Items: hold/eat/give/drop/appear take "item" (a built-in prop); hug/high_five/give/point take "to" (another role);
sign takes "text"; face takes "face".
"""
import argparse
import copy
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ROOT, os.path.join(ROOT, "bounce", "core"), os.path.join(ROOT, "bounce", "tools")]
import propinfo  # noqa: E402

# ------------------------------------------------------------------ formats (pluggable)
FORMATS = {
    "disney4": {
        "name": "short Disney movie",
        "parts": ["opening", "problem", "loophole", "solution"],
        "part_beats": {"opening": (1, 2), "problem": (2, 3), "loophole": (1, 2), "solution": (2, 3)},
        "guide": {
            "opening": "startling opening: 'In this town, ...' states the rule AND shows it firing on the hero at its "
                       "peak (big visible motion in the first line); the hero and what they want are clear",
            "problem": "the rule blocks the hero's want and it gets worse; one clear emotional low (cries, sad, gasps)",
            "loophole": "the hero spots the clever twist: a gap in the exact words of the rule (thinks, points, a sign)",
            "solution": "the hero uses exactly that loophole, it fixes the problem and they get what they wanted: a "
                        "satisfying, warm happy ending (cheer, hug, high five) with a funny last image",
        },
        "words": (70, 95), "beats": (6, 9), "sets": (2, 3),
        "low_events": ("cry", "sad", "shock", "fall", "worried"),
        "joy_events": ("cheer", "hug", "high_five", "laugh", "clap", "hop", "jump", "dance"),
        "hook_events": ("fly", "fall", "drop", "pop", "sink", "vanish", "jump", "run", "dog", "turkey", "appear"),
    },
}
FORMATS["spooky4"] = {
    "name": "spooky short Disney movie (kid-safe horror)",
    "mood": "spooky",
    "parts": ["opening", "problem", "loophole", "solution"],
    "part_beats": {"opening": (1, 2), "problem": (2, 3), "loophole": (1, 2), "solution": (2, 3)},
    "guide": {
        "opening": "STARTLE: 'In this town, ...' states a creepy rule and it fires on the hero as a jump-scare on the "
                   "first line (lights flicker, a door creaks open, something appears/vanishes, the hero falls or "
                   "floats); a creepy reveal; the hero and what they want are clear",
        "problem": "tension builds: the spooky rule blocks the hero's want and gets scarier (a monster rises, things "
                   "fly, the hero gasps, shivers, cries); one clear emotional low",
        "loophole": "the hero spots the clever twist: a gap in the exact words of the rule (thinks, points, a sign)",
        "solution": "the hero uses exactly that loophole, the scary thing is beaten or turns friendly, relief and a "
                    "warm happy ending (cheer, hug, high five) with a funny last image",
    },
    "words": (70, 95), "beats": (6, 9), "sets": (2, 3),
    "low_events": ("cry", "sad", "shock", "fall", "worried"),
    "joy_events": ("cheer", "hug", "high_five", "laugh", "clap", "hop", "jump", "dance"),
    "hook_events": ("fly", "fall", "drop", "pop", "sink", "vanish", "jump", "run", "dog", "turkey", "appear", "flicker",
                    "door", "monster", "thunder", "shake"),
    "scare_events": ("flicker", "door", "monster", "thunder", "shake", "vanish", "appear", "fog"),
    "kid_safe": "no blood, gore, death, weapons, kidnapping or real danger; scary = creepy, funny-scary, ends safe",
}
# Storybook fable (Vic, 2026-12-29 13:30): "a normal storybook fable like a short Disney movie", NO horror, NO jump-scare.
# Shape (his own example, used ONLY as a style reference, never as a topic): the town's rule + who is on top ->
# the hero discovers a hidden magical place/thing -> a guardian states a magical condition -> everyone rushes in
# (crowd conflict) -> the hero speaks up and explains -> happy ever after for everyone.
FORMATS["fable"] = {
    "name": "storybook fable (short Disney movie, warm, no horror)",
    "mood": "day",
    "magic_ok": True,
    "parts": ["world", "discovery", "condition", "crisis", "speak_up", "ever_after"],
    "part_beats": {"world": (1, 2), "discovery": (1, 2), "condition": (1, 2), "crisis": (1, 2), "speak_up": (1, 2),
                   "ever_after": (1, 2)},
    "guide": {
        "world": "'In this town, ...' the town's rule with real stakes, shown happening on screen, and who is on top "
                 "(the unfair status quo: e.g. the mayor always has the most); the hero and what they want are clear",
        "discovery": "the hero finds a surprising hidden magical place or thing (a scene cut to a new place: e.g. the cave "
                     "under the town) and holds or sees the treasure",
        "condition": "a guardian character (witch, wizard, keeper...) appears and states a clever magical condition or "
                     "twist (\"if you share it, its power grows\"); the hero agrees",
        "crisis": "everyone rushes in and wants it: several townsfolk run in, grab, gasp; the hero is worried (the low point)",
        "speak_up": "the hero shouts / speaks up and explains the condition to everyone, and honours it (shares / gives)",
        "ever_after": "the condition comes true and everyone lives happily ever after: the whole town cheers, hugs, dances",
    },
    "words": (85, 115), "beats": (7, 11), "sets": (2, 3),
    "low_part": "crisis",
    "low_events": ("cry", "sad", "shock", "fall", "worried"),
    "joy_events": ("cheer", "hug", "high_five", "laugh", "clap", "hop", "jump", "dance"),
    "hook_events": ("fly", "fall", "drop", "pop", "sink", "vanish", "jump", "run", "dog", "turkey", "appear", "appear_prop",
                    "hold", "give", "cheer", "walk", "laugh", "point", "wave", "eat", "ride", "hop"),
    "no_scare_events": ("monster", "thunder", "flicker"),
    "crowd_min": 3,
    "guardians": ("witch", "wizard", "grandma", "santa", "mrsclaus", "doctor", "teacher", "principal", "mayor"),
    "honor_events": ("give", "hug", "high_five", "clap", "hold", "point", "nod", "talk"),
    "example": (
        "In this town, every house grows flowers, and the better your flower, the more money you earn. The mayor always "
        "has unlimited money. One day Leo finds an underground place full of valuable flowers and a sunflower, the best "
        "seed of all, that for some reason could never grow. When Leo tries to take a seed, the seed witch appears: "
        "'If you share it, its power will grow.' Leo agrees to share, but then everyone rushes in and wants it! Leo "
        "shouts and explains everything, shares the seeds, the sunflower finally grows, and everyone lives happily "
        "ever after."),
}
SCARE_WORDS = set("""monster monsters creepy scary spooky haunted ghost ghosts horror beast creature creatures shadow shadows
thunder lightning darkness scream screamed screams jumpscare""".split())
DEFAULT_FORMAT = "fable"
ARC_ALIAS = {"start": "opening", "setup": "opening", "hook": "opening", "intro": "opening", "rule": "opening",
             "beginning": "opening", "trouble": "problem", "conflict": "problem", "escalation": "problem",
             "twist": "loophole", "idea": "loophole", "gap": "loophole", "fix": "solution", "resolution": "solution",
             "ending": "solution", "happy_ending": "solution", "payoff": "solution", "end": "solution",
             "climax": "solution", "status_quo": "world", "find": "discovery",
             "secret": "discovery", "magic": "condition", "guardian": "condition", "rush": "crisis", "chaos": "crisis",
             "speak": "speak_up", "speakup": "speak_up", "explain": "speak_up", "happily_ever_after": "ever_after",
             "everafter": "ever_after"}

# ------------------------------------------------------------------ locations
STORY_SETS = {          # daytime sets that read instantly as a place (playground is night by default; maze sets are lore)
    "school_front": "outside the school, sidewalk, bus stop, arriving at school",
    "school_hall": "inside school: hallway, lockers, between classes",
    "cafeteria": "school cafeteria, lunch, food",
    "park": "park, outside fun, weekend, sports, games",
    "bedroom": "kid's bedroom at home, waking up, getting ready, thinking alone",
    "dining_room": "home dining room/kitchen, family dinner",
    "driveway": "home front yard / driveway, leaving or coming home",
    "doctor_office": "doctor's office, check-up",
    "north_pole": "christmas only: santa, elves, snow, presents",
    "town_square": "sunny town square: fountain, market stalls, flower beds, colourful houses, the mayor's town hall (the whole town gathers)",
    "cave": "hidden underground cave under the town: lanterns, glowing crystals, a glowing treasure on a pedestal (secret place, magic, guardian); warm, not scary",
}
SET_WORDS = [
    (("underground", "cave", "tunnel", "secret", "hidden", "crystal", "crystals", "treasure", "witch", "wizard"), "cave"),
    (("town square", "square", "market", "fountain", "mayor", "town hall", "townsfolk", "everyone"), "town_square"),
    (("christmas", "santa", "elf", "elves", "north pole", "reindeer", "sleigh"), "north_pole"),
    (("hallway", "locker", "lockers", "hall"), "school_hall"),
    (("cafeteria", "lunch", "lunchroom", "pizza", "food"), "cafeteria"),
    (("school", "class", "teacher", "principal", "bus", "recess"), "school_front"),
    (("doctor", "hospital", "nurse", "check-up", "sick"), "doctor_office"),
    (("bedroom", "bed", "woke", "wake", "sleep", "asleep", "pajamas"), "bedroom"),
    (("dinner", "kitchen", "dining", "family", "grandma", "breakfast"), "dining_room"),
    (("home", "house", "yard", "driveway", "car", "street"), "driveway"),
    (("park", "playground", "soccer", "game", "games", "field", "picnic", "swing", "race", "catch"), "park"),
]
SET_PAIR = {"park": ["school_front", "bedroom"], "school_front": ["school_hall", "park"], "school_hall": ["cafeteria", "park"],
            "cafeteria": ["school_hall", "park"], "bedroom": ["dining_room", "park"], "dining_room": ["bedroom", "park"],
            "driveway": ["bedroom", "park"], "doctor_office": ["driveway", "park"], "north_pole": ["park", "bedroom"],
            "town_square": ["cave", "park"], "cave": ["town_square", "park"]}

# ------------------------------------------------------------------ events (what a line may claim; each is staged)
# kind: body (a whole-body motion), face (expression; framed close), prop (an object moves/appears), creature, sign.
EVENTS = {
    "fly":       dict(kind="body", words="float floats floated floating fly flies flew flying drift drifts drifted drifting rise rises rose rising soar soars soared hover hovers hovered levitate levitated lifted"),
    "land":      dict(kind="body", words="land lands landed landing"),
    "fall":      dict(kind="body", words="fall falls fell falling trip trips tripped slip slips slipped tumble tumbled tumbles flop flopped faceplant faceplanted collapsed"),
    "run":       dict(kind="body", words="run runs ran running race races raced racing dash dashed sprint sprinted chase chased chasing rush rushed hurry hurried zoom zoomed zooming"),
    "walk":      dict(kind="body", words="walk walks walked walking stroll strolled march marched marching tiptoe tiptoed wander wandered"),
    "jump":      dict(kind="body", words="jump jumps jumped jumping leap leaps leaped leapt bounce bounced bouncing"),
    "hop":       dict(kind="body", words="hop hops hopped hopping dance dances danced dancing skip skipped skipping"),
    "cheer":     dict(kind="body", words="cheer cheers cheered cheering celebrate celebrated celebrating hooray yay won win wins winning victory"),
    "cry":       dict(kind="face", words="cry cries cried crying sob sobbed sobbing tears wept weep"),
    "sad":       dict(kind="face", words="sad sigh sighed upset frown frowned lonely gloomy heartbroken miserable"),
    "worried":   dict(kind="face", words="worried worry nervous scared afraid panic panicked"),
    "laugh":     dict(kind="face", words="laugh laughs laughed laughing giggle giggles giggled giggling chuckle chuckled smile smiled smiling grin grinned"),
    "shock":     dict(kind="body", words="gasp gasps gasped shocked scream screamed screams yell yelled froze startled surprised"),
    "think":     dict(kind="body", words="think thinks thought idea realized realised realizes notice noticed wonder wondered figured remembered plan planned"),
    "talk":      dict(kind="face", words="say says said shout shouted shouts whisper whispered asked ask told tell tells"),
    "point":     dict(kind="body", words="point points pointed pointing"),
    "wave":      dict(kind="body", words="wave waves waved waving"),
    "clap":      dict(kind="body", words="clap claps clapped clapping applause applauded"),
    "nod":       dict(kind="body", words="nod nods nodded agreed"),
    "hug":       dict(kind="body", words="hug hugs hugged hugging", needs="to"),
    "high_five": dict(kind="body", words="high-five high-fived high-fives high-fiving", needs="to"),
    "give":      dict(kind="body", words="give gives gave handed hands share shared", needs="to item"),
    "hold":      dict(kind="body", words="hold holds held holding grab grabs grabbed picked catch caught found finds got gets carried carry carries", needs="item"),
    "eat":       dict(kind="body", words="eat eats ate eating bite bit munched chomped", needs="item"),
    "sink":      dict(kind="body", words="sink sinks sank sinking sunk"),
    "pop":       dict(kind="body", words="pop pops popped popping sprang"),
    "vanish":    dict(kind="body", words="vanish vanishes vanished disappear disappears disappeared poof poofed"),
    "appear":    dict(kind="body", words="appear appears appeared reappear reappeared"),
    "sleep":     dict(kind="body", words="sleep sleeps slept sleeping asleep nap napped snore snored"),
    "sit":       dict(kind="body", words="sit sits sat sitting"),
    "ride":      dict(kind="body", words="ride rides rode riding bike biked pedaled"),
    "drop":      dict(kind="prop", words="fall falls fell falling drop drops dropped dropping rain rains rained crash crashes crashed land lands landed plop plopped tumbled", needs="item"),
    "appear_prop": dict(kind="prop", words="appear appears appeared pop pops popped show shows showed sprout sprouted sprouts arrive arrives arrived grow grows grew growing bloom bloomed blooms", needs="item"),
    "dog":       dict(kind="creature", words="dog dogs puppy puppies pup pups doggy"),
    "turkey":    dict(kind="body", words="turkey turkeys gobble gobbled"),
    "sign":      dict(kind="sign", words="sign signs rule rules read reads poster says", needs="text"),
    "face":      dict(kind="face", words="", needs="face"),
    # spooky set events (2026-12-29): the set itself reacts on the word
    "flicker":   dict(kind="fx", words="flicker flickers flickered flickering blink blinked blinking lights darkness dark"),
    "door":      dict(kind="prop", words="door doors creak creaks creaked creaking swung slam slams slammed"),
    "fog":       dict(kind="fx", words="fog foggy mist misty"),
    "thunder":   dict(kind="fx", words="thunder lightning boom"),
    "shake":     dict(kind="fx", words="shake shakes shook shaking rumble rumbled rumbling tremble trembled quake"),
    "monster":   dict(kind="creature", words="monster monsters creature creatures beast shadow shadows"),
}
for _e in EVENTS.values():
    _e["words"] = set(_e["words"].split())
WORD_EVENTS = {}
for _k, _e in EVENTS.items():
    for _w in _e["words"]:
        WORD_EVENTS.setdefault(_w, []).append(_k)
# claim words the engine cannot show: the writer must rewrite the line (never narrate it unseen)
UNSHOWABLE = set("""steal steals stole stolen whistle whistles whistled whistling hum hums hummed humming sing sings sang
singing sung shrink shrinks shrank shrunk melt melts melted explode explodes exploded burn burned
burns swim swims swam throw throws threw thrown kick kicks kicked climb climbs climbed drive drives drove build builds
built break breaks broke broken smash smashed push pushed pull pulled write wrote writes bark barks barked fight fought
punch punched shoe shoes sneaker sneakers sock socks hat hats ceiling roof rocket car cars train water rain-soaked
stretch stretched sticky stuck glow glowed glows turned turns invisible blood bloody gore dead die died dies death kill
killed knife gun guns sword weapon zombie zombies skeleton skeletons coffin grave graves""".split())
UNSHOWABLE_OK_AFTER = {"turned": {"into"}, "turns": {"into"}}   # "turned into a turkey" is showable (turkey event)
FACES = ["neutral", "happy", "grin", "talk", "shock", "worried", "sad", "smug", "sus", "angry", "blank", "cry", "sleep"]
FACE_OF = {"cry": "cry", "sad": "sad", "worried": "worried", "laugh": "grin", "talk": "talk", "think": "sus",
           "cheer": "happy", "shock": "shock"}


def _norm(w):
    return re.sub(r"[^a-z0-9'\-]", "", str(w).lower()).strip("'-")


def words_of(line):
    return [w for w in str(line).split() if w.strip()]


def _fmt(spec):
    return FORMATS.get((spec or {}).get("format") or DEFAULT_FORMAT, FORMATS[DEFAULT_FORMAT])


def arc_of(v):
    t = str(v or "").strip().lower().replace(" ", "_")
    return t if t in FORMATS[DEFAULT_FORMAT]["parts"] or any(t in f["parts"] for f in FORMATS.values()) else ARC_ALIAS.get(t, "")


def catalog():
    hand = sorted(x for x in propinfo.HAND if x not in propinfo.INTERNAL)
    placed = sorted(x for x, v in propinfo.PROPS.items() if not v.get("hand") and x not in propinfo.INTERNAL)
    return {"formats": FORMATS, "sets": STORY_SETS,
            "events": {k: {"kind": v["kind"], "words": sorted(v["words"]), "needs": v.get("needs", "")} for k, v in EVENTS.items()},
            "unshowable_words": sorted(UNSHOWABLE), "hand_items": hand, "placed_props": placed, "faces": FACES,
            "default_format": DEFAULT_FORMAT}


# ------------------------------------------------------------------ normalise + anchor (safe deterministic fixes)
def anchor(spec):
    """Normalise arc names / roles and anchor every event on the word that says it. Returns a list of fixes."""
    fixes = []
    spec.setdefault("format", DEFAULT_FORMAT)
    cast = {str(k).lower(): v for k, v in (spec.get("cast") or {}).items()}
    spec["cast"] = cast
    hero = spec.get("hero") or {}
    if isinstance(hero, str):
        hero = {"name": hero}
    hero["name"] = str(hero.get("name") or (list(cast)[0] if cast else "leo")).lower()
    spec["hero"] = hero
    if hero["name"] not in cast:
        cast[hero["name"]] = "red" if hero["name"] == "leo" else "kai"
        fixes.append("hero %s added to the cast" % hero["name"])
    for i, b in enumerate(spec.get("beats") or []):
        a = arc_of(b.get("arc"))
        if a != b.get("arc"):
            fixes.append("beat %d: arc %r -> %r" % (i, b.get("arc"), a))
            b["arc"] = a
        b["line"] = re.sub(r"\s+", " ", str(b.get("line") or b.get("text") or "")).strip()
        b.pop("text", None)
        toks = [_norm(w) for w in words_of(b["line"])]
        used = {}         # word index -> (event, {who}): a group action ("everyone ran") may share its word
        evs = []
        for e in b.get("events") or []:
            if not isinstance(e, dict):
                continue
            e = dict(e)
            e["event"] = str(e.get("event") or e.get("do") or "").lower().replace(" ", "_").replace("-", "_")
            e["who"] = str(e.get("who") or hero["name"]).lower()
            if e["who"] not in cast and e["event"] not in ("drop", "appear_prop", "dog", "sign"):
                cast[e["who"]] = "mia" if "mia" not in cast.values() else "kai"
                fixes.append("beat %d: %s added to the cast" % (i, e["who"]))
            free = lambda j, e=e: j not in used or (used[j][0] == e["event"] and e["who"] not in used[j][1])  # noqa: E731
            want = _norm(e.get("word", ""))
            ewords = EVENTS.get(e["event"], {}).get("words", set())
            idx = e.get("word_index")
            item_ev = e["event"] in ("drop", "appear_prop", "hold", "eat", "give") and e.get("item")
            says = lambda t: (t in ewords) or not ewords or (item_ev and t == want)  # noqa: E731
            ok_idx = isinstance(idx, int) and 0 <= idx < len(toks) and says(toks[idx]) and (not want or toks[idx] == want or toks[idx] in ewords)
            if not ok_idx:                         # the word must SAY the event ("fly" on "into" is never kept)
                cand = [j for j, t in enumerate(toks) if want and t == want and says(t) and free(j)]
                if not cand and ewords:                # anchor on the event's own word in the line (never a random word)
                    cand = [j for j, t in enumerate(toks) if t in ewords and free(j)]
                if not cand and e["event"] in ("drop", "appear_prop", "hold", "eat", "give") and e.get("item"):
                    it = _norm(e["item"]).replace("_", " ").split()
                    cand = [j for j, t in enumerate(toks) if t.rstrip("s") in [x.rstrip("s") for x in it] and free(j)]
                if cand:
                    if isinstance(idx, int) and idx != cand[0]:
                        fixes.append("beat %d: %s re-anchored to w%d (%r)" % (i, e["event"], cand[0], toks[cand[0]]))
                    idx = cand[0]
                else:
                    idx = None
            e["word_index"] = idx
            if idx is not None:
                used.setdefault(idx, (e["event"], set()))[1].add(e["who"])
                e["word"] = toks[idx]
            evs.append(e)
        b["events"] = evs
    return fixes


_OPEN = ('"', "\u201c", "'", "\u2018")
_CLOSE = ('"', "\u201d", "'", "\u2019")


def speech(line):
    """Word indexes inside quoted speech ("If you share it, it grows"): a character SAYS those words, they are not
    events the picture must show (2026-12-29, fables: the guardian states a condition)."""
    out, inside = set(), False
    for j, w in enumerate(words_of(line)):
        w2 = w.rstrip(".,!?;:")
        if not inside and w2[:1] in _OPEN:
            inside = True
        if inside:
            out.add(j)
            if (len(w2) > 1 or j) and w2[-1:] in _CLOSE and not re.search(r"(n't|'s|'re|'ll|'ve|'m|'d)$", w2.lower()) \
                    and not (w2[:1] in _OPEN and len(w2) == 1):
                inside = False
    return out if not inside else set()        # an unclosed quote is not speech


def claimed(line):
    """[(word index, word, [event ids])] for every claim word in a line (quoted speech is said, not shown)."""
    out = []
    toks = [_norm(w) for w in words_of(line)]
    sp = speech(line)
    for j, t in enumerate(toks):
        if t in WORD_EVENTS and j not in sp:
            out.append((j, t, WORD_EVENTS[t]))
    return out


def autostage_claims(spec):
    """A line word that claims an event no event covers: add it when it needs nothing (e.g. 'gasped' -> shock on the
    subject). Returns fixes. Items/partners are never invented."""
    fixes = []
    hero = spec["hero"]["name"]
    cast = spec["cast"]
    for i, b in enumerate(spec.get("beats") or []):
        covered = {e.get("word_index") for e in b["events"]}
        toks = words_of(b["line"])
        for j, t, evs in claimed(b["line"]):
            if j in covered:
                continue
            prev = _norm(toks[j - 1]) if j else ""
            if "appear" in evs and any(_norm(x) in EVENTS["monster"]["words"] | EVENTS["dog"]["words"] for x in toks[max(0, j - 4):j]):
                continue                                # "a monster appears": the creature's entrance, not a person's
            if t in ("says", "rule", "rules", "read", "reads", "sign", "signs") or (t in ("hands",) and prev in ("your", "his", "her", "their", "both")):
                continue                                # "the rule says" is narration about the rule, not an action
            who = _subject(b["line"], j, cast, hero)
            items = [(abs(k - j), w) for k, w in _line_items(b["line"]) if abs(k - j) <= 6 and k != j]
            item = min(items)[1] if items else None
            others = [r for r in cast if r != who and re.search(r"\b%s\b" % re.escape(r), b["line"].lower())]
            ev, extra = None, {}
            for x in sorted(evs, key=lambda x: 0 if ("item" in EVENTS[x].get("needs", "")) == bool(item and min(items)[0] <= 5) else 1):
                need = EVENTS[x].get("needs", "")
                if "item" in need and not item:
                    continue
                if "to" in need and not others:
                    continue
                ev = x
                extra = ({"item": item} if "item" in need else {})
                if "to" in need:
                    extra["to"] = others[0]
                break
            if ev is None:
                continue
            b["events"].append(dict({"event": ev, "who": who, "word": t, "word_index": j, "auto": True}, **extra))
            fixes.append("beat %d: line says %r -> staged %s on %s at w%d" % (i, t, ev, who, j))
            covered.add(j)
    return fixes


def _line_items(line):
    """[(word index, item)] for every word of a line that names a built-in prop (gift, pizza box, cake...)."""
    out = []
    toks = [_norm(w) for w in words_of(line)]
    for j, t in enumerate(toks):
        if t in WORD_EVENTS and t not in propinfo.ALIASES:
            continue
        c = propinfo.canon(t, hand=None) if (t in propinfo.ALIASES or t in propinfo.PROPS or t.rstrip("s") in propinfo.PROPS) else None
        if c and not c.startswith("placeholder") and c not in propinfo.INTERNAL:
            prev = toks[j - 1] if j else ""
            if prev in ("pizza",) and t in ("box", "boxes"):
                c = "pizza_box"
            out.append((j, c))
        elif t in ("box", "boxes") and j and toks[j - 1] == "pizza":
            out.append((j, "pizza_box"))
    return out


def _subject(line, j, cast, hero):
    toks = [_norm(w) for w in words_of(line)]
    for k in range(j - 1, -1, -1):
        if toks[k] in cast:
            return toks[k]
    for k in range(j + 1, len(toks)):
        if toks[k] in cast:
            return toks[k]
    return hero


# ------------------------------------------------------------------ check
def check(spec, fmt_name=None):
    """Problems [(beat, code, message)] for a spec (call anchor() first, or let check do it on a copy)."""
    spec = copy.deepcopy(spec)
    anchor(spec)
    autostage_claims(spec)
    F = FORMATS.get(fmt_name or spec.get("format") or DEFAULT_FORMAT) or FORMATS[DEFAULT_FORMAT]
    P = []
    beats = spec.get("beats") or []
    cast = spec["cast"]
    hero = spec["hero"]["name"]
    if not beats:
        return [(-1, "EMPTY", "the story has no beats")]
    lines = [b["line"] for b in beats]
    nw = sum(len(words_of(x)) for x in lines)
    lo, hi = F["words"]
    if not (lo <= nw <= hi):
        P.append((-1, "LENGTH", "the narration has %d words; it needs %d-%d" % (nw, lo, hi)))
    blo, bhi = F["beats"]
    if not (blo <= len(beats) <= bhi):
        P.append((-1, "BEATS", "%d lines; the story needs %d-%d lines (one line per beat)" % (len(beats), blo, bhi)))
    if not re.match(r"^in this town\b", lines[0].lower()):
        P.append((0, "HOOK_LINE", "the first line must start with 'In this town,' (the rule)"))
    if not str(spec["hero"].get("want") or "").strip():
        P.append((-1, "HERO_WANT", "say what the hero (%s) wants (hero.want)" % hero))
    # arc: every part present, in order
    parts = F["parts"]
    idx = [parts.index(b["arc"]) if b["arc"] in parts else -1 for b in beats]
    for i, k in enumerate(idx):
        if k < 0:
            P.append((i, "ARC", "beat %d has no arc part; tag it one of %s" % (i, ", ".join(parts))))
    miss = [p for n, p in enumerate(parts) if n not in idx]
    if miss:
        P.append((-1, "ARC", "the story is missing the %s part(s); it must go %s" % (", ".join(miss), " -> ".join(parts))))
    if any(b >= 0 and a >= 0 and b < a for a, b in zip(idx, idx[1:])):
        P.append((-1, "ARC_ORDER", "the parts are out of order; keep %s" % " -> ".join(parts)))
    if idx and idx[0] != 0:
        P.append((0, "ARC", "the first line must be the %s" % parts[0]))
    # locations
    sets = [b.get("set") for b in beats]
    for i, s in enumerate(sets):
        if s not in STORY_SETS:
            P.append((i, "SET", "set %r is not a story set; use one of %s" % (s, ", ".join(STORY_SETS))))
    ds = len(set(sets))
    slo, shi = F["sets"]
    if not (slo <= ds <= shi):
        P.append((-1, "LOCATIONS", "the story uses %d location(s); it needs %d-%d sets with a scene cut where the story moves" % (ds, slo, shi)))
    # events: every beat stages something, every event valid + anchored on its own word, every claim covered
    for i, b in enumerate(beats):
        toks = [_norm(w) for w in words_of(b["line"])]
        evs = b["events"]
        if not evs:
            P.append((i, "NO_EVENT", "line %d stages nothing; every line needs an event the engine shows on its word" % i))
        if not any(EVENTS.get(e["event"], {}).get("kind") in ("body", "prop", "creature", "fx") for e in evs):
            if evs and not any(EVENTS.get(e["event"], {}).get("kind") == "face" for e in evs):
                P.append((i, "NOT_VISIBLE", "line %d has no visible motion or face event" % i))
        for e in evs:
            ev = e["event"]
            if ev not in EVENTS:
                P.append((i, "UNKNOWN_EVENT", "event %r is not one the engine can stage; use one of %s" % (ev, ", ".join(EVENTS))))
                continue
            if e.get("word_index") is None:
                P.append((i, "UNANCHORED", "event %s (%s) has no word in the line that says it; the line must say it (one of: %s)"
                          % (ev, e.get("word"), ", ".join(sorted(EVENTS[ev]["words"])[:8]) or "any")))
            elif ev != "face" and toks[e["word_index"]] not in EVENTS[ev]["words"] and not (
                    ev in ("drop", "appear_prop", "hold") and e.get("item")):
                P.append((i, "WRONG_WORD", "event %s is anchored on %r, which does not say it" % (ev, toks[e["word_index"]])))
            if ev not in ("drop", "appear_prop", "dog", "sign") and e["who"] not in cast:
                P.append((i, "WHO", "event %s: %r is not in the cast" % (ev, e["who"])))
            needs = EVENTS[ev].get("needs", "")
            if "to" in needs and (e.get("to") not in cast or e.get("to") == e["who"]):
                P.append((i, "PARTNER", "event %s needs \"to\": another cast role" % ev))
            if "item" in needs:
                it = e.get("item")
                hand = ev in ("hold", "eat", "give")
                c = propinfo.canon(it, hand=hand) if it else "placeholder"
                if not it or propinfo.is_placeholder(c) or c.startswith("placeholder"):
                    P.append((i, "ITEM", "event %s needs a built-in item; %r is not built in (hand items: %s; props: %s)"
                              % (ev, it, ", ".join(sorted(propinfo.HAND - propinfo.INTERNAL)),
                                 ", ".join(catalog()["placed_props"]))))
                elif ev == "eat" and c not in ("cookie", "pizza_slice", "cake_slice", "cupcake", "sandwich", "ice_cream", "donut", "apple"):
                    P.append((i, "ITEM", "eat needs a food item (cookie, pizza_slice, cake_slice, cupcake, sandwich, ice_cream, donut, apple)"))
            if ev == "sign" and not str(e.get("text") or "").strip():
                P.append((i, "SIGN", "a sign needs \"text\" (2-4 words, shown over the hero)"))
            if ev == "face" and e.get("face") not in FACES:
                P.append((i, "FACE", "face must be one of %s" % ", ".join(FACES)))
            if ev == "sleep" and b.get("set") != "bedroom":
                P.append((i, "SLEEP_SET", "sleeping needs the bedroom set (the bed is there)"))
        covered = {e.get("word_index") for e in evs}
        for j, t, evl in claimed(b["line"]):
            if j in covered or t in ("says", "rule", "rules", "read", "reads", "sign", "signs"):
                continue
            prev = toks[j - 1] if j else ""
            if t == "hands" and prev in ("your", "his", "her", "their", "both"):
                continue
            P.append((i, "UNSTAGED_CLAIM", "line %d says %r but no event stages it (add %s with its item/partner, or rewrite the line)"
                      % (i, t, " or ".join(evl))))
        sp = speech(b["line"])
        for j, t in enumerate(toks):
            if j in sp:
                continue
            if t in UNSHOWABLE and not (j + 1 < len(toks) and toks[j + 1] in UNSHOWABLE_OK_AFTER.get(t, ())):
                P.append((i, "UNSHOWABLE", "line %d says %r, which the engine cannot show; rewrite the line around an event it can show" % (i, t)))
    # story shape: hero in every part, hook motion, an emotional low, a joyful payoff
    for p in parts:
        bs = [b for b in beats if b["arc"] == p]
        if bs and not any(e["who"] == hero for b in bs for e in b["events"]):
            P.append((-1, "HERO", "the hero (%s) does nothing on screen in the %s" % (hero, p)))
    if beats and not any(e["event"] in F["hook_events"] for e in beats[0]["events"]):
        P.append((0, "HOOK", "the opening line must show the rule firing with a big motion (%s)" % ", ".join(F["hook_events"])))
    if F.get("scare_events"):          # spooky: a jump-scare on the opening, tension in the problem
        sc = set(F["scare_events"])
        if not any(e["event"] in sc for b in beats if b["arc"] == parts[0] for e in b["events"]):
            P.append((0, "SCARE", "the opening needs a jump-scare the set shows (%s)" % ", ".join(F["scare_events"])))
        if not any(e["event"] in sc or e["event"] == "shock" for b in beats if b["arc"] == "problem" for e in b["events"]):
            P.append((-1, "SCARE", "the problem needs a scary moment on screen (%s, or a gasp)" % ", ".join(F["scare_events"])))
    low = F.get("low_part", "problem")
    if not any(e["event"] in F["low_events"] or (e["event"] == "face" and e.get("face") in ("sad", "cry", "worried", "shock"))
               for b in beats if b["arc"] == low for e in b["events"]):
        P.append((-1, "EMOTION", "the %s part needs an emotional low on screen (%s)" % (low, ", ".join(F["low_events"]))))
    if F.get("mood") != "spooky":
        P += fable_checks(spec, F) if "speak_up" in parts else no_scare(spec, F)
    if not any(e["event"] in F["joy_events"] for b in beats if b["arc"] == parts[-1] for e in b["events"]):
        P.append((-1, "PAYOFF", "the %s needs a joyful payoff on screen (%s)" % (parts[-1], ", ".join(F["joy_events"]))))
    return P


def no_scare(spec, F):
    """Normal (non-spooky) stories: no horror events or scary words (Vic, 2026-12-29)."""
    P = []
    bad = set(F.get("no_scare_events") or ("monster", "thunder", "flicker"))
    if not F.get("magic_ok"):
        bad |= {"fog", "shake"}
    for i, b in enumerate(spec.get("beats") or []):
        for e in b.get("events") or []:
            if e.get("event") in bad:
                P.append((i, "NO_SCARE", "event %s is a scare; these are warm storybook stories with no horror (remove it)" % e["event"]))
        for t in (_norm(w) for w in words_of(b.get("line", ""))):
            if t in SCARE_WORDS:
                P.append((i, "NO_SCARE", "line %d says %r; no horror or scary words (warm storybook story)" % (i, t)))
    return P


def fable_checks(spec, F):
    """The storybook fable's own rules: hero named, guardian states a condition that is honoured, a crowd conflict
    with several characters, the hero speaks up, everyone happy at the end, a hidden place (scene cut), no horror."""
    P = no_scare(spec, F)
    beats = spec.get("beats") or []
    cast = spec.get("cast") or {}
    hero = spec["hero"]["name"]
    by = lambda part: [b for b in beats if b.get("arc") == part]
    def who_in(part, evs=None):
        return {e.get("who") for b in by(part) for e in b.get("events") or []
                if e.get("who") in cast and (evs is None or e.get("event") in evs)}
    if hero in ("hero", "kid", "boy", "girl", "child", "you", "") or len(hero) < 2:
        P.append((-1, "HERO_NAME", "the hero needs a real name (cast role like \"leo\"), not %r" % hero))
    g = str(spec.get("guardian") or "").lower()
    if not g or g not in cast or g == hero:
        P.append((-1, "GUARDIAN", "name the guardian character (spec \"guardian\": a cast role other than the hero, e.g. "
                  "\"witch\" or \"wizard\")"))
    elif not any(e.get("who") == g and e.get("event") in ("talk", "appear", "point", "give", "nod", "wave")
                 for b in by("condition") for e in b.get("events") or []):
        P.append((-1, "GUARDIAN", "the guardian (%s) must appear and SAY the condition on screen in the condition part "
                  "(talk event on said/says/whispered)" % g))
    if not str(spec.get("condition") or "").strip():
        P.append((-1, "CONDITION", "state the guardian's magical condition in spec \"condition\" (e.g. \"if you share it, "
                  "its power grows\")"))
    if not any(e.get("who") == hero and e.get("event") in ("nod", "talk", "think", "laugh", "point", "hold")
               for b in by("condition") for e in b.get("events") or []):
        P.append((-1, "CONDITION", "the hero (%s) must react to / agree with the condition on screen (nod/said/thought)" % hero))
    hon = spec.get("honor") or {}
    hev = str((hon.get("event") if isinstance(hon, dict) else hon) or "give").lower()
    if hev not in EVENTS:
        P.append((-1, "HONOR", "spec \"honor\".event %r is not an engine event" % hev))
    elif not any(e.get("who") == hero and e.get("event") == hev
                 for b in by("speak_up") + by("ever_after") for e in b.get("events") or []):
        P.append((-1, "HONOR", "the hero (%s) must honour the condition on screen in speak_up/ever_after (%s event)" % (hero, hev)))
    n = int(F.get("crowd_min", 3))
    if len(who_in("crisis")) < n:
        P.append((-1, "CROWD", "the crisis needs a crowd: at least %d different characters doing something on screen "
                  "(everyone rushes in: run/shock/hold...), has %d" % (n, len(who_in("crisis")))))
    if hero not in who_in("speak_up", ("talk",)):
        P.append((-1, "SPEAK_UP", "the hero (%s) must shout / speak up and explain in the speak_up part (talk event)" % hero))
    if len(who_in("ever_after", set(F["joy_events"]))) < n:
        P.append((-1, "EVERYONE", "happily ever after for EVERYONE: at least %d characters cheer/hug/dance in the ever_after" % n))
    if len(who_in("world")) < 2:
        P.append((-1, "WORLD", "the world part must show the town and who is on top (at least 2 characters on screen)"))
    w = [b.get("set") for b in by("world")]
    d = [b.get("set") for b in by("discovery")]
    if w and d and d[0] == w[0]:
        P.append((-1, "DISCOVERY", "the discovery must cut to a NEW hidden place (e.g. cave), not the world's set %r" % w[0]))
    return P


def problem_text(p):
    i, code, msg = p
    return ("beat %d " % i if i >= 0 else "") + "[%s] %s" % (code, msg)


# ------------------------------------------------------------------ compile -> plan.json
def _stage(set_name):
    try:
        import setinfo
        st = (setinfo.get(set_name) or {}).get("stage")
        if st:
            return tuple(st)
    except Exception:  # noqa: BLE001
        pass
    return (-12.0, -3.0, 12.0, 4.0)


def _clamp(v, a, b):
    return max(a, min(b, v))


def _face_front(shots, do, place):
    """A single-subject shot after the subject turned sideways (walked/ran somewhere, turned to hand/hug/point at
    someone) frames from the FRONT, 30 deg toward where they now face: a camera angle relative to a sideways body
    ends up behind them (the backdrop props and the partner then block the lens) and shows the back of the head."""
    def wi(v):
        m = re.match(r"w(\d+)", str(v))
        return int(m.group(1)) if m else 0
    for sh in shots:
        on = sh.get("on")
        if not isinstance(on, str) or on not in place or sh.get("world_az"):
            continue
        t = wi(sh.get("at"))
        if sh.get("follow"):                     # following a walker: stay on the side of the face (ahead, in front)
            mv = [d for d in do if d.get("who") == on and isinstance(d.get("to"), (list, tuple)) and wi(d.get("at")) <= t + 1]
            if mv:
                d = max(mv, key=lambda d: wi(d.get("at")))
                fx = [place[on][0]] + [float(m["to"][0]) for m in sorted(mv, key=lambda d: wi(d.get("at")))]
                dx = fx[-1] - fx[-2]
                if abs(dx) > 0.3:
                    sh["az"] = abs(sh.get("az", 30)) if dx > 0 else -abs(sh.get("az", 30))
            continue
        x = place[on][0]
        dx = 0.0
        for d in sorted((d for d in do if d.get("who") == on), key=lambda d: wi(d.get("at"))):
            if wi(d.get("at")) > t:
                break
            to = d.get("to")
            if isinstance(to, (list, tuple)) and len(to) >= 2:
                dx, x = float(to[0]) - x, float(to[0])
            elif isinstance(to, str) and to in place and d.get("do") in ("give", "hug", "high_five", "point", "talk"):
                dx = place[to][0] - x
        if abs(dx) > 0.3:
            sh["az"] = -30 if dx > 0 else 30
            sh["world_az"] = True


def compile_spec(spec):
    """Spec -> plan.json dict. Deterministic: the same spec always gives the same plan."""
    spec = copy.deepcopy(spec)
    anchor(spec)
    autostage_claims(spec)
    cast = spec["cast"]
    hero = spec["hero"]["name"]
    beats = []
    for i, b in enumerate(spec["beats"]):
        set_name = b.get("set") if b.get("set") in STORY_SETS else "park"
        x0, y0, x1, y1 = _stage(set_name)
        cx = _clamp(0.0, x0 + 4, x1 - 4)
        cy = _clamp(0.6, y0 + 1.0, y1 - 1.0)
        evs = sorted([e for e in b["events"] if e.get("word_index") is not None and e["event"] in EVENTS],
                     key=lambda e: e["word_index"])
        roles = [hero] + [r for r in dict.fromkeys([e["who"] for e in evs] + [e.get("to") for e in evs if e.get("to")])
                          if r and r != hero and r in cast]
        if len(roles) == 1 and len(cast) > 1:          # a second person to react / share the moment
            roles.append(next(r for r in cast if r != hero))
        roles = roles[:3]
        spots = [(cx - 2.2, cy, 0), (cx + 2.4, cy - 0.2, 0), (cx + 0.2, cy + 2.0, 0)]
        place = {r: [round(_clamp(spots[k][0], x0 + 1, x1 - 1), 2), round(_clamp(spots[k][1], y0 + 0.5, y1 - 0.5), 2), spots[k][2]]
                 for k, r in enumerate(roles)}
        do, props, signs, turkeys, shots = [], [], [], [], []
        fxs, shakes, fog = [], [], False
        flying = {}
        hidden = set()
        nwords = len(words_of(b["line"]))
        _cre = [e["word_index"] for e in evs if e["event"] in ("monster", "dog")]
        # "a monster appears" / "the dog appeared": the creature's own entrance; never hides the person until then
        evs = [e for e in evs if not (e["event"] == "appear" and any(0 <= e["word_index"] - c <= 4 for c in _cre))]
        _seen_m = set()
        evs = [e for e in evs if not (e["event"] == "monster" and (_seen_m or _seen_m.add(1)))]   # one monster a beat
        for e in evs:
            ev, who, w = e["event"], e["who"], "w%d" % e["word_index"]
            px = place.get(who, place[hero])[0]
            other = next((r for r in roles if r != who), None)
            if ev == "fly":
                do.append({"who": who, "do": "fly", "h": 4.5, "at": w}); flying[who] = True
            elif ev == "land":
                if not flying.get(who):
                    do.append({"who": who, "do": "fly", "h": 4.0, "at": 0.0}); flying[who] = True
                do.append({"who": who, "do": "land", "at": w}); flying[who] = False
            elif ev == "fall":
                do.append({"who": who, "do": "fall", "face": "shock", "direction": 1, "at": w})
            elif ev in ("run", "walk"):
                dx = 4.0 if ev == "run" else 2.6
                right = [v[0] for r_, v in place.items() if r_ != who and v[0] > px]
                sgn = -1 if right and px - dx > x0 + 1 else 1      # run away from the others, never through them
                tx = px + sgn * dx if x0 + 1 < px + sgn * dx < x1 - 1 else px - sgn * dx
                do.append({"who": who, "do": ev, "to": [round(tx, 2), place.get(who, place[hero])[1]], "at": w})
            elif ev == "jump":
                do.append({"who": who, "do": "jump", "height": 2.6, "at": w})
            elif ev == "hop":
                do.append({"who": who, "do": "hop", "at": w})
            elif ev == "cheer":
                do.append({"who": who, "do": "pose", "pose": "both_arms_up", "face": "happy", "at": w})
                do.append({"who": who, "do": "hop", "at": w + "+0.25"})
            elif ev == "cry":
                do.append({"who": who, "do": "pose", "pose": "hands_on_face", "face": "cry", "at": w})
            elif ev == "sad":
                do.append({"who": who, "do": "pose", "pose": "rest", "face": "sad", "at": w})
            elif ev == "worried":
                do.append({"who": who, "do": "pose", "pose": "hands_on_head", "face": "worried", "at": w})
            elif ev == "laugh":
                do.append({"who": who, "do": "pose", "pose": "hips", "face": "grin", "at": w})
            elif ev == "shock":
                do.append({"who": who, "do": "shock", "at": w})
            elif ev == "think":
                do.append({"who": who, "do": "pose", "pose": "think", "face": "sus", "at": w})
            elif ev == "talk":
                do.append({"who": who, "do": "face", "face": "talk", "at": w})
                do.append({"who": who, "do": "nod", "at": w + "+0.2"})
            elif ev == "point":
                xy = place.get(e.get("to") or other or hero, place[hero])[:2] if (e.get("to") or other) else [px, cy + 6]
                do.append({"who": who, "do": "point", "xy": xy, "at": w})
            elif ev in ("wave", "nod"):
                do.append({"who": who, "do": ev, "at": w})
            elif ev == "clap":
                do.append({"who": who, "do": "clap", "n": 3, "at": w})
            elif ev in ("hug", "high_five"):
                do.append({"who": who, "do": ev, "to": e["to"], "at": w})
            elif ev == "give":
                do.append({"who": who, "do": "give", "to": e["to"], "item": propinfo.canon(e.get("item"), hand=True), "at": w})
            elif ev == "hold":
                do.append({"who": who, "do": "hold", "item": propinfo.canon(e.get("item"), hand=True), "at": w})
            elif ev == "eat":
                it = propinfo.canon(e.get("item"), hand=True)
                it = {"cake": "cake_slice"}.get(it, it)
                do.append({"who": who, "do": "eat", "item": it, "at": w})
            elif ev == "sink":
                do.append({"who": who, "do": "sink", "to": 2.0, "slam": True, "at": w})
            elif ev == "pop":
                do.append({"who": who, "do": "pop", "at": w})
            elif ev == "vanish":
                do.append({"who": who, "do": "vanish", "at": w}); hidden.add(who)
            elif ev == "appear":
                do.append({"who": who, "do": "show", "at": w})
            elif ev == "sleep":
                do.append({"who": who, "do": "sleep", "on": "bed", "at": w})
            elif ev == "sit":
                do.append({"who": who, "do": "sit", "on": "floor", "at": w})
            elif ev == "ride":
                right = [v[0] for r_, v in place.items() if r_ != who and v[0] > px]
                tx = px - 5 if right and px - 5 > x0 + 1 else (px + 5 if px + 5 < x1 - 1 else px - 5)
                do.append({"who": who, "do": "ride", "to": [round(tx, 2), place.get(who, place[hero])[1]], "at": w})
            elif ev == "turkey":
                tid = "t%d" % len(turkeys)
                turkeys.append({"id": tid})
                do.append({"who": who, "do": "turkey", "id": tid, "at": w})
            elif ev == "face":
                do.append({"who": who, "do": "face", "face": e.get("face", "happy"), "at": w})
            elif ev in ("drop", "appear_prop"):
                big = ev == "drop"
                name = propinfo.canon(e.get("item"), hand=False)
                if big and name in propinfo.HAND_TO_BIG and not str(e.get("item", "")).startswith("small"):
                    name = propinfo.HAND_TO_BIG[name]
                hx = place[hero][0]
                sx = hx + 3.4 if hx + 3.4 < x1 - 1 else hx - 3.4
                sx, sy = propinfo.story_spot(name, sx, place[hero][1] - 0.4, 1.0, [v[:2] for v in place.values()],
                                             bounds=(x0 + 1, y0 + 0.5, x1 - 1, y1 - 0.5))
                pr = {"prop": name, "name": str(e.get("item") or name).lower().replace(" ", "_"), "pos": [sx, sy, 0], "yaw": 0}
                pr["anim"] = [{"type": "drop", "at": w, "height": 9}] if ev == "drop" else [{"type": "appear", "at": w}]
                if ev == "appear_prop":
                    pr["show"] = w
                props.append(pr)
                e["_prop"] = pr["name"]
            elif ev == "dog":
                hx, hy = place[hero][:2]
                sx = x1 - 1.5 if hx < (x0 + x1) / 2 else x0 + 1.5
                tx = hx + (1.8 if sx > hx else -1.8)
                turkeys.append({"id": "dog%d" % len(turkeys), "style": "dog", "at": [round(sx, 2), round(hy + 0.8, 2), 90 if sx > hx else -90],
                                "show": w + "-0.6", "walk": [[w + "-0.5", round(tx, 2), round(hy + 0.8, 2)]], "speed": 7.0})
            elif ev == "flicker":
                fxs.append({"type": "flicker", "at": w})
            elif ev == "thunder":
                fxs.append({"type": "lightning", "at": w})
            elif ev == "fog":
                fog = True
            elif ev == "shake":
                shakes.append(w)
                fxs.append({"type": "flicker", "at": w})
            elif ev == "door":
                hx, hy = place[hero][:2]
                dx_ = hx + 3.2 if hx + 3.2 < x1 - 2 else hx - 3.2
                props.append({"prop": "door_leaf", "name": "door", "pos": [round(dx_, 2), round(y0 + 1.2, 2), 0], "yaw": 0,
                              "anim": [{"type": "spin", "at": w, "turns": 0.25, "dur": 0.9}]})
                e["_prop"] = "door"
            elif ev == "monster":
                hx, hy = place[hero][:2]
                xs = [v[0] for v in place.values()]
                mx = max(xs) + 6.0 if max(xs) + 6.0 < x1 - 3 else min(xs) - 6.0     # beside the group, never in it
                turkeys.append({"id": "m%d" % len(turkeys), "style": "gatekeeper", "scale": 2.2,
                                "at": [round(mx, 2), round(y0 + 1.0, 2), -20 if mx > hx else 20], "show": w + "-0.1",
                                "z_keys": [[w + "-0.1", -9.0], [w + "+0.7", 0.0]]})
            elif ev == "sign":
                signs.append({"text": str(e.get("text", "")).upper()[:28], "over": hero, "show": w,
                              "hide": "w%d" % min(nwords - 1, e["word_index"] + 6)})
        for r in hidden:
            pass
        # appear: the person is hidden until the word (plan_story "show" handles it)
        # ---- camera: an establishing shot, then a cut that frames each event on its word
        kinds = {e["event"]: EVENTS[e["event"]]["kind"] for e in evs}
        first = evs[0] if evs else None
        hook_motion = i == 0
        airborne = any(e["event"] == "land" for e in evs)      # still up in the air from the last line: frame wide
        shots.append({"at": "w0", "on": roles[:2] if len(roles) > 1 else hero,
                      "size": "wide" if airborne else "medium" if hook_motion else "wide" if (first and kinds.get(first["event"]) in ("prop", "creature")) else "medium",
                      "height": "chest", "az": 20 if i % 2 == 0 else -25, "move": "push", "amount": 0.45 if hook_motion else 0.25})
        last_w = 0
        for e in evs:
            k = EVENTS[e["event"]]["kind"]
            wi = e["word_index"]
            subj = e["who"] if e["who"] in place else hero
            if k == "face":
                size, height, on = "close", "chest", subj
            elif k == "prop":
                size, height, on = "wide", "chest", [subj, "prop:" + e["_prop"]] if e.get("_prop") else subj
            elif k == "creature":
                size, height, on = "wide", "ground" if e["event"] == "monster" else "chest", subj
            elif e["event"] == "fly":
                size, height, on = "wide", "ground", subj      # framed at the height they rise to (pose_at below)
            elif e["event"] == "land":
                size, height, on = "wide", "chest", subj       # framed where they touch down (pose_at below)
            elif e["event"] == "jump":
                size, height, on = "medium", "ground", subj
            elif e["event"] in ("fall", "sink", "pop"):
                size, height, on = "wide", "ground", subj
            elif e["event"] in ("hug", "high_five", "give", "point") and e.get("to") in place:
                size, height, on = "wide", "chest", [subj, e["to"]]
            elif e["event"] in ("run", "walk", "ride"):
                size, height, on = "wide", "chest", subj
            elif e["event"] == "sign":
                size, height, on = "medium", "chest", hero
            else:
                size, height, on = "medium", "chest", subj
            sh = {"at": "w%d-0.35" % wi if wi else "w0", "on": on, "size": size, "height": height,
                  "az": [25, -30, 45, -50][len(shots) % 4], "move": "push", "amount": 0.2}
            if e["event"] in ("run", "walk", "ride"):
                sh["follow"] = True
            if isinstance(on, list) and e["event"] in ("hug", "high_five", "give", "point"):
                sh.update(az=0, world_az=True)              # side-on two-shot from the front: nobody blocks anybody
            if e["event"] in ("run", "walk", "ride", "hug", "high_five", "give"):
                sh["pose_at"] = "w%d+0.5" % wi
            if e["event"] == "fly":
                sh["pose_at"] = "w%d+0.8" % wi
            if e["event"] == "land":
                sh["pose_at"] = "w%d+0.6" % wi             # in the air: the whole body stays in frame as they rise             # frame them as they will face (runners turn, huggers turn in)
            if e["event"] in ("fall", "sink", "drop"):
                sh["kick"] = "w%d" % wi
            if e["event"] in ("shock", "cheer", "cry"):
                sh["punch"] = "w%d" % wi
            if wi - last_w < 2 and len(shots) > 1:      # two events on neighbouring words: one shot frames both
                prev = shots[-1]
                prev_on = prev["on"] if isinstance(prev["on"], list) else [prev["on"]]
                new_on = on if isinstance(on, list) else [on]
                prev["on"] = list(dict.fromkeys(prev_on + new_on))
                if size == "wide" or prev["size"] == "wide":
                    prev["size"] = "wide"
                elif size == "medium":
                    prev["size"] = "medium"
                continue
            if wi <= 1:                                  # event on the first words: the opening shot is its shot
                shots[0].update({k_: v for k_, v in sh.items() if k_ != "at"})
                continue
            shots.append(sh)
            last_w = wi
        # never a shot longer than ~2.2 s: a reaction cut on the group every 6 words without a cut
        cut_words = sorted({0} | {int(re.match(r"w(\d+)", s["at"]).group(1)) for s in shots})
        extra = []
        for a, c in zip(cut_words, cut_words[1:] + [nwords]):
            k = a + 6
            while c - k >= 2:
                two = len(roles) > 1
                extra.append({"at": "w%d" % k, "on": roles[:2] if two else hero, "size": "wide" if two else "medium",
                              "height": "high" if len(extra) % 2 else "chest", "az": [-20, 20][len(extra) % 2] if two else [-40, 35][len(extra) % 2],
                              "world_az": two, "move": "push", "amount": 0.2})
                k += 6
        shots = sorted(shots + extra, key=lambda s: int(re.match(r"w(\d+)", s["at"]).group(1)))
        _face_front(shots, do, place)
        bt = {"arc": b["arc"], "text": b["line"], "set": set_name, "place": place, "do": do, "shots": shots, "life": [2, 1]}
        if props:
            bt["props"] = props
        if signs:
            bt["signs"] = signs
        if turkeys:
            bt["turkeys"] = turkeys
        if fxs:
            bt["fx"] = fxs
        _picture_props(bt, hero, (x0, y0, x1, y1))
        # the set: fully dressed, mood lighting, animated elements on the narrated words (set_dresser)
        import set_dresser
        mood = FORMATS.get(spec.get("format"), {}).get("mood", "day")
        set_dresser.dress_beat(bt, i, mood=mood, cast=list(cast), seed=len(spec.get("title") or ""))
        if fog:
            lk = bt.get("look") or {"base": "night" if set_name in ("park", "school_front", "driveway", "north_pole") else "hall_night"}
            lk["haze"] = dict(color="#1c2530", start=3.0, scale=14.0, max=0.9)
            bt["look"] = lk
        for w_ in shakes:                                # everything in the room shakes on the word
            for pr in bt.get("props", []):
                if pr.get("dressing") and not pr.get("anim"):
                    pr["anim"] = [{"type": "shake", "at": w_, "dur": 1.0}]
        if flying and any(v for v in flying.values()) and i + 1 < len(spec["beats"]):
            pass
        beats.append(bt)
    # carry "still in the air" into the next beat until someone lands (a float that lasts across lines)
    up = {}
    for bt in beats:
        if up:
            bt["flying"] = {r: h for r, h in up.items() if r in bt["place"]}
            if not bt["flying"]:
                bt.pop("flying")
        for d in bt["do"]:
            if d["do"] == "fly":
                up[d["who"]] = d.get("h", 4.5)
            elif d["do"] == "land":
                up.pop(d["who"], None)
    plan = {"cast": cast, "beats": beats, "format": spec.get("format", DEFAULT_FORMAT), "spec_staged": True,
            "dressed": FORMATS.get(spec.get("format"), {}).get("mood", "day"),
            "hero": spec["hero"]}
    return plan


def _picture_props(bt, hero, bounds):
    """A thing the line names ("playing soccer", "the ball") that nothing shows yet: put the built-in prop beside the
    hero from the start of the beat (picture_check vocabulary). Places/sets can't be added: check reports them."""
    try:
        import picture_check
    except Exception:  # noqa: BLE001
        return
    x0, y0, x1, y1 = bounds
    missing, _w, _x = picture_check.check_beat(bt)
    for word, need in missing:
        opts = [n.strip() for n in need.split(" or ")]
        prop = next((o[5:] for o in opts if o.startswith("prop:") and propinfo.known(o[5:]) and o[5:] not in propinfo.INTERNAL
                     and "+" not in o), None)
        if not prop:
            continue
        hx, hy = bt["place"][hero][:2]
        px = hx - 2.0 if hx - 2.0 > x0 + 1 else hx + 2.0
        px, py = propinfo.story_spot(prop, px, hy - 1.2, 1.0, [v[:2] for v in bt["place"].values()],
                                     bounds=(x0 + 1, y0 + 0.5, x1 - 1, y1 - 0.5))
        bt.setdefault("props", []).append({"prop": prop, "name": prop, "pos": [round(px, 2), round(py, 2), 0], "yaw": 0,
                                           "picture": word})


# ------------------------------------------------------------------ fallback: best-effort spec from a bare script
def _names(text, extra=()):
    stop = set("in then but so now the a an he she they it when every everyone this that one after at on his her if and "
               "soon finally today later suddenly because while once until even there their we you i my our nobody "
               "everybody someone no yes oh wow instead meanwhile also next first town".split())
    out = []
    for sent in re.findall(r"[^.!?]+[.!?\"]*", text):
        for w in re.findall(r"[A-Za-z']+", sent):
            lw = w.lower().strip("'")
            if w[:1].isupper() and lw not in stop and len(lw) >= 3 and not lw.endswith("'s") and lw not in out:
                out.append(lw)
    return out


def _set_for(line):
    low = " " + line.lower() + " "
    for keys, st in SET_WORDS:
        if any(re.search(r"\b%s\b" % re.escape(k), low) for k in keys):
            return st
    return None


def _items_in(line):
    out = []
    toks = [_norm(w) for w in words_of(line)]
    for j, t in enumerate(toks):
        base = t.rstrip("s") if t not in propinfo.ALIASES else t
        if t in propinfo.ALIASES or (t in propinfo.PROPS and t not in propinfo.INTERNAL) or base in propinfo.PROPS:
            prev = " ".join(toks[max(0, j - 2):j])
            out.append((j, t, prev))
    return out


def spec_from_script(text, title=""):
    """Bare script -> a disney4 spec (the fallback when no spec came with the script). Every claim word the engine
    knows becomes an event on its word; lines are spread over 2-3 locations; arc parts are inferred from the cues."""
    sents = [s.strip() for s in re.findall(r"[^.!?]+[.!?\"]*", text) if s.strip()]
    names = _names(text)
    hero = names[0] if names else "leo"
    avs = ["red", "mia", "kai", "zoe", "theo", "lily", "jax", "nora"]
    cast = {}
    for n in ([hero] + names[1:3]):
        cast[n] = "red" if n == "leo" or not cast and "red" not in cast.values() else next(a for a in avs if a not in cast.values())
    if len(cast) < 2:
        cast["mia" if "mia" not in cast else "kai"] = "mia" if "mia" not in cast.values() else "kai"
    n = len(sents)
    arcs = []
    seen_loop = False
    for i, s in enumerate(sents):
        low = s.lower()
        if i == 0:
            arcs.append("opening"); continue
        if not seen_loop and (re.match(r"^(but|then (he|she|they) (realized|noticed|read|had an idea))", low) or
                              any(k in low for k in ("only says", "never says", "loophole", "idea", "realized", "noticed", "the rule"))):
            arcs.append("loophole"); seen_loop = True; continue
        if seen_loop and (re.match(r"^(so|now|finally|from then|in the end|soon)", low) or arcs[-1] in ("loophole", "solution")):
            arcs.append("solution"); continue
        arcs.append("problem")
    if "loophole" not in arcs and n >= 4:
        arcs[n - 2] = "loophole"; arcs[n - 1] = "solution"
    if "solution" not in arcs and n >= 3:
        arcs[-1] = "solution"
    if "problem" not in arcs and n >= 3:
        arcs[1] = "problem"
    beats = []
    cur = _set_for(sents[0]) or "park"
    for i, s in enumerate(sents):
        st = _set_for(s)
        if st and i:
            cur = st
        b = {"arc": arcs[i], "set": cur, "line": s, "events": []}
        items = _items_in(s)
        toks = [_norm(w) for w in words_of(s)]
        for j, t, evl in claimed(s):
            if t in ("says", "rule", "rules", "read", "reads", "sign", "signs"):
                continue
            who = _subject(s, j, cast, hero)
            near_item = any(abs(x[0] - j) <= 5 for x in items)
            evl = sorted(evl, key=lambda ev: 0 if ("item" in EVENTS[ev].get("needs", "")) == near_item else 1)
            for ev in evl:
                need = EVENTS[ev].get("needs", "")
                e = {"event": ev, "who": who, "word": t, "word_index": j}
                if "item" in need:
                    near = sorted(items, key=lambda x: abs(x[0] - j))
                    if not near or abs(near[0][0] - j) > 8:
                        continue
                    e["item"] = (near[0][2].split()[-1] + "_" if near[0][2].split() and near[0][2].split()[-1] in propinfo.BIG_WORDS else "") + near[0][1]
                if "to" in need:
                    others = [r for r in cast if r != who and re.search(r"\b%s\b" % r, s.lower())]
                    if not others:
                        continue
                    e["to"] = others[0]
                b["events"].append(e)
                break
        for j, t in enumerate(toks):                       # creatures named in the line
            if t in EVENTS["dog"]["words"] and not any(e["event"] == "dog" for e in b["events"]):
                b["events"].append({"event": "dog", "who": hero, "word": t, "word_index": j})
        if not b["events"]:                                # nothing the engine knows: an honest reaction for the part
            react = {"opening": "shock", "problem": "worried", "loophole": "think", "solution": "cheer"}[arcs[i]]
            b["events"].append({"event": "face" if react == "worried" else react, "face": "worried", "who": hero,
                                "word_index": 0, "word": toks[0] if toks else "", "fallback": True})
        beats.append(b)
    # 2-3 locations: a scene cut where the story moves (problem -> loophole -> solution)
    sets = [b["set"] for b in beats]
    if len(set(sets)) < 2:
        alt = SET_PAIR.get(sets[0], ["school_front", "park"])
        for b in beats:
            if b["arc"] in ("loophole",):
                b["set"] = alt[0]
            elif b["arc"] == "solution":
                b["set"] = alt[1] if alt[1] != sets[0] else alt[0]
    order = list(dict.fromkeys(b["set"] for b in beats))
    if len(order) > 3:
        keep = order[:3]
        for b in beats:
            if b["set"] not in keep:
                b["set"] = keep[-1]
    return {"format": "disney4", "title": title, "hero": {"name": hero, "want": "(fallback: not stated)"},
            "cast": cast, "beats": beats, "from_script": True}


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["catalog", "check", "compile", "from-script"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "catalog":
        print(json.dumps(catalog(), indent=1, default=list))
        return
    if a.cmd == "from-script":
        res = spec_from_script(a.arg)
    else:
        spec = json.load(open(a.arg, encoding="utf8"))
        if a.cmd == "check":
            P = check(spec)
            for p in P:
                print("STORY: " + problem_text(p))
            print("%d story problem(s)" % len(P))
            sys.exit(1 if P else 0)
        res = compile_spec(spec)
    txt = json.dumps(res, indent=1)
    if a.out:
        open(a.out, "w", encoding="utf8").write(txt)
    else:
        print(txt)


if __name__ == "__main__":
    main()
