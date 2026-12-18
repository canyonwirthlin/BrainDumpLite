// Settings: sectioned (Appearance, AI, Voice, Data, About) with a per-section
// "Advanced" switch — the standing progressive-disclosure rule for every settings screen.
import { $, $$, esc, toast, modal, colorCss, relTime } from "../ui.js";
import { api } from "../api.js";
import { state, clearPoll, refreshStatus, loadTypes } from "../state.js";
import { native, openExternal, showWhatsNew, checkForUpdates, isAutostartEnabled, setAutostart, getQuitOnClose, setQuitOnClose, getQuickCapture, setQuickCapture, saveAs, streakNotifyOn, setStreakNotify } from "../native.js";
import { setActive, importTheme, deleteTheme, exportUrl, setDensity, setMotion, BUILTIN_IDS } from "../theme.js";
import { openThemeEditor } from "../themeeditor.js";
import { resolveHex, isHex6 } from "../color.js";
import { lockNow } from "../shell.js";
import { runTool, MODE_LABEL } from "../tools.js";
import { replayTutorial } from "../onboarding.js";
import { mountDupeSettings } from "./smart_dupes.js";
import { paintPipeline } from "./pipeline.js";
import { mountDumpImport } from "./dumpimport.js";
import { mountFollowupSetting } from "../followup.js";
import { modelOptions, geminiSetup, autoPickNote } from "../geminipicker.js";
import { mountTemplateManager } from "../templates-ui.js";
import { modelDirsHtml, loadModelDirs, wireModelDirs } from "../modeldirs-ui.js";

const SECTIONS = [["appearance", "Appearance"], ["templates", "Templates"], ["ai", "AI"], ["voice", "Voice"], ["data", "Data"], ["integrations", "Integrations"], ["extend", "Plugins & MCP"], ["about", "About"]];
const advOn = (s) => { try { return localStorage.getItem("bdl-adv-" + s) === "1"; } catch { return false; } };
const setAdv = (s, v) => { try { localStorage.setItem("bdl-adv-" + s, v ? "1" : "0"); } catch {} };

export async function render(ctx) {
  const section = SECTIONS.some(([id]) => id === ctx.params[0]) ? ctx.params[0] : "appearance";
  ctx.setTitle("Settings");
  ctx.setLayout("full");
  $("#view").innerHTML = `<div class="split settings has-detail">
    <nav class="master subnav">${SECTIONS.map(([id, label]) => `<a href="#settings/${id}" class="${id === section ? "on" : ""}">${label}</a>`).join("")}</nav>
    <div class="detail body" id="sec"><div class="center">Loading…</div></div></div>`;
  let s;
  try { s = await api.get("/settings"); } catch (e) { $("#sec").innerHTML = `<div class="center">Couldn't load settings: ${esc(e.message)}</div>`; return; }
  const paint = { appearance: sectionAppearance, templates: (box) => { box.innerHTML = `<div class="h"><h2>Dump templates</h2></div><div class="tm-inline"></div>`; mountTemplateManager($(".tm-inline", box)); }, ai: sectionAI, voice: sectionVoice, data: sectionData, integrations: sectionIntegrations, extend: sectionExtend, about: sectionAbout }[section];
  paint($("#sec"), s);
}

// Section header with the Advanced switch; hasAdv=false hides the switch.
function head(box, section, title, hasAdv, repaint) {
  const on = advOn(section);
  box.innerHTML = `<div class="h"><h2>${title}</h2><div class="grow"></div>
    ${hasAdv ? `<label class="sw">Advanced <input type="checkbox" id="adv" ${on ? "checked" : ""}><i></i></label>` : ""}</div><div id="body"></div>`;
  if (hasAdv) $("#adv", box).onchange = (e) => { setAdv(section, e.target.checked); repaint(); };
  return { on, body: $("#body", box) };
}

// ── Appearance ───────────────────────────────────────────────────────────────

function sectionAppearance(box, s) {
  const { on, body } = head(box, "appearance", "Appearance", true, () => sectionAppearance(box, s));
  const root = document.documentElement;
  const repaint = () => sectionAppearance(box, s);
  body.innerHTML = `
    <p class="small muted" style="margin-bottom:12px">Pick a theme, edit one of your own, or import a theme JSON file.</p>
    <div class="themes">${state.themes.map((t) => `
      <div class="theme-swatch ${t.id === state.activeTheme ? "active" : ""}" data-theme="${t.id}" title="${esc(t.name)}">
        <button class="sw-pick" data-pick="${t.id}">
          <div class="sw-colors"><i style="background:${t.colors.bg}"></i><i style="background:${t.colors.panel}"></i><i style="background:${t.colors.accent}"></i></div>
          <span>${esc(t.name)}</span></button>
        <button class="sw-edit" data-edit="${t.id}" title="${BUILTIN_IDS.includes(t.id) ? "Edit a copy" : "Edit this theme"}">✎</button>
      </div>`).join("")}
    </div>
    <div class="row" style="margin:12px 0 0">
      <button class="btn ghost small" id="theme-new">+ New theme</button>
      <label class="btn ghost small">Import theme… <input type="file" id="theme-file" accept=".json,application/json" hidden></label>
      <a class="btn ghost small" href="${exportUrl(state.activeTheme)}" download>Export current</a>
      ${BUILTIN_IDS.includes(state.activeTheme) ? "" : `<button class="btn danger small" id="theme-del">Delete current</button>`}
      <span class="small muted" id="theme-msg"></span>
    </div>
    <div id="theme-editor-slot"></div>
    <div class="sec">Capture screen</div>
    <div class="card"><div class="row" style="margin:0">
      <div class="grow"><b>Journal prompt</b>
        <div class="small muted">A different, thought-provoking question above the writing box every time you open Capture — some drawn from your own dumps. Turn it off for a clean page.</div></div>
      <label class="sw"><input type="checkbox" id="prompt-on" ${s.journal_prompt_enabled !== false ? "checked" : ""}><i></i></label>
    </div></div>
    ${on ? `<div class="adv">
      <div class="sec" style="margin-top:0">Advanced</div>
      <div class="field"><label>Density</label>
        <select id="f-density"><option value="comfortable" ${root.dataset.density !== "compact" ? "selected" : ""}>Comfortable</option><option value="compact" ${root.dataset.density === "compact" ? "selected" : ""}>Compact</option></select></div>
      <div class="field"><label>Motion</label>
        <select id="f-motion"><option value="auto" ${root.dataset.motion !== "reduce" ? "selected" : ""}>Follow system</option><option value="reduce" ${root.dataset.motion === "reduce" ? "selected" : ""}>Reduce animations</option></select></div>
    </div>` : ""}`;
  $$("[data-pick]", body).forEach((b) => b.onclick = async () => { await setActive(b.dataset.pick); repaint(); });
  $$("[data-edit]", body).forEach((b) => b.onclick = () => {
    const t = state.themes.find((x) => x.id === b.dataset.edit);
    const editingId = BUILTIN_IDS.includes(t.id) ? null : t.id;
    $("#theme-editor-slot", body).scrollIntoView({ behavior: "smooth", block: "nearest" });
    openThemeEditor($("#theme-editor-slot", body), { base: t, editingId, onDone: () => repaint() });
  });
  $("#theme-new", body).onclick = () => {
    const base = state.themes.find((x) => x.id === state.activeTheme) || state.themes[0];
    openThemeEditor($("#theme-editor-slot", body), { base, editingId: null, onDone: () => repaint() });
  };
  $("#theme-file", body).onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { const t = await importTheme(f); await setActive(t.id); repaint(); toast(`Imported "${t.name}"`); }
    catch (err) { $("#theme-msg", body).textContent = err.message; }
  };
  if ($("#theme-del", body)) $("#theme-del", body).onclick = async () => { await deleteTheme(state.activeTheme); await setActive("midnight"); repaint(); };
  $("#prompt-on", body).onchange = async (e) => {
    const want = e.target.checked;
    try { Object.assign(s, await api.put("/settings", { journal_prompt_enabled: want })); toast(want ? "Journal prompt on" : "Journal prompt off"); }
    catch (err) { e.target.checked = !want; toast("Couldn't save: " + err.message, true); }
  };
  if ($("#f-density", body)) $("#f-density", body).onchange = (e) => setDensity(e.target.value);
  if ($("#f-motion", body)) $("#f-motion", body).onchange = (e) => setMotion(e.target.value);
}

// ── AI ───────────────────────────────────────────────────────────────────────

export const PROVIDER_META = [
  { id: "builtin", name: "Built-in", desc: "Free · runs on this PC", help: "Runs a small AI model directly on this computer — GPU-accelerated, no account, no cost, and nothing you write ever leaves your machine. One-time model download (2–5 GB), then it works offline." },
  { id: "anthropic", name: "Claude", desc: "Anthropic API key", help: "Get a key at console.anthropic.com → API Keys. Costs cents/day at normal use." },
  { id: "openai", name: "OpenAI", desc: "OpenAI API key", help: "Get a key at platform.openai.com → API Keys. Also enables semantic search embeddings." },
  { id: "gemini", name: "Gemini", desc: "Google · free tier", help: "Get a free key at aistudio.google.com → Get API key. Free quota; the app asks Google for its current models and picks the best free one for you." },
  { id: "local", name: "Self-hosted", desc: "LM Studio / Ollama", help: "Point at any OpenAI-compatible server. Nothing ever leaves your machine." },
  { id: "off", name: "Off", desc: "No AI", help: "Dumps are stored raw. You can turn AI on any time — old dumps stay as they are." },
];

