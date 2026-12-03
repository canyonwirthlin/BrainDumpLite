# Smarter Duplicates, Categories and Learned Feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Find far more duplicate and related concepts cheaply on any PC, group related concepts under non-destructive categories, and learn from the user's yes/no answers, with three controls (strength dial, Deep scan, Background detection).

**Architecture:** One scan pipeline in `app/dupes.py` with three strengths. New pure modules supply blocking and approximate vector search; a SQLite cache stores one normalised vector per concept name; a feedback store adjusts per-signal thresholds; a scheduler runs the same pipeline incrementally. Categories are a settings-JSON overlay on concepts and never rewrite dumps.

**Tech Stack:** Python 3 stdlib only (no numpy), FastAPI, SQLite, vanilla JS (no build step).

**Spec:** `docs/superpowers/specs/2026-12-03-smart-duplicates-and-categories-design.md`

## Global Constraints

- Stdlib only: no numpy, no vector DB, no new dependency. No model downloads; use only the embedder the user configured (`ai.embed`).
- Every dump query excludes trashed and private dumps: `deleted_at IS NULL AND {db.PRIVATE_SQL}`.
- Schema: additive only. The one new table goes in `SCHEMA` in `app/db.py` (`CREATE TABLE IF NOT EXISTS`). Everything else is free-form settings JSON.
- Settings keys: `dupe_strength` (`light`|`balanced`|`thorough`, default `light`), `dupe_background` (bool, default `false`), `concept_categories`, `dupe_feedback`, `dupe_suggestion_cache` (the word `cache` keeps it out of data exports), existing `dupe_dismissed`.
- Categories never rewrite dumps. Only true duplicate merges rewrite (existing `graph.merge_names` with undo).
- Light needs no AI model and must be at least as good as today's scan (`tests/test_dupes.py` stays green).
- Embeddings unavailable (`ai.embed` returns None, provider Claude, or no embed model): Balanced and Thorough fall back to Light and add a note.
- New endpoints in `app/routes_smart_dupes.py` plus one `include_router` line in `app/main.py`; new UI in `static/js/views/smart_dupes.js`. Edits to shared files (`app/main.py`, `app/routes.py`, `app/routes_graph_undo.py`, `app/graph.py`, `static/js/views/settings.js`, `static/js/views/search.js`) are minimal and listed in the final report.
- Commit with `git -c core.safecrlf=false`; never push, tag or run `release.ps1`. Run `.venv/Scripts/python -m pytest -q` and `npm run lint:js` before each commit. Last step before hand-back: `.venv/Scripts/python scripts/codemap.py`, and say "tutorial walked".
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Empty or tiny vault (0 or 1 concepts, no dumps, all dumps trashed): scans, category suggestions and the scheduler return empty results, never raise.
2. Embedder fails or the embed model changes halfway through filling: cache never mixes models or vector sizes; the scan still returns Light results with a note.
3. Names that tokenise to nothing (emoji, punctuation only, 200+ characters, unicode accents): not dropped silently, no crash, still reachable by trigram blocking.
4. Stale references: a category member, feedback entry or cached vector whose concept was merged, renamed or deleted must be pruned or ignored, never shown or crash.
5. Privacy flip: a dump made private or trashed after vectors/snippets/categories were built must stop contributing (snippet `ctx_hash` changes; category rollups and suggestions exclude it).

## File Structure

- Create `app/name_vectors.py`: vector cache and filler (Task 1).
- Create `app/vecsearch.py`: pure approximate nearest-neighbour helpers (Task 2).
- Create `app/dupe_blocking.py`: blocking, generic-word guard, IDF neighbour similarity (Task 3).
- Create `app/dupe_feedback.py`: decision log and learned threshold offsets (Task 4).
- Modify `app/dupes.py`: `scan()` gains strengths, uses the above (Task 5).
- Create `app/categories.py`: categories (Task 6).
- Create `app/dupe_background.py`: scheduler and Deep scan job (Task 7).
- Create `app/routes_smart_dupes.py`: all new endpoints (Task 7).
- Create `static/js/views/smart_dupes.js`; minimal hooks in `settings.js` and `search.js`; tour cards (Task 8).
- Tests: `tests/test_name_vectors.py`, `test_vecsearch.py`, `test_dupe_blocking.py`, `test_dupe_feedback.py`, `test_dupes.py` (extend), `test_categories.py`, `test_dupe_background.py`.

