# Changelog

Written by hand before every release. The section for the version being
released becomes the GitHub release notes AND the "What's New" panel in the
app. Format: `## X.Y.Z — YYYY-MM-DD`, then markdown. Newest first.

## 0.28.0 — 2026-12-17
Smarter duplicate hints, importing dumps another AI already sorted, and using GGUF models you already have on disk.

### Import pre-processed dumps
- **Settings, Data, Import pre-processed dumps**: bring in dumps that were sorted outside the app, by any AI or by hand. Use a JSON or JSONL file, or paste it in. Preview first, then Import.
- Almost nothing is required: each dump needs only some text (the original transcript or the cleaned one). Title, summary, date, tags, people, tasks and more are all optional, and unknown fields are just ignored with a warning.
- **Copy AI system prompt** gives you wording to hand any AI so its answer imports cleanly. **Download example.json** shows the shape.
- Imported dumps skip the AI (they are already sorted) and are skipped if they are already in your vault.

### Extra model folders
- **Settings, AI, Extra model folders**: point the built-in AI at a folder of .gguf files, like LM Studio's models folder. The models show up in the list and load right where they are, with no copying or downloading. Embedding-only models are labelled.

### Duplicates
- New duplicate-detection strengths (Light, Balanced, Thorough), an optional background look while you are idle, and a deep scan. Related topics are no longer flagged as duplicates, a rejected suggestion stays away, and nothing merges until you say so.
- Concept categories now keep their members.

### Tutorial
- New "Duplicate detection" card; the Settings card now mentions importing dumps and extra model folders.

## 0.27.0 — 2026-11-17
Your busiest ideas now stand out on the Brain map, the layouts have room to breathe, and the Stats page can compare models.

### Brain map
- **Size by mentions** (View tab): the more dumps mention a concept or person, the bigger its dot. Turn it off for the old, even look.
- **Names shown** (View tab): the most-mentioned ideas and people (12 by default, up to 40) always keep their name on screen, even zoomed all the way out.
- **Galaxy** now works: a spiral with one arm per topic, oldest dumps in the middle, newest on the rim, faint rings marking the months, and no more pile-up in the centre.
- The **Spacing** slider now visibly changes the spacing (the map used to zoom out by the same amount, so nothing looked different).
- Dots get more breathing room in every layout, and Cluster islands sizes itself around the bigger dots.

### Smarter names
- The word "will" (and "may", "mark", "bill", "grace", "hope", "rose" and friends) is no longer mistaken for a person when you use it as an ordinary word, like "I will do this". "Will" as a person still works: "told Will", "Will's", "[[Will]]". To clear old bogus nodes, re-process your dumps from Settings, AI (needs an AI model on).

### Stats
- **Model comparison**: tick two or more models to see speed, how often they fell back or failed, and how often you kept their tasks, side by side. Choose 7, 30, 90 days or all time.

### Tutorial
- New "Spot your busiest ideas" card for the two new View tools, and the Statistics card now mentions Model comparison.

## 0.26.1 — 2026-11-17
A tidier Brain map with a toolbar across the top, link and merge tools you can undo, editable dump templates, and fixes for imported transcripts.

### Fixes
- A one-word dump like "cancel" no longer turns into a made-up essay. Very short dumps are left as you wrote them, and any rewrite or summary that balloons far past what you said is thrown away.
- Imported text files with no heading now get a proper AI-written title instead of the file name or the first few words cut off.
- Imported dumps keep their original day for streaks.
- The saved-search ✕ and Recent "clear" buttons on the Search page are visible again.
- Your templates can no longer be overwritten if they fail to load once.

### Brain map toolbar
- The cluttered bar and side panel are now a toolbar across the top with tabs: View, Layout, Overlays, Filter, Edit and Tools. Hover any button for a tip, and press "?" on a tab to see what each tool does. Everything that was there before is still there.

### Link mode
- Edit → Link: drag from one note, idea or person to another and a wire connects them, without opening anything. Your links show as bright wires. Click one and press Delete to remove it.

