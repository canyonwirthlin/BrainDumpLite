// Smarter duplicate detection, the UI half (backend: app/dupe_background.py, app/categories.py, app/routes_smart_dupes.py).
//   mountDupeSettings(box)  Settings -> Data -> "Duplicate detection": the strength dial, background switch, name-index progress.
//   deepScan(kind, onStatus) / cancelDeepScan() / phaseText(s)   the Deep scan job used by Search -> Browse.
//   paintCategories(box, changed)   Browse -> Concepts: the user's groups (like Foods) and suggested new ones.
// Nothing here merges anything. Groups are labels over concepts; the concepts and the dumps stay exactly as they were.
import { $, $$, esc, toast } from "../ui.js";
import { api } from "../api.js";

const LEVELS = [
  ["light", "Light", "Fast and works on any computer, no AI model needed. Checks spelling, shared words and which names show up alongside each other."],
  ["balanced", "Balanced", "Also matches by meaning with your AI model. The first time, it builds a name index quietly in the background."],
  ["thorough", "Thorough", "The deepest check. Reads a little context for each name and asks the AI to confirm. Slower and uses your AI model more."],
];

let timer = null;

export async function mountDupeSettings(box) {
  clearTimeout(timer);
  if (!box || !box.isConnected) return;
  let s;
  try { s = await api.get("/dupes/settings"); } catch (e) { box.innerHTML = `<div class="small bad">${esc(e.message)}</div>`; return; }
  const v = s.vectors || {};
  const heavy = s.strength !== "light";
  box.innerHTML = `
    <p class="small muted" style="margin-bottom:10px">How hard BrainDump looks for duplicate and related names. Nothing merges until you say so.</p>
    ${LEVELS.map(([id, label, desc]) => `<label style="display:block;margin:6px 0"><input type="radio" name="dstrength" value="${id}" ${s.strength === id ? "checked" : ""}> <b>${label}</b> <span class="small muted">${esc(desc)}</span></label>`).join("")}
    ${heavy && !s.available ? `<div class="small bad" style="margin:6px 0">${esc(s.strength === "balanced" ? "Balanced" : "Thorough")} needs an AI model that can read meaning. Turn one on in Settings → AI; until then Light is used.</div>` : ""}
    <div class="row" style="margin:12px 0 0"><span class="grow"><b>Look in the background</b><div class="small muted">While you're not capturing, quietly check for duplicates and keep suggestions ready for Search → Browse.</div></span>
      <label class="sw"><input type="checkbox" id="dupe-bg" ${s.background ? "checked" : ""}><i></i></label></div>
    ${heavy && s.available ? `<div class="small muted" style="margin-top:10px" id="dupe-index">Name index: ${v.cached || 0} of ${v.total || 0} names ready${v.missing ? " · building…" : " ✓"}</div>
      ${v.missing && v.total ? `<div class="progress"><i style="width:${Math.round(100 * (v.total - v.missing) / v.total)}%"></i></div>` : ""}` : ""}
    <div class="small" style="margin-top:10px"><a href="#" id="dupe-reset">Forget what I've told it about suggestions</a></div>`;
  $$("input[name=dstrength]", box).forEach((r) => r.onchange = async () => {
    try { await api.put("/dupes/settings", { strength: r.value }); } catch (e) { toast(e.message, true); }
    mountDupeSettings(box);
  });
  $("#dupe-bg", box).onchange = async (e) => {
    try { await api.put("/dupes/settings", { background: e.target.checked }); } catch (err) { toast(err.message, true); e.target.checked = !e.target.checked; }
    mountDupeSettings(box);
  };
  $("#dupe-reset", box).onclick = async (e) => {
    e.preventDefault();
    try { await api.post("/dupes/feedback/reset"); toast("Forgotten. Suggestions start fresh."); } catch (err) { toast(err.message, true); }
  };
  if (heavy && s.available && s.background && v.missing) timer = setTimeout(() => mountDupeSettings(box), 5000);
}

// ── Deep scan ────────────────────────────────────────────────────────────────

export const cancelDeepScan = () => api.post("/dupes/deep-scan/cancel");