---

### Task 1: Name vector cache

**Files:**
- Modify: `app/db.py` (add table to `SCHEMA`)
- Create: `app/name_vectors.py`
- Test: `tests/test_name_vectors.py`

**Interfaces:**
- Produces:
  - `model_key() -> str`: `f"{c['provider']}:{c['embed_model']}"` from `ai.config()`.
  - `snippets(kind: str, name: str, limit: int = 3, chars: int = 300) -> list[str]`: up to `limit` short texts from ready, non-trashed, non-private dumps whose concepts/people include `name` (case-insensitive; prefer the dump summary, else the first sentence containing the name).
  - `ctx_hash(kind: str, name: str, mode: str) -> str`: `""` for mode `"name"`; sha1 of the snippets for mode `"context"`.
  - `get(kind: str, names: list[str], mode: str) -> dict[str, array.array]`: only fresh vectors (current `model_key()` and current `ctx_hash`), L2-normalised `array('f')`, keyed by the original name.
  - `missing(kind: str, names: list[str], mode: str) -> list[str]`.
  - `fill(kind: str, names: list[str], mode: str, budget_s: float) -> dict`: embeds missing names until the time budget ends; returns `{"done": int, "left": int, "error": str}`; stops early with an error string if the first 3 calls return None.
  - `purge_other_models() -> int`.
  - `status() -> dict`: `{"available": bool, "model": str, "cached": int}`.
- Table: `name_vectors(kind TEXT, key TEXT, model TEXT, ctx_hash TEXT, dim INTEGER, vec BLOB, updated_at TEXT, PRIMARY KEY (kind, key, model))`, `key` = lowercased name.

- [ ] **Step 1: Write failing tests** in `tests/test_name_vectors.py` (monkeypatch `ai.embed`, `ai.available`, `ai.config`; insert dumps like `tests/test_dupes.py::_dump`):
  - `test_fill_caches_and_get_returns_normalised_vectors`: after `fill("concept", ["pizza","sushi"], "name", 5)`, `get` returns both, each with unit norm (`abs(sum(x*x)-1) < 1e-4`), and a second `fill` makes zero `ai.embed` calls.
  - `test_model_change_invalidates`: change `ai.config` embed_model; `missing(...)` returns both names again; `purge_other_models()` returns 2.
  - `test_embedder_none_stops_early`: `ai.embed` always None; `fill` returns `error` non-empty after at most 3 calls and `done == 0`.
  - `test_context_mode_reembeds_when_snippet_changes`: add a dump mentioning "pizza"; `ctx_hash` differs from before; `missing` lists "pizza".
  - `test_private_and_trashed_dumps_excluded_from_snippets`: set `is_private=1` on one dump and `deleted_at` on another; `snippets` returns only the visible dump's text.
  - `test_budget_respected`: `budget_s=0` embeds nothing and reports `left == len(names)`.
- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_name_vectors.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Add the `name_vectors` table to `SCHEMA` in `app/db.py`; implement `app/name_vectors.py` per the interfaces. Pack vectors with `array('f', normalised).tobytes()`.
- [ ] **Step 4:** Re-run the test file. Expected: PASS. Also run `tests/test_db*.py` if present.
- [ ] **Step 5:** Commit `feat: name vector cache for duplicate detection`.

---

### Task 2: Approximate vector search (pure)

**Files:**
- Create: `app/vecsearch.py`
- Test: `tests/test_vecsearch.py`

**Interfaces:**
- Consumes: `dict[str, array.array]` of unit vectors (Task 1 output).
- Produces:
  - `dot(a: array.array, b: array.array) -> float`.
  - `candidate_pairs(vecs: dict[str, array.array], bits: int = 12, tables: int = 4, seed: int = 7) -> set[tuple[str, str]]`: random-hyperplane hashing; pairs sharing a bucket in any table; each pair sorted.
  - `similar_pairs(vecs, floor: float = 0.80, pct: float = 0.95, budget_s: float = 5.0) -> dict[tuple[str, str], float]`: cosine for candidate pairs at or above `max(floor, percentile(pct) of each-name's best neighbour similarity)`; stops at the budget and returns what it has.

