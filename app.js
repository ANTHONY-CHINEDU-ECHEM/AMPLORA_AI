/* Amplora dashboard. Dependency free: one router, one API client, small views. */
(() => {
  "use strict";

  // ------------------------------------------------------------------ utilities
  const API = "/api/v1";
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const view = $("#view");
  const state = { info: null, skills: [], selectedSkill: null, lastPlan: null };

  const esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (v, d = 0) => (v === null || v === undefined || Number.isNaN(+v) ? "n/a" : (+v).toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d }));
  const money = (v) => (v === null || v === undefined ? "n/a" : "£" + num(v, 2));
  const pct = (v, d = 2) => (v === null || v === undefined ? "n/a" : (v * 100).toFixed(d) + "%");
  const ago = (iso) => {
    if (!iso) return "";
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return "just now";
    if (s < 3600) return Math.floor(s / 60) + " min ago";
    if (s < 86400) return Math.floor(s / 3600) + " h ago";
    return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  };
  const badge = (status) => `<span class="badge ${esc(status)}">${esc(String(status).replace(/_/g, " "))}</span>`;
  const title = (s) => String(s).replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

  function toast(message, bad = false) {
    const el = $("#toast");
    el.textContent = message;
    el.classList.toggle("bad", bad);
    el.classList.remove("hidden");
    clearTimeout(toast.t);
    toast.t = setTimeout(() => el.classList.add("hidden"), 3800);
  }

  async function api(path, options = {}) {
    const headers = { ...(options.body && !(options.body instanceof FormData) ? { "Content-Type": "application/json" } : {}) };
    const key = localStorageGet("amplora_api_key");
    if (key) headers["X-API-Key"] = key;
    const res = await fetch(API + path, { ...options, headers: { ...headers, ...(options.headers || {}) } });
    const text = await res.text();
    const data = text ? JSON.parse(text) : null;
    if (!res.ok) throw new Error((data && (data.detail?.[0]?.msg || data.detail)) || res.statusText);
    return data;
  }
  function localStorageGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
  function localStorageSet(k, v) { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } }

  // Minimal, safe Markdown renderer (escapes first, then formats).
  function md(src) {
    const lines = esc(src || "").split("\n");
    let html = "", list = null;
    const inline = (t) => t
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|\W)\*(?!\s)(.+?)\*(?=\W|$)/g, "$1<em>$2</em>")
      .replace(/\[(.+?)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    const close = () => { if (list) { html += `</${list}>`; list = null; } };
    for (const raw of lines) {
      const line = raw.trimEnd();
      const ul = line.match(/^\s*[*\u2022-]\s+(.*)/), ol = line.match(/^\s*\d+\.\s+(.*)/), h = line.match(/^(#{1,4})\s+(.*)/);
      if (ul || ol) {
        const tag = ul ? "ul" : "ol";
        if (list !== tag) { close(); html += `<${tag}>`; list = tag; }
        html += `<li>${inline((ul || ol)[1])}</li>`;
      } else if (h) { close(); html += `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`; }
      else if (!line.trim()) { close(); }
      else { close(); html += `<p>${inline(line)}</p>`; }
    }
    close();
    return html;
  }

  function bars(rows, key, labelKey = "channel", fmt = (v) => num(v), ink = false) {
    const max = Math.max(...rows.map((r) => +r[key] || 0), 1);
    return `<div class="bars">${rows.map((r) => `
      <div class="bar"><div class="ellipsis" title="${esc(r[labelKey])}">${esc(r[labelKey])}</div>
        <div class="track"><div class="fill ${ink ? "ink" : ""}" style="width:${(100 * (+r[key] || 0)) / max}%"></div></div>
        <div class="val">${fmt(r[key])}</div></div>`).join("")}</div>`;
  }

  function ring(score) {
    const r = 34, c = 2 * Math.PI * r, s = Math.max(0, Math.min(100, score || 0));
    const colour = s >= 80 ? "#138a4b" : s >= 60 ? "#a86400" : "#c2261b";
    return `<svg class="score-ring" viewBox="0 0 84 84" role="img" aria-label="Score ${s}">
      <circle cx="42" cy="42" r="${r}" fill="none" stroke="#f0f0f3" stroke-width="8"/>
      <circle cx="42" cy="42" r="${r}" fill="none" stroke="${colour}" stroke-width="8" stroke-linecap="round"
        stroke-dasharray="${(c * s) / 100} ${c}" transform="rotate(-90 42 42)"/>
      <text x="42" y="47" text-anchor="middle" font-size="18" font-weight="700" fill="#111114">${s}</text></svg>`;
  }

  // ------------------------------------------------------------------ router
  const routes = {};
  function route(name, fn) { routes[name] = fn; }
  async function render() {
    const name = (location.hash.replace(/^#\//, "") || "overview").split("?")[0];
    $$(".sidebar nav a").forEach((a) => a.classList.toggle("active", a.dataset.route === name));
    const fn = routes[name] || routes.overview;
    view.innerHTML = `<div class="empty"><span class="spinner"></span></div>`;
    try { await fn(); } catch (err) { view.innerHTML = `<div class="card empty">Could not load this view: ${esc(err.message)}</div>`; }
    view.focus({ preventScroll: true });
    refreshBadges();
  }
  window.addEventListener("hashchange", render);

  async function refreshBadges() {
    try {
      const pending = await api("/actions?status=pending");
      const b = $("#badge-approvals");
      b.textContent = pending.length;
      b.classList.toggle("hidden", pending.length === 0);
    } catch { /* offline */ }
  }

  async function loadInfo() {
    state.info = await api("/info");
    const chip = $("#mode-chip");
    chip.textContent = state.info.dry_run ? "Dry run" : "Live";
    chip.classList.toggle("live", !state.info.dry_run);
    $("#provider-chip").textContent = "LLM: " + state.info.provider_chain.join(" → ");
  }

  // ------------------------------------------------------------------ overview
  route("overview", async () => {
    await loadInfo();
    const [runs, artifacts, integrations] = await Promise.all([api("/runs?limit=6"), api("/artifacts?limit=6"), api("/integrations")]);
    const s = state.info.stats;
    view.innerHTML = `
      <div class="page-head"><div><h1>Good to see you</h1><p>${esc(state.info.brand)} · ${state.info.skills} marketing skills ready</p></div>
        <a class="btn accent" href="#/agent">New task</a></div>
      <div class="grid">
        <div class="card hero"><h2>What should we grow today?</h2>
          <p>Describe an outcome. Amplora plans the work, uses its skills across SEO, content, social, email, ads and analytics, and queues anything that publishes for your approval.</p>
          <div class="chips">${["Plan a six week LinkedIn and email launch for our new analytics course",
            "Audit the SEO of our pricing page and fix the top issues",
            "Write five Instagram posts announcing our spring sale",
            "Draft Google search ads for payroll software for charities"].map((p) => `<button data-prompt="${esc(p)}">${esc(p)}</button>`).join("")}</div></div>
        <div class="grid g5">
          ${[["Agent runs", s.runs, "all time"], ["Artifacts", s.artifacts, "posts, ads, reports"], ["Campaigns", s.campaigns, "planned"],
             ["Approvals", s.pending_actions, "awaiting review"], ["Scheduled", s.scheduled_posts, "posts queued"]]
            .map(([k, v, d]) => `<div class="card stat"><div class="k">${k}</div><div class="v">${num(v)}</div><div class="d">${d}</div></div>`).join("")}
        </div>
        <div class="grid g2">
          <div class="card"><h2>Recent runs <a class="muted" href="#/agent">Open agent</a></h2><div class="list">
            ${runs.length ? runs.map((r) => `<div class="item"><div class="grow"><div class="ellipsis"><b>${esc(r.goal)}</b></div>
              <div class="muted small">${ago(r.created_at)} · ${(r.steps || []).map((x) => esc(x.tool)).join(", ") || "no tools"} · ${num(r.usage?.total_tokens)} tokens</div></div>${badge(r.status)}</div>`).join("")
              : `<div class="empty">No runs yet. Try one of the prompts above.</div>`}</div></div>
          <div class="card"><h2>Latest work <a class="muted" href="#/library">Library</a></h2><div class="list">
            ${artifacts.length ? artifacts.map((a) => `<div class="item"><span class="badge accent">${esc(a.kind.replace(/_/g, " "))}</span>
              <div class="grow ellipsis">${esc(a.title)}</div><span class="muted small">${ago(a.created_at)}</span></div>`).join("")
              : `<div class="empty">Generated posts, ads, audits and reports will appear here.</div>`}</div></div>
        </div>
        <div class="card"><h2>Channels <span class="muted">${state.info.dry_run ? "dry run: nothing is sent" : "live publishing"}</span></h2>
          <table class="t"><thead><tr><th>Connector</th><th>Channels</th><th>Mode</th><th>Setup</th></tr></thead><tbody>
          ${integrations.map((i) => `<tr><td><b>${esc(i.label)}</b></td><td class="muted">${esc(i.channels.join(", "))}</td><td>${badge(i.mode)}</td>
            <td class="muted small">${i.configured ? "Configured" : esc(i.missing.join(", ") || "No credentials needed")}</td></tr>`).join("")}
          </tbody></table></div>
      </div>`;
    $$("[data-prompt]").forEach((b) => b.addEventListener("click", () => { sessionStorage.setItem("amplora_prompt", b.dataset.prompt); location.hash = "#/agent"; }));
  });

  // ------------------------------------------------------------------ agent
  route("agent", async () => {
    const preset = sessionStorage.getItem("amplora_prompt") || "";
    sessionStorage.removeItem("amplora_prompt");
    const runs = await api("/runs?limit=12");
    view.innerHTML = `
      <div class="page-head"><div><h1>Agent</h1><p>Give Amplora a goal. Watch each step as it plans, uses skills and reports back.</p></div></div>
      <div class="console">
        <div class="grid">
          <div class="card composer">
            <textarea id="goal" placeholder="e.g. Plan a two week Instagram campaign for our new vegan menu, with posts and a budget split">${esc(preset)}</textarea>
            <div class="row" style="margin-top:10px">
              <div class="chips">${["Write a blog post on email marketing for dentists", "Score these subject lines: Spring sale is here, 5 ways to save time", "Plan a webinar campaign for UK HR leaders"]
                .map((p) => `<button data-p="${esc(p)}">${esc(p)}</button>`).join("")}</div>
              <span class="spacer"></span>
              <button id="go" class="btn primary">Run agent</button>
            </div>
          </div>
          <div id="trace" class="timeline"></div>
          <div id="answer"></div>
        </div>
        <div class="card"><h2>History</h2><div class="list" id="history">
          ${runs.map((r) => `<div class="item" data-run="${r.id}" style="cursor:pointer"><div class="grow"><div class="ellipsis">${esc(r.goal)}</div>
            <div class="muted small">${ago(r.created_at)} · ${esc(r.provider)}</div></div>${badge(r.status)}</div>`).join("") || `<div class="empty">No runs yet.</div>`}
        </div></div>
      </div>`;
    $$("[data-p]").forEach((b) => b.addEventListener("click", () => ($("#goal").value = b.dataset.p)));
    $("#go").addEventListener("click", runAgent);
    $("#goal").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) runAgent(); });
    $$("[data-run]").forEach((el) => el.addEventListener("click", () => showRun(el.dataset.run)));
    if (preset) runAgent();
  });

  function traceItem(kind, icon, titleHtml, bodyHtml = "") {
    const el = document.createElement("div");
    el.className = `tl ${kind}`;
    el.innerHTML = `<div class="dot">${icon}</div><div class="body"><div class="title">${titleHtml}</div>${bodyHtml}</div>`;
    $("#trace").appendChild(el);
    return el;
  }

  function renderAnswer(answer, status, usage) {
    $("#answer").innerHTML = `<div class="card"><h2>Result ${badge(status)} <span class="muted">${num(usage?.input_tokens)} in · ${num(usage?.output_tokens)} out tokens</span></h2>
      <div class="answer">${md(answer)}</div></div>`;
  }

  async function runAgent() {
    const goal = $("#goal").value.trim();
    if (goal.length < 3) return toast("Describe what you want first.", true);
    const btn = $("#go");
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Working`;
    $("#trace").innerHTML = "";
    $("#answer").innerHTML = "";
    let thinking = null;
    try {
      const headers = { "Content-Type": "application/json" };
      const key = localStorageGet("amplora_api_key");
      if (key) headers["X-API-Key"] = key;
      const res = await fetch(API + "/agent/stream", { method: "POST", headers, body: JSON.stringify({ goal }) });
      if (!res.ok || !res.body) throw new Error(res.statusText);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf("\n\n")) >= 0) {
          const chunk = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);
          const dataLine = chunk.split("\n").find((l) => l.startsWith("data: "));
          if (!dataLine) continue;
          const ev = JSON.parse(dataLine.slice(6));
          if (thinking) { thinking.remove(); thinking = null; }
          if (ev.type === "thinking") thinking = traceItem("", '<span class="spinner"></span>', `<span class="muted">Step ${ev.step}: planning the next action</span>`);
          if (ev.type === "tool_call") traceItem("call", "→", `<span class="mono">${esc(ev.data.tool)}</span>`,
            `<details><summary class="muted small">Arguments</summary><pre class="json">${esc(JSON.stringify(ev.data.arguments, null, 2))}</pre></details>`);
          if (ev.type === "tool_result") {
            const d = ev.data;
            if (d.approval_required) traceItem("pending", "!", `Approval required ${badge("pending")}`, `<div class="muted small">Action ${esc(d.action_id)} is waiting in <a href="#/approvals">Approvals</a>. Nothing was published.</div>`);
            else if (d.ok) traceItem("ok", "✓", `<span class="mono">${esc(d.tool)}</span> ${badge("ok")} <span class="muted small">${d.duration_ms} ms</span>`,
              `<details><summary class="muted small">Output</summary><pre class="json">${esc(JSON.stringify(d.data, null, 2).slice(0, 6000))}</pre></details>`);
            else traceItem("bad", "×", `<span class="mono">${esc(d.tool)}</span> ${badge("failed")}`, `<div class="small">${esc(d.error)}</div>`);
          }
          if (ev.type === "final") renderAnswer(ev.data.answer, ev.data.status, ev.data.usage);
          if (ev.type === "error") traceItem("bad", "×", "Run failed", `<div class="small">${esc(ev.data.error)}</div>`);
        }
      }
    } catch (err) {
      toast("Run failed: " + err.message, true);
    } finally {
      if (thinking) thinking.remove();
      btn.disabled = false;
      btn.textContent = "Run agent";
      refreshBadges();
    }
  }

  async function showRun(id) {
    const r = await api("/runs/" + id);
    $("#goal").value = r.goal;
    $("#trace").innerHTML = "";
    for (const s of r.steps || []) {
      traceItem("call", "→", `<span class="mono">${esc(s.tool)}</span>`);
      const res = s.result || {};
      if (res.approval_required) traceItem("pending", "!", `Approval required ${badge("pending")}`);
      else if (res.ok) traceItem("ok", "✓", `<span class="mono">${esc(s.tool)}</span> ${badge("ok")}`,
        `<details><summary class="muted small">Output</summary><pre class="json">${esc(JSON.stringify(res.data, null, 2).slice(0, 6000))}</pre></details>`);
      else traceItem("bad", "×", `<span class="mono">${esc(s.tool)}</span>`, `<div class="small">${esc(res.error)}</div>`);
    }
    renderAnswer(r.final_answer, r.status, r.usage);
  }

  // ------------------------------------------------------------------ campaigns
  route("campaigns", async () => {
    const campaigns = await api("/campaigns");
    view.innerHTML = `
      <div class="page-head"><div><h1>Campaign autopilot</h1><p>From a short brief to strategy, budget split, calendar, tracking and first drafts.</p></div></div>
      <div class="grid">
        <div class="card"><h2>New campaign brief</h2>
          <form id="brief" class="form-grid">
            <label class="field full">Product or offer<input type="text" name="product" required value="Online data analytics bootcamp"></label>
            <label class="field">Objective<select name="objective">${["leads", "signups", "sales", "awareness", "traffic", "event", "retention", "app_installs"].map((o) => `<option ${o === "signups" ? "selected" : ""}>${o}</option>`).join("")}</select></label>
            <label class="field">Audience<input type="text" name="audience" value="UK career changers aged 25 to 40"></label>
            <label class="field">Budget (GBP)<input type="number" name="budget" value="8000" min="0" step="100"></label>
            <label class="field">Duration (weeks)<input type="number" name="weeks" value="6" min="1" max="26"></label>
            <label class="field full">Landing page<input type="url" name="landing_page" value="https://example.com/bootcamp"></label>
            <div class="row full"><label class="check"><input type="checkbox" name="generate_assets" checked> Draft social posts, email and ads</label>
              <span class="spacer"></span><button class="btn primary" id="plan-btn" type="submit">Plan campaign</button></div>
          </form></div>
        <div id="plan"></div>
        <div class="card"><h2>All campaigns</h2>
          ${campaigns.length ? `<table class="t"><thead><tr><th>Name</th><th>Objective</th><th class="num">Budget</th><th>Status</th><th>Created</th></tr></thead><tbody>
            ${campaigns.map((c) => `<tr data-c="${c.id}" style="cursor:pointer"><td><b>${esc(c.name)}</b></td><td>${esc(c.objective)}</td><td class="num">${money(c.budget)}</td><td>${badge(c.status)}</td><td class="muted">${ago(c.created_at)}</td></tr>`).join("")}
            </tbody></table>` : `<div class="empty">No campaigns yet.</div>`}</div>
      </div>`;
    $("#brief").addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      const body = { product: f.get("product"), objective: f.get("objective"), audience: f.get("audience"), budget: +f.get("budget"),
        weeks: +f.get("weeks"), landing_page: f.get("landing_page"), generate_assets: f.get("generate_assets") === "on" };
      const btn = $("#plan-btn");
      btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> Planning`;
      try {
        const res = await api("/campaigns", { method: "POST", body: JSON.stringify(body) });
        if (!res.ok) throw new Error(res.error);
        renderPlan(res.data);
        toast("Campaign planned and saved.");
      } catch (err) { toast(err.message, true); }
      finally { btn.disabled = false; btn.textContent = "Plan campaign"; }
    });
    $$("[data-c]").forEach((row) => row.addEventListener("click", async () => renderPlan((await api("/campaigns/" + row.dataset.c)).plan)));
    if (state.lastPlan) renderPlan(state.lastPlan);
  });

  function calendarGrid(entries, start, days = 14) {
    const s = new Date(start + "T00:00:00");
    const cells = [];
    for (let i = 0; i < days; i++) {
      const d = new Date(s); d.setDate(s.getDate() + i);
      const iso = d.toISOString().slice(0, 10);
      const posts = entries.filter((e) => e.date === iso);
      cells.push(`<div class="day"><div class="d">${d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric" })}</div>
        ${posts.map((p) => `<div class="post ${esc(p.platform)}" title="${esc(p.theme)}">${esc(p.time)} ${esc(p.pillar)}</div>`).join("")}</div>`);
    }
    return `<div class="cal">${cells.join("")}</div>`;
  }

  function renderPlan(plan) {
    state.lastPlan = plan;
    const s = plan.strategy, alloc = plan.budget?.plan?.allocation || [];
    const assets = plan.assets || {};
    const tabs = Object.keys(assets);
    $("#plan").innerHTML = `
      <div class="grid">
        <div class="card"><div class="row"><div><div class="muted small">${esc(plan.dates.start)} to ${esc(plan.dates.end)} · ${plan.dates.weeks} weeks · ${esc(plan.objective)}</div>
          <h2 style="font-size:20px;margin:4px 0 0">${esc(plan.name)}</h2></div><span class="spacer"></span>${badge("draft")}</div>
          <div class="kv" style="margin-top:14px"><div class="k">Big idea</div><div>${esc(s.big_idea)}</div><div class="k">Key message</div><div><b>${esc(s.key_message)}</b></div>
            <div class="k">Audience</div><div>${esc(s.audience_summary)}</div></div></div>
        <div class="grid g2">
          <div class="card"><h2>Budget allocation <span class="muted">${money(plan.budget.total)}</span></h2>
            ${alloc.length ? bars(alloc, "spend", "channel", money) + `<div class="muted small" style="margin-top:10px">Expected conversions ${num(plan.budget.plan.expected_conversions, 1)} · blended CPA ${money(plan.budget.plan.blended_cpa)}</div>` : `<div class="empty">No paid channels.</div>`}</div>
          <div class="card"><h2>KPI targets</h2><table class="t"><tbody>${s.kpis.map((k) => `<tr><td><b>${esc(k.metric)}</b><div class="muted small">${esc(k.rationale)}</div></td><td class="num">${esc(k.target)}</td></tr>`).join("")}</tbody></table></div>
        </div>
        <div class="grid g2">
          <div class="card"><h2>Channel roles</h2><table class="t"><thead><tr><th>Channel</th><th>Stage</th><th>Role</th></tr></thead><tbody>
            ${s.channels.map((c) => `<tr><td><b>${esc(c.channel)}</b> ${c.paid ? '<span class="badge accent">paid</span>' : '<span class="badge">organic</span>'}</td><td>${esc(c.funnel_stage)}</td><td class="muted">${esc(c.role)}</td></tr>`).join("")}</tbody></table></div>
          <div class="card"><h2>Timeline</h2><div class="list">${s.phases.map((p) => `<div class="item"><span class="badge">Wk ${p.start_week} to ${p.end_week}</span><div class="grow"><b>${esc(p.name)}</b><div class="muted small">${esc(p.focus)}</div></div></div>`).join("")}</div>
            <h3>Objectives</h3><ul>${s.smart_objectives.map((o) => `<li>${esc(o)}</li>`).join("")}</ul></div>
        </div>
        <div class="card"><h2>Content calendar <span class="muted">${plan.calendar.total_posts} posts · ${esc(plan.calendar.platforms.join(", "))}</span></h2>${calendarGrid(plan.calendar.entries, plan.dates.start)}</div>
        ${tabs.length ? `<div class="card"><h2>Drafted assets</h2><div class="tabs">${tabs.map((t, i) => `<button data-tab="${t}" class="${i === 0 ? "active" : ""}">${title(t)}</button>`).join("")}</div><div id="asset-body"></div></div>` : ""}
      </div>`;
    const showTab = (t) => {
      $$("[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
      $("#asset-body").innerHTML = renderAsset(t, assets[t]);
    };
    $$("[data-tab]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
    if (tabs.length) showTab(tabs[0]);
  }

  function renderAsset(kind, a) {
    if (kind === "social") return `<div class="grid g3">${a.posts.map((p) => `<div class="post-card"><div class="row"><span class="badge accent">${esc(p.platform)}</span><span class="muted small">${p.char_count}/${p.char_limit} chars</span><span class="spacer"></span>${badge(p.compliance.passed ? "pass" : "fail")}</div><div class="txt">${esc(p.text)}</div><div class="muted small">Visual: ${esc(p.visual_brief)}</div></div>`).join("")}</div>`;
    if (kind === "email") return `<div class="grid g2"><div><h3>Recommended subject</h3><p><b>${esc(a.recommended_subject)}</b></p><h3>Subject scores</h3>${bars(a.subject_scores, "score", "subject", (v) => v, true)}<h3>Preheader</h3><p>${esc(a.preheader)}</p></div><div><h3>Preview</h3><iframe title="Email preview" style="width:100%;height:420px;border:1px solid var(--line);border-radius:10px" srcdoc="${esc(a.html)}"></iframe></div></div>`;
    if (kind === "search_ads") return `<div class="grid g2"><div><h3>Headlines</h3><table class="t"><tbody>${a.headlines.map((h) => `<tr><td>${esc(h.text)}</td><td class="num muted">${h.chars}/30</td></tr>`).join("")}</tbody></table></div><div><h3>Descriptions</h3><table class="t"><tbody>${a.descriptions.map((d) => `<tr><td>${esc(d.text)}</td><td class="num muted">${d.chars}/90</td></tr>`).join("")}</tbody></table><h3>Keywords</h3><p class="mono">${esc([...a.keywords.exact, ...a.keywords.phrase].join("  "))}</p></div></div>`;
    return `<pre class="json">${esc(JSON.stringify(a, null, 2))}</pre>`;
  }

  // ------------------------------------------------------------------ studio
  route("studio", async () => {
    if (!state.skills.length) state.skills = await api("/skills");
    const cats = [...new Set(state.skills.map((s) => s.category))];
    view.innerHTML = `
      <div class="page-head"><div><h1>Skill studio</h1><p>Run any of the ${state.skills.length} skills directly. Forms are generated from each skill's schema.</p></div></div>
      <div class="studio">
        <div class="card skill-list">${cats.map((c) => `<div class="cat">${esc(c)}</div>${state.skills.filter((s) => s.category === c).map((s) => `<button data-skill="${s.name}">${esc(s.name)}</button>`).join("")}`).join("")}</div>
        <div id="skill-pane" class="grid"></div>
      </div>`;
    $$("[data-skill]").forEach((b) => b.addEventListener("click", () => openSkill(b.dataset.skill)));
    openSkill(state.selectedSkill || "write_social_posts");
  });

  const LONG_FIELDS = /(text|html|body|source|content|review|csv|markdown|problem|context|message|note)/i;
  function resolve(schema) {
    if (schema.anyOf) { const opt = schema.anyOf.find((s) => s.type !== "null"); return { ...opt, ...schema, anyOf: undefined, nullable: true }; }
    return schema;
  }
  function fieldHtml(name, raw, required, example) {
    const s = resolve(raw);
    const label = `${title(name)}${required ? ' <span style="color:var(--accent)">*</span>' : ""}`;
    const hint = s.description ? `<span class="hint">${esc(s.description)}</span>` : "";
    const val = example !== undefined ? example : s.default;
    const id = `f-${name}`;
    if (s.enum) return `<label class="field">${label}<select id="${id}" data-name="${name}" data-kind="string">${s.nullable && !required ? "<option value=''></option>" : ""}${s.enum.map((o) => `<option ${o === val ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>${hint}</label>`;
    if (s.type === "boolean") return `<label class="field"><span class="check"><input type="checkbox" id="${id}" data-name="${name}" data-kind="boolean" ${val ? "checked" : ""}> ${label}</span>${hint}</label>`;
    if (s.type === "integer" || s.type === "number") return `<label class="field">${label}<input type="number" id="${id}" data-name="${name}" data-kind="number" step="${s.type === "integer" ? 1 : "any"}" value="${val ?? ""}">${hint}</label>`;
    if (s.type === "array" && (s.items?.type === "string" || resolve(s.items || {}).enum)) return `<label class="field full">${label}<textarea id="${id}" data-name="${name}" data-kind="lines" rows="3" placeholder="One per line">${esc((val || []).join("\n"))}</textarea>${hint}</label>`;
    if (s.type === "array" || s.type === "object" || (!s.type && s.properties)) return `<label class="field full">${label}<textarea class="mono" id="${id}" data-name="${name}" data-kind="json" rows="6" placeholder="JSON">${val !== undefined ? esc(JSON.stringify(val, null, 2)) : ""}</textarea>${hint}</label>`;
    const long = LONG_FIELDS.test(name) || (s.maxLength || 0) > 300;
    return long
      ? `<label class="field full">${label}<textarea id="${id}" data-name="${name}" data-kind="string" rows="5">${esc(val ?? "")}</textarea>${hint}</label>`
      : `<label class="field">${label}<input type="text" id="${id}" data-name="${name}" data-kind="string" value="${esc(val ?? "")}">${hint}</label>`;
  }

  function openSkill(name) {
    const skill = state.skills.find((s) => s.name === name) || state.skills[0];
    state.selectedSkill = skill.name;
    $$("[data-skill]").forEach((b) => b.classList.toggle("active", b.dataset.skill === skill.name));
    const props = skill.parameters.properties || {}, req = new Set(skill.parameters.required || []);
    const example = skill.examples?.[0] || {};
    $("#skill-pane").innerHTML = `
      <div class="card"><div class="row"><h2 class="mono" style="margin:0">${esc(skill.name)}</h2>${badge(skill.side_effect ? "pending" : skill.uses_llm ? "accent" : "ok").replace(/>[^<]+</, `>${skill.side_effect ? "needs approval" : skill.uses_llm ? "AI" : "compute"}<`)}</div>
        <p class="muted">${esc(skill.description)}</p>
        <form id="skill-form" class="form-grid">${Object.entries(props).map(([k, v]) => fieldHtml(k, v, req.has(k), example[k])).join("")}
          <div class="row full"><span class="spacer"></span><button class="btn primary" id="run-skill" type="submit">Run skill</button></div></form></div>
      <div id="skill-out"></div>`;
    $("#skill-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const args = {};
      try {
        for (const el of $$("[data-name]", e.target)) {
          const k = el.dataset.name, kind = el.dataset.kind;
          if (kind === "boolean") { args[k] = el.checked; continue; }
          const v = el.value.trim();
          if (!v) continue;
          if (kind === "number") args[k] = +v;
          else if (kind === "lines") args[k] = v.split("\n").map((x) => x.trim()).filter(Boolean);
          else if (kind === "json") args[k] = JSON.parse(v);
          else args[k] = v;
        }
      } catch (err) { return toast("Invalid JSON: " + err.message, true); }
      const btn = $("#run-skill");
      btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> Running`;
      try {
        const res = await api(`/skills/${skill.name}/invoke`, { method: "POST", body: JSON.stringify({ arguments: args }) });
        $("#skill-out").innerHTML = renderResult(res);
        if (res.approval_required) refreshBadges();
      } catch (err) { toast(err.message, true); }
      finally { btn.disabled = false; btn.textContent = "Run skill"; }
    });
  }

  function renderResult(res) {
    if (!res.ok) return `<div class="card"><h2>Failed ${badge("failed")}</h2><p>${esc(res.error)}</p></div>`;
    if (res.approval_required) return `<div class="card"><h2>Queued for approval ${badge("pending")}</h2><p>Action <span class="mono">${esc(res.action_id)}</span> is waiting in <a href="#/approvals">Approvals</a>.</p></div>`;
    const d = res.data || {};
    let rich = "";
    if (typeof d.score === "number" && Array.isArray(d.checks)) {
      rich = `<div class="row" style="gap:18px">${ring(d.score)}<div><div style="font-size:18px;font-weight:700">${d.grade ? "Grade " + esc(d.grade) : "Score"}</div><div class="muted">${d.checks.filter((c) => c.status === "pass").length} of ${d.checks.length} checks passed</div></div></div>
        <table class="t" style="margin-top:12px"><thead><tr><th>Check</th><th>Status</th><th>Detail</th><th>Recommendation</th></tr></thead><tbody>${d.checks.map((c) => `<tr><td><b>${esc(c.label)}</b></td><td>${badge(c.status)}</td><td class="muted">${esc(c.detail)}</td><td>${esc(c.recommendation || "")}</td></tr>`).join("")}</tbody></table>`;
    } else if (Array.isArray(d.posts)) {
      rich = `<div class="grid g2">${d.posts.map((p) => `<div class="post-card"><div class="row"><span class="badge accent">${esc(p.platform)}</span><span class="muted small">${p.char_count}/${p.char_limit}</span><span class="spacer"></span>${badge(p.compliance?.passed ? "pass" : "fail")}</div><div class="txt">${esc(p.text)}</div></div>`).join("")}</div>`;
    } else if (d.body_markdown) {
      rich = `<div class="answer">${md(d.body_markdown)}</div>`;
    } else if (Array.isArray(d.allocation)) {
      rich = bars(d.allocation, "spend", "channel", money) + `<p class="muted small">Expected conversions ${num(d.expected_conversions, 1)} · blended CPA ${money(d.blended_cpa)}</p>`;
    } else if (d.verdict) {
      rich = `<p style="font-size:16px"><b>${esc(d.verdict)}</b></p>`;
    }
    return `<div class="card"><h2>Result ${badge("ok")} <span class="muted">${res.duration_ms} ms</span></h2>${rich}
      <details ${rich ? "" : "open"}><summary class="muted small">Raw JSON</summary><pre class="json">${esc(JSON.stringify(d, null, 2))}</pre></details></div>`;
  }

  // ------------------------------------------------------------------ analytics
  route("analytics", async () => {
    view.innerHTML = `
      <div class="page-head"><div><h1>Analytics</h1><p>Upload campaign data for KPIs by channel, anomalies and prioritised insights.</p></div>
        <div class="row"><button class="btn" id="sample">Load sample data</button><label class="btn primary">Upload CSV<input id="csv" type="file" accept=".csv" hidden></label></div></div>
      <div id="report"><div class="card drop">Expected columns: date, channel, campaign, impressions, clicks, spend, conversions, revenue. Common export names are recognised automatically.</div></div>`;
    const upload = async (file) => {
      const fd = new FormData(); fd.append("file", file);
      $("#report").innerHTML = `<div class="empty"><span class="spinner"></span></div>`;
      try { renderReport(await api("/analytics/upload", { method: "POST", body: fd })); } catch (err) { toast(err.message, true); }
    };
    $("#csv").addEventListener("change", (e) => e.target.files[0] && upload(e.target.files[0]));
    $("#sample").addEventListener("click", async () => {
      const blob = await (await fetch("/static/sample_campaign_data.csv")).blob();
      upload(new File([blob], "sample_campaign_data.csv", { type: "text/csv" }));
    });
  });

  function renderReport(r) {
    const o = r.overall;
    $("#report").innerHTML = `<div class="grid">
      <div class="grid g5">${[["Spend", money(o.spend)], ["Conversions", num(o.conversions)], ["CPA", money(o.cpa)], ["ROAS", o.roas ? o.roas + "x" : "n/a"], ["CTR", pct(o.ctr)]]
        .map(([k, v]) => `<div class="card stat"><div class="k">${k}</div><div class="v">${v}</div><div class="d">${r.period ? esc(r.period.start) + " to " + esc(r.period.end) : ""}</div></div>`).join("")}</div>
      <div class="card"><h2>Insights</h2><ul>${r.insights.map((i) => `<li>${esc(i)}</li>`).join("") || "<li>No material insights.</li>"}</ul></div>
      <div class="grid g2"><div class="card"><h2>Spend by channel</h2>${bars(r.by_channel, "spend", "channel", money)}</div>
        <div class="card"><h2>Conversions by channel</h2>${bars(r.by_channel, "conversions", "channel", (v) => num(v), true)}</div></div>
      <div class="card"><h2>Channel performance</h2><table class="t"><thead><tr><th>Channel</th><th class="num">Spend</th><th class="num">Share</th><th class="num">CTR</th><th class="num">CVR</th><th class="num">Conv.</th><th class="num">CPA</th><th class="num">ROAS</th></tr></thead><tbody>
        ${r.by_channel.map((c) => `<tr><td><b>${esc(c.channel)}</b></td><td class="num">${money(c.spend)}</td><td class="num">${pct(c.spend_share, 1)}</td><td class="num">${pct(c.ctr)}</td><td class="num">${pct(c.cvr)}</td><td class="num">${num(c.conversions)}</td><td class="num">${money(c.cpa)}</td><td class="num">${c.roas ?? "n/a"}</td></tr>`).join("")}</tbody></table></div>
      ${r.anomalies.length ? `<div class="card"><h2>Anomalies <span class="muted">robust z score</span></h2><table class="t"><thead><tr><th>Date</th><th>Channel</th><th>Metric</th><th class="num">Value</th><th class="num">Median</th><th>Direction</th></tr></thead><tbody>
        ${r.anomalies.map((a) => `<tr><td>${esc(a.date)}</td><td>${esc(a.channel)}</td><td>${esc(a.metric)}</td><td class="num">${num(a.value, 1)}</td><td class="num">${num(a.median, 1)}</td><td>${badge(a.direction === "spike" ? "warn" : "fail").replace(/>[^<]+</, `>${a.direction}<`)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    </div>`;
  }

  // ------------------------------------------------------------------ approvals
  route("approvals", async () => {
    const [pending, all] = await Promise.all([api("/actions?status=pending"), api("/actions")]);
    const decided = all.filter((a) => a.status !== "pending").slice(0, 20);
    view.innerHTML = `
      <div class="page-head"><div><h1>Approvals</h1><p>Every action that would publish, send or schedule waits here for a human decision.</p></div></div>
      <div class="grid">
        <div class="card"><h2>Waiting for you <span class="muted">${pending.length} pending</span></h2>
          ${pending.length ? pending.map((a) => `<div class="post-card" style="margin-bottom:10px"><div class="row"><span class="mono"><b>${esc(a.tool)}</b></span>${badge("pending")}<span class="muted small">${ago(a.created_at)}</span><span class="spacer"></span>
            <button class="btn sm" data-reject="${a.id}">Reject</button><button class="btn sm primary" data-approve="${a.id}">Approve</button></div>
            <pre class="json">${esc(JSON.stringify(a.arguments, null, 2))}</pre></div>`).join("") : `<div class="empty">Nothing is waiting. Publishing requests from the agent will appear here.</div>`}</div>
        <div class="card"><h2>History</h2>${decided.length ? `<table class="t"><thead><tr><th>Tool</th><th>Status</th><th>Decided</th><th>Outcome</th></tr></thead><tbody>
          ${decided.map((a) => `<tr><td class="mono">${esc(a.tool)}</td><td>${badge(a.status)}</td><td class="muted">${ago(a.decided_at)}</td><td class="muted small">${esc(outcome(a))}</td></tr>`).join("")}</tbody></table>` : `<div class="empty">No decisions yet.</div>`}</div>
      </div>`;
    $$("[data-approve]").forEach((b) => b.addEventListener("click", async () => {
      b.disabled = true;
      try { const r = await api(`/actions/${b.dataset.approve}/approve`, { method: "POST" }); toast(r.status === "executed" ? "Approved and executed." : "Execution failed: " + (r.result?.error || "")); render(); }
      catch (err) { toast(err.message, true); b.disabled = false; }
    }));
    $$("[data-reject]").forEach((b) => b.addEventListener("click", async () => {
      try { await api(`/actions/${b.dataset.reject}/reject`, { method: "POST", body: JSON.stringify({ reason: "Rejected in dashboard" }) }); toast("Rejected."); render(); }
      catch (err) { toast(err.message, true); }
    }));
  });

  function outcome(a) {
    const r = a.result || {}, d = r.data || {};
    if (r.reason) return "Reason: " + r.reason;
    if (r.error) return r.error;
    if (d.publish_at) return "Scheduled for " + new Date(d.publish_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
    if (d.status === "dry_run") return "Dry run: request prepared, not sent";
    return d.note || d.status || "";
  }

  // ------------------------------------------------------------------ library
  route("library", async () => {
    const items = await api("/artifacts?limit=200");
    const kinds = [...new Set(items.map((a) => a.kind))];
    view.innerHTML = `
      <div class="page-head"><div><h1>Library</h1><p>Everything Amplora has produced, saved and searchable.</p></div>
        <select id="kind" style="width:220px"><option value="">All types</option>${kinds.map((k) => `<option value="${k}">${title(k)}</option>`).join("")}</select></div>
      <div class="grid g2"><div class="card"><div class="list" id="items"></div></div><div id="detail"></div></div>`;
    const draw = (kind) => {
      const rows = items.filter((a) => !kind || a.kind === kind);
      $("#items").innerHTML = rows.length ? rows.map((a) => `<div class="item" data-a="${a.id}" style="cursor:pointer"><span class="badge accent">${esc(a.kind.replace(/_/g, " "))}</span><div class="grow ellipsis">${esc(a.title)}</div><span class="muted small">${ago(a.created_at)}</span></div>`).join("") : `<div class="empty">Nothing here yet.</div>`;
      $$("[data-a]").forEach((el) => el.addEventListener("click", () => {
        const a = items.find((x) => x.id === el.dataset.a);
        const c = a.content || {};
        $("#detail").innerHTML = `<div class="card"><h2>${esc(a.title)}</h2>${c.body_markdown ? `<div class="answer">${md(c.body_markdown)}</div>` : ""}
          <details ${c.body_markdown ? "" : "open"}><summary class="muted small">Data</summary><pre class="json">${esc(JSON.stringify(c, null, 2).slice(0, 20000))}</pre></details></div>`;
      }));
    };
    $("#kind").addEventListener("change", (e) => draw(e.target.value));
    draw("");
  });

  // ------------------------------------------------------------------ settings
  route("settings", async () => {
    const [providers, integrations, brand] = await Promise.all([api("/providers"), api("/integrations"), api("/brand")]);
    view.innerHTML = `
      <div class="page-head"><div><h1>Settings</h1><p>Providers and connectors are configured with environment variables; the brand kit can be edited here.</p></div></div>
      <div class="grid">
        <div class="grid g2">
          <div class="card"><h2>LLM providers</h2><table class="t"><thead><tr><th>Provider</th><th>Model</th><th>Status</th></tr></thead><tbody>
            ${providers.map((p) => `<tr><td><b>${esc(p.name)}</b> ${p.active ? '<span class="badge accent">in chain</span>' : ""}</td><td class="mono">${esc(p.model)}</td><td>${badge(p.ready ? "ready" : "warn")}<div class="muted small">${esc(p.issues.join("; "))}</div></td></tr>`).join("")}</tbody></table></div>
          <div class="card"><h2>Connectors</h2><table class="t"><thead><tr><th>Connector</th><th>Mode</th><th>Missing</th></tr></thead><tbody>
            ${integrations.map((i) => `<tr><td><b>${esc(i.label)}</b></td><td>${badge(i.mode)}</td><td class="muted small">${esc(i.missing.join(", "))}</td></tr>`).join("")}</tbody></table></div>
        </div>
        <div class="card"><h2>Brand kit</h2><textarea id="brand" class="mono" rows="18">${esc(JSON.stringify(brand, null, 2))}</textarea>
          <div class="row" style="margin-top:10px"><span class="muted small">Used in every prompt and compliance check.</span><span class="spacer"></span><button class="btn primary" id="save-brand">Save brand kit</button></div></div>
        <div class="card"><h2>API key</h2><div class="row"><input type="text" id="apikey" placeholder="Only needed when AMPLORA_API_KEY is set on the server" value="${esc(localStorageGet("amplora_api_key") || "")}" style="max-width:520px"><button class="btn" id="save-key">Save</button></div></div>
      </div>`;
    $("#save-brand").addEventListener("click", async () => {
      try { await api("/brand", { method: "PUT", body: $("#brand").value }); toast("Brand kit saved."); }
      catch (err) { toast(err.message, true); }
    });
    $("#save-key").addEventListener("click", () => { localStorageSet("amplora_api_key", $("#apikey").value.trim()); toast("Saved in this browser."); });
  });

  // ------------------------------------------------------------------ boot
  loadInfo().catch(() => {}).finally(render);
})();