### Merge mode and undo
- Edit → Merge: drag one concept, person or note onto another and it merges straight away, no confirmation.
- Ctrl+Z undoes a link or a merge, and Ctrl+Shift+Z does it again. Undo and Redo are also on the Edit tab. One catch: undoing a merge of two notes puts the kept note back as it was when you merged, so edits you made to it in between are lost.

### Dump templates
- Edit the built-in templates, delete the ones you don't want, and write your own. The Capture screen shows only your pinned templates, and a searchable Templates menu holds the rest, so it stays tidy even with hundreds. Manage them from that menu or Settings → Templates.

### Tutorial
- The tutorial is rebuilt as 19 short cards that match the current app, and no longer stops at the Search step. New cards cover templates, the Brain map toolbar, Link, Merge and Undo, and Ask.

## 0.26.0 — 2026-10-28
The Brain map got a big overhaul: new ways to see your thinking, a calmer control panel, and a lot more it can tell you.

### New layouts
Pick how your map is drawn. Every layout now has a short description in the panel so you know what you're looking at.
- Ego rings: put one idea in the middle and see everything around it, ring by ring.
- Topic timeline: time runs left to right with a lane for each of your busiest topics.
- Cluster islands: the groups of notes that belong together, each on its own labelled island.
- Concept map: hides the dumps and shows just your ideas and people, linked by how often they show up together.
- People × concepts grid: a heat map of who you mention against what you think about. Click a cell to see its dumps.

### A cleaner control panel
- The cluttered toolbar is now a slim bar (find, layout switcher, fit, node count) plus a side panel you can open or close, with sections for Layout, Overlays, Show, Links, Display and Tools.
- New link controls: show or hide "mentioned in" lines and "similar to" lines, and choose how alike two dumps must be.

### Overlays you can switch on
Each one is a toggle in the panel with a plain-English description.
- Cluster outlines: soft outlines around groups of related things, named after their main topic.
- Connectors: the ideas and people that bridge otherwise separate parts of your life.
- Rising & fading: what you've been thinking about more or less lately.
- Lonely dumps: notes nothing else connects to, with a few suggestions of where they might belong.
- Open loops: dumps that still have unfinished tasks, with a red ring when something is overdue.
- Suggested links: ideas that look related but aren't connected yet. Link them, or tell it they're not related.

### Easier to explore
- Hover over any node for a quick preview card: date, a snippet, key topics and open tasks.
- Keyboard navigation: arrow keys move between connected nodes, Enter opens, / finds, F fits the screen, P and H toggle Path and Focus, and ? shows every shortcut.
- Click an idea or person to see a mini chart of how often you've mentioned it, month by month, and whether it's rising or fading.
- Hold Shift and drag one idea onto another of the same kind to merge them. It asks first, and a merge can't be undone.

### Time-lapse and export
- Time-lapse now has a play bar: pause, step, scrub through time, change the speed, loop, follow the newest node, and record it as a video.
- Export your map as an image (PNG), a vector image (SVG), or an Obsidian canvas.

### Faster big maps
Maps with more than about 1,500 nodes now open in a fraction of a second instead of freezing while they settle, and panning and zooming stay smooth.

### Also
- A corrupted saved filter list no longer breaks the Brain map.

## 0.25.2 — 2026-10-04
A hotfix.
- Fixed voice transcription: the mic recorded but transcribing failed with an "unexpected keyword argument" error. A newer audio library had slipped into the last build; it's now pinned to a working version.

## 0.25.1 — 2026-10-02
A small fix-up release.
- Fixed the Search tab: clicking it showed the Graph or Ask screen instead.
- Capture templates are now just Morning, Night, Meeting and Worry. If the box already has text, picking one asks first and then clears the box, so templates no longer pile up.
- The installer now refreshes Windows' icon cache, so a pinned taskbar icon picks up the new app icon after updating. (If yours still looks old, unpin and re-pin once.)