- [ ] **Step 1: Write failing tests:**
  - `test_recall_vs_bruteforce`: 300 seeded random unit vectors in 24 clusters (cluster centre + small noise); every brute-force pair with cosine >= 0.9 is found by `similar_pairs(floor=0.8, pct=0.0)` at >= 95% recall.
  - `test_no_false_similarity`: every returned similarity equals `dot` of its pair within 1e-6.
  - `test_empty_and_single`: `{}` and one vector return `{}`.
  - `test_budget_zero_returns_quickly`: `budget_s=0` returns a dict without raising.
  - `test_deterministic`: same input and seed give identical output.
- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_vecsearch.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement with `random.Random(seed)` hyperplanes (Gaussian components), bucket key = tuple of sign bits packed into an int. Choose `bits`/`tables` defaults so the recall test passes; adjust if not.
- [ ] **Step 4:** Re-run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: stdlib approximate nearest-neighbour search`.

---

### Task 3: Blocking, generic guard, neighbour similarity (pure)

**Files:**
- Create: `app/dupe_blocking.py`
- Test: `tests/test_dupe_blocking.py`

**Interfaces:**
- Consumes: `graph._tokset(name) -> frozenset`, `dupes._GENERIC` (seed list).
- Produces:
  - `blocked_pairs(names: list[str], max_block: int = 200) -> set[tuple[str, str]]`: sorted pairs of names sharing a stemmed token or a lowercased character trigram; blocks bigger than `max_block` are skipped; names with no token/trigram (e.g. emoji, 1-2 chars) are paired by exact lowercase only.
  - `generic_words(usage: dict[str, set[str]], pct: float = 0.90, min_dumps: int = 3) -> set[str]`: words whose dump-frequency is at or above the `pct` percentile and at least `min_dumps`, unioned with `dupes._GENERIC`. `usage` maps concept name to dump ids.
  - `idf_weights(around: dict[str, set[str]]) -> dict[str, float]`: `log((1+N)/(1+df)) + 1` per neighbour name.
  - `neighbour_similarity(ca: set[str], cb: set[str], idf: dict[str, float]) -> float`: IDF-weighted Jaccard in 0..1; 0.0 when either set is empty.

- [ ] **Step 1: Write failing tests:**
  - `test_blocking_keeps_every_scored_pair`: on 150 fixture names (typos, reordered words, containment, acronyms), every pair for which `dupes._score_pair("concept", a, b)` is truthy appears in `blocked_pairs(names)` except acronym pairs (document that acronyms are added by a separate "acronym index" inside `blocked_pairs`: initials key; assert `ML`/`machine learning` is present).
  - `test_blocking_shrinks_pair_count`: 2,000 synthetic distinct names produce far fewer than n*(n-1)/2 pairs (assert < 10%).
  - `test_unicode_and_emoji_names_do_not_crash`: names `["🍕", "!!!", "é", "x"*300, "Café au lait", "cafe au lait"]` run through `blocked_pairs` and the last two are paired.
  - `test_generic_words_by_percentile`: a word used in 50 of 60 dumps is generic; a word in 2 is not; a vault with < 3 dumps returns only the seed list.
  - `test_neighbour_similarity_weights_rare_neighbours`: sharing a rare neighbour scores higher than sharing a common one; empty sets give 0.0.
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3:** Implement. Inverted indexes are plain dicts of lists. Percentile via sorted list index, no external libs.
- [ ] **Step 4:** Re-run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: blocking and generic-word guard for duplicate scan`.

---

### Task 4: Learned feedback

**Files:**
- Create: `app/dupe_feedback.py`
- Test: `tests/test_dupe_feedback.py`

**Interfaces:**
- Consumes: `dupes._dismissed()`, `dupes._pair_key(a, b)`, `db.get_setting/set_setting`.
- Produces:
  - `SIGNALS: tuple[str, ...]` = `("spelling","words","containment","abbreviation","person","neighbours","meaning","shared_word","category")`.
  - `record(kind: str, action: str, signal: str, names: list[str]) -> None`: `action` in `accept|reject|undo`; `undo` counts as `reject`; `reject` also calls `dupes.dismiss(kind, names)`; unknown action raises `ValueError`; unknown signal is stored under `"other"`.
  - `threshold_offset(signal: str) -> float`: 0.0 below 5 answers, else `clamp((0.5 - r) * 0.4, -0.1, 0.1)` with `r = (accept + 1) / (accept + reject + 2)`. Positive offset raises that signal's threshold.
  - `stats() -> dict[str, dict[str, int]]`; `reset() -> None` (clears `dupe_feedback` only, not `dupe_dismissed`).

