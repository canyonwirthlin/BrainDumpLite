"""Concept categories: a parent label ("Foods") over concepts that stay exactly as they are ("pizza", "sushi").

Nothing here rewrites a dump. A category is only an overlay stored in the `concept_categories` setting:
    {"Foods": {"members": ["pizza", "sushi"], "auto": true}}
so it can be changed or removed at any time without touching the user's notes (unlike a duplicate merge).
Suggestions get more capable with the detection strength, like the duplicate scan:
    light     names that share a head/first word ("pasta recipe", "pizza recipe"), or always sit next to the same things
    balanced  clusters of names with similar meaning (cached name vectors); the user names the group
    thorough  the same, then the AI names each group and keeps only the members that clearly belong
A "not in this group" answer is remembered, and every answer feeds the learned thresholds (dupe_feedback).
"""
from __future__ import annotations

import json
import re

from . import ai, db, dupes, graph

KEY = "concept_categories"
REJECTED_KEY = "category_rejected"      # settings: ["category|member", ...] lowercased
MIN_MEMBERS = 3
MAX_MEMBERS = 12
BASE_CONFIDENCE = 0.6


# ── storage ──────────────────────────────────────────────────────────────────────────────────────

def _load() -> dict:
    d = db.get_setting(KEY, {})
    out = {}
    if isinstance(d, dict):
        for name, v in d.items():
            if isinstance(v, dict) and isinstance(v.get("members"), list):
                out[str(name)] = {"members": [str(m) for m in v["members"]], "auto": bool(v.get("auto", True))}
    return out


def _save(d: dict) -> None:
    db.set_setting(KEY, d)


def _rejected() -> set:
    v = db.get_setting(REJECTED_KEY, [])
    return set(v) if isinstance(v, list) else set()


def _rejected_members() -> set[str]:
    return {r.split("|", 1)[1] for r in _rejected() if "|" in r}


def _find(d: dict, name: str) -> str | None:
    want = name.strip().lower()
    return next((k for k in d if k.lower() == want), None)


def _known() -> tuple[dict, dict]:
    """(canonical map, {group key: {"name", "count"}}) for the concepts that exist right now."""
    cmap = graph.canonical_map("concepts")
    tally = {graph._group_key(e["name"], cmap): e for e in graph.concepts()}
    return cmap, tally


def _resolve(member: str, cmap: dict, aliases: dict) -> str:
    return graph._group_key(aliases.get(member.lower(), member), cmap)


def prune() -> int:
    """Drop members whose concept no longer exists; follow merge aliases and spelling groups to the surviving name.
    Returns how many members were dropped."""
    d = _load()
    if not d:
        return 0
    cmap, tally = _known()
    aliases = graph._aliases().get("concept") or {}
    dropped, changed = 0, False
    for name in list(d):
        keep, seen = [], set()
        for m in d[name]["members"]:
            k = _resolve(m, cmap, aliases)
            if k not in tally:
                dropped += 1
                changed = True
                continue
            display = tally[k]["name"]
            if display != m:
                changed = True
            if k not in seen:
                seen.add(k)
                keep.append(display)
            else:
                changed = True
        if keep:
            d[name]["members"] = keep
        else:
            del d[name]
            changed = True
    if changed:
        _save(d)
    return dropped


def list_categories() -> list[dict]:
    """Each category with its members' dump counts and how many distinct visible dumps mention any member."""
    prune()
    d = _load()
    if not d:
        return []
    cmap, tally = _known()
    member_keys = {name: {graph._group_key(m, cmap) for m in c["members"]} for name, c in d.items()}
    rolled = dict.fromkeys(d, 0)
    for r in db.query(f"SELECT concepts FROM dumps WHERE status='ready' AND deleted_at IS NULL AND {db.PRIVATE_SQL}"):
        keys = {graph._group_key(n, cmap) for n in graph._names(r["concepts"])}
        for name, mk in member_keys.items():
            if keys & mk:
                rolled[name] += 1
    out = []
    for name in sorted(d, key=str.lower):
        members = [{"name": m, "count": tally.get(graph._group_key(m, cmap), {}).get("count", 0)} for m in d[name]["members"]]
        out.append({"name": name, "members": members, "count": rolled[name], "auto": d[name]["auto"]})
    return out