## 0.25.0 — 2026-10-02
This is a big one: 34 improvements across capturing, tasks, search, the Brain map, backups and AI.

### Capture
- Quick capture from anywhere. Press Ctrl+Shift+Space — even with the window closed to the tray — and a small box pops up. Type, Ctrl+Enter, and it's saved as a dump. Switch it off in Settings → Data if another program wants that key.
- Templates on the Capture screen: Morning pages, Shutdown, Meeting and Worry fill the box with a gentle structure to write into.
- The journal prompt now has a "Hide this" button right on the Capture screen (Settings → Appearance turns it back on).
- Capture from your phone. Settings → Data → "Capture from my phone" shows a QR code; scan it on the same Wi-Fi and type a dump into a tiny page. It only ever lets the phone *add* dumps, can't read anything, and is off every time the app restarts. Use it on networks you trust.
- No AI on? Dumps captured while your AI is set up but not running now wait in a queue ("waiting for AI") and are processed automatically as soon as it's available.
- Follow-up question. After a dump, the AI may ask one short, specific question. Answer it and your answer is added to the dump (and searched); or dismiss it. Turn it off in Settings.

### Dumps
- Split a dump in two, or merge several into one — with an "Undo merge" toast if you change your mind.
- Trash. Deleted dumps sit in a Trash (a chip at the top of History) for 30 days; restore them or delete forever.
- Pin dumps and tasks to keep them at the top.
- Tick tasks off right inside a dump's page.
- A "≈ duplicate?" badge appears on a dump that looks like one you already wrote.
- Private dumps. Tick "Private" when you capture (or press "Make private" on a dump) and it's kept out of Search, Ask your brain, duplicate checks, the weekly digest, the Brain map, your tasks lists, Markdown/JSON exports and the Obsidian mirror — and it's hidden whenever the app is locked. It needs an app PIN (Settings). Heads-up: private dumps are still read by your AI model like any other, and backups still contain them.

### Tasks
- Task lists: make folders to keep tasks in separate lists (deleting a folder never deletes the tasks).
- Repeating tasks: every day, week or month, or "every 2 weeks after I finish it". Completing one creates the next.
- Snooze and reschedule. Every task has a 💤 button: "Not today" hides it until tomorrow, next week or a date you pick, and it comes back by itself (see the new Snoozed tab). Overdue tasks get a Reschedule button, and the Overdue tab can reschedule all of them at once.
- Just one thing. 🎯 shows only the single task you should do next — overdue first, then today, then priority — with its first tiny step and an optional 10-minute focus timer.
- "I have 10 minutes": pick 10 / 20 / 30 minutes (or your own) and see the tasks that fit. Tag tasks home, PC or errand to narrow it down, and set your own time guess on any task.
- Time-blindness correction. Time a task (or tell the app how long it took when you tick it off) and it shows "you guessed 20 min, it took 35". After a few tasks it learns that you typically take, say, 1.8× your guess and adjusts the estimates it shows.
- Habits. A Habits tab for things you repeat rather than finish: check in each day (or "3× a week"), see your streak and the last two weeks, fix a day you forgot.
- Search bar in Tasks, with the same typo-forgiving search as the Search page.

### Search
- Saved and recent searches (☆ Save search). They now live in your vault, so they're backed up and travel with it; any you had before are moved over automatically.
- Scan for duplicates in Search → People / Concepts. Catches typos, nicknames ("Liz" / "Elizabeth"), first names, initials and abbreviations, one name inside another, and — with an AI model on — names that mean the same thing. "Not the same" is remembered (and can be undone), and a ⚠ badge appears next to People / Concepts when the quick check spots a likely duplicate.
- Rebuild search index (Settings → Data) gives meaning-based search to dumps captured while no AI was on or imported from elsewhere. It skips trashed dumps.

### Ask your brain
- A new Ask tab: chat with your own dumps. Answers use only what you've written and cite their sources — click a citation to open that dump. If nothing relevant turns up it says so instead of guessing.