- [ ] **Step 1: Write failing tests:** `test_below_five_answers_no_offset`; `test_many_rejects_raise_threshold_bounded` (20 rejects -> offset == 0.1 exactly... assert `0 < offset <= 0.1`); `test_many_accepts_lower_threshold_bounded` (offset in `[-0.1, 0)`); `test_reject_adds_to_dismissed`; `test_undo_counts_as_reject`; `test_unknown_action_raises`; `test_reset_clears_stats_keeps_dismissed`.
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3:** Implement storing `{signal: {"accept": n, "reject": n}}` in setting `dupe_feedback`.
- [ ] **Step 4:** Re-run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: learned feedback store for duplicate suggestions`.

---

### Task 5: Strengths in `dupes.scan`

**Files:**
- Modify: `app/dupes.py` (`scan`, `_semantic`, `_score_pair` call sites)
- Modify: `app/routes.py` (`POST /merge/dismiss`: call `dupe_feedback.record(kind, "reject", ...)`); `app/routes_graph_undo.py` (undo of a name merge: record `undo`). Both edits minimal.
- Test: `tests/test_dupes.py` (extend)

**Interfaces:**
- Consumes: Tasks 1 to 4.
- Produces: `scan(kind: str, use_ai: bool = True, strength: str | None = None, budget_s: float | None = None) -> dict`. `strength=None` reads setting `dupe_strength` (default `light`). Result keeps today's keys and adds `"strength": str` (the strength actually used) and a `"signal": str` on every group (one of `dupe_feedback.SIGNALS`, derived from the winning reason).

Behaviour by strength:
- `light`: no embedding calls. Candidate pairs = `dupe_blocking.blocked_pairs` plus pairs with `neighbour_similarity >= 0.6` that never share a dump and both appear in >= 2 dumps (reason `"always seen with the same things"`, signal `neighbours`). Generic guard replaces `_GENERIC` in `_shared_word`.
- `balanced`: light plus `name_vectors.fill(..., "name", budget)` then `vecsearch.similar_pairs`; covers all names, not the first 160. No AI review.
- `thorough`: balanced with mode `"context"` and the AI review kept as today (`_ai_review`).
- Every threshold test uses `THRESHOLD + dupe_feedback.threshold_offset(signal)`.
- No embedder, `use_ai=False`, or `fill` error: run as light, set `strength` to `"light"` and add the note `"No AI embeddings available, used the light check."`.
- `MAX_NAMES_EMBED` is removed.

- [ ] **Step 1: Write failing tests** (extend `tests/test_dupes.py`; existing tests must stay unchanged and green):
  - `test_light_strength_makes_no_embed_calls`: monkeypatch `ai.embed` to raise; `scan("concept", strength="light")` succeeds.
  - `test_light_finds_same_surroundings_pair`: two concepts never in one dump, each with the same 3 rare people, are reported with `signal == "neighbours"`.
  - `test_balanced_covers_more_than_160_names`: 400 synthetic concepts with a stub `ai.embed` giving two names near-identical vectors; the pair is found and `ai.embed` was called for all 400.
  - `test_embedder_none_falls_back_to_light_with_note`.
  - `test_rejected_signal_raises_bar`: 20 recorded rejects for `neighbours` make a borderline neighbours pair disappear.
  - `test_empty_vault_returns_empty_groups`.
  - `test_every_group_has_signal`.
- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_dupes.py -q`. Expected: new tests FAIL, old PASS.
- [ ] **Step 3:** Implement as above; keep `_score_pair` signals untouched, route all pair generation through `blocked_pairs` instead of the double loop.
- [ ] **Step 4:** Run `tests/test_dupes.py tests/test_graph.py tests/test_private.py -q`. Expected: PASS.
- [ ] **Step 5:** Commit `feat: duplicate scan strengths with cached vectors and feedback`.

---

### Task 6: Categories

**Files:**
- Create: `app/categories.py`
- Modify: `app/graph.py` (`for_concept` expands a category name via `categories.expand`), and the Ask/search call sites that look up dumps by concept (find with `grep -rn "for_concept\|concepts LIKE" app/`; keep each edit to one line).
- Test: `tests/test_categories.py`