function sectionAI(box, s) {
  const { on, body } = head(box, "ai", "AI provider", true, () => sectionAI(box, s));
  const cur = s.provider;
  const meta = PROVIDER_META.find((p) => p.id === cur) || PROVIDER_META[4];
  const cloud = cur === "anthropic" || cur === "openai" || cur === "gemini";
  const engineDir = (state.status.data_dir || "%LOCALAPPDATA%\\BrainDumpLite") + "\\engine";
  body.innerHTML = `
    <p class="small muted" style="margin-bottom:12px">Your dumps only ever go to the provider you choose.</p>
    <div class="providers">${PROVIDER_META.filter((p) => p.id !== "builtin" || state.status.builtin_ai || cur === "builtin").map((p) => `
      <button class="provider ${p.id === cur ? "active" : ""}" data-p="${p.id}"><b>${p.name}</b><span>${p.desc}</span></button>`).join("")}
    </div>
    <div class="card">
      <p class="small muted" style="margin-bottom:14px">${meta.help}</p>
      ${cur === "builtin" ? `<div id="engine-panel"><div class="center"><span class="spin"></span></div></div>` : ""}
      ${cloud ? `<div class="field"><label>API key</label>
        <input type="password" id="f-key" value="${esc(s.api_key)}" placeholder="${cur === "anthropic" ? "sk-ant-…" : cur === "gemini" ? "AIza…" : "sk-…"}"></div>` : ""}
      ${cur === "gemini" ? `<div class="field"><label>Chat model</label>
          <div class="row" style="margin:0"><select id="f-model" class="grow"><option value="${esc(s.model)}">${esc(s.model)}</option></select>
            <button class="btn ghost small" id="g-best" title="Ask Google which free model answers best for your key">Pick best</button>
            <button class="btn ghost small" id="g-refresh">Refresh list</button></div></div>
        <div class="field"><label>Search model <span class="muted">(powers semantic search)</span></label>
          <select id="f-embed"><option value="${esc(s.embed_model)}">${esc(s.embed_model)}</option></select></div>
        <p class="small muted" id="g-msg">The list comes straight from Google, so it stays current.</p>` : ""}
      ${cur === "local" && !on ? `<p class="small muted">Server URL and model live under <b>Advanced</b>.</p>` : ""}
      ${on && cur !== "off" && cur !== "gemini" ? `<div class="adv">
        <div class="sec" style="margin-top:0">Advanced</div>
        ${cur === "builtin" ? `
          <div class="field"><label>Engine folder</label><div class="ro">${esc(engineDir)}</div></div>
          <div class="field"><label>Ports</label><div class="ro">chat 8790 · embed 8820 · app ${esc(location.port || "80")}</div></div>
          <div class="field"><label>Context window</label><div class="ro">4096 tokens</div></div>` : `
          ${cur === "local" ? `<div class="field"><label>Server URL</label>
            <input type="text" id="f-url" value="${esc(s.base_url)}" placeholder="http://localhost:1234/v1"></div>` : ""}
          <div class="field"><label>Chat model</label>
            <div class="row" style="margin:0">
              <input type="text" id="f-model" class="grow" value="${esc(s.model)}" placeholder="${esc(s.defaults[cur]?.model || "model id")}">
              <button class="btn ghost small" id="f-list">List</button>
            </div></div>
          ${cur !== "anthropic" ? `<div class="field"><label>Embedding model <span class="muted">(optional — enables semantic search)</span></label>
            <input type="text" id="f-embed" value="${esc(s.embed_model)}" placeholder="${cur === "openai" ? "text-embedding-3-small" : "e.g. text-embedding-nomic-embed-text-v1.5"}"></div>` : ""}`}
      </div>` : ""}
      ${cur !== "builtin" ? `<div class="row">
        <button class="btn" id="save">Save</button>
        ${cur !== "off" ? `<button class="btn ghost" id="test">Test connection</button>` : ""}
      </div>
      <div id="test-out"></div>` : ""}
    </div>
    ${cur !== "off" ? `<div class="card">
      <div class="row" style="margin:0">
        <div class="grow"><b>Have AI clean up my dumps</b>
          <div class="small muted">Tidies each dump into a readable, journal-style entry (paragraphs, grammar, order) before
            it's sorted. Turn off to keep your exact words as the transcript — dumps also process a little faster.</div></div>
        <label class="sw"><input type="checkbox" id="cleanup-on" ${s.cleanup_enabled !== false ? "checked" : ""}><i></i></label>
      </div></div>` : ""}
    ${cur !== "off" ? `<div id="followup-setting"></div>` : ""}
    ${on ? `<div class="sec">Extraction types</div>
    <p class="small muted" style="margin-bottom:10px">What the AI looks for in every dump. Add your own, rename, recolor; built-ins can't be removed.</p>
    <div class="card" id="types-editor"></div>` : ""}`;
  if (on) paintTypesEditor($("#types-editor", body));
  mountFollowupSetting($("#followup-setting", body));
  if ($("#cleanup-on", body)) $("#cleanup-on", body).onchange = async (e) => {
    const want = e.target.checked;
    try {
      Object.assign(s, await api.put("/settings", { cleanup_enabled: want }));
      toast(want ? "The AI will clean up new dumps" : "New dumps keep your exact words");
    } catch (err) { e.target.checked = !want; toast("Couldn't save: " + err.message, true); }
  };
  $$(".provider", body).forEach((b) => b.onclick = async () => {
    clearPoll();
    s.provider = b.dataset.p;
    const d = s.defaults[s.provider] || {};
    s.base_url = d.base_url || ""; s.model = d.model || ""; s.embed_model = d.embed_model || "";
    try { Object.assign(s, await api.put("/settings", { provider: s.provider })); await refreshStatus(); }
    catch (e) { toast("Couldn't switch provider: " + e.message, true); }
    sectionAI(box, s);
  });
  const gather = () => ({
    provider: s.provider,
    api_key: $("#f-key", body)?.value ?? s.api_key,
    base_url: $("#f-url", body)?.value ?? s.base_url,
    model: $("#f-model", body)?.value ?? s.model,
    embed_model: $("#f-embed", body)?.value ?? s.embed_model,
  });
  if ($("#save", body)) $("#save", body).onclick = async () => {
    try { Object.assign(s, await api.put("/settings", gather())); await refreshStatus(); $("#test-out", body).innerHTML = `<div class="test-result ok">Saved.</div>`; }
    catch (e) { $("#test-out", body).innerHTML = `<div class="test-result bad">${esc(e.message)}</div>`; }
  };
  if ($("#test", body)) $("#test", body).onclick = async () => {
    $("#test-out", body).innerHTML = `<div class="test-result"><span class="spin"></span> Testing…</div>`;
    try {
      Object.assign(s, await api.put("/settings", gather()));
      await refreshStatus();
      const r = await api.post("/settings/test");
      $("#test-out", body).innerHTML = `<div class="test-result ${r.ok ? "ok" : "bad"}">${esc(r.message)}</div>`;
    } catch (e) { $("#test-out", body).innerHTML = `<div class="test-result bad">${esc(e.message)}</div>`; }
  };
  if ($("#f-list", body)) $("#f-list", body).onclick = async () => {
    await api.put("/settings", gather());
    try {
      const { models } = await api.get("/models");
      const pick = prompt("Available models:\n\n" + models.join("\n") + "\n\nCopy one into the model field.", $("#f-model", body).value);
      if (pick) $("#f-model", body).value = pick.trim();
    } catch (e) { toast("Could not list models: " + e.message, true); }
  };
  if (cur === "gemini") {
    const msg = $("#g-msg", body);
    const fill = async (probe) => {
      const k = $("#f-key", body).value.trim();
      if (!k) { msg.textContent = "Enter your API key first."; return; }
      msg.className = "small muted";
      msg.innerHTML = `<span class="spin"></span> ${probe ? "Checking which free models answer for your key…" : "Asking Google…"}`;
      try {
        const r = await geminiSetup(k, probe);
        const m = $("#f-model", body), e = $("#f-embed", body);
        const wantM = probe && r.model ? r.model : m.value, wantE = probe && r.embed_model ? r.embed_model : e.value;
        m.innerHTML = modelOptions(r.chat_models, wantM);
        e.innerHTML = modelOptions(r.embed_models, wantE);
        msg.className = "small " + (probe && !r.model ? "bad" : "muted");
        msg.textContent = probe ? autoPickNote(r) + " Press Save to keep it." : `${r.chat_models.length} chat and ${r.embed_models.length} search models available.`;
      } catch (err) { msg.className = "small bad"; msg.textContent = err.message; }
    };
    $("#g-refresh", body).onclick = () => fill(false);
    $("#g-best", body).onclick = () => fill(true);
    $("#f-key", body).onchange = () => fill(false);
    if (s.api_key) fill(false);
  }
  if (cur === "builtin") paintEnginePanel();
}

// ── Voice ────────────────────────────────────────────────────────────────────

function sectionVoice(box, s) {
  const { body } = head(box, "voice", "Voice", false, () => sectionVoice(box, s));
  body.innerHTML = `
    <div class="card">
      <div class="field"><label>Voice model (local Whisper — audio never leaves this machine)</label>
        <select id="f-whisper">${["tiny", "base", "small"].map((w) => `<option ${w === s.whisper_model ? "selected" : ""}>${w}</option>`).join("")}</select></div>
      <p class="small muted">tiny is fastest, small is most accurate. The model downloads once on first use.</p>
      <div class="row"><button class="btn" id="save">Save</button><span class="small muted" id="voice-msg"></span></div>
    </div>`;
  $("#save", body).onclick = async () => {
    try { Object.assign(s, await api.put("/settings", { whisper_model: $("#f-whisper", body).value })); $("#voice-msg", body).textContent = "Saved."; }
    catch (e) { toast(e.message, true); }
  };
}

// ── Data ─────────────────────────────────────────────────────────────────────

function sectionData(box, s) {
  const { body } = head(box, "data", "Data", false, () => sectionData(box, s));
  body.innerHTML = `<div class="center"><span class="spin"></span></div>`;
  paintData(body);
}