export function phaseText(s) {
  if (s.phase === "embedding") return `Reading names… ${s.done} of ${s.total}`;
  if (s.phase === "comparing") return "Comparing names…";
  return "Starting…";
}

export async function deepScan(kind, onStatus) {
  const r = await api.post("/dupes/deep-scan", { kind });
  if (!r.started) throw new Error(r.message || "A scan is already running");
  for (;;) {
    await new Promise((res) => setTimeout(res, 700));
    const s = await api.get("/dupes/deep-scan/status");
    if (onStatus) onStatus(s);
    if (s.running) continue;
    if (s.phase === "cancelled") throw Object.assign(new Error("Scan cancelled"), { cancelled: true });
    if (s.error) throw new Error(s.error);
    return s.result;
  }
}

// ── Groups (categories) ──────────────────────────────────────────────────────

export async function paintCategories(box, changed) {
  if (!box) return;
  let cats = [], sug = [];
  try { [cats, sug] = await Promise.all([api.get("/categories"), api.get("/categories/suggestions")]); } catch { box.innerHTML = ""; return; }
  sug = sug.slice(0, 4);
  if (!cats.length && !sug.length) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="card cats">
    ${cats.length ? `<div class="small muted" style="margin-bottom:6px">Groups · each item keeps its own entry</div>${cats.map((c, i) => `
      <div style="margin:6px 0"><div class="row" style="margin:0"><a class="grow" href="#search/type/concept/${encodeURIComponent(c.name)}"><b>${esc(c.name)}</b> <span class="small muted">· ${c.count} dump${c.count === 1 ? "" : "s"}</span></a>
        <button class="btn ghost small" data-del="${i}" title="Remove this group. Your concepts and dumps are not touched.">Remove group</button></div>
        <div style="margin-top:4px">${c.members.map((m) => `<span class="chip">${esc(m.name)} <a href="#" data-rm="${i}" data-m="${esc(m.name)}" title="Not in this group" aria-label="Remove ${esc(m.name)} from the group">×</a></span>`).join(" ")}</div></div>`).join("")}` : ""}
    ${sug.length ? `<div class="small muted" style="margin:${cats.length ? "12px" : "0"} 0 6px">Could be grouped</div>${sug.map((g, i) => `
      <div class="cat-sug" style="margin:8px 0"><div class="row" style="margin:0"><input type="text" class="grow" value="${esc(g.name)}" data-name="${i}" aria-label="Group name" autocomplete="off">
        <button class="btn small" data-make="${i}">Create group</button><button class="btn ghost small" data-no="${i}" title="Don't suggest this group again">Not a group</button></div>
        <div class="small muted" style="margin-top:4px">${g.members.map(esc).join(" · ")} — ${esc(g.reason)}</div></div>`).join("")}` : ""}</div>`;
  const done = () => { if (changed) changed(); else paintCategories(box); };
  $$("[data-del]", box).forEach((b) => b.onclick = async () => {
    try { await api.del("/categories/" + encodeURIComponent(cats[+b.dataset.del].name)); } catch (e) { toast(e.message, true); return; }
    done();
  });
  $$("[data-rm]", box).forEach((a) => a.onclick = async (e) => {
    e.preventDefault();
    try { await api.post(`/categories/${encodeURIComponent(cats[+a.dataset.rm].name)}/members/remove`, { member: a.dataset.m }); } catch (err) { toast(err.message, true); return; }
    done();
  });
  $$("[data-make]", box).forEach((b) => b.onclick = async () => {
    const i = +b.dataset.make, name = $(`[data-name="${i}"]`, box).value.trim();
    try { await api.post("/categories", { name, members: sug[i].members }); } catch (e) { toast(e.message, true); return; }
    toast(`Grouped under “${name}”`);
    done();
  });
  $$("[data-no]", box).forEach((b) => b.onclick = async () => {
    try { await api.post("/dupes/feedback", { kind: "concept", action: "reject", signal: "category", names: sug[+b.dataset.no].members }); } catch (e) { toast(e.message, true); return; }
    done();
  });
}
