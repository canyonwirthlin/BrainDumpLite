"""Smarter duplicate scan for concepts and people (Search -> Browse -> "Scan for duplicates").

graph.duplicate_groups() is the quick, always-on check (spelling + word subset). This is the deeper,
on-demand one. Every pair of names is scored from several independent signals:

  spelling / typo        "Bela" ~ "Bella", "Work out" ~ "Workout"
  word order / fuzzy     "gym routine" ~ "routine gym", "excercise plan" ~ "exercise plan"
  containment            "internships" inside "internship applications"          (concepts)
  nickname / first name  "Liz" ~ "Elizabeth", "Marlon" ~ "Marlon Funaki", "Bell" ~ "Bella"   (people)
  initials / acronym     "J. Smith" ~ "John Smith", "ML" ~ "machine learning"
  meaning                the embedding model says the two names mean the same thing (when one is available)

and then adjusted by how the names are used: two names that keep turning up in the SAME dump are
probably two different things ("Sam" and "Samuel" in one breath), while names that never meet and
share the same surroundings are probably one thing said two ways. If an AI provider is configured,
the candidate groups get a final yes/no review from it. Nothing merges here - the user decides.
"""
from __future__ import annotations

import difflib
import json
import re

from . import ai, db, graph

DISMISS_KEY = "dupe_dismissed"    # settings: ["a|b", ...] lowercased, sorted name pairs the user said are NOT the same
THRESHOLD = 0.6
STRENGTH_KEY = "dupe_strength"     # settings: "light" | "balanced" | "thorough" (default light)
STRENGTHS = ("light", "balanced", "thorough")
BUDGET_S = {"balanced": 20.0, "thorough": 60.0}   # seconds a scan may spend embedding names before it hands back what it has
NO_EMBED_NOTE = "No AI embeddings available, so the meaning check used names and surroundings only."
NEIGHBOUR_REASON = "always seen with the same things"

NICKNAMES = [
    {"mom", "mother", "mama", "mum", "mommy", "mummy"}, {"dad", "father", "papa", "daddy", "pops"},
    {"grandma", "grandmother", "nana", "granny", "gran"}, {"grandpa", "grandfather", "granddad", "pawpaw"},
    {"liz", "lizzy", "beth", "betty", "elizabeth", "eliza"}, {"mike", "mikey", "michael"},
    {"matt", "matthew"}, {"chris", "christopher", "christian", "christine", "christina"},
    {"alex", "alexander", "alexandra", "alexis"}, {"sam", "samuel", "samantha"},
    {"jake", "jacob"}, {"josh", "joshua"}, {"dan", "danny", "daniel"}, {"nick", "nicholas", "nico"},
    {"tom", "tommy", "thomas"}, {"will", "william", "bill", "billy", "liam"}, {"rob", "bob", "robert", "bobby", "robbie"},
    {"jim", "james", "jimmy", "jamie"}, {"joe", "joseph", "joey"}, {"ben", "benjamin", "benny"},
    {"andy", "andrew", "drew"}, {"tony", "anthony"}, {"steve", "steven", "stephen"}, {"kate", "katie", "katherine", "catherine", "kathy"},
    {"jen", "jenny", "jennifer"}, {"becky", "rebecca"}, {"abby", "abigail"}, {"maggie", "margaret", "meg"},
    {"sophie", "sophia"}, {"izzy", "izzie", "isabel", "isabella", "isabelle", "bella", "belle"},
    {"ally", "allie", "allison", "alison"}, {"nate", "nathan", "nathaniel"}, {"zach", "zachary", "zack"},
    {"ed", "eddie", "edward", "ted"}, {"charlie", "charles", "chuck"}, {"hannah", "hanna"}, {"emma", "emily", "em"},
]
_NICK = {}
for _i, _g in enumerate(NICKNAMES):
    for _n in _g:
        _NICK.setdefault(_n, set()).add(_i)


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", name.lower())


def _ratio(a: str, b: str, floor: float = 0.0) -> float:
    """Similarity 0..1. With `floor`, pairs that cannot reach it (by cheap upper bounds) return 0.0 without the full
    comparison; anything at or above `floor` is the exact ratio."""
    sm = difflib.SequenceMatcher(None, a, b)
    if floor and (sm.real_quick_ratio() < floor or sm.quick_ratio() < floor):
        return 0.0
    return sm.ratio()


