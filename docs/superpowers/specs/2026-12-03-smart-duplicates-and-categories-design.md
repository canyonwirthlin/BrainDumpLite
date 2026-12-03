# Smarter duplicate detection, categories and learned feedback — design

Status: awaiting approval. Size: a project (several modules, settings, UI, tour cards).

## Intent and why
Duplicate detection today misses a lot: the meaning check only embeds the 160 most-used names
(`MAX_NAMES_EMBED`, `app/dupes.py`), every pair is compared with `difflib` (O(n²)), "too generic to merge" is a
hand-written list (`_GENERIC`), and the AI only filters candidates, never finds them. Canyon also wants *similar*
things grouped (pizza, sushi -> Foods), and wants the app to learn from yes/no answers.
BrainDump Lite is multi-user and must run on low-end PCs, so the default has to be cheap and heavier detection
must be opt-in.

## Goals
- Find far more real duplicates and near-duplicates than today, with fewer false positives.
- Group related concepts under a category without destroying the members.
- Learn from the user's answers: a "no" is never asked again, and repeated "no"s on a kind of suggestion make that
  kind rarer.
- Three user-visible controls (all requested, all shipped): a **Detection strength** dial, a **Deep scan** button,
  and **Background detection** on/off.
- Light strength behaves at least as well as today's scan and needs no AI model.

## Non-goals
- No new heavy dependency (no numpy, no vector DB). Stdlib only.
- No model downloads. Use whatever embedder the user already configured.
- Categories do not rewrite dumps. Only true duplicate merges rewrite (existing `graph.merge_names`, with undo).
- No change to people-merging rules beyond sharing the feedback store.

## Anti-goals (a failure even if it works)
- Freezing or fan-spinning a slow PC by default.
- Merging anything without the user saying yes. Everything stays a suggestion.
- Leaking private or trashed dumps into vectors, snippets, categories or suggestions.

## Constraints
- Follow `CLAUDE.md`: every dump query excludes trashed (`deleted_at IS NULL`) and private (`db.PRIVATE_SQL`).
- Schema: additive only through `_migrate()` in `app/db.py`; settings keys are free-form JSON.
- New endpoints in their own `routes_<name>.py` plus one `include_router` line in `app/main.py`; new UI in its own
  `static/js/views/<name>.js`.
- Tutorial protocol: tour cards and `tests/test_tour.py` updated; codemap rebuilt last.
- Embeddings may be unavailable (Claude provider, no embed model): everything must degrade to Light with a note.

## Approaches considered
- A. One scan with a strength dial (Light / Balanced / Thorough). One code path.
- B. Cheap always-on check plus a separate heavy Deep scan button.
- C. Fully background, incremental, always-learning.
Canyon asked for all three as settings. They compose, so: **A is the engine, B is a one-shot trigger of A at
Thorough, C is a scheduler that runs A incrementally.** One pipeline, three controls.

## Decisions (Canyon's)
- All three controls ship as settings.
- Low-end PCs come first: the default must be cheap, heavy modes opt-in.
- Categories: Canyon asked for "foods merged into one category". **My call, marked:** a category is a parent label
  and members stay as their own concepts (merge would erase "pizza" from every dump). Reversible if he disagrees.

## Design

### Settings (no schema change)
`dupe_strength` = `light` | `balanced` | `thorough` (default `light`). `dupe_background` = bool (default false).
`concept_categories` = `{ "Foods": {"members": [...], "auto": true} }`. `dupe_feedback` = learned counts (below).
Existing `dupe_dismissed` stays and is read by everything.

### 1. Name vector cache — `app/name_vectors.py` (new)
Table `name_vectors(kind, key, model, ctx_hash, dim, vec BLOB, updated_at)` via `_migrate()`. Vectors are stored
normalised as `array('f')` bytes so comparison is a plain dot product. Keyed by embedding model: switching model
invalidates the cache (vectors of different models cannot be compared; mirror the "different vector size" note in
`app/embeddings.py`). A background filler like `embeddings.py` (thread, progress state, stops if the provider
cannot embed) fills missing names a few at a time and is resumable; a slow PC just takes longer.
- Balanced: embeds the bare name.
- Thorough: embeds name + up to 3 short snippets (about 300 chars) from non-private, non-trashed dumps that mention
  it. This resolves ambiguous names ("will", "home"). `ctx_hash` re-embeds only when the snippets change.