**Interfaces:**
- Consumes: `name_vectors`, `vecsearch`, `dupe_blocking`, `dupe_feedback`, `graph.concepts()`.
- Produces (stored in setting `concept_categories` as `{ "Foods": {"members": ["pizza","sushi"], "auto": true} }`):
  - `list_categories() -> list[dict]`: `{"name","members":[{"name","count"}],"count": int,"auto": bool}`; `count` = distinct non-trashed, non-private dumps mentioning any member; members that no longer exist as concepts are pruned first.
  - `suggest(strength: str, budget_s: float = 5.0) -> list[dict]`: `{"name": str, "members": list[str], "reason": str, "confidence": float, "signal": "category"}`; light = shared head word or shared neighbours, groups of >= 3; balanced = vector clusters, `name` prefilled with the most central member; thorough = AI names the category and vets members (conservative like `_ai_review`). Excludes members already in a category and pairs/members rejected via feedback.
  - `accept(name: str, members: list[str], auto: bool = True) -> dict`; records `accept` feedback with signal `category`. A category name equal to an existing concept is allowed; members cannot be in two categories (moved).
  - `remove_member(name: str, member: str) -> None`: removes, records `reject` and remembers it so it is not suggested again.
  - `delete(name: str) -> None`; `expand(name: str) -> list[str]` (`[name] + members` case-insensitive when `name` is a category, else `[name]`).
  - `prune() -> int`.

- [ ] **Step 1: Write failing tests:** `test_light_suggests_shared_head_word` ("pasta recipe", "pizza recipe", "soup recipe" -> category suggestion); `test_accept_keeps_members_and_dumps_unchanged` (dump concepts JSON identical before and after); `test_rollup_count_excludes_private_and_trashed`; `test_remove_member_not_suggested_again`; `test_expand_is_case_insensitive_and_plain_name_unchanged`; `test_prune_drops_missing_concepts`; `test_member_moves_between_categories`; `test_balanced_clusters_with_stub_embedder` (pizza/sushi/ramen vectors near each other, "bicycle" far; suggestion contains the three, not bicycle); `test_for_concept_on_category_returns_member_dumps`; `test_empty_vault_suggests_nothing`.
- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_categories.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement `app/categories.py`; add the `expand` hooks.
- [ ] **Step 4:** Run `tests/test_categories.py tests/test_graph.py tests/test_ask.py tests/test_private.py -q`. Expected: PASS.
- [ ] **Step 5:** Commit `feat: concept categories that keep their members`.

---

### Task 7: Background detection, Deep scan job and endpoints

**Files:**
- Create: `app/dupe_background.py`, `app/routes_smart_dupes.py`
- Modify: `app/main.py` (one `include_router` line plus start/stop the scheduler where other background workers start; find with `grep -n "reprocess\|lock\|startup\|lifespan" app/main.py`)
- Test: `tests/test_dupe_background.py`

**Interfaces:**
- Consumes: Tasks 1 to 6, `app/embeddings.py` thread pattern.
- Produces in `dupe_background.py`:
  - `start_scheduler() -> None` (idempotent daemon thread) and `stop_scheduler() -> None`.
  - `tick(force: bool = False) -> dict`: one unit of work: if `dupe_background` is false and not `force`, return `{"ran": False}`; skip when `is_busy()`; otherwise fill a small batch of missing vectors and, when new dumps arrived since the last run (or a day has passed), run `dupes.scan` for concept and person at the current strength and store group counts and groups in setting `dupe_suggestion_cache`.
  - `is_busy() -> bool`: true while capture or the pipeline queue is processing (builder confirms the hook in `app/pipeline.py`/`app/reprocess.py`).
  - `cached(kind: str) -> dict`: `{"groups": [...], "at": iso}` or empty.
  - Deep scan job: `start_deep_scan(kind: str) -> tuple[bool, str]`, `cancel_deep_scan() -> None`, `deep_scan_status() -> dict` (`{"running","phase","done","total","result","error"}`); runs `dupes.scan(kind, strength="thorough")` in a thread, checking a cancel flag between embedding batches.
- Endpoints in `routes_smart_dupes.py` (all under `/api`): `GET /dupes/settings` -> `{strength, background, available}`; `PUT /dupes/settings` body `{strength?, background?}` (invalid strength -> 400); `POST /dupes/deep-scan` body `{kind}`; `GET /dupes/deep-scan/status`; `POST /dupes/deep-scan/cancel`; `GET /dupes/vectors/status`; `GET /dupes/cached?kind=`; `POST /dupes/feedback` body `{kind, action, signal, names}`; `POST /dupes/feedback/reset`; `GET /categories`; `GET /categories/suggestions`; `POST /categories` body `{name, members}`; `DELETE /categories/{name}`; `POST /categories/{name}/members/remove` body `{member}`.