def _nick_match(a: str, b: str) -> bool:
    return bool(_NICK.get(a) and _NICK.get(b) and (_NICK[a] & _NICK[b])) and a != b


# ── pairwise signals: each returns (score 0-1, short reason) or None ─────────────────────────────

def _spelling(a: str, b: str):
    r = _ratio(a.lower(), b.lower(), 0.86)
    return (0.55 + 0.45 * r if r >= 0.86 else None, "spelling variant")


def _fuzzy_words(a: str, b: str):
    wa, wb = _words(a), _words(b)
    if len(wa) < 2 or len(wa) != len(wb):
        return None
    left = list(wb)
    for w in wa:
        best = max(left, key=lambda x: _ratio(w, x, 0.8))
        if _ratio(w, best, 0.8) < 0.8:
            return None
        left.remove(best)
    return 0.86, "same words (reordered or misspelled)"


def _containment(a: str, b: str):
    ta, tb = graph._tokset(a), graph._tokset(b)
    if ta and tb and (ta < tb or tb < ta):
        small, big = (ta, tb) if len(ta) < len(tb) else (tb, ta)
        return (0.78 if len(small) >= 2 or len(big) <= 2 else 0.68), "one name is part of the other"
    return None


def _acronym(a: str, b: str):
    for short, long_ in ((a, b), (b, a)):
        s = re.sub(r"[^a-z0-9]", "", short.lower())
        w = [x for x in _words(long_) if x not in graph._STOP_TOK] or _words(long_)
        if len(s) >= 2 and len(w) >= 2 and len(s) == len(w) and s == "".join(x[0] for x in w) and " " not in short.strip():
            return 0.8, "abbreviation"
    return None


def _person(a: str, b: str):
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return None
    # one-word name vs. a fuller name that starts with it ("Marlon" / "Marlon Funaki")
    for s, l in ((wa, wb), (wb, wa)):
        if len(s) == 1 and len(l) > 1 and (s[0] == l[0] or _nick_match(s[0], l[0]) or _ratio(s[0], l[0], 0.85) >= 0.85):
            return 0.72, "first name of the fuller name"
    if len(wa) == len(wb) == 1:
        x, y = wa[0], wb[0]
        if _nick_match(x, y):
            return 0.82, "nickname"
        s, l = sorted((x, y), key=len)
        if len(s) >= 3 and l.startswith(s) and len(l) - len(s) <= 4:
            return 0.66, "short form of the name"
    if len(wa) >= 2 and len(wa) == len(wb) and wa[-1] == wb[-1]:   # same surname, first names match loosely
        f, g = wa[0], wb[0]
        if (len(f) == 1 and g.startswith(f)) or (len(g) == 1 and f.startswith(g)):
            return 0.78, "initial + surname"
        if _nick_match(f, g) or (len(min(f, g, key=len)) >= 3 and max(f, g, key=len).startswith(min(f, g, key=len))):
            return 0.8, "nickname + same surname"
    return None


_GENERIC = {"day", "time", "work", "life", "plan", "plans", "planning", "thing", "things", "stuff", "issue", "issues", "feeling",
            "feelings", "people", "social", "personal", "general", "online", "session", "routine", "habit", "habits", "new", "way",
            "app", "out", "get", "one", "big", "end", "off"}


def _shared_word(a: str, b: str, generic=None):
    """Two concepts built on the same distinctive word ("smoking break" / "smoking cessation"). Related, maybe
    the same - only a candidate for the AI review, never shown on its own."""
    gen = _GENERIC if generic is None else generic
    sa = {w for w in graph._tokset(a) if len(w) >= 3 and w not in gen}
    sb = {w for w in graph._tokset(b) if len(w) >= 3 and w not in gen}
    return (0.5, "shares the word '" + sorted(sa & sb)[0] + "'") if sa & sb else None


def _score_pair(kind: str, a: str, b: str, candidates: bool = False, generic=None):
    sigs = [_spelling(a, b), _fuzzy_words(a, b)]
    if kind == "person":
        sigs.append(_person(a, b))
    else:
        sigs += [_containment(a, b), _acronym(a, b)]
        if candidates:
            sigs.append(_shared_word(a, b, generic))
    sigs = [s for s in sigs if s and s[0]]
    return max(sigs, key=lambda s: s[0]) if sigs else None