def expand(name: str) -> list[str]:
    """[name] plus its members when `name` is a category (case-insensitive); just [name] otherwise."""
    d = _load()
    k = _find(d, name)
    return [name, *d[k]["members"]] if k else [name]


# ── changes the user makes ──────────────────────────────────────────────────────────────────────

def accept(name: str, members: list[str], auto: bool = True) -> dict:
    from . import dupe_feedback
    name = graph._clean_name(name)
    if not name:
        raise ValueError("A category needs a name")
    clean, seen = [], {name.lower()}
    for m in members:
        m = graph._clean_name(m)
        if m and m.lower() not in seen:
            seen.add(m.lower())
            clean.append(m)
    if not clean:
        raise ValueError("Pick at least one concept for the category")
    d = _load()
    for other in list(d):                      # a concept sits in one category: moving it empties it from the old one
        if other.lower() == name.lower():
            continue
        d[other]["members"] = [m for m in d[other]["members"] if m.lower() not in {c.lower() for c in clean}]
        if not d[other]["members"]:
            del d[other]
    key = _find(d, name) or name
    have = d.setdefault(key, {"members": [], "auto": auto})["members"]
    for m in clean:
        if m.lower() not in {h.lower() for h in have}:
            have.append(m)
    _save(d)
    dupe_feedback.record("concept", "accept", "category", [key, *clean])
    return {"name": key, "members": have}


def remove_member(name: str, member: str) -> None:
    from . import dupe_feedback
    d = _load()
    k = _find(d, name)
    if not k:
        raise ValueError("No such category")
    d[k]["members"] = [m for m in d[k]["members"] if m.lower() != member.strip().lower()]
    if not d[k]["members"]:
        del d[k]
    _save(d)
    rej = _rejected()
    rej.add(f"{k.lower()}|{member.strip().lower()}")
    db.set_setting(REJECTED_KEY, sorted(rej))
    dupe_feedback.record("concept", "reject", "category", [k, member])


def delete(name: str) -> None:
    d = _load()
    k = _find(d, name)
    if k:
        del d[k]
        _save(d)


# ── suggestions ─────────────────────────────────────────────────────────────────────────────────

def _stars(pairs: dict, min_size: int = MIN_MEMBERS, cap: int = MAX_MEMBERS) -> list[tuple[str, list[str], float]]:
    """Greedy star clustering over {(a, b): similarity}: the best-connected name plus its unclaimed neighbours.
    (Joining everything connected would chain unrelated groups together.)"""
    adj: dict[str, dict[str, float]] = {}
    for (a, b), s in pairs.items():
        adj.setdefault(a, {})[b] = s
        adj.setdefault(b, {})[a] = s
    out, claimed = [], set()
    for seed in sorted(adj, key=lambda n: (-len(adj[n]), n)):
        if seed in claimed:
            continue
        near = [n for n in sorted(adj[seed], key=lambda n: (-adj[seed][n], n)) if n not in claimed][:cap - 1]
        if len(near) + 1 >= min_size:
            claimed.update([seed, *near])
            out.append((seed, [seed, *near], sum(adj[seed][n] for n in near) / len(near)))
    return out


def _word_groups(names: list[str], uses: dict) -> list[dict]:
    """Names that share their last word or first word ("pasta recipe", "pizza recipe", "soup recipe")."""
    groups: dict[tuple[str, str], dict[str, str]] = {}
    for n in names:
        toks = [t for t in re.findall(r"[a-z0-9]+", n.lower()) if t not in graph._STOP_TOK]
        if len(toks) < 2:
            continue
        for where, tok in (("end", toks[-1]), ("start", toks[0])):
            if len(tok) >= 3:
                groups.setdefault((where, graph._stem(tok)), {})[n] = tok
    out, claimed = [], set()
    for (where, _stem), members in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        free = [m for m in members if m not in claimed]
        if len(free) < MIN_MEMBERS:
            continue
        free.sort(key=lambda m: -len(uses.get(m, ())))
        free = free[:MAX_MEMBERS]
        claimed.update(free)
        word = sorted(members.values(), key=lambda w: (-list(members.values()).count(w), w))[0]
        out.append({"name": word.title(), "members": free, "reason": f"names {'end' if where == 'end' else 'start'} with '{word}'",
                    "confidence": 0.7, "signal": "category"})
    return out