- [ ] **Step 1: Write failing tests** (FastAPI `TestClient` as in existing route tests; monkeypatch embedder):
  - `test_settings_roundtrip_and_validation`.
  - `test_tick_does_nothing_when_background_off`; `test_tick_skips_when_busy`; `test_tick_caches_groups_when_on`.
  - `test_deep_scan_runs_and_reports_result`; `test_deep_scan_cancel_stops_early`; `test_deep_scan_when_already_running_refuses`.
  - `test_category_endpoints_flow` (suggest, accept, list, remove member, delete).
  - `test_feedback_endpoint_records_and_reset_clears`.
  - `test_suggestion_cache_excluded_from_data_export` (key name contains `cache`; check `dataio.export_data`).
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3:** Implement; `tick` is the only unit the scheduler loop calls (sleep 60 s between ticks, wake early on stop).
- [ ] **Step 4:** Run `tests/test_dupe_background.py tests/test_extras.py -q`. Expected: PASS.
- [ ] **Step 5:** Commit `feat: background detection, deep scan job and smart-duplicate endpoints`.

---

### Task 8: UI, tour cards and docs

**Files:**
- Create: `static/js/views/smart_dupes.js`
- Modify: `static/js/views/settings.js` (mount the "Duplicate detection" panel next to "Search index"; one call), `static/js/views/search.js` (Deep scan button replaces "Scan for duplicates" calling the job endpoints; category suggestions and accept/"Not in this group" buttons; "Not the same" posts feedback), `static/js/tour-steps.js` and `static/js/tour-scenes.js`, `docs/TUTORIAL-CHECKLIST.md`, `CHANGELOG.md`
- Test: `tests/test_tour.py` (must pass; extend only if a new card needs a static assertion)

**Interfaces:**
- Consumes: endpoints from Task 7.
- Produces in `smart_dupes.js`: `mountDupeSettings(box: HTMLElement): Promise<void>` (strength dial with a plain cost line per level, Background toggle, vector progress, "Reset learned preferences"); `paintCategories(main: HTMLElement): Promise<void>` (suggestions with editable name field, accepted categories with rolled-up counts and "Remove" per member).

- [ ] **Step 1:** Implement `smart_dupes.js` and the minimal hooks. Plain-English copy: Light "Fast, works on any computer, no AI needed"; Balanced "Also matches by meaning using your AI model; first run builds a name index in the background"; Thorough "Deepest check, slower, uses your AI model more".
- [ ] **Step 2:** Update the tour: extend the Browse/Search card mock and `mirrors` entry in `tour-steps.js` together, add one card for categories ("Groups like Foods keep each item"), one for the strength dial. Plain English, one idea per card.
- [ ] **Step 3:** Run `npm run lint:js` and `.venv/Scripts/python -m pytest tests/test_tour.py -q`. Expected: PASS.
- [ ] **Step 4:** Walk the tour headless against a sandbox vault per `docs/TUTORIAL-CHECKLIST.md` (dark and light, about 1300x850 and about 420 wide, clean console). Never touch the real vault.
- [ ] **Step 5:** Add a CHANGELOG entry (no version bump, no release). Commit `feat: duplicate detection settings, categories UI and tour cards`.

---

### Task 9: Measure, full verify, hand back

**Files:** none new (fix whatever the checks surface).

- [ ] **Step 1:** Run `.venv/Scripts/python -m pytest -q` (about 45 s). Expected: all pass.
- [ ] **Step 2:** Run `npm run lint:js`. Expected: clean.
- [ ] **Step 3:** Measure on a synthetic vault of 3,000 and 5,000 concept names (script in the scratchpad, not committed): Light scan seconds, Balanced vector build per 100 names with a stub embedder, bucket count and recall. Record numbers in the final report; retune `bits`/`tables`/budgets in `vecsearch.py` and `dupes.py` if Light exceeds about 3 s at 5,000 names.
- [ ] **Step 4:** Run `.venv/Scripts/python scripts/codemap.py` (and `--check`). Commit `docs: rebuild codemap`.
- [ ] **Step 5:** Final report: shipped, files touched, shared files edited, measured numbers, anything incomplete or needing a decision, and "tutorial walked".