# ── scan ─────────────────────────────────────────────────────────────────────────────────────────

def _usage(kind: str):
    """({name: set(dump ids)}, {dump id: title}) for every name in ready dumps, spelling variants already folded."""
    col = "people" if kind == "person" else "concepts"
    cmap = graph.canonical_map(col)
    uses: dict[str, set] = {}
    titles: dict[str, str] = {}
    for r in db.query(f"SELECT id, title, {col} FROM dumps WHERE status='ready' AND deleted_at IS NULL AND {db.PRIVATE_SQL}"):
        titles[r["id"]] = r["title"] or "Untitled"
        for k in {graph._group_key(n, cmap) for n in graph._names(r[col])}:
            uses.setdefault(cmap.get(k, k), set()).add(r["id"])
    return uses, titles


def _neighbours(kind: str) -> dict[str, set]:
    """For each name, the OTHER kind of names it shares dumps with (a rough 'what it's about' fingerprint)."""
    other = "concepts" if kind == "person" else "people"
    ocmap = graph.canonical_map(other)
    col = "people" if kind == "person" else "concepts"
    cmap = graph.canonical_map(col)
    ctx: dict[str, set] = {}
    for r in db.query(f"SELECT {col}, {other} FROM dumps WHERE status='ready' AND deleted_at IS NULL AND {db.PRIVATE_SQL}"):
        around = {graph._group_key(n, ocmap) for n in graph._names(r[other])}
        for k in {graph._group_key(n, cmap) for n in graph._names(r[col])}:
            ctx.setdefault(cmap.get(k, k), set()).update(around)
    return ctx


def _dismissed() -> set:
    d = db.get_setting(DISMISS_KEY, [])
    return set(d) if isinstance(d, list) else set()


def _pair_key(a: str, b: str) -> str:
    return "|".join(sorted((a.lower(), b.lower())))


def dismiss(kind: str, names: list[str]) -> int:
    """Remember 'these are different things' so the scan stops suggesting them."""
    d = _dismissed()
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            d.add(f"{kind}:{_pair_key(a, b)}")
    db.set_setting(DISMISS_KEY, sorted(d))
    return len(d)


def _ai_review(kind: str, groups: list[dict], titles: dict, notes: list[str]) -> list[dict]:
    if not groups or not ai.available():
        return groups
    payload = [{"id": i, "names": [{"name": m["name"], "mentioned_in_dumps": m["count"]} for m in g["members"]],
                "why_flagged": g["reason"]} for i, g in enumerate(groups[:30])]
    system = (
        f"You review a personal notes app's list of possible duplicate {kind} names. For each candidate group decide whether "
        "ALL the names clearly refer to the SAME " + ("person" if kind == "person" else "topic/concept") + ", so that merging them "
        "into one is correct. Be conservative: names that are related but different (e.g. 'home' vs 'home lab', 'Sam' vs 'Samuel' "
        "when they could be two people, a parent topic vs a sub-topic) are NOT the same. "
        'Return {"verdicts":[{"id":<number>,"same":true|false,"keep":"<best name to keep>","reason":"<short>"}]}')
    try:
        data = ai.chat_json(system, json.dumps(payload), max_tokens=1500)
    except Exception as e:
        notes.append(f"AI review skipped ({str(e)[:80]})")
        return groups
    verdicts = {v.get("id"): v for v in data.get("verdicts", []) if isinstance(v, dict)}
    kept = []
    for i, g in enumerate(groups):
        v = verdicts.get(i)
        if v is None:
            kept.append(g)
        elif v.get("same") is True:
            g["ai"] = "confirmed"
            if v.get("reason"):
                g["reason"] = str(v["reason"])[:90]
            names = [m["name"] for m in g["members"]]
            if v.get("keep") in names:
                g["suggested"] = v["keep"]
            kept.append(g)
    notes.append(f"AI review dropped {len(groups[:30]) - sum(1 for g in kept if g.get('ai') == 'confirmed')} of {len(groups[:30])} candidates")
    return kept