### Reflect
- Week at a glance on the Reflect tab: dumps, words, which days you dumped, mood, your themes (✨ marks ones you hadn't mentioned before), people, tasks and habits — for any week, with ◀ ▶ to go back. No AI needed.
- Week in words: with an AI on, a written digest of the week — themes, wins, what's still open, habits, mood and a suggested focus for next week. Regenerate it, copy it as Markdown, or save it as a dump.

### Brain map
- Easier to get around: Find a node (type a name, jump to it), Min mentions, a date range, Path (click two nodes to see how they connect), Time-lapse (watch the map grow dump by dump), and nodes you drag stay pinned (double-click to release).
- It remembers your pan and zoom — even after restarting the app.
- Busy dumps get more room, titles no longer overlap, and Galaxy is no longer clumped when you have few dumps.
- "Titles only on hover" and a Focus mode that hides everything beyond two hops of what you select.

### Your data
- Automatic backups: a copy of your vault about once a day, keeping the newest 7, in a folder you choose (Settings → Data). "Back up now" is there too, failures are shown instead of silent, and you can restore any backup from the same card (the current vault is saved first).
- Export everything to a single JSON file and import it back (nothing is duplicated if you import twice), or export as Markdown.
- Obsidian mirror: pick a folder in your Obsidian vault and your dumps are kept there as Markdown notes, with people and concepts as [[links]]. It updates itself, moves trashed dumps to a `_trash` folder, and never touches notes it didn't create. It's one-way — edits made in Obsidian are overwritten.
- Re-process dumps (Settings → Data): re-run the AI over dumps made without AI, with a different provider, or all of them — only after you confirm.

### AI models
- Model downloads show the speed and time left, sit directly under the model you picked, and can be paused and resumed or cancelled. (Cancelling now discards the partly downloaded file.) The models list shows a few at a time with a "Show more" button, and so does the changelog.
- Copy diagnostics (Settings → About): copies a support summary with no dump text, keys or your user name in it.

### Also
- New brain-of-nodes app icon.

## 0.20.4 — 2026-09-30
- Merge nodes. See "internships" and "internship applications" as two topics, or "Bela" and "Bella" as two people? In Search → Browse → People or Concepts, tick the duplicates and press "Merge into one…" (or open one and use "Merge into another…"). Pick which name survives, or type a new one; every dump is updated, and future dumps that use the old wording land on the merged node instead of splitting it again. The app also flags likely duplicates at the top of the list for you.

## 0.20.3 — 2026-09-30
- Brain map controls tidied: Layout, Spacing and a "Fit to screen" button now sit together in one row under the description instead of scattered across the top.

## 0.20.2 — 2026-09-30
- Fixes updates sometimes showing the old screens: the app now makes its window re-check the interface files every time it opens, so a new version is what you actually see. (If 0.20.0/0.20.1 looked unchanged after updating, fully quit the app from the tray and reopen it after installing this.)
- Settings → AI → Extraction types now lists People and Concepts at the top as built-in types — rename or recolor them there, and see what the AI looks for. They were always extracted; they just weren't shown alongside the other types.

## 0.20.1 — 2026-09-30
- Dumps are no longer automatically linked to each other. The Brain map now connects them through what they share — people and concepts — which keeps it far less tangled. The dump-to-dump links the app made on its own in earlier versions are removed on first launch; links you added by hand are kept, and you can still add more from a dump's page.
- The Brain map no longer turns into a hairball as your dumps pile up. Nodes now start spread out and push each other apart across the whole map (with hubs kept from being crushed and no overlapping), the view zooms to fit everything on open — there's also a Fit button — lines fade as their number grows, and labels show only on the busiest hubs until you zoom in.
- New Layout menu above the map: Organic (clusters form around shared topics, the default) or Galaxy (by time) — every dump gets a slot on a spiral, oldest in the middle and newest on the rim, so you can see your history grow outward, with topics and people sitting among the dumps that mention them.

## 0.20.0 — 2026-09-30
- Journal prompt on the Capture screen. A different, thought-provoking question above the writing box every time — hand-written ones like "What are you pretending not to know?", and some built from your own dumps ("'Book a personal trainer' has been on your list for 19 days. What's the real reason it hasn't happened?"). Nothing repeats until you've seen them all. "Write about this" starts your dump with the question; "Another" swaps it. Switch it off in Settings → Appearance.
- Search is much smarter. It forgives typos ("dentst" finds "dentist") and word endings ("run" finds "running"), finds half-typed words, ranks dumps that match every word first, and finds people and topics by name — search "Bella" and every dump she's in comes up, with her name as a chip you can click.
- Browse by type, inside Search. The left column lists every type (People, Concepts, Tasks, Goals, Ideas…) with how many entries each has. Open People and each person shows how many dumps they appear in — click Bella (2×) to read the two dumps. Goals, ideas and the rest list the items themselves.
- Tasks vs goals vs ideas. "Get stronger at the gym" is a goal, not a chore you can tick off. The AI is now told the difference, and a backstop files habit- and aspiration-style tasks as goals. The Tasks tab keeps real, finishable tasks in the backlog and moves Goals and Ideas to their own tabs, with "→ Task" to promote one once it has a concrete next step.
- Edit and add your own tasks. Every task has a pencil (text, first step, type, priority, plus the date chip), and the box at the top of the Tasks tab adds your own — no dump needed.
- People you've mentioned before are now picked up again even when the AI misses their name.
- Removed the Inbox tab. Sending a task to Google Calendar or Todoist still works from the ⇪ button on any task, and "Plan my day" now blocks time straight onto your calendar. Plugins can no longer queue proposals (`api.propose` is now a no-op; use `api.action`).
- Reflect now carries a work-in-progress mark, since it's still being built.
- Under the hood: the search index was rebuilt on first launch to support stemming (automatic), and `dev.ps1` now runs against a sandbox vault by default — see DEVELOPING.md.

## 0.19.5 — 2026-09-27
- New setting: "Have AI clean up my dumps". It's offered during first-run setup and lives in Settings → AI. On (the default) tidies each dump into a readable journal-style entry before it's sorted; off keeps your exact words as the transcript, and dumps process a little faster.
- Fixed the Brain map's node-type buttons (People, Task, Goal…) spilling over the graph when the window is narrow. The top bar now grows to fit them instead.

## 0.19.4 — 2026-09-22
- "What's new" now shows every version between the one you had before and this one, not just this one — so updating across a few skipped releases doesn't lose their notes. Older releases are listed too, collapsed under "Older releases (N)" if you want to scroll back through the full history.

## 0.19.3 — 2026-09-21
- Cleaned dumps now read like a proper journal entry: reorganized into paragraphs so related thoughts sit together, grammatically correct, in an order that makes sense rather than the order you happened to say things — nothing is added, removed, or reworded in meaning.
- Settings → AI: the Delete button on a downloaded model now shows even when it's your only one (or the one currently in use) — it turns built-in AI off until you pick another. Clicking Start/Use this/Get now immediately shows "Starting…" instead of sitting there looking unresponsive while it loads.

## 0.19.2 — 2026-09-21
- Removed the Today tab. It only re-listed what you'd already dumped; Capture, History and Tasks cover it. The tutorial no longer shows it either.

## 0.19.1 — 2026-09-20
- BrainDump Lite can only be open once now. Launching it again (Start Menu, a double-click, the startup item) brings the window that's already running to the front instead of starting a second copy that fights over your vault.
- New setting: Settings → Data → "Quit when I close the window". Off (the default) keeps the current behaviour — the close button sends the app to the tray. On, the close button quits it for real. Streak reminders only fire while the app is running, so they stop when you quit.

## 0.19.0 — 2026-09-20
- BrainDump Lite now runs on macOS, for both Apple Silicon and Intel Macs. Download the .dmg from the releases page; the app is not notarized yet, so the first launch needs right-click → Open (the friends guide has the steps). It uses the normal Mac title bar and ⌘ shortcuts, sits in the menu bar, comes back when you click the Dock icon, and updates itself like the Windows app. Your data lives in ~/Library/Application Support/BrainDumpLite.
- On a Mac, pick Gemini (free), Claude, OpenAI or your own server for the AI. The built-in local AI is Windows-only for now, so it isn't offered on Mac.
- Under the hood: every release now also starts the packaged backend on each Mac build before publishing, so a broken package can't ship.

## 0.18.2 — 2026-09-20
- Fixes Gemini. Google closed 2.5 Flash to new users and shut down the old search model, so setup failed with a fresh key. The app now asks Google for its current model list, picks the newest free model that actually answers for your key (never a Pro model, so nothing gets billed by surprise), and lets you choose any other model from a dropdown in onboarding and Settings → AI ("Pick best" and "Refresh list" buttons). If a saved model is ever retired, the app swaps in a working one on its own.

## 0.18.1 — 2026-09-20
- Reworked how recurring topics connect. The concept grouping from 0.18.0 was too aggressive (it could fold "home lab" into "home") and the AI prompt grew with every concept you had, so both are gone. Concepts now only merge when they're spelling variants (case, plural, word order). Instead, a new dump is softly linked to earlier dumps whose concepts share a distinctive word (e.g. "internship search" ↔ "internships"), without renaming anything or adding to the prompt. Words that appear across many dumps are ignored, and you can remove any link from the dump page.

## 0.18.0 — 2026-09-20
- Edit anything the AI produced: rename a dump, edit each extracted item's text / first step / type, and add, rename or remove concepts and people. Add or remove links between dumps. Works right after a dump and from History.
- Dump pages now show the cleaned transcript first, with the key-point bullets underneath it.
- "Export .md" (and Settings → "Export all as markdown") opens a Save-as window so you choose where the file goes.
- Capture modes look and feel different: each has its own colour, headline and a short explainer that appears when you pick it. Brainstorm and Therapy are now a chat window (with AI on); Execution is a ruled checklist. Text you type before "Start talking" now becomes your first message instead of being dropped.
- History moved above Today in the left rail.
- Tasks opens on a new "All" tab (every open task, nothing from Done), then Overdue / Today / Upcoming / Someday / Done.
- Graph: a Spacing slider above the graph controls how far apart nodes sit.
- Topics that come up in several dumps now connect: similar concept names ("internships" / "internship applications") are grouped in the graph, concept pages and "Also about", and the AI is told your existing concept names so it reuses them.
- The tutorial is now an interactive replica of the app — click through every tab and try demo versions of capture, history editing, tasks, the graph and more. Nothing you do in it is saved. Replay it from Settings → About.
- Streak reminders are on by default (opt out during setup or in Settings → Data). The "Skip tutorial" button is now in the window corner.

## 0.17.1 — 2026-09-20
- Your current streak now shows right on the Capture screen too, not just Statistics — click it to jump to the full breakdown. Warns you when today's still open.

## 0.17.0 — 2026-09-20
- New Statistics tab: a daily dump streak (gained by dumping once a day, lost after a full empty day — the flame warns you when today's still open), longest and average streak, days dumped, words dumped this week/month/year/all-time, plus the model-activity numbers that used to live under Settings → Stats.
- Onboarding now asks whether to open at startup, with the free-tier "open at startup" being the honest choice: closing the window already just sends it to the tray, this only decides whether it's there when you log in. Shows the actual background footprint for the AI provider you picked (RAM/CPU while idle vs. while a dump is processing).
- The built-in local model now unloads itself after 10 idle minutes and reloads on the next dump — RAM/VRAM back for everything else when you're not actively using it.
- Opt-in notifications (Settings → Data) remind you about today's dump / streak every couple hours, only during waking hours, and only until you've dumped that day.
- The tutorial now covers every tab, including the new Statistics one, and mentions the startup/notification settings.
- `scripts/install_count.py`: a rough, privacy-respecting install count from GitHub's own public release download stats — no telemetry in the app itself. See the README's "Checking install counts" section.

## 0.16.0 — 2026-09-19
- The window no longer looks like a browser tab: a custom titlebar with its own minimize/maximize/close replaces the OS chrome, UI elements (buttons, nav, chips, labels) no longer drag-select like webpage text, right-click no longer shows a browser menu on the app's own chrome, and Ctrl+scroll/Ctrl+=/− page-zoom is disabled.
- Onboarding's "Recommended" badge now checks your hardware: a capable GPU points you at the free built-in local model, otherwise it points at Gemini's free tier instead — with a line explaining why.

## 0.15.0 — 2026-09-19
- First-run setup: pick an AI provider before doing anything else. Free options (Gemini's free tier, the built-in local model) are front and center; Claude and OpenAI are clearly marked as paid, with a cost acknowledgement before you can continue. A step-by-step tutorial walks through getting a free Gemini API key, with `gemini-2.5-flash` recommended for this app.
- A short, skippable tour of the app follows setup — Capture, Today/Tasks, History/Search/Graph, Inbox, and Settings in six slides. Replay it anytime from Settings → About.
- Removed the per-dump "reflection" (the brainstorm/therapy/execution/freeform AI take shown after Processing) — it burned an extra model call on every single dump for a paragraph nobody acted on. Capture modes still pick the tone of a live "Talk it through" conversation.

## 0.14.0 — 2026-09-19
- Graph and Search moved up in the left rail, right under Capture.
- Theme editor: pick every color by hand, name your own theme, and see the whole app repaint live before you save. Edit a built-in theme to start a copy of it.
- Node types are yours to customize: rename or recolor Dumps, Concepts and People from the Graph legend (with a reset), and add your own node types right there too — the AI looks for them from the next dump on.
- Delete a downloaded built-in model to free up space, including the one you're currently using; stray or partial download files can be cleared too.
- Optional "Show AI output as it arrives" panel under Processing, off by default, for watching what each pipeline stage actually produced.
- Removed the Gemma 4 family from the model catalog (e2b/e4b/12b/26b-a4b/31b): a user report showed classify failing outright on it with this app's pinned llama.cpp build. Held back pending a fix or an engine upgrade.

## 0.13.2 — 2026-09-18
- The built-in model catalog grows from 4 to 17 models, from 3B up to 32B: Qwen, Mistral, IBM Granite, Microsoft Phi, Ai2 Olmo and more, including a mixture-of-experts model for bigger GPUs.
- Every model now shows its size, parameter count, quantization, license, the GPU memory it needs, the RAM a CPU-only run needs, and plain-language caveats. Models bigger than your GPU are flagged before you download them.
- New 12, 16 and 24 GB filters, and search now matches model family and license.
- The list is sorted smallest to largest. The recommended model for your GPU can now be a bigger one if your card has the room.
- Only models that answer directly are listed, because ones that think out loud first can run out of response budget.

## 0.13.1 — 2026-09-18
- Fixes the release build. Every release since 0.5.0 failed before producing an installer because the automated tests could not find the app; this is the first one that should reach you. No changes inside the app.

## 0.13.0 — 2026-09-18
- Connect MCP servers: paste the same config block you'd give any other desktop client and their tools appear in the app. Run one from Settings or from Ctrl+K.
- Every tool has its own switch: hidden from the AI, propose-and-confirm, or run freely.
- In a conversation, the AI can now suggest a tool call and show you exactly what it would send before you press Run. Off by default, in Settings → Plugins & MCP → Advanced.
- Plugins: drop a folder of Python in your plugins directory to react to dumps, add actions and propose things. An example plugin ships with the app; anything a plugin proposes waits in the Inbox.

## 0.12.0 — 2026-09-18
- New Inbox: when a dump produces a dated task or event, the app proposes sending it to your connected services and waits. Nothing leaves your machine until you press the button, and you can edit the title and date first.
- Google Calendar connects with one click (Settings → Integrations). Tokens are encrypted with Windows DPAPI, and the app only ever pushes what you approve.
- Todoist connects with a personal API token.
- "Send to…" on any task pushes it straight to Calendar or Todoist.
- Reflect → Plan my day fits your open tasks into the free gaps around your real calendar events, then blocks the ones you pick.

## 0.11.0 — 2026-09-18
- Google Gemini is a provider now (free tier from AI Studio), with embeddings for semantic search.
- Built-in AI has a browsable model catalog: search, filter by VRAM, see tags; nothing downloads until you press Get. "Check for new models" pulls the latest curated list.
- New Settings → Stats: model calls, success rate, latency per stage, tokens and estimated cost per provider, dumps per day, vault growth.

## 0.10.0 — 2026-09-18
- Export any dump, or the whole vault, as Obsidian-compatible markdown with [[wikilinks]] (toggleable).
- Type [[ in the editor to link concepts, people or dumps with autocomplete; explicit links always count.
- Import a folder of markdown notes: each file becomes a dump and runs through the pipeline in the background.
- Multiple vaults: create or add vault folders and switch between them in Settings → Data.
- Git mirror: point at a repo you own and "Sync now" commits a markdown copy of everything plus a backup zip.

## 0.9.0 — 2026-09-18
- The graph knows your item types: every type is a colored node kind you can toggle from the legend (off by default), and Focus dims everything more than two hops from what you select.
- Click a concept or person to browse every dump that mentions it; every dump shows what it's linked from.
- New Today view: the day's dumps in order with their items, a quick-capture box on top, and a way to walk back day by day.
- Reflect opens with an "on this day" card resurfacing an older dump.

## 0.8.0 — 2026-09-18
- Therapy and Brainstorm are now conversations: pick the mode, hit "Talk it through", and the AI replies live while it notes the items it hears. Ending the chat saves it as one dump.
- Unfinished conversations wait in History with a Resume link.
- Optional app lock: set a passphrase in Settings → Data and the app locks at launch and after 10 idle minutes.
- Optional nudge notification when you haven't captured anything for three days (Settings → Data).

## 0.7.0 — 2026-09-18
- Extraction types are yours to customize: add "Question", "Decision", anything — the AI looks for them from the next dump on (Settings → AI → Advanced).
- Every dump now gets a tone (calm, anxious, excited…) and every item an effort estimate, an urgency marker and the time phrase it came from.
- On-device / cloud badge on every dump so you always know where your text went.
- Search finds items too, not just dumps.
- Backup and restore your whole vault as one zip (Settings → Data).
- Move the vault to any folder, e.g. a synced Dropbox/OneDrive folder.

## 0.6.0 — 2026-09-18
- New look: a slim left rail, a focused Capture stage, and History/Tasks as list + detail side by side.
- Ctrl+K command palette: jump anywhere, switch themes, open recent dumps. Ctrl+N starts a new dump.
- Settings reorganised into sections (Appearance, AI, Voice, Data, About); each has an "Advanced" switch so the basics stay simple.
- Themes are now JSON files: import your own, export the current one.
- Bundled Inter font, compact density and reduced-motion options.
- Graph fills the window; toggle dumps/concepts/people from the legend.

## 0.5.0 — 2026-09-18
- BrainDump Lite is now a real Windows app: an installer, a Start Menu entry, its own window (no more black console + browser tab).
- Tray icon: closing the window keeps the app running; right-click → Quit to exit.
- Automatic updates with release notes shown in the app before you install.
- "What's New" panel after every update (Settings → About shows it any time).
- Your existing data and downloaded AI models carry over unchanged.

## 0.4.3 — 2026-07-20
- Built-in local AI engine (llama.cpp) with curated models picked by VRAM.
- Semantic search via a bundled embedding model.