async function paintData(body) {
  let v = null;
  try { v = await api.get("/vault"); } catch (e) { body.innerHTML = `<div class="center">Couldn't read vault info: ${esc(e.message)}</div>`; return; }
  const mb = (v.size_bytes / 1048576).toFixed(1);
  const autostartOn = await isAutostartEnabled();
  const quitOnClose = await getQuitOnClose();
  const quickOn = await getQuickCapture();
  body.innerHTML = `
    <div class="card">
      <h2>Vault</h2>
      <div class="field"><label>Your dumps, items and settings live in</label><div class="ro">${esc(v.db_path)}</div></div>
      <p class="small muted">${mb} MB · ${v.custom ? "custom location" : "default location"}. Downloaded AI models stay in <code>${esc(v.default_dir)}</code> and are not part of the vault.</p>
      <div class="row" style="margin:12px 0 0">
        <button class="btn ghost small" id="reveal">${native ? "Reveal in Explorer" : "Copy path"}</button>
        <button class="btn ghost small" id="vault-move">Move vault…</button>
        ${v.custom ? `<button class="btn ghost small" id="vault-reset">Use default location</button>` : ""}
      </div>
    </div>
    <div class="card">
      <h2>Backup</h2>
      <p class="small muted" style="margin-bottom:12px">One zip file with everything. Keep it somewhere safe; restore it here on any PC.</p>
      <div class="row" style="margin:0">
        <a class="btn small" href="/api/backup" download>Download backup</a>
        <label class="btn ghost small">Restore from backup… <input type="file" id="restore-file" accept=".zip,application/zip" hidden></label>
        <span class="small muted" id="data-msg"></span>
      </div>
      <p class="small muted" style="margin:14px 0 8px">Portable export: every dump, item, habit and setting in one JSON file you can import into any vault (importing twice never duplicates anything).</p>
      <div class="row" style="margin:0">
        <a class="btn ghost small" href="/api/data/export.json" download>Export JSON</a>
        <a class="btn ghost small" href="/api/data/export.md" download>Export Markdown</a>
        <label class="btn ghost small">Import JSON… <input type="file" id="import-json" accept=".json,application/json" hidden></label>
      </div>
    </div>
    <div class="card">
      <h2>Capture from my phone</h2>
      <div id="phone-panel"><span class="spin"></span></div>
    </div>
    <div class="card">
      <h2>Automatic backups</h2>
      <div id="autobackup"><span class="spin"></span></div>
    </div>
    <div class="card">
      <h2>Search index</h2>
      <div id="index-panel"><span class="spin"></span></div>
    </div>
    <div class="card">
      <h2>Duplicate detection</h2>
      <div id="dupes-panel"><span class="spin"></span></div>
    </div>
    <div class="card">
      <h2>Re-process dumps</h2>
      <div id="reprocess-panel"><span class="spin"></span></div>
    </div>
    <div class="card">
      <h2>Markdown export &amp; import</h2>
      <p class="small muted" style="margin-bottom:12px">Every dump as an Obsidian-compatible <code>.md</code> file — frontmatter, items as a task list, concepts and people as <code>[[wikilinks]]</code>. Import a folder of notes the same way; each file becomes a dump and goes through the pipeline.</p>
      <div class="row" style="margin:0">
        <a class="btn small" id="md-export" href="/api/export/markdown.zip?wikilinks=1" download>Export all as markdown</a>
        <label class="sw" title="Render concepts/people as [[wikilinks]]"><input type="checkbox" id="md-wiki" checked><i></i> wikilinks</label>
        <label class="btn ghost small">Import markdown files… <input type="file" id="md-import" accept=".md,.txt,text/markdown,text/plain" multiple hidden></label>
        <span class="small muted" id="md-msg"></span>
      </div>
    </div>
    <div class="card">
      <h2>Import pre-processed dumps</h2>
      <div id="dumpimport-panel"></div>
    </div>
    <div class="card">
      <h2>Obsidian mirror</h2>
      <p class="small muted" style="margin-bottom:10px">Keeps a folder in your Obsidian vault up to date, one note per dump (one-way: edits made in Obsidian get overwritten). Trashed dumps move to <code>_trash</code>. Files BrainDump didn't create are never touched.</p>
      <div id="obs-panel"><span class="spin"></span></div>
    </div>
    <div class="card">
      <h2>Vaults</h2>
      <p class="small muted" style="margin-bottom:10px">Keep separate vaults (Work, Personal…) and switch between them. A vault in a Dropbox/OneDrive/Drive folder syncs by itself.</p>
      <div id="vault-list"></div>
      <div class="row" style="margin:10px 0 0">
        <input type="text" id="pv-name" placeholder="Name" style="width:140px">
        <button class="btn ghost small" id="pv-create">Create new…</button>
        <button class="btn ghost small" id="pv-add">Add existing…</button>
        <span class="small muted" id="pv-msg"></span>
      </div>
    </div>
    <div class="card">
      <h2>Git mirror</h2>
      <p class="small muted" style="margin-bottom:10px">Point at a folder that is a git repository you own. "Sync now" writes every dump as markdown plus a backup zip into it, commits, and pushes — readable version history for free.</p>
      <div id="git-panel"><span class="spin"></span></div>
    </div>
    <div class="card">
      <h2>App lock</h2>
      <p class="small muted" style="margin-bottom:12px">${state.status.lock_set
        ? "A passphrase is set. The app locks at launch and after 10 minutes idle. There is no recovery if you forget it."
        : "Optional. Ask for a passphrase at launch and after 10 minutes idle — handy if Therapy conversations get personal. No recovery if you forget it."}</p>
      <div class="row" style="margin:0;gap:8px">
        ${state.status.lock_set ? `
          <input type="password" id="lk-cur" placeholder="Current passphrase" style="width:170px">
          <input type="password" id="lk-new" placeholder="New passphrase" style="width:170px">
          <button class="btn ghost small" id="lk-change">Change</button>
          <button class="btn danger small" id="lk-remove">Remove lock</button>
          <button class="btn ghost small" id="lk-now">Lock now</button>`
        : `<input type="password" id="lk-new" placeholder="Choose a passphrase (4+ chars)" style="width:240px">
          <button class="btn small" id="lk-set">Set passphrase</button>`}
        <span class="small muted" id="lk-msg"></span>
      </div>
    </div>
    ${native ? `<div class="card">
      <h2>Startup, tray &amp; notifications</h2>
      <label class="sw" style="font-size:13.5px;color:var(--text);margin-bottom:10px"><input type="checkbox" id="startup-on" ${autostartOn ? "checked" : ""}><i></i> Open BrainDump Lite when my computer starts</label>
      <label class="sw" style="font-size:13.5px;color:var(--text);margin-bottom:10px"><input type="checkbox" id="quick-capture-on" ${quickOn ? "checked" : ""}><i></i> <span><kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Space</kbd> opens a quick-capture box from anywhere, even when the window is hidden</span></label>
      <label class="sw" style="font-size:13.5px;color:var(--text);margin-bottom:10px"><input type="checkbox" id="quit-on-close" ${quitOnClose ? "checked" : ""}><i></i> Quit when I close the window (instead of staying in the tray)</label>
      <label class="sw" style="font-size:13.5px;color:var(--text)"><input type="checkbox" id="streak-notify-on" ${streakNotifyOn() ? "checked" : ""}><i></i> Remind me about today's dump / streak, every couple hours</label>
    </div>` : ""}`;
  const msg = (m, bad) => { const el = $("#data-msg", body); el.textContent = m; el.className = "small " + (bad ? "bad" : "muted"); };
  $("#reveal", body).onclick = async () => {
    if (native) { try { await native.opener.revealItemInDir(v.db_path); } catch (e) { toast("Couldn't open Explorer: " + (e.message || e), true); } }
    else { try { await navigator.clipboard.writeText(v.db_path); toast("Path copied"); } catch { toast(v.db_path); } }
  };
  $("#vault-move", body).onclick = async () => {
    let folder = null;
    if (native && native.dialog) {
      try { folder = await native.dialog.open({ directory: true, multiple: false, title: "Choose the new vault folder" }); }
      catch (e) { toast("Couldn't open the folder picker: " + (e.message || e), true); return; }
    } else {
      folder = prompt("Folder to move the vault into (it will be created if needed):", v.dir);
    }
    if (!folder) return;
    try {
      const info = await api.post("/vault/move", { path: folder });
      toast("Vault moved to " + info.dir);
      await refreshStatus();
      paintData(body);
    } catch (e) { toast(e.message, true); }
  };
  if ($("#vault-reset", body)) $("#vault-reset", body).onclick = async () => {
    if (!confirm("Switch back to the default vault location? The copy in the custom folder stays where it is.")) return;
    try { await api.post("/vault/reset"); await refreshStatus(); paintData(body); } catch (e) { toast(e.message, true); }
  };
  // markdown export / import
  $("#md-wiki", body).onchange = (e) => { $("#md-export", body).href = "/api/export/markdown.zip?wikilinks=" + (e.target.checked ? 1 : 0); };
  $("#md-export", body).onclick = async (e) => {  // native: pick where the zip goes; browser: normal download
    e.preventDefault();
    try {
      const path = await saveAs({ defaultName: "braindump-markdown.zip", ext: "zip", label: "Markdown export (zip)", endpoint: "/export/markdown/save",
        body: { wikilinks: $("#md-wiki", body).checked }, downloadUrl: e.currentTarget.href });
      if (path) toast("Saved to " + path);
    } catch (err) { toast("Couldn't save: " + (err.message || err), true); }
  };
  $("#md-import", body).onchange = async (e) => {
    const files = [...e.target.files]; if (!files.length) return;
    const fd = new FormData(); files.forEach((f) => fd.append("files", f));
    const m = (t, bad) => { const el = $("#md-msg", body); el.textContent = t; el.className = "small " + (bad ? "bad" : "muted"); };
    m(`Importing ${files.length} file${files.length === 1 ? "" : "s"}…`);
    try {
      const r = await api.post("/import/markdown", fd);
      m(`Imported ${r.imported}, skipped ${r.skipped}. Processing in the background — watch History.`);
    } catch (err) { m(err.message, true); }
    e.target.value = "";
  };
  $("#import-json", body).onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    msg("Importing…");
    try { const r = await api.post("/data/import", fd); msg(`Imported ${r.added} new rows; everything already in the vault was left alone.`); }
    catch (err) { msg(err.message, true); }
    e.target.value = "";
  };
  paintVaults(body);
  paintGit(body);
  paintObsidian(body);
  paintAutoBackup($("#autobackup", body));
  paintPhone($("#phone-panel", body));
  paintIndex($("#index-panel", body));
  mountDupeSettings($("#dupes-panel", body));
  paintPipeline($("#reprocess-panel", body));
  mountDumpImport($("#dumpimport-panel", body));
  if ($("#quick-capture-on", body)) $("#quick-capture-on", body).onchange = async (e) => {
    const err = await setQuickCapture(e.target.checked);
    if (err) { toast(err, true); e.target.checked = !e.target.checked; }
    else toast(e.target.checked ? "Quick capture is on - press Ctrl+Shift+Space anywhere" : "Quick capture hotkey is off");
  };
  const lkmsg = (m, bad) => { const el = $("#lk-msg", body); el.textContent = m; el.className = "small " + (bad ? "bad" : "muted"); };
  if ($("#lk-set", body)) $("#lk-set", body).onclick = async () => {
    try { await api.post("/lock/set", { passphrase: $("#lk-new", body).value }); await refreshStatus(); paintData(body); toast("App lock set"); }
    catch (e) { lkmsg(e.message, true); }
  };
  if ($("#lk-change", body)) $("#lk-change", body).onclick = async () => {
    try { await api.post("/lock/set", { passphrase: $("#lk-new", body).value, current: $("#lk-cur", body).value }); lkmsg("Passphrase changed."); $("#lk-cur", body).value = $("#lk-new", body).value = ""; }
    catch (e) { lkmsg(e.message, true); }
  };
  if ($("#lk-remove", body)) $("#lk-remove", body).onclick = async () => {
    try { await api.post("/lock/clear", { passphrase: $("#lk-cur", body).value }); await refreshStatus(); paintData(body); toast("App lock removed"); }
    catch (e) { lkmsg(e.message, true); }
  };
  if ($("#lk-now", body)) $("#lk-now", body).onclick = () => lockNow();
  if ($("#startup-on", body)) $("#startup-on", body).onchange = (e) => setAutostart(e.target.checked);
  if ($("#quit-on-close", body)) $("#quit-on-close", body).onchange = (e) => setQuitOnClose(e.target.checked);
  if ($("#streak-notify-on", body)) $("#streak-notify-on", body).onchange = async (e) => {
    setStreakNotify(e.target.checked);
    if (e.target.checked && native?.notification) {
      try { if (!(await native.notification.isPermissionGranted())) await native.notification.requestPermission(); } catch {}
    }
  };
  $("#restore-file", body).onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    if (!confirm(`Replace the current vault with "${f.name}"? Everything you have now is kept as a .bak file next to the vault.`)) { e.target.value = ""; return; }
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api.post("/restore", fd);
      msg(`Restored — ${r.dumps} dump${r.dumps === 1 ? "" : "s"}. Reloading…`);
      setTimeout(() => location.reload(), 900);
    } catch (err) { msg(err.message, true); }
    e.target.value = "";
  };
}