def current_strength() -> str:
    """The strength the user picked in Settings (default light). Callers pass this to scan() explicitly."""
    s = db.get_setting(STRENGTH_KEY, "light")
    return s if s in STRENGTHS else "light"


def _signal(reason: str) -> str:
    """Which learned-feedback signal produced a suggestion (see dupe_feedback.SIGNALS)."""
    r = reason.split(", same surroundings")[0].lower()
    if r.startswith("spelling"):
        return "spelling"
    if r.startswith("same words"):
        return "words"
    if r.startswith("one name is part"):
        return "containment"
    if r.startswith("abbreviation"):
        return "abbreviation"
    if r.startswith("shares the word"):
        return "shared_word"
    if r.startswith("same meaning"):
        return "meaning"
    if r.startswith(NEIGHBOUR_REASON):
        return "neighbours"
    if r in ("first name of the fuller name", "nickname", "short form of the name", "initial + surname", "nickname + same surname"):
        return "person"
    return "other"


def _vector_pairs(kind: str, names: list[str], mode: str, budget_s: float, notes: list[str]):
    """{(a, b): cosine} from cached name vectors, or None when no embedder works (caller falls back)."""
    from . import name_vectors, vecsearch
    if kind != "concept" or len(names) < 2:
        return {}
    if not ai.available():
        notes.append(NO_EMBED_NOTE)
        return None
    r = name_vectors.fill(kind, names, mode, budget_s)
    vecs = name_vectors.get(kind, names, mode)
    if not vecs:
        notes.append(NO_EMBED_NOTE)
        return None
    if r["left"]:
        notes.append(f"meaning check covers {len(vecs)} of {len(names)} names so far - scan again to continue")
    return vecsearch.similar_pairs(vecs, floor=0.80)


def _neighbour_pairs(uses: dict, around: dict, idf: dict, min_sim: float = 0.6, unique: bool = False) -> dict[tuple[str, str], float]:
    """Concept pairs that sit next to the same (rare) people, at least two of them, and are each used more than once.
    unique=True keeps only unambiguous pairs: each name's best partner is this one, clearly ahead of any other. Related
    topics that all sit with the same people form a cluster with no clear pair, which is a category, not a duplicate."""
    idx: dict[str, list[str]] = {}
    for n, s in around.items():
        if n in uses and len(uses[n]) >= 2:
            for x in s:
                idx.setdefault(x, []).append(n)
    from . import dupe_blocking as blk
    out: dict[tuple[str, str], float] = {}
    for members in idx.values():
        if len(members) > 200:
            continue
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                key = (a, b) if a < b else (b, a)
                if key in out or len(around[a] & around[b]) < 2:
                    continue
                sim = blk.neighbour_similarity(around[a], around[b], idf)
                if sim >= min_sim:
                    out[key] = sim
    if not unique:
        return out
    partners: dict[str, list[float]] = {}
    for (a, b), sim in out.items():
        partners.setdefault(a, []).append(sim)
        partners.setdefault(b, []).append(sim)

    def clear(n: str, sim: float) -> bool:
        others = sorted(partners[n], reverse=True)
        return sim >= others[0] and (len(others) == 1 or others[0] - others[1] >= 0.05)

    return {k: v for k, v in out.items() if clear(k[0], v) and clear(k[1], v)}


