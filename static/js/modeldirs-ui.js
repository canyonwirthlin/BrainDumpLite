// Settings -> AI -> built-in engine: "Extra model folders" (LM Studio / llama.cpp style GGUF folders).
// Models are loaded in place from their folder; nothing is copied or deleted.
import { $, $$, esc, toast } from "./ui.js";
import { api } from "./api.js";
import { native } from "./native.js";

const STATUS = { missing: "Folder not found", not_a_folder: "Not a folder", unreadable: "Can't read this folder" };

/** HTML for the block. `es` is the /engine/status payload (external_models, server). */
export function modelDirsHtml(es, dirs, busy) {
  const ext = es.external_models || [];
  const rows = (dirs || []).map((d) => `
    <div class="row" style="margin:4px 0;gap:8px">
      <code class="grow small" style="overflow-wrap:anywhere">${esc(d.path)}</code>
      ${d.status === "ok"
        ? `<span class="small muted">${d.count} model${d.count === 1 ? "" : "s"}${d.truncated ? "+" : ""}</span>`
        : `<span class="small model-warn">${esc(STATUS[d.status] || d.status)}</span>`}
      <button class="iconbtn no" title="Stop using this folder (its files are not touched)" data-md-rm="${esc(d.path)}">✕</button>
    </div>`).join("");
  const models = ext.map((m) => {
    const gb = (m.size_mb / 1024).toFixed(1);
    const btn = m.embedding_only
      ? `<span class="chip" title="Looks like an embedding model; it can't chat">embedding only</span>`
      : m.active && es.server.running && !busy ? `<button class="btn ghost small" disabled>Running ✓</button>`
      : `<button class="btn ${m.active ? "ghost " : ""}small" data-em="${esc(m.id)}" ${busy ? "disabled" : ""}>${m.active ? "Start" : "Use this"}</button>`;
    return `<div class="engine-model ${m.active ? "active" : ""}">
      <div class="grow"><b>${esc(m.label)}</b> <span class="chip">External folder</span>
        <div class="small muted">${gb} GB${m.shards > 1 ? ` · ${m.shards} parts` : ""} · ${esc(m.subfolder || m.file)}</div></div>${btn}</div>`;
  }).join("");
  return `<div id="md-block" style="margin-top:16px;border-top:1px solid var(--line);padding-top:10px">
    <b>Extra model folders</b>
    <div class="small muted" style="margin:2px 0 8px">Point at a folder of .gguf files (an LM Studio models folder, a llama.cpp folder) and its models show up below. They're used right where they are; nothing is copied or deleted.</div>
    ${rows}
    <div class="row" style="margin:8px 0 0;gap:8px">
      <input type="text" id="md-path" class="grow" placeholder="C:\\Users\\you\\.lmstudio\\models" style="padding:6px 10px;font-size:12.5px">
      ${native && native.dialog && native.dialog.open ? `<button class="btn ghost small" id="md-browse">Browse…</button>` : ""}
      <button class="btn small" id="md-add">Add folder</button>
      <button class="btn ghost small" id="md-rescan">Rescan</button>
    </div>
    ${models ? `<div style="margin-top:8px">${models}</div>` : ""}
  </div>`;
}

export async function loadModelDirs() {
  try { return (await api.get("/modeldirs")).dirs; } catch { return []; }
}

/** Wire the block; `repaint` re-renders the engine panel. The "Use this" buttons (data-em) are wired by the panel itself. */
export function wireModelDirs(box, repaint) {
  const input = $("#md-path", box);
  if (!input) return;
  const add = async (path) => {
    try { const r = await api.post("/modeldirs", { path }); toast(`Added - ${r.count} model${r.count === 1 ? "" : "s"} found`); }
    catch (e) { toast(e.message, true); return; }
    repaint();
  };
  $("#md-add", box).onclick = () => add(input.value);
  input.onkeydown = (e) => { if (e.key === "Enter") add(input.value); };
  $("#md-rescan", box).onclick = repaint;
  const br = $("#md-browse", box);
  if (br) br.onclick = async () => {
    try { const p = await native.dialog.open({ directory: true, title: "Choose a models folder" }); if (p) add(Array.isArray(p) ? p[0] : p); }
    catch (e) { toast(e.message || "Couldn't open the folder picker", true); }
  };
  $$("[data-md-rm]", box).forEach((b) => b.onclick = async () => {
    try { await api.post("/modeldirs/remove", { path: b.dataset.mdRm }); } catch (e) { toast(e.message, true); }
    repaint();
  });
}