def _neighbour_groups(names: list[str]) -> list[dict]:
    from . import dupe_blocking as blk
    uses, _titles = dupes._usage("concept")
    around = dupes._neighbours("concept")
    pairs = dupes._neighbour_pairs(uses, around, blk.idf_weights(around))
    allowed = set(names)
    pairs = {k: v for k, v in pairs.items() if k[0] in allowed and k[1] in allowed}
    return [{"name": seed, "members": members, "reason": dupes.NEIGHBOUR_REASON, "confidence": round(min(0.9, avg), 2), "signal": "category"}
            for seed, members, avg in _stars(pairs)]


def _vector_groups(names: list[str], strength: str, budget_s: float):
    from . import name_vectors, vecsearch
    if not ai.available() or len(names) < MIN_MEMBERS:
        return None
    mode = "context" if strength == "thorough" else "name"
    name_vectors.fill("concept", names, mode, budget_s)
    vecs = name_vectors.get("concept", names, mode)
    if len(vecs) < MIN_MEMBERS:
        return None
    pairs = vecsearch.similar_pairs(vecs, floor=0.70, budget_s=budget_s)
    return [{"name": seed, "members": members, "reason": "similar meaning", "confidence": round(min(0.95, avg), 2), "signal": "category"}
            for seed, members, avg in _stars(pairs)]


def _ai_vet(sugs: list[dict]) -> list[dict]:
    """Ask the model to name each group and keep only the members that clearly belong; drop groups it will not stand behind."""
    if not sugs:
        return sugs
    payload = [{"id": i, "members": s["members"]} for i, s in enumerate(sugs[:20])]
    system = ("You review suggested groupings of concepts from a personal notes app. For each group give a short, plain category name "
              "(1-3 words, e.g. 'Foods') and list ONLY the members that clearly belong under it. Omit any group that is not a "
              "coherent category. Be conservative. "
              'Return {"groups":[{"id":<number>,"name":"<category>","members":["<member>", ...]}]}')
    try:
        data = ai.chat_json(system, json.dumps(payload), max_tokens=1200)
    except Exception:
        return sugs
    verdicts = {g.get("id"): g for g in data.get("groups", []) if isinstance(g, dict)}
    out = []
    for i, s in enumerate(sugs[:20]):
        v = verdicts.get(i)
        if not v:
            continue
        members = [m for m in (v.get("members") or []) if m in s["members"]]
        if len(members) < MIN_MEMBERS:
            continue
        out.append({**s, "name": graph._clean_name(v.get("name") or s["name"]) or s["name"], "members": members, "ai": "confirmed"})
    return out


def suggest(strength: str, budget_s: float = 5.0) -> list[dict]:
    """Possible categories: {"name", "members", "reason", "confidence", "signal": "category"}. Nothing is saved."""
    from . import dupe_feedback as fb
    d = _load()
    taken = {m.lower() for c in d.values() for m in c["members"]} | {n.lower() for n in d} | _rejected_members()
    names = [e["name"] for e in graph.concepts() if e["name"].lower() not in taken]
    if len(names) < MIN_MEMBERS:
        return []
    uses, _titles = dupes._usage("concept")
    out = _word_groups(names, uses)
    claimed = {m for s in out for m in s["members"]}
    rest = [n for n in names if n not in claimed]
    extra = _vector_groups(rest, strength, budget_s) if strength in ("balanced", "thorough") else None
    out += extra if extra is not None else _neighbour_groups(rest)
    if strength == "thorough" and ai.available():
        out = _ai_vet(out)
    skip = dupes._dismissed()       # "not a group": drop members the user already said do not go with the group's lead name
    for s in out:
        lead = s["members"][0]
        s["members"] = [lead] + [m for m in s["members"][1:] if f"concept:{dupes._pair_key(lead, m)}" not in skip]
    bar = BASE_CONFIDENCE + fb.threshold_offset("category")
    out = [s for s in out if s["confidence"] >= bar and len(s["members"]) >= MIN_MEMBERS]
    out.sort(key=lambda s: (-s["confidence"], -len(s["members"]), s["name"].lower()))
    return out[:20]