def scan(kind: str, use_ai: bool = True, strength: str | None = None, budget_s: float | None = None) -> dict:
    """Find duplicate names. `strength`: light (no model at all), balanced (+ cached name vectors),
    thorough (+ snippet vectors and an AI yes/no review). None = the original behaviour for callers that never
    chose: vectors for names when an embedder works, and the AI review when a chat model is on."""
    from . import dupe_blocking as blk
    from . import dupe_feedback as fb
    if kind not in ("person", "concept"):
        raise ValueError("kind must be person or concept")
    if strength is not None and strength not in STRENGTHS:
        raise ValueError("strength must be light, balanced or thorough")
    legacy = strength is None
    uses, titles = _usage(kind)
    around = _neighbours(kind)
    names = sorted(uses, key=lambda n: -len(uses[n]))
    skip = _dismissed()
    notes: list[str] = []
    chat_on = bool(use_ai and ai.available())
    wants_vectors = use_ai and ((legacy and chat_on) or strength in ("balanced", "thorough"))
    review = chat_on and (legacy or strength == "thorough")
    sem: dict = {}
    vectors_used = False
    if wants_vectors:
        mode = "context" if strength == "thorough" else "name"
        got = _vector_pairs(kind, names, mode, budget_s or BUDGET_S.get(strength or "balanced", 20.0), notes)
        if got is not None:
            sem, vectors_used = got, kind == "concept" and len(names) >= 2
    if use_ai and not chat_on and legacy:
        notes.append("No AI model is on, so only spelling-level matches were checked. Turn one on in Settings → AI to also catch same-meaning names.")
    generic = blk.generic_words(uses, total_dumps=len(titles)) if review else None

    idf = blk.idf_weights(around) if kind == "concept" else {}
    npairs = _neighbour_pairs(uses, around, idf, min_sim=0.7, unique=True) if kind == "concept" else {}
    cand = blk.blocked_pairs(names) | set(npairs) | set(sem)

    edges: list[tuple[str, str, float, str]] = []
    for a, b in sorted(cand):
        if f"{kind}:{_pair_key(a, b)}" in skip:
            continue
        hit = _score_pair(kind, a, b, candidates=review, generic=generic)
        score, reason = hit if hit else (0.0, "")
        c = sem.get((a, b))
        if c is not None and (not hit or c >= 0.9):
            s = 0.5 + (c - 0.8) * 2.2              # 0.80 -> 0.50, 0.90 -> 0.72, 1.0 -> 0.94
            if s > score:
                score, reason = s, "same meaning"
        sim = npairs.get((a, b))
        if sim is not None and score < THRESHOLD:
            score, reason = 0.6 + 0.3 * (sim - 0.6), NEIGHBOUR_REASON    # 0.60 .. 0.72
        if score < 0.5:
            continue
        together = len(uses[a] & uses[b])
        if reason != NEIGHBOUR_REASON:
            if together:                              # said in the same dump: probably two different things
                score -= 0.4 if kind == "person" else 0.2
                if score < THRESHOLD:
                    continue
            else:
                score += 0.06                         # never mentioned together: consistent with one thing said two ways
            ca, cb = around.get(a, set()), around.get(b, set())
            if ca and cb and blk.neighbour_similarity(ca, cb, idf) >= 0.3:
                score += 0.08                         # shows up alongside the same things
                reason += ", same surroundings"
        elif together:
            continue
        if reason.startswith("shares the word"):
            score = 0.62                              # passes to the AI review, which decides; never shown unreviewed
        if score >= THRESHOLD + fb.threshold_offset(_signal(reason)):
            edges.append((a, b, min(score, 0.99), reason))

    parent = {n: n for n in names}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, *_ in edges:
        parent[find(a)] = find(b)
    comp: dict[str, list[str]] = {}
    for n in {x for e in edges for x in e[:2]}:
        comp.setdefault(find(n), []).append(n)
    groups = []
    for members in comp.values():
        members.sort(key=lambda n: -len(uses[n]))
        members = members[:5]
        es = [e for e in edges if e[0] in members and e[1] in members]
        if len(members) < 2 or not es:
            continue
        top = max(es, key=lambda e: e[2])
        groups.append({"members": [{"name": n, "count": len(uses[n])} for n in members],
                       "confidence": round(sum(e[2] for e in es) / len(es), 2), "reason": top[3], "signal": _signal(top[3]),
                       "examples": [titles[d] for d in list(uses[members[-1]])[:2]]})
    groups.sort(key=lambda g: (-g["confidence"], -sum(m["count"] for m in g["members"])))
    groups = groups[:40]
    reviewed = False
    if not review:   # a shared-word guess is only a candidate for the AI review; with nothing to judge it, leave it out
        groups = [g for g in groups if not g["reason"].startswith("shares the word")]
    if review and groups:
        n_before = len(groups)
        groups = _ai_review(kind, groups, titles, notes)
        reviewed = any(g.get("ai") for g in groups) or len(groups) != n_before
    used = "thorough" if review else ("balanced" if vectors_used else "light")
    return {"groups": groups, "checked": len(names), "ai_reviewed": reviewed, "notes": notes, "strength": used}