### 2. Candidate generation — refactor of `app/dupes.py`
- **Blocking:** inverted index token -> names and neighbour -> names, so only pairs sharing something are scored.
- **Generic guard:** a name or word used in more than about the 90th percentile of dumps is weak merge evidence.
  Replaces the hand-written `_GENERIC` (keep it as a seed list for tiny vaults).
- **Neighbour similarity:** IDF-weighted overlap of the people/concepts a name sits next to, plus "never in the same
  dump" as today. This is the main Light-mode meaning signal.
- **Vector search (Balanced/Thorough):** stdlib approximate nearest neighbours via random-hyperplane hashing; only
  compare within a bucket (plus the nearest neighbour buckets). Cutoff is adaptive: a percentile of each name's
  nearest-neighbour similarities, never below a fixed floor (today's 0.80).
- **Per-strength CPU budget:** Light about 1 s of work at a few thousand names; Balanced and Thorough bounded by a
  time budget per scan and per background tick, then resume. Numbers are targets for the builder to measure.
- Everything existing in `_score_pair` (spelling, word order, containment, acronym, nickname) stays.

### 3. Categories — `app/categories.py`, `app/routes_categories.py` (new)
- Suggestions = clusters of related-but-not-same concepts. Light: shared head word and shared neighbours.
  Balanced: vector clusters. Thorough: the AI names the category and vets the members (conservative, like
  `_ai_review`).
- Accepting writes `concept_categories`. Members keep their own nodes, counts and wikilinks.
- Shown in Browse and the Brain map as a parent grouping with rolled-up counts. Whether Ask/search expand a category
  to its members is **builder's call, default yes** for search and Ask.
- "Not in Foods" removes one member and is remembered.

### 4. Learned feedback — `app/dupe_feedback.py` (new)
Every decision (merge accepted, not-the-same, category accepted or member removed, **undo of a merge counts as a
reject**) is recorded with the signal that produced the suggestion. Per signal (spelling, containment, neighbours,
meaning, category-by-vector, ...) keep accept/reject counts. With at least about 5 answers, nudge that signal's
threshold by a bounded amount (±0.1) from its smoothed accept rate. Pairs said "no" are suppressed permanently.
Settings gets "Reset learned preferences".

### 5. Controls
- **Detection strength** dial in Settings (placement is the builder's call; Data or AI tab). Each level shows a plain
  cost line ("uses your AI model; first run embeds your names in the background").
- **Deep scan** button in Search -> Browse (replaces today's "Scan for duplicates"): runs Thorough once, shows
  progress, cancelable.
- **Background detection**: a low-priority thread that wakes after a number of new dumps or once a day, runs the
  current strength incrementally, and caches suggestions. Never starts while capture or the pipeline is busy
  (builder confirms the hook). Feeds the existing `/merge/hints` badge. Off by default.
- If the provider cannot embed, Balanced/Thorough fall back to Light and say so in a note.

## Left to the builder
Exact thresholds, bucket count, budgets, table indexes, Settings placement, how the Brain map draws categories,
and the batch size and sleep for the background thread. Measure on a synthetic vault of a few thousand names.

## Testing
- Blocked scan equals brute-force scan on fixtures (no recall lost); Light is no worse than current
  `tests/test_dupes.py` cases.
- Cache: model change invalidates; only new or changed names are embedded; private and trashed dumps never enter
  vectors, snippets or categories.
- Feedback: rejects suppress; undo counts as reject; thresholds stay within bounds.
- No-embedder fallback; background thread start/stop; Light on about 5,000 synthetic names finishes in a few seconds.
- Tour cards updated and walked per `docs/TUTORIAL-CHECKLIST.md`; codemap rebuilt last.

## Calls I made (check these)
1. Categories keep their members (not a merge).
2. Stdlib-only approximate search instead of adding numpy.
3. Feedback adjusts thresholds per signal, bounded, instead of training a model.
4. Light is the default and Background is off by default.
5. New table via `_migrate()`; everything else in settings JSON.
6. Search and Ask expand a category to its members.