// ── Phone capture (Settings → Data) ──────────────────────────────────────────

async function paintPhone(box) {
  if (!box) return;
  let s;
  try { s = await api.get("/phone/status"); } catch (e) { box.innerHTML = `<div class="small bad">${esc(e.message)}</div>`; return; }
  box.innerHTML = `
    <label class="row"><input type="checkbox" id="ph-on" ${s.enabled ? "checked" : ""}> <span>Let my phone add dumps over Wi-Fi</span></label>
    <p class="small muted" style="margin:8px 0">Off by default and off again after every restart. Only a minimal capture page is shared: your phone can add dumps but never read anything. It uses plain HTTP, so only turn it on at home or on a Wi-Fi network you trust.</p>
    ${s.enabled && s.qr_svg ? `<div style="max-width:200px;margin:8px 0;background:#fff;border-radius:8px">${s.qr_svg}</div>
      <p class="small" style="margin:0 0 8px;word-break:break-all"><code>${esc(s.url)}</code></p>
      <button class="btn ghost small" id="ph-rot">New link (invalidates the old QR code)</button>` : ""}
    ${s.enabled && !s.qr_svg ? `<p class="small bad">Couldn't find this computer's Wi-Fi address. Are you connected to a network?</p>` : ""}`;
  $("#ph-on", box).onchange = async (e) => { try { await api.put("/phone/enable", { enabled: e.target.checked }); } catch (err) { toast(err.message, true); } paintPhone(box); };
  const rot = $("#ph-rot", box);
  if (rot) rot.onclick = async () => { try { await api.post("/phone/rotate"); toast("New link created"); } catch (err) { toast(err.message, true); } paintPhone(box); };
}

// ── Automatic backups (Settings → Data) ──────────────────────────────────────

