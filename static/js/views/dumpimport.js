// Settings, Data: "Import pre-processed dumps". For dumps already sorted outside the app (by any AI, or by hand).
// Backend: app/routes_dump_import.py. The AI system prompt and the example come from the server so they never drift.
import { $, esc, toast } from "../ui.js";
import { api } from "../api.js";

export function mountDumpImport(box) {
  box.innerHTML = `
    <p class="small muted" style="margin-bottom:12px">Already sorted your dumps with an AI or by hand? Import them here as JSON (a file, or pasted text). Nothing is re-processed and no AI is used. Only some text is needed per dump; titles, tasks, tags and the rest are optional. Dumps that are already in your vault are skipped.</p>
    <div class="row" style="margin:0 0 10px">
      <label class="btn ghost small">Choose a .json / .jsonl file… <input type="file" id="di-file" accept=".json,.jsonl,.txt,application/json" hidden></label>
      <button class="btn ghost small" id="di-prompt">Copy AI system prompt</button>
      <button class="btn ghost small" id="di-example">Download example.json</button>
    </div>
    <div class="field"><label for="di-text">…or paste JSON here</label>
      <textarea id="di-text" rows="6" spellcheck="false" placeholder='{"bdl_import":1,"dumps":[{"raw_transcript":"Call the dentist tomorrow"}]}' style="width:100%;font-family:var(--mono, monospace);font-size:12.5px"></textarea></div>
    <div class="row" style="margin:0">
      <button class="btn ghost small" id="di-preview">Preview</button>
      <button class="btn small" id="di-import" disabled>Import</button>
      <span class="small muted" id="di-msg"></span>
    </div>
    <div id="di-out" style="margin-top:10px"></div>`;
  const ta = $("#di-text", box), out = $("#di-out", box), go = $("#di-import", box);
  const msg = (m, bad) => { const el = $("#di-msg", box); el.textContent = m; el.className = "small " + (bad ? "bad" : "muted"); };
  const lines = (title, rows, cls) => rows.length ? `<details ${cls === "bad" ? "open" : ""} style="margin-top:6px"><summary class="small ${cls}">${title} (${rows.length})</summary>
    <ul class="small" style="margin:6px 0 0 18px;max-height:180px;overflow:auto">${rows.slice(0, 200).map((r) => `<li>${esc(r.message)}</li>`).join("")}${rows.length > 200 ? "<li>…and more</li>" : ""}</ul></details>` : "";
  const counts = (r, done) => `<div class="small"><b>${done ? r.created : r.valid}</b> ${done ? "imported" : "ready to import"} · <b>${r.items}</b> task${r.items === 1 ? "" : "s"} · <b>${r.skipped}</b> already here (skipped) · <b>${r.failed}</b> failed · ${r.total} in the file</div>`;
  const show = (r, done) => { out.innerHTML = counts(r, done) + lines("Problems", r.errors, "bad") + lines("Notes", r.warnings, "muted") + lines("Skipped", r.skipped_detail, "muted"); };
  ta.oninput = () => { go.disabled = true; };

  $("#di-file", box).onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { ta.value = await f.text(); msg(`Loaded ${f.name}. Press Preview.`); go.disabled = true; out.innerHTML = ""; }
    catch (err) { msg("Couldn't read that file: " + (err.message || err), true); }
    e.target.value = "";
  };
  $("#di-preview", box).onclick = async () => {
    msg("Checking…"); out.innerHTML = "";
    try { const r = await api.post("/import/dumps/preview", { text: ta.value }); show(r, false); go.disabled = !r.valid; msg(r.valid ? "Looks good. Nothing is saved until you press Import." : "Nothing new to import."); }
    catch (err) { go.disabled = true; msg(err.message, true); }
  };
  go.onclick = async () => {
    go.disabled = true; msg("Importing…");
    try {
      const r = await api.post("/import/dumps", { text: ta.value }); show(r, true);
      msg(r.created ? `Imported ${r.created}. Find them in History.` : "Nothing was imported.", !r.created && r.failed > 0);
      if (r.created) toast(`Imported ${r.created} dump${r.created === 1 ? "" : "s"}`);
    } catch (err) { msg(err.message, true); }
  };
  $("#di-prompt", box).onclick = async () => {
    try {
      const { prompt } = await api.get("/import/dumps/prompt");
      try { await navigator.clipboard.writeText(prompt); toast("AI system prompt copied. Paste it into your AI, then give it your dump."); }
      catch { ta.value = prompt; ta.select(); msg("Couldn't use the clipboard; the prompt is in the box above. Copy it from there.", true); }
    } catch (err) { msg(err.message, true); }
  };
  $("#di-example", box).onclick = async () => {
    try {
      const { example } = await api.get("/import/dumps/prompt");
      const url = URL.createObjectURL(new Blob([JSON.stringify(example, null, 2)], { type: "application/json" }));
      const a = document.createElement("a"); a.href = url; a.download = "example.json"; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (err) { msg(err.message, true); }
  };
}