async function paintAutoBackup(box) {
  if (!box) return;
  let s;
  try { s = await api.get("/autobackup"); } catch (e) { box.innerHTML = `<div class="small bad">${esc(e.message)}</div>`; return; }
  const last = s.backups[0];
  box.innerHTML = `
    <p class="small muted" style="margin-bottom:10px">A copy of your whole vault, saved automatically about once a day, keeping the newest few. It's your safety net if the vault file is ever damaged.</p>
    <label class="sw" style="font-size:13.5px;color:var(--text);margin-bottom:10px"><input type="checkbox" id="ab-on" ${s.enabled ? "checked" : ""}><i></i> Back up automatically</label>
    <div class="field"><label>Backup folder <span class="muted">(blank = the default below)</span></label>
      <input type="text" id="ab-dir" value="${esc(s.dir)}" placeholder="${esc(s.folder)}" spellcheck="false"></div>
    <div class="row" style="margin:8px 0 0">
      <label class="small muted">Keep the newest <input type="number" id="ab-keep" min="1" max="60" value="${s.keep}" style="width:64px"> copies</label>
      <button class="btn ghost small" id="ab-save">Save</button>
      <button class="btn small" id="ab-now">Back up now</button>
      <span class="small muted" id="ab-msg"></span>
    </div>
    ${s.last_error ? `<p class="small bad" style="margin:10px 0 0">Last backup failed${s.last_error_at ? ` (${esc(relTime(s.last_error_at))})` : ""}: ${esc(s.last_error)}</p>` : ""}
    ${s.folder_error ? `<p class="small bad" style="margin:10px 0 0">Can't use the backup folder: ${esc(s.folder_error)}</p>` : ""}
    <p class="small muted" style="margin:10px 0 0">${last ? `Latest: <b>${esc(last.name)}</b> · ${last.size_mb} MB · ${esc(relTime(last.at))}` : "No backups yet."} · ${s.count} kept in <code>${esc(s.folder)}</code>.</p>
    ${s.backups.length ? `<details style="margin-top:8px"><summary class="small muted">Restore one of these…</summary>
      ${s.backups.map((b) => `<div class="row" style="margin:6px 0"><span class="small">${esc(b.name)} · ${b.size_mb} MB · ${esc(relTime(b.at))}</span><button class="btn ghost small" data-restore="${esc(b.name)}">Restore</button></div>`).join("")}
      <p class="small muted">Restoring first saves your current vault as a <code>braindump-prerestore-…</code> copy in the same folder.</p></details>` : ""}`;
  const msg = (m, bad) => { const el = $("#ab-msg", box); el.textContent = m; el.className = "small " + (bad ? "bad" : "muted"); };
  $("#ab-on", box).onchange = async (e) => { try { await api.put("/autobackup", { enabled: e.target.checked }); msg(e.target.checked ? "Automatic backups on" : "Automatic backups off"); } catch (err) { msg(err.message, true); } };
  $("#ab-save", box).onclick = async () => {
    try { await api.put("/autobackup", { dir: $("#ab-dir", box).value, keep: +$("#ab-keep", box).value || 7 }); toast("Backup settings saved"); paintAutoBackup(box); }
    catch (err) { msg(err.message, true); }
  };
  box.querySelectorAll("[data-restore]").forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm(`Replace your current vault with ${btn.dataset.restore}? Your current vault is saved as a pre-restore copy first.`)) return;
      try { const r = await api.post("/autobackup/restore", { name: btn.dataset.restore }); toast(`Restored (${r.dumps} dumps). Previous vault saved as ${r.pre_restore_copy}`); setTimeout(() => location.reload(), 1500); }
      catch (err) { msg(err.message, true); }
    };
  });
  $("#ab-now", box).onclick = async () => {
    $("#ab-now", box).disabled = true; msg("Backing up…");
    try { const r = await api.post("/autobackup/run"); toast(`Backed up (${r.size_mb} MB)`); paintAutoBackup(box); }
    catch (err) { msg(err.message, true); $("#ab-now", box).disabled = false; }
  };
}

// ── Search index: rebuild missing embeddings ─────────────────────────────────

let indexTimer = null;
async function paintIndex(box) {
  clearTimeout(indexTimer);
  if (!box || !box.isConnected) return;
  let s;
  try { s = await api.get("/embeddings/status"); } catch (e) { box.innerHTML = `<div class="small bad">${esc(e.message)}</div>`; return; }
  const total = s.running ? s.total : 0;
  box.innerHTML = `
    <p class="small muted" style="margin-bottom:10px">Meaning-based search needs each dump to be indexed by an AI model. Dumps captured while no AI was on, or imported from elsewhere, are skipped until you rebuild.</p>
    <div class="row" style="margin:0">
      <button class="btn small" id="ix-go" ${s.running || !s.missing || !s.available ? "disabled" : ""}>${s.running ? "Rebuilding…" : "Rebuild search index"}</button>
      <span class="small muted" id="ix-msg">${s.running ? `${s.done} of ${total} done${s.failed ? ` · ${s.failed} failed` : ""}`
        : !s.available ? "Turn on an AI model first (Settings → AI)."
        : s.missing ? `${s.missing} of ${s.total_dumps} dump${s.total_dumps === 1 ? "" : "s"} aren't indexed yet.`
        : `All ${s.total_dumps} dump${s.total_dumps === 1 ? " is" : "s are"} indexed. ✓`}</span>
    </div>
    ${s.running ? `<div class="progress" style="margin-top:8px"><i style="width:${total ? Math.round(100 * (s.done + s.failed) / total) : 0}%"></i></div>` : ""}
    ${!s.running && s.error ? `<div class="small bad" style="margin-top:6px">${esc(s.error)}</div>` : ""}`;
  $("#ix-go", box).onclick = async () => {
    try { await api.post("/embeddings/rebuild"); } catch (e) { toast(e.message, true); }
    paintIndex(box);
  };
  if (s.running) indexTimer = setTimeout(() => paintIndex(box), 1000);
}

// ── About ────────────────────────────────────────────────────────────────────

function sectionAbout(box, s) {
  const { body } = head(box, "about", "About", false, () => sectionAbout(box, s));
  body.innerHTML = `
    <div class="card">
      <p class="small" style="margin-bottom:12px">BrainDump Lite <b>v${esc(state.status.version || "?")}</b> · ${native ? "native app" : "browser mode"}</p>
      <div class="row" style="margin:0">
        <button class="btn ghost" id="about-whatsnew">What's new</button>
        <button class="btn ghost" id="about-tutorial">Replay tutorial</button>
        ${native ? `<button class="btn ghost" id="about-update">Check for updates</button>` : ""}
        <button class="btn ghost" id="about-diag" title="Copies versions, GPU, model and engine status - never your dumps or keys.">Copy diagnostics</button>
      </div>
    </div>`;
  $("#about-diag", body).onclick = async () => {
    try { const d = await api.get("/diagnostics"); await navigator.clipboard.writeText(d.text); toast("Diagnostics copied"); }
    catch (e) { toast("Couldn't copy diagnostics: " + (e.message || e), true); }
  };
  $("#about-whatsnew", body).onclick = () => showWhatsNew(state.status.version);
  $("#about-tutorial", body).onclick = () => replayTutorial();
  if ($("#about-update", body)) $("#about-update", body).onclick = () => checkForUpdates({ silent: false });
}

// ── Built-in AI engine panel (inside Settings) ───────────────────────────────

const ENGINE_PHASES = {
  queued: "Starting setup…",
  engine: "Downloading AI engine",
  model: "Downloading model",
  embed: "Downloading semantic-search model",
  starting: "Loading model into memory…",
};
let enginePrevPhase = null;
let dlSample = null;   // {t, mb, speed}: previous poll, to turn "MB done" into MB/s and a time-left estimate

// "12.4 MB/s · about 3 min left" from successive progress polls (smoothed so it doesn't jitter).
function downloadRate(setup) {
  const now = Date.now(), mb = setup.done_mb || 0;
  if (!setup.total_mb || !["engine", "model", "embed"].includes(setup.phase)) { dlSample = null; return ""; }
  if (setup.speed_mbps) {  // the backend measures this between chunks - more accurate than polling
    const s = setup.speed_mbps, secs = setup.eta_s ?? (setup.total_mb - mb) / s;
    const left = secs < 90 ? `${Math.max(5, Math.round(secs / 5) * 5)} sec` : secs < 5400 ? `${Math.round(secs / 60)} min` : `${(secs / 3600).toFixed(1)} h`;
    return ` · ${s >= 10 ? Math.round(s) : s.toFixed(1)} MB/s · about ${left} left`;
  }
  let speed = dlSample?.speed || 0;
  if (dlSample && mb >= dlSample.mb && now > dlSample.t) {
    const inst = (mb - dlSample.mb) / ((now - dlSample.t) / 1000);
    if (mb > dlSample.mb) speed = speed ? speed * 0.7 + inst * 0.3 : inst;
  }
  dlSample = { t: now, mb, speed };
  if (speed < 0.05) return "";
  const secs = (setup.total_mb - mb) / speed;
  const left = secs < 90 ? `${Math.max(5, Math.round(secs / 5) * 5)} sec` : secs < 5400 ? `${Math.round(secs / 60)} min` : `${(secs / 3600).toFixed(1)} h`;
  return ` · ${speed >= 10 ? Math.round(speed) : speed.toFixed(1)} MB/s · about ${left} left`;
}
const browseState = { q: "", vram: 0, limit: 6 };   // limit: how many models are listed until "Show more"
const MODEL_PAGE = 6;

export async function paintEnginePanel() {
  const box = $("#engine-panel");
  if (!box) return;  // user navigated away — route() clears the poll timer
  let es;
  try { es = await api.get("/engine/status"); }
  catch (e) { box.innerHTML = `<div class="test-result bad">Engine status failed: ${esc(e.message)}</div>`; return; }

  const ph = es.setup.phase;
  const busy = !!ENGINE_PHASES[ph];
  const mdDirs = await loadModelDirs();
  const vramGb = es.gpu.vram_mb ? Math.round(es.gpu.vram_mb / 1024) : 0;
  const gpuLine = es.gpu.name
    ? `🎮 ${esc(es.gpu.name)} — about ${vramGb} GB VRAM. Models it can't fit run on the CPU instead (slower).`
    : `🎮 No GPU detected — models will run on the CPU. Slower, but it works.`;

  const q = (browseState.q || "").toLowerCase();
  // Same headroom rule the backend uses for its recommendation (Windows itself holds some VRAM).
  const fitsGpu = (m) => es.gpu.vram_mb >= m.vram_gb * 1024 - 600;
  const shown = es.models.filter((m) => (!browseState.vram || m.vram_gb <= browseState.vram) &&
    (!q || [m.label, m.blurb, m.family, m.license].some((s) => (s || "").toLowerCase().includes(q)) || (m.tags || []).some((t) => t.includes(q))))
    .sort((a, b) => a.vram_gb - b.vram_gb);  // stable: catalog order breaks ties within a tier
  const progressHtml = busy ? (() => {
    const pct = es.setup.pct;
    const mb = es.setup.total_mb ? ` — ${es.setup.done_mb} / ${es.setup.total_mb} MB` : "";
    const canCancel = ["queued", "engine", "model", "embed"].includes(ph);
    return `<div class="engine-progress">
      <div class="small">${ENGINE_PHASES[ph]}${es.setup.message ? ": " + esc(es.setup.message) : ""}${mb}${downloadRate(es.setup)}</div>
      <div class="progress ${pct == null ? "indet" : ""}"><i style="width:${pct == null ? 40 : pct}%"></i></div>
      <div class="row" style="margin:6px 0 0;gap:10px"><span class="small muted grow">You can keep using the app — this runs in the background.</span>
        ${canCancel ? `<button class="btn ghost small" data-pause title="Pause. What's already downloaded is kept, and Resume continues from there.">Pause</button>
        <button class="btn ghost small" data-cancel title="Stop and discard the partial download.">Cancel</button>` : ""}</div>
    </div>`;
  })() : "";
  // List a page at a time; the model being downloaded is always kept in view.
  const visible = shown.filter((m, i) => i < browseState.limit || m.id === es.setup.model_id);
  const rows = visible.map((m) => {
    const gb = (m.size_mb / 1024).toFixed(1);
    const specs = [
      m.params && `${m.params}${m.arch === "moe" ? " · mixture-of-experts" : ""}`,
      m.quant, `${gb} GB download`, `needs ~${m.vram_gb} GB VRAM`,
      m.ram_gb && `${m.ram_gb} GB RAM if run on the CPU`,
      m.context_k && `${m.context_k}K native context`, m.license,
    ].filter(Boolean).map(esc).join(" · ");
    const spill = es.gpu.vram_mb && !fitsGpu(m)
      ? `<div class="small model-warn">Bigger than your GPU's memory — it will split between GPU and RAM and run slower.</div>` : "";
    const caveats = (m.caveats || []).length
      ? `<ul class="small muted model-caveats">${m.caveats.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : "";
    let btn;
    const mine = busy && es.setup.model_id === m.id;  // this row owns the running download
    if (m.active && es.server.running && !busy) btn = `<button class="btn ghost small" disabled>Running ✓</button>`;
    else if (m.downloaded) btn = `<button class="btn ghost small" data-em="${m.id}" ${busy ? "disabled" : ""}>${m.active ? "Start" : "Use this"}</button>`;
    else btn = `<button class="btn small" data-em="${m.id}" ${busy ? "disabled" : ""}>${mine ? "Downloading…" : `Get · ${gb} GB`}</button>`;
    return `
      <div class="engine-model ${m.active ? "active" : ""}">
        <div class="grow">
          <b>${esc(m.label)}</b>
          ${m.recommended ? `<span class="chip due">⭐ recommended for this PC</span>` : ""}
          ${m.downloaded ? `<span class="chip">downloaded</span>` : ""}
          ${(m.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join("")}
          <div class="small muted">${esc(m.blurb)}</div>
          <div class="small muted model-specs">${specs}</div>
          ${spill}${caveats}
          ${mine ? progressHtml : ""}
        </div>
        ${btn}
        ${m.downloaded ? `<button class="iconbtn no" title="Delete downloaded file" data-del="${m.id}" ${busy ? "disabled" : ""}>🗑</button>` : ""}
      </div>`;
  }).join("");

  let foot = "";
  // Progress sits under its model's row; fall back to the footer if that row is filtered out.
  if (busy) {
    if (!visible.some((m) => m.id === es.setup.model_id)) foot = progressHtml;
  } else if (ph === "paused") {
    dlSample = null;
    foot = `<div class="row" style="margin:10px 0 0;gap:10px"><span class="small muted grow">${esc(es.setup.message)} (${es.setup.done_mb} / ${es.setup.total_mb} MB)</span>
      <button class="btn small" data-resume>Resume</button><button class="btn ghost small" data-cancel>Cancel</button></div>`;
  } else if (ph === "cancelled") {
    dlSample = null;
    foot = `<div class="small muted" style="margin-top:10px">${esc(es.setup.message)}</div>`;
  } else if (ph === "error") {
    foot = `<div class="test-result bad">Setup failed: ${esc(es.setup.message)}<br>Press a model button to retry — downloads resume where they left off.</div>`;
  }

  box.innerHTML = `
    <div class="small muted" style="margin-bottom:8px">${gpuLine}</div>
    <div class="row browse" style="margin:0 0 8px">
      <input type="text" id="mb-q" class="grow" placeholder="Search models…" value="${esc(browseState.q || "")}" style="padding:6px 10px;font-size:12.5px">
      ${[0, 4, 6, 8, 12, 16, 24].map((v) => `<button class="chip ${browseState.vram === v ? "on" : ""}" data-vram="${v}">${v ? "≤ " + v + " GB" : "Any VRAM"}</button>`).join("")}
      <button class="btn ghost small" id="mb-refresh" title="Fetch the latest curated list">↻ Check for new models</button>
    </div>
    ${rows || `<div class="small muted" style="padding:8px 0">No models match.</div>`}
    ${shown.length > visible.length ? `<div class="row" style="margin:8px 0 0"><button class="btn ghost small" id="mb-more">Show ${Math.min(MODEL_PAGE, shown.length - visible.length)} more (${shown.length - visible.length} left)</button></div>` : ""}
    ${foot}
    ${modelDirsHtml(es, mdDirs, busy)}
    <p class="small muted" style="margin:12px 0 0">One-time download per model; it's saved for next time. A tiny semantic-search model (~0.15 GB) is included automatically.</p>
    <p class="small muted" style="margin:6px 0 0">VRAM and RAM figures are estimates for full GPU offload or a CPU-only run. Every model runs with an 8K context here, whatever its native window. Only models that answer directly are listed; ones that think out loud first would burn the response budget.</p>`;

  wireModelDirs(box, paintEnginePanel);
  const qEl = $("#mb-q", box);
  qEl.oninput = () => { browseState.q = qEl.value; browseState.limit = MODEL_PAGE; const pos = qEl.selectionStart; paintEnginePanel(); setTimeout(() => { const el = $("#mb-q"); if (el) { el.focus(); el.setSelectionRange(pos, pos); } }, 0); };
  $$("[data-vram]", box).forEach((b) => b.onclick = () => { browseState.vram = +b.dataset.vram; browseState.limit = MODEL_PAGE; paintEnginePanel(); });
  if ($("#mb-more", box)) $("#mb-more", box).onclick = () => { browseState.limit += MODEL_PAGE; paintEnginePanel(); };
  $("#mb-refresh", box).onclick = async () => {
    try { const c = await api.get("/catalog?refresh=1"); toast(`Catalog v${c.version} — ${c.chat_models.length} models`); paintEnginePanel(); }
    catch (e) { toast("Couldn't refresh the catalog: " + e.message, true); }
  };
  $$("[data-em]", box).forEach((b) => b.onclick = async () => {
    b.disabled = true;
    b.textContent = "Starting…";
    try { await api.post("/engine/setup", { model: b.dataset.em }); }
    catch (e) { toast(e.message, true); paintEnginePanel(); return; }
    paintEnginePanel();
  });
  $$("[data-cancel]", box).forEach((b) => b.onclick = async () => {
    b.disabled = true; b.textContent = "Cancelling…";
    try { await api.post("/engine/cancel"); } catch (e) { toast(e.message, true); }
    paintEnginePanel();
  });
  $$("[data-pause]", box).forEach((b) => b.onclick = async () => {
    b.disabled = true; b.textContent = "Pausing…";
    try { await api.post("/engine/pause"); } catch (e) { toast(e.message, true); }
    paintEnginePanel();
  });
  $$("[data-resume]", box).forEach((b) => b.onclick = async () => {
    b.disabled = true;
    try { await api.post("/engine/resume"); } catch (e) { toast(e.message, true); }
    paintEnginePanel();
  });
  $$("[data-del]", box).forEach((b) => b.onclick = async () => {
    const model = shown.find((m) => m.id === b.dataset.del);
    const warn = model?.active ? " It's the model in use — built-in AI will turn off until you pick another." : "";
    if (!confirm(`Delete this downloaded model file?${warn}`)) return;
    b.disabled = true;
    try { await api.del("/engine/models/" + b.dataset.del); }
    catch (e) { toast(e.message, true); }
    paintEnginePanel();
  });

  // Poll while setup runs; celebrate exactly once when it lands.
  const prev = enginePrevPhase;
  enginePrevPhase = ph;  // set BEFORE any await — overlapping paints must not re-toast
  if (busy) {
    if (!state.pollTimer) state.pollTimer = setInterval(paintEnginePanel, 1200);
  } else {
    if (state.pollTimer) { clearInterval(state.pollTimer); state.pollTimer = null; }
    if (ENGINE_PHASES[prev] && ph === "done") {
      toast("Built-in AI is ready 🎉");
      await refreshStatus();
    }
  }
}


// ── Extraction types editor (Settings → AI → Advanced) ───────────────────────

async function paintTypesEditor(box) {
  if (!box) return;
  await loadTypes();
  const hex = (c) => resolveHex(c, "#8b93a8");
  let base = [];
  try { base = (await api.get("/graph/types")).filter((t) => t.id === "person" || t.id === "concept"); } catch {}
  const BASE_RULE = { person: "Names of real people (first names, Mom, Dr. Kim) — not companies or places. Each becomes a node on the Brain map and an entry under Search → Browse.",
    concept: "Specific topics, projects and recurring themes. Each becomes a node on the Brain map and an entry under Search → Browse." };
  const baseRows = base.map((t) => `
    <div class="type-row" data-base="${t.id}">
      <span class="te-color" style="gap:4px"><input type="color" class="t-color" title="Color" value="${hex(t.color)}"><input type="text" class="t-hex" value="${hex(t.color)}" maxlength="7" spellcheck="false"></span>
      <span class="kind" style="--kc:${colorCss(t.color)}">${t.id === "person" ? "🧑" : "💡"} ${esc(t.label)}</span>
      <input class="t-label" value="${esc(t.label)}" placeholder="Label" maxlength="30">
      <div class="small muted grow">${BASE_RULE[t.id]}</div>
      <label class="sw" title="Always on"><input type="checkbox" checked disabled><i></i></label>
      <span class="small muted" style="width:52px;text-align:center">built-in</span>
    </div>`).join("");
  const rows = baseRows + state.types.map((t) => `
    <div class="type-row ${t.enabled ? "" : "off"}" data-id="${t.id}">
      <span class="te-color" style="gap:4px"><input type="color" class="t-color" title="Color" value="${hex(t.color)}"><input type="text" class="t-hex" value="${hex(t.color)}" maxlength="7" spellcheck="false"></span>
      <span class="kind" style="--kc:${colorCss(t.color)}">${t.icon ? t.icon + " " : ""}${esc(t.label)}</span>
      <input class="t-icon" value="${esc(t.icon)}" placeholder="icon" title="Emoji" maxlength="4">
      <input class="t-label" value="${esc(t.label)}" placeholder="Label" maxlength="30">
      <input class="t-hint grow" value="${esc(t.hint)}" placeholder="Rule shown to the model, e.g. 'a question the user wants answered'" maxlength="200">
      <label class="sw" title="${t.builtin ? "Built-in types are always on" : "Enabled"}"><input type="checkbox" class="t-on" ${t.enabled ? "checked" : ""} ${t.builtin ? "disabled" : ""}><i></i></label>
      ${t.builtin ? `<span class="small muted" style="width:52px;text-align:center">built-in</span>` : `<button class="iconbtn no t-del" title="Delete (its items become notes)">✕</button>`}
    </div>`).join("");
  box.innerHTML = `${rows}
    <div class="type-row add">
      <input class="t-new-label" placeholder="New type, e.g. Question" maxlength="30">
      <input class="t-new-hint grow" placeholder="How to recognise it (optional)" maxlength="200">
      <button class="btn small" id="t-add">Add type</button>
    </div>
    <div class="small muted" id="t-msg"></div>`;
  const msg = (m, bad) => { $("#t-msg", box).textContent = m; $("#t-msg", box).className = "small " + (bad ? "bad" : "muted"); };
  const save = async (row, fields) => {
    try { await api.put("/item-types/" + row.dataset.id, fields); await paintTypesEditor(box); }
    catch (e) { msg(e.message, true); }
  };
  $$(".type-row[data-base]", box).forEach((row) => {
    const colorEl = $(".t-color", row), hexEl = $(".t-hex", row);
    const saveBase = async (fields) => {
      try { await api.put("/graph/types/" + row.dataset.base, fields); await paintTypesEditor(box); }
      catch (e) { msg(e.message, true); }
    };
    colorEl.oninput = () => { hexEl.value = colorEl.value; };
    colorEl.onchange = () => saveBase({ color: colorEl.value });
    hexEl.onchange = () => {
      const v = hexEl.value.trim().startsWith("#") ? hexEl.value.trim() : "#" + hexEl.value.trim();
      if (!/^#[0-9a-f]{6}$/i.test(v)) { msg("Color must be #rrggbb.", true); return; }
      saveBase({ color: v });
    };
    $(".t-label", row).onchange = (e) => saveBase({ label: e.target.value });
  });
  $$(".type-row[data-id]", box).forEach((row) => {
    const colorEl = $(".t-color", row), hexEl = $(".t-hex", row);
    colorEl.oninput = () => { hexEl.value = colorEl.value; };
    colorEl.onchange = () => save(row, { color: colorEl.value });
    hexEl.onchange = () => {
      const v = hexEl.value.trim().startsWith("#") ? hexEl.value.trim() : "#" + hexEl.value.trim();
      if (!/^#[0-9a-f]{6}$/i.test(v)) { msg("Color must be #rrggbb.", true); return; }
      colorEl.value = v;
      save(row, { color: v });
    };
    $(".t-on", row).onchange = (e) => save(row, { enabled: e.target.checked });
    for (const [cls, key] of [[".t-icon", "icon"], [".t-label", "label"], [".t-hint", "hint"]]) {
      const inp = $(cls, row);
      inp.onchange = () => save(row, { [key]: inp.value });
      inp.onkeydown = (e) => { if (e.key === "Enter") inp.blur(); };
    }
    const del = $(".t-del", row);
    if (del) del.onclick = async () => {
      if (!confirm(`Delete this type? Existing items of this type become notes.`)) return;
      try { await api.del("/item-types/" + row.dataset.id); await paintTypesEditor(box); } catch (e) { msg(e.message, true); }
    };
  });
  $("#t-add", box).onclick = async () => {
    const label = $(".t-new-label", box).value.trim();
    if (!label) { msg("Give the type a name first.", true); return; }
    try { await api.post("/item-types", { label, hint: $(".t-new-hint", box).value.trim() }); await paintTypesEditor(box); toast(`Added "${label}" — the AI will look for it from the next dump on.`); }
    catch (e) { msg(e.message, true); }
  };
}


// ── Vault profiles (Phase 6) ─────────────────────────────────────────────────

async function pickFolder(promptText, fallback) {
  if (native && native.dialog) {
    try { return await native.dialog.open({ directory: true, multiple: false, title: promptText }); }
    catch (e) { toast("Couldn't open the folder picker: " + (e.message || e), true); return null; }
  }
  return prompt(promptText, fallback || "");
}

async function paintVaults(body) {
  const box = $("#vault-list", body); if (!box) return;
  let list;
  try { list = await api.get("/profiles"); } catch (e) { box.innerHTML = `<span class="small bad">${esc(e.message)}</span>`; return; }
  box.innerHTML = list.map((p) => `<div class="type-row">
      <b style="width:140px">${esc(p.name)}${p.active ? ` <span class="tag">active</span>` : ""}</b>
      <span class="small muted grow" style="font-family:var(--mono)">${esc(p.dir)}${p.exists === false ? " (no vault yet)" : ""}</span>
      ${p.active ? "" : `<button class="btn ghost small" data-switch="${esc(p.name)}">Switch</button>`}
      ${p.default || p.active ? "" : `<button class="iconbtn no" title="Forget (files stay)" data-forget="${esc(p.name)}">✕</button>`}
    </div>`).join("");
  const msg = (m, bad) => { const el = $("#pv-msg", body); el.textContent = m; el.className = "small " + (bad ? "bad" : "muted"); };
  $$("[data-switch]", box).forEach((b) => b.onclick = async () => {
    if (!confirm(`Switch to the "${b.dataset.switch}" vault? The app reloads.`)) return;
    try { await api.post("/profiles/switch", { name: b.dataset.switch }); location.reload(); } catch (e) { msg(e.message, true); }
  });
  $$("[data-forget]", box).forEach((b) => b.onclick = async () => {
    try { await api.post("/profiles/remove", { name: b.dataset.forget }); paintVaults(body); } catch (e) { msg(e.message, true); }
  });
  const nameOf = () => $("#pv-name", body).value.trim();
  $("#pv-create", body).onclick = async () => {
    const name = nameOf(); if (!name) { msg("Give the vault a name first.", true); return; }
    const dir = await pickFolder("Choose an empty folder for the new vault"); if (!dir) return;
    try { await api.post("/profiles/create", { name, dir }); $("#pv-name", body).value = ""; msg(`Created "${name}". Switch to it when you're ready.`); paintVaults(body); }
    catch (e) { msg(e.message, true); }
  };
  $("#pv-add", body).onclick = async () => {
    const name = nameOf(); if (!name) { msg("Give the vault a name first.", true); return; }
    const dir = await pickFolder("Choose a folder that already contains braindump.db"); if (!dir) return;
    try { await api.post("/profiles/add", { name, dir }); $("#pv-name", body).value = ""; msg(`Added "${name}".`); paintVaults(body); }
    catch (e) { msg(e.message, true); }
  };
}

// ── Git mirror (Phase 6) ─────────────────────────────────────────────────────

async function paintGit(body) {
  const box = $("#git-panel", body); if (!box) return;
  let g;
  try { g = await api.get("/gitsync"); } catch (e) { box.innerHTML = `<span class="small bad">${esc(e.message)}</span>`; return; }
  if (!g.git_available) { box.innerHTML = `<p class="small muted">git isn't installed (or not on PATH). Install it from git-scm.com to use the mirror.</p>`; return; }
  box.innerHTML = `
    <div class="row" style="margin:0">
      <span class="small muted grow" style="font-family:var(--mono)">${g.configured ? esc(g.dir) : "No repository chosen"}</span>
      <button class="btn ghost small" id="git-pick">${g.configured ? "Change folder…" : "Choose repository…"}</button>
      ${g.configured ? `<button class="btn small" id="git-sync">Sync now</button><button class="btn ghost small" id="git-off">Disconnect</button>` : ""}
    </div>
    ${g.last_sync ? `<div class="small muted" style="margin-top:8px">Last sync ${esc(new Date(g.last_sync).toLocaleString())}</div>` : ""}
    <pre class="git-log" id="git-log" ${g.last_log ? "" : "hidden"}>${esc(g.last_log || "")}</pre>`;
  const showLog = (t) => { const el = $("#git-log", body); el.hidden = false; el.textContent = t; };
  $("#git-pick", body).onclick = async () => {
    const dir = await pickFolder("Choose a folder that is a git repository", g.dir); if (!dir) return;
    try { await api.post("/gitsync/configure", { dir }); paintGit(body); } catch (e) { toast(e.message, true); }
  };
  if ($("#git-sync", body)) $("#git-sync", body).onclick = async () => {
    $("#git-sync", body).disabled = true; showLog("Syncing…");
    try { const r = await api.post("/gitsync/now", {}); showLog(r.log); toast(r.pushed === false ? "Committed, but push failed — see the log" : "Synced"); }
    catch (e) { showLog(e.message); }
    finally { $("#git-sync", body).disabled = false; }
  };
  if ($("#git-off", body)) $("#git-off", body).onclick = async () => { await api.post("/gitsync/configure", { dir: null }); paintGit(body); };
}


async function paintObsidian(body) {
  const box = $("#obs-panel", body); if (!box) return;
  let o;
  try { o = await api.get("/obsidian"); } catch (e) { box.innerHTML = `<span class="small bad">${esc(e.message)}</span>`; return; }
  box.innerHTML = `<div class="row" style="margin:0">
      <span class="small muted grow" style="font-family:var(--mono)">${o.dir ? esc(o.dir) : "No folder chosen"}</span>
      <button class="btn ghost small" id="obs-pick">${o.dir ? "Change folder…" : "Choose folder…"}</button>
      ${o.dir ? `<label class="sw"><input type="checkbox" id="obs-on" ${o.enabled ? "checked" : ""}><i></i> mirror</label>` : ""}
      ${o.enabled ? `<button class="btn small" id="obs-sync">Sync now</button>` : ""}
    </div>
    ${o.last_sync ? `<div class="small muted" style="margin-top:8px">Last sync ${esc(new Date(o.last_sync).toLocaleString())} · ${o.count} notes</div>` : ""}
    ${o.last_error ? `<div class="small bad" style="margin-top:6px">${esc(o.last_error)}</div>` : ""}`;
  const cfg = async (dir, enabled) => { try { await api.post("/obsidian/configure", { dir, enabled }); } catch (e) { toast(e.message, true); } paintObsidian(body); };
  $("#obs-pick", body).onclick = async () => { const dir = await pickFolder("Choose a folder inside your Obsidian vault", o.dir); if (dir) cfg(dir, true); };
  if ($("#obs-on", body)) $("#obs-on", body).onchange = (e) => cfg(o.dir, e.target.checked);
  if ($("#obs-sync", body)) $("#obs-sync", body).onclick = async () => {
    try { const r = await api.post("/obsidian/sync", {}); toast(`Synced: ${r.written} written, ${r.removed} moved to _trash`); } catch (e) { toast(e.message, true); }
    paintObsidian(body);
  };
}

// ── Integrations (Phase 8) ───────────────────────────────────────────────────
async function sectionIntegrations(box, s) {
  const { on, body } = head(box, "integrations", "Integrations", true, () => sectionIntegrations(box, s));
  body.innerHTML = `<div class="center">Loading…</div>`;
  let i;
  try { i = await api.get("/integrations"); } catch (e) { body.innerHTML = `<div class="center">${esc(e.message)}</div>`; return; }
  const g = i.google, t = i.todoist;
  body.innerHTML = `
    <p class="small muted" style="margin-bottom:14px">Connected services only ever receive what you send yourself, with the ⇪ button on a task.
      Tokens are stored ${i.secrets === "dpapi" ? "encrypted with Windows DPAPI (tied to your Windows account)" : "<b>unencrypted</b> on this platform"}.</p>
    <div class="card">
      <div class="row" style="margin:0">
        <div class="grow"><b>📅 Google Calendar</b>
          <div class="small muted">${g.connected ? `Connected${g.account ? " as " + esc(g.account) : ""}. “Plan my day” uses your free time and can block it out on your calendar.` : "One-click sign-in. Push-only, plus reading your day for the planner."}</div></div>
        ${g.connected ? `<button class="btn ghost" id="g-off">Disconnect</button>`
          : `<button class="btn" id="g-on" ${g.client_id ? "" : `disabled title="Add a Google OAuth client id under Advanced first"`}>Sign in with Google</button>`}
      </div>
      ${on ? `<div class="sec">OAuth client (Advanced)</div>
        <p class="small muted">Create a <b>Desktop app</b> OAuth client in Google Cloud Console (Calendar API enabled), then paste it here. The secret is optional for desktop clients with PKCE.</p>
        <div class="row" style="margin-top:8px">
          <input type="text" id="g-cid" class="grow" placeholder="Client id (…apps.googleusercontent.com)" value="${esc(g.client_id || "")}">
          <input type="password" id="g-sec" placeholder="${g.has_secret ? "Client secret (saved)" : "Client secret (optional)"}">
          <button class="btn ghost small" id="g-save">Save</button>
        </div>` : ""}
    </div>
    <div class="card">
      <div class="row" style="margin:0">
        <div class="grow"><b>✅ Todoist</b>
          <div class="small muted">${t.connected ? "Connected. “Send to…” on any task pushes it there." : "Paste a personal API token from Todoist → Settings → Integrations → Developer."}</div></div>
        ${t.connected ? `<button class="btn ghost" id="td-off">Disconnect</button>` : ""}
      </div>
      ${t.connected ? "" : `<div class="row" style="margin-top:8px">
        <input type="password" id="td-tok" class="grow" placeholder="Todoist API token">
        <button class="btn small" id="td-save">Connect</button></div>`}
    </div>`;
  const again = () => sectionIntegrations(box, s);
  $("#g-on", body)?.addEventListener("click", async () => {
    try {
      const r = await api.post("/integrations/google/connect");
      openExternal(r.url);
      toast("Finish signing in in your browser, then come back here.");
      const poll = setInterval(async () => { const j = await api.get("/integrations"); if (j.google.connected) { clearInterval(poll); toast("Google Calendar connected"); again(); } }, 2000);
      setTimeout(() => clearInterval(poll), 5 * 60 * 1000);
    } catch (e) { toast(e.message, true); }
  });
  $("#g-off", body)?.addEventListener("click", async () => { await api.post("/integrations/google/disconnect"); toast("Disconnected"); again(); });
  $("#g-save", body)?.addEventListener("click", async () => {
    await api.put("/integrations/google/client", { client_id: $("#g-cid", body).value, client_secret: $("#g-sec", body).value });
    toast("Saved"); again();
  });
  $("#td-save", body)?.addEventListener("click", async () => {
    const b = $("#td-save", body); b.disabled = true;
    try { await api.put("/integrations/todoist", { token: $("#td-tok", body).value }); toast("Todoist connected"); again(); }
    catch (e) { toast(e.message, true); b.disabled = false; }
  });
  $("#td-off", body)?.addEventListener("click", async () => { await api.put("/integrations/todoist", { token: "" }); toast("Disconnected"); again(); });
}

// ── Plugins & MCP (Phase 9) ──────────────────────────────────────────────────
async function sectionExtend(box, s) {
  const { on, body } = head(box, "extend", "Plugins & MCP", true, () => sectionExtend(box, s));
  body.innerHTML = `<div class="center">Loading…</div>`;
  let servers = [], plugins = [], examples = [], folder = "";
  try {
    [servers, plugins, examples, folder] = await Promise.all([
      api.get("/mcp/servers"), api.get("/plugins"), api.get("/plugins/examples").catch(() => []),
      api.get("/plugins/folder").then((r) => r.path).catch(() => ""),
    ]);
  } catch (e) { body.innerHTML = `<div class="center">${esc(e.message)}</div>`; return; }
  const again = () => sectionExtend(box, s);
  const installed = new Set(plugins.map((p) => p.id));

  body.innerHTML = `
    <div class="sec" style="margin-top:0">MCP servers</div>
    <p class="small muted">Connect a Model Context Protocol server and its tools show up here. Paste the same
      <code>mcpServers</code> block you would give any other desktop client. Servers run as programs on this
      machine with your permissions.</p>
    ${servers.length ? `<div class="card">${servers.map(serverRow).join("")}</div>` : ""}
    <div class="card">
      <div class="sec" style="margin-top:0">Add a server</div>
      <textarea id="mcp-cfg" class="editor" rows="5" spellcheck="false" placeholder='{ "mcpServers": { "filesystem": { "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:/Notes"] } } }'></textarea>
      <div class="row"><div class="grow"></div><button class="btn small" id="mcp-add">Add</button></div>
    </div>
    ${on ? `<div class="card">
      <div class="sec" style="margin-top:0">Tools in chat</div>
      <div class="row" style="margin:0">
        <div class="grow small muted">After each reply in a conversation, let the AI propose one tool call.
          You confirm every call unless its tool is set to “AI may run”. Off by default — small local models propose poorly.</div>
        <label class="sw"><input type="checkbox" id="tools-chat" ${s.tools_in_chat ? "checked" : ""}><i></i></label>
      </div></div>` : ""}

    <div class="sec">Plugins</div>
    <p class="small muted">Plugins are folders of Python that run <b>inside the app with your permissions</b>, like a
      code-editor extension. Only enable code you trust. <a href="#" id="plug-docs">How to write one</a>.</p>
    ${plugins.length ? `<div class="card">${plugins.map(pluginRow).join("")}</div>`
      : `<div class="card small muted">No plugins installed yet.</div>`}
    ${examples.filter((e) => !installed.has(e.id)).length ? `<div class="card">
      <div class="sec" style="margin-top:0">Included examples</div>
      ${examples.filter((e) => !installed.has(e.id)).map((e) => `<div class="row" style="margin:6px 0">
        <div class="grow"><b>${esc(e.name)}</b> <span class="small muted">${esc(e.description)}</span></div>
        <button class="btn ghost small" data-example="${esc(e.path)}">Install</button></div>`).join("")}</div>` : ""}
    <div class="row">
      <input type="text" id="plug-path" class="grow" placeholder="Path to a plugin folder or .zip">
      <button class="btn ghost small" id="plug-install">Install</button>
      <button class="btn ghost small" id="plug-reload">Reload all</button>
    </div>
    ${folder ? `<p class="small muted" style="margin-top:8px">Plugins folder: <code>${esc(folder)}</code></p>` : ""}`;

  $("#mcp-add", body).onclick = async () => {
    const t = $("#mcp-cfg", body).value.trim();
    if (!t) return;
    try { const r = await api.post("/mcp/servers", { config: t }); toast(`Added ${r.added.join(", ")}`); again(); }
    catch (e) { toast(e.message, true); }
  };
  if ($("#tools-chat", body)) $("#tools-chat", body).onchange = async (e) => {
    await api.put("/settings", { tools_in_chat: e.target.checked });
    toast(e.target.checked ? "The AI may propose tool calls in conversations" : "Tools in chat off");
  };
  $("#plug-docs", body).onclick = (e) => { e.preventDefault(); openExternal("https://github.com/canyonwirthlin/BrainDumpLite/blob/master/docs/plugins.md"); };
  $$("[data-example]", body).forEach((b) => b.onclick = () => installPlugin(b.dataset.example, again));
  $("#plug-install", body).onclick = () => installPlugin($("#plug-path", body).value.trim(), again);
  $("#plug-reload", body).onclick = async () => { await api.post("/plugins/reload"); toast("Plugins reloaded"); again(); };

  $$("[data-srv]", body).forEach((el) => {
    const name = el.dataset.srv;
    const act = async (fn, msg) => { try { await fn(); if (msg) toast(msg); again(); } catch (e) { toast(e.message, true); } };
    $(".srv-start", el)?.addEventListener("click", () => act(() => api.post(`/mcp/servers/${encodeURIComponent(name)}/start`), "Started"));
    $(".srv-stop", el)?.addEventListener("click", () => act(() => api.post(`/mcp/servers/${encodeURIComponent(name)}/stop`), "Stopped"));
    $(".srv-enable", el)?.addEventListener("change", (e) => act(() => api.put(`/mcp/servers/${encodeURIComponent(name)}/enabled`, { enabled: e.target.checked })));
    $(".srv-remove", el)?.addEventListener("click", () => {
      if (confirm(`Remove '${name}'? Its tools disappear from the app; the program itself is untouched.`)) act(() => api.del("/mcp/servers/" + encodeURIComponent(name)), "Removed");
    });
    $$("[data-tool]", el).forEach((row) => {
      const tool = servers.find((x) => x.name === name).tools.find((t) => t.name === row.dataset.tool);
      $(".t-run", row).onclick = () => runTool({ ...tool, server: name });
      $(".t-mode", row).onchange = async (e) => {
        try { await api.put(`/mcp/tools/${encodeURIComponent(name)}/${encodeURIComponent(tool.name)}/mode`, { mode: e.target.value }); }
        catch (err) { toast(err.message, true); }
      };
    });
  });

  $$("[data-plug]", body).forEach((el) => {
    const pid = el.dataset.plug;
    $(".p-enable", el).onchange = async (e) => {
      if (e.target.checked && !confirm(`Enable '${pid}'?\n\nIt runs inside BrainDump Lite with your permissions and is not sandboxed.`)) { e.target.checked = false; return; }
      try { await api.put(`/plugins/${encodeURIComponent(pid)}/enabled`, { enabled: e.target.checked }); again(); }
      catch (err) { toast(err.message, true); }
    };
    $(".p-remove", el).onclick = async () => {
      if (!confirm(`Delete the '${pid}' folder from your plugins directory?`)) return;
      await api.del("/plugins/" + encodeURIComponent(pid)); toast("Removed"); again();
    };
    $$("[data-act]", el).forEach((b) => b.onclick = async () => {
      try { const r = await api.post(`/plugins/${encodeURIComponent(pid)}/actions/${encodeURIComponent(b.dataset.act)}`, { args: {} });
        modal(`<h2>${esc(b.textContent)}</h2><pre class="toolout">${esc(JSON.stringify(r, null, 2))}</pre>`);
      } catch (e) { toast(e.message, true); }
    });
  });
}

async function installPlugin(path, again) {
  if (!path) return toast("Give a folder or .zip path first", true);
  try { const r = await api.post("/plugins/install", { path }); toast(`Installed ${r.name} — enable it to run it`); again(); }
  catch (e) { toast(e.message, true); }
}

function serverRow(s) {
  const dot = s.error ? "bad" : s.running ? "on" : "";
  return `<div class="srv" data-srv="${esc(s.name)}">
    <div class="row" style="margin:0">
      <span class="dot ${dot}" title="${s.error ? "error" : s.running ? "running" : "stopped"}"></span>
      <div class="grow"><b>${esc(s.name)}</b>
        <div class="small muted mono">${esc(s.command)} ${esc((s.args || []).join(" ")).slice(0, 90)}</div>
        ${s.error ? `<div class="small bad">${esc(s.error).slice(0, 200)}</div>` : ""}
        ${s.env_keys.length ? `<div class="small muted">env: ${s.env_keys.map(esc).join(", ")}</div>` : ""}</div>
      <label class="sw" title="Enabled"><input type="checkbox" class="srv-enable" ${s.enabled ? "checked" : ""}><i></i></label>
      ${s.running ? `<button class="btn ghost small srv-stop">Stop</button>` : `<button class="btn ghost small srv-start">Start</button>`}
      <button class="iconbtn srv-remove" title="Remove">✕</button>
    </div>
    ${s.tools.length ? `<div class="tools">${s.tools.map((t) => `
      <div class="trow" data-tool="${esc(t.name)}">
        <span class="grow"><b class="mono">${esc(t.name)}</b> <span class="small muted">${esc(t.description).slice(0, 110)}</span></span>
        <select class="t-mode">${Object.entries(MODE_LABEL).map(([v, l]) => `<option value="${v}" ${t.mode === v ? "selected" : ""}>${l}</option>`).join("")}</select>
        <button class="btn ghost small t-run">Run</button>
      </div>`).join("")}</div>`
      : `<div class="small muted" style="margin-top:6px">${s.running ? "This server offers no tools." : "Start it to see its tools."}</div>`}
  </div>`;
}

function pluginRow(p) {
  return `<div class="srv" data-plug="${esc(p.id)}">
    <div class="row" style="margin:0">
      <span class="dot ${p.error ? "bad" : p.loaded ? "on" : ""}"></span>
      <div class="grow"><b>${esc(p.name)}</b> <span class="small muted mono">v${esc(p.version)}</span>
        <div class="small muted">${esc(p.description || "")}</div>
        ${p.permissions.length ? `<div class="small muted">wants: ${p.permissions.map((x) => `<span class="chip">${esc(x)}</span>`).join(" ")}</div>` : ""}
        ${p.error ? `<pre class="toolout bad">${esc(p.error).slice(0, 400)}</pre>` : ""}</div>
      <label class="sw"><input type="checkbox" class="p-enable" ${p.enabled ? "checked" : ""}><i></i></label>
      <button class="iconbtn p-remove" title="Delete">✕</button>
    </div>
    ${p.actions.length ? `<div class="row" style="margin:8px 0 0">${p.actions.map((a) =>
      `<button class="btn ghost small" data-act="${esc(a.id)}">${esc(a.label)}</button>`).join("")}</div>` : ""}
  </div>`;
}
