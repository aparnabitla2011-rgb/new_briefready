/* BriefReady Main SPA Controller — All 8 Modules & 9 Workspace Tabs */

const State = {
  route: "dashboard",
  dimensions: [],
  stages: ["Quotation", "Design", "Development", "Launch"],
  project: null,
  wsTab: "overview",
  reqFilterClass: "All",
  reqFilterDim: "All",
  qFilterPriority: "All",
  clFilterStage: "All",
  selectedBriefVersion: null,
  selectedDepNode: null,
  showMasked: true,
};

const SAMPLE_REQUEST =
  "Hi! I need a modern website for my business. Make it professional and deliver it next month. " +
  "You can reach me at alex.verma@northstar-ops.com or +91 98200 11223 to discuss details.";

async function boot() {
  try {
    const meta = await API.meta();
    State.dimensions = meta.dimensions;
    State.stages = meta.stages;
  } catch (_) {}

  document.getElementById("brandHome").onclick = () => navigate("dashboard");
  document.querySelectorAll("#mainNav .nav-item").forEach((btn) => {
    btn.onclick = () => navigate(btn.dataset.route);
  });

  navigate("dashboard");
}

function setActiveNav(route) {
  document.querySelectorAll("#mainNav .nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.route === route);
  });
}

async function navigate(route, opts = {}) {
  State.route = route;
  setActiveNav(route === "project" ? "history" : route);
  const root = document.getElementById("viewRoot");

  try {
    if (route === "dashboard") await renderDashboard(root);
    else if (route === "new-request") renderNewRequest(root);
    else if (route === "drafts") await renderProjectList(root, "draft", "Drafts", "Continue unfinished client request analyses and briefs.");
    else if (route === "history") await renderProjectList(root, "all", "Project History", "Reopen, review, and manage all client project records.");
    else if (route === "library") await renderLibrary(root);
    else if (route === "settings") await renderSettings(root);
    else if (route === "project") {
      State.project = await API.getProject(opts.projectId);
      State.wsTab = opts.tab || State.wsTab || "overview";
      State.selectedBriefVersion = State.project.brief_versions[0]?.version_number || null;
      State.selectedDepNode = null;
      renderWorkspace(root);
    }
  } catch (err) {
    root.innerHTML = `<div class="card"><strong>Error:</strong> ${UI.esc(err.message)}</div>`;
    UI.toast(err.message, "error");
  }
}

async function refreshProject() {
  if (!State.project) return;
  State.project = await API.getProject(State.project.id);
  if (
    !State.selectedBriefVersion ||
    !State.project.brief_versions.some((b) => b.version_number === State.selectedBriefVersion)
  ) {
    State.selectedBriefVersion = State.project.brief_versions[0]?.version_number || null;
  }
  renderWorkspace(document.getElementById("viewRoot"));
}

function openProject(id, tab = "overview") {
  navigate("project", { projectId: id, tab });
}

/* =========================================================================
   1. DASHBOARD
   ========================================================================= */

async function renderDashboard(root) {
  const data = await API.dashboard();
  const s = data.stats;

  root.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Dashboard</h1>
        <p class="page-subtitle">Turn vague client messages into verified, evidence-backed project briefs.</p>
      </div>
      <div class="header-actions">
        <button class="btn" id="dashLibBtn">Question Library (${s.library_questions})</button>
        <button class="btn btn-primary" id="dashNewBtn">＋ New Client Request</button>
      </div>
    </div>

    <div class="grid-4 mb-4">
      <div class="stat-card">
        <div class="stat-label">Total Projects</div>
        <div class="stat-value">${s.total_projects}</div>
        <div class="stat-foot">${s.active_projects} active · ${s.draft_projects} drafts</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Open Blockers</div>
        <div class="stat-value" style="color:${s.open_blockers > 0 ? "#be123c" : "#047857"}">${s.open_blockers}</div>
        <div class="stat-foot">Clarifications needed before work</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Approved Briefs</div>
        <div class="stat-value" style="color:#047857">${s.approved_projects}</div>
        <div class="stat-foot">Manually recorded by freelancer</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Reusable Questions</div>
        <div class="stat-value">${s.library_questions}</div>
        <div class="stat-foot">Auto-suggested by keywords</div>
      </div>
    </div>

    <div class="grid-2" style="grid-template-columns: 2fr 1fr; align-items: start;">
      <div>
        <div class="card-title" style="padding:0 2px;">
          <span>Recent Projects</span>
          <button class="btn btn-ghost btn-sm" id="dashAllBtn">View all →</button>
        </div>
        <div class="stack">
          ${data.projects.length ? data.projects.map(projectCardHtml).join("") : `<div class="empty-state">No projects yet. Click <strong>New Client Request</strong> to analyze your first message.</div>`}
        </div>
      </div>

      <div class="card">
        <div class="card-title">Recent Activity</div>
        <div class="stack" style="gap:10px;">
          ${data.recent_activity.length ? data.recent_activity.map((a) => `
            <div style="border-bottom:1px solid var(--border); padding-bottom:8px;">
              <div style="font-size:12.5px; font-weight:700; color:var(--navy);">${UI.esc(a.action)}</div>
              <div class="subtle">${UI.esc(a.project_title)} · ${UI.formatDateTime(a.created_at)}</div>
              ${a.details ? `<div style="font-size:12px; color:var(--text-muted); margin-top:2px;">${UI.esc(a.details)}</div>` : ""}
            </div>
          `).join("") : `<div class="subtle">Activity will appear here as you analyze requests.</div>`}
        </div>
      </div>
    </div>
  `;

  document.getElementById("dashNewBtn").onclick = () => navigate("new-request");
  document.getElementById("dashLibBtn").onclick = () => navigate("library");
  document.getElementById("dashAllBtn").onclick = () => navigate("history");
  root.querySelectorAll("[data-open-project]").forEach((el) => {
    el.onclick = () => openProject(Number(el.dataset.openProject));
  });
}

function projectCardHtml(p) {
  return `
    <div class="project-card" data-open-project="${p.id}">
      <div class="project-card-top">
        <div>
          <div class="project-card-title">${UI.esc(p.title)}</div>
          <div class="project-card-meta">${UI.esc(p.client_name || "Unnamed client")} · ${UI.esc(p.project_type)} · Updated ${UI.formatDate(p.updated_at)}</div>
        </div>
        <div class="flex gap-2 wrap">
          ${UI.badge(p.status === "approved" ? "Approved" : (p.status === "draft" ? "Draft" : p.latest_approval_status))}
          ${p.open_blockers > 0 ? `<span class="badge badge-blocker">${p.open_blockers} Blocker${p.open_blockers > 1 ? "s" : ""}</span>` : ""}
        </div>
      </div>
      ${UI.trustBar(p.counts)}
      <div class="flex items-center justify-between wrap gap-2">
        <div class="subtle">
          <strong style="color:#047857">${p.counts.Confirmed}</strong> Confirmed ·
          <strong style="color:#b45309">${p.counts.Unclear}</strong> Unclear ·
          <strong style="color:#be123c">${p.counts.Missing}</strong> Missing ·
          <strong style="color:#4338ca">${p.counts.Inferred}</strong> Inferred
        </div>
        <div class="subtle"><strong>${p.readiness_percent}%</strong> verified · ${p.open_questions} open Qs</div>
      </div>
    </div>
  `;
}

/* =========================================================================
   2. NEW REQUEST
   ========================================================================= */

function renderNewRequest(root) {
  root.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">New Client Request</h1>
        <p class="page-subtitle">Paste a client email, chat, or project description. Sensitive contact details are masked before AI analysis.</p>
      </div>
      <div class="header-actions">
        <button class="btn" id="loadSampleBtn">Load Example Request</button>
      </div>
    </div>

    <div class="grid-2" style="grid-template-columns: 1.45fr 1fr; align-items: start;">
      <div class="card">
        <div class="form-row">
          <div class="form-group">
            <label class="form-label">Project Title *</label>
            <input class="input" id="nrTitle" placeholder="e.g., NorthStar Business Website" />
          </div>
          <div class="form-group">
            <label class="form-label">Client Name (optional)</label>
            <input class="input" id="nrClient" placeholder="e.g., Alex Verma" />
          </div>
        </div>

        <div class="form-group">
          <label class="form-label">Original Client Message / Email / Notes *</label>
          <textarea class="textarea" id="nrRaw" style="min-height:190px;" placeholder="Paste what the client actually said..."></textarea>
        </div>

        <div class="flex items-center justify-between wrap gap-2 mb-3">
          <label class="flex items-center gap-2" style="cursor:pointer; font-size:13px; font-weight:500;">
            <input type="checkbox" id="nrMask" checked />
            Mask emails, phone numbers, URLs &amp; handles before AI processing
          </label>
          <button class="btn btn-sm" id="previewMaskBtn">Preview Masked Text</button>
        </div>

        <div class="flex gap-2 wrap">
          <button class="btn btn-primary" id="nrAnalyzeBtn">Analyze &amp; Create Project →</button>
          <button class="btn" id="nrDraftBtn">Save as Draft</button>
        </div>
      </div>

      <div class="stack">
        <div class="card">
          <div class="card-title">Privacy Shield Preview</div>
          <p class="subtle" style="margin-top:0;">Sensitive contact info is redacted while preserving the original wording for your records.</p>
          <div id="piiPreviewBox" class="mono-box muted">Click "Preview Masked Text" to inspect redactions.</div>
        </div>
        <div class="callout-blue">
          <strong>What happens next?</strong><br/>
          BriefReady extracts findings across <strong>8 dimensions</strong>, labels each as <strong>Confirmed</strong>, <strong>Unclear</strong>, <strong>Missing</strong>, or <strong>Inferred</strong>, links exact client quotes, generates blocker-first questions, and builds a starter brief &amp; dependency map.
        </div>
      </div>
    </div>
  `;

  document.getElementById("loadSampleBtn").onclick = () => {
    document.getElementById("nrTitle").value = "NorthStar Business Website";
    document.getElementById("nrClient").value = "Alex Verma";
    document.getElementById("nrRaw").value = SAMPLE_REQUEST;
    document.getElementById("previewMaskBtn").click();
  };

  document.getElementById("previewMaskBtn").onclick = async () => {
    const raw = document.getElementById("nrRaw").value.trim();
    if (!raw) return UI.toast("Paste a client message first.", "error");
    const res = await API.previewPii(raw);
    const box = document.getElementById("piiPreviewBox");
    box.classList.remove("muted");
    box.textContent = res.masked_text;
    UI.toast(res.count ? `Masked ${res.count} sensitive item(s).` : "No sensitive contact info detected.");
  };

  const submit = async (saveAsDraft, autoAnalyze) => {
    const title = document.getElementById("nrTitle").value.trim();
    const raw = document.getElementById("nrRaw").value.trim();
    const client = document.getElementById("nrClient").value.trim();
    const maskPii = document.getElementById("nrMask").checked;
    if (!title) return UI.toast("Please enter a project title.", "error");
    if (raw.length < 5) return UI.toast("Please paste the client request message.", "error");

    const btn = saveAsDraft ? document.getElementById("nrDraftBtn") : document.getElementById("nrAnalyzeBtn");
    btn.disabled = true;
    btn.textContent = autoAnalyze ? "Analyzing..." : "Saving...";
    try {
      const p = await API.createProject({
        title,
        client_name: client,
        raw_request: raw,
        mask_pii: maskPii,
        save_as_draft: saveAsDraft,
        auto_analyze: autoAnalyze,
      });
      UI.toast(autoAnalyze ? "Project analyzed successfully!" : "Draft saved!", "success");
      openProject(p.id, autoAnalyze ? "requirements" : "overview");
    } catch (e) {
      UI.toast(e.message, "error");
      btn.disabled = false;
      btn.textContent = saveAsDraft ? "Save as Draft" : "Analyze & Create Project →";
    }
  };

  document.getElementById("nrAnalyzeBtn").onclick = () => submit(false, true);
  document.getElementById("nrDraftBtn").onclick = () => submit(true, false);
}

/* =========================================================================
   3. DRAFTS & PROJECT HISTORY
   ========================================================================= */

async function renderProjectList(root, statusFilter, heading, sub) {
  const projects = await API.listProjects(statusFilter);
  root.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">${UI.esc(heading)}</h1>
        <p class="page-subtitle">${UI.esc(sub)}</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-primary" id="listNewBtn">＋ New Request</button>
      </div>
    </div>

    <div class="filter-bar">
      <input class="input" id="listSearch" style="max-width:300px;" placeholder="Search by project, client, or type..." />
      ${statusFilter === "all" ? `
        <button class="chip active" data-st="all">All</button>
        <button class="chip" data-st="active">Active</button>
        <button class="chip" data-st="draft">Drafts</button>
        <button class="chip" data-st="approved">Approved</button>
      ` : ""}
    </div>

    <div id="listGrid" class="grid-2">
      ${projects.length ? projects.map(projectCardHtml).join("") : `<div class="empty-state" style="grid-column:1/-1;">No matching projects found.</div>`}
    </div>
  `;

  document.getElementById("listNewBtn").onclick = () => navigate("new-request");
  const bindCards = () => {
    root.querySelectorAll("[data-open-project]").forEach((el) => {
      el.onclick = () => openProject(Number(el.dataset.openProject));
    });
  };
  bindCards();

  let currentSt = statusFilter;
  const reload = async () => {
    const q = document.getElementById("listSearch").value.trim();
    const list = await API.listProjects(currentSt, q);
    document.getElementById("listGrid").innerHTML = list.length
      ? list.map(projectCardHtml).join("")
      : `<div class="empty-state" style="grid-column:1/-1;">No matching projects found.</div>`;
    bindCards();
  };

  document.getElementById("listSearch").oninput = reload;
  root.querySelectorAll(".chip[data-st]").forEach((chip) => {
    chip.onclick = () => {
      root.querySelectorAll(".chip[data-st]").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      currentSt = chip.dataset.st;
      reload();
    };
  });
}

/* =========================================================================
   4. REUSABLE QUESTION LIBRARY (MODULE 4)
   ========================================================================= */

async function renderLibrary(root) {
  const items = await API.listLibrary();
  root.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Reusable Question Library</h1>
        <p class="page-subtitle">Save frequent clarification questions with matching keywords. BriefReady suggests them automatically on relevant projects.</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-primary" id="addLibBtn">＋ Add Saved Question</button>
      </div>
    </div>

    <div class="filter-bar">
      <input class="input" id="libSearch" style="max-width:340px;" placeholder="Filter by short name, keyword, or question..." />
    </div>

    <div class="card table-wrap" style="padding:0;">
      <table>
        <thead>
          <tr>
            <th>Short Name</th>
            <th>Question &amp; Why It Matters</th>
            <th>Dimension / Keywords</th>
            <th>Priority</th>
            <th>Used</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody id="libBody">
          ${items.map(libRowHtml).join("")}
        </tbody>
      </table>
    </div>
  `;

  const bindRowActions = () => {
    root.querySelectorAll("[data-lib-del]").forEach((btn) => {
      btn.onclick = async () => {
        if (!confirm("Delete this saved question?")) return;
        await API.deleteLibrary(Number(btn.dataset.libDel));
        UI.toast("Deleted saved question.");
        renderLibrary(root);
      };
    });
    root.querySelectorAll("[data-lib-edit]").forEach((btn) => {
      btn.onclick = () => {
        const it = items.find((x) => x.id === Number(btn.dataset.libEdit));
        if (it) openLibModal(it, () => renderLibrary(root));
      };
    });
  };
  bindRowActions();

  document.getElementById("addLibBtn").onclick = () => openLibModal(null, () => renderLibrary(root));
  document.getElementById("libSearch").oninput = async (e) => {
    const filtered = await API.listLibrary(e.target.value.trim());
    document.getElementById("libBody").innerHTML = filtered.map(libRowHtml).join("");
    bindRowActions();
  };
}

function libRowHtml(i) {
  return `
    <tr>
      <td><strong>${UI.esc(i.short_name)}</strong></td>
      <td>
        <div>${UI.esc(i.question_text)}</div>
        ${i.why_it_matters ? `<div class="subtle mt-2">Why: ${UI.esc(i.why_it_matters)}</div>` : ""}
      </td>
      <td>
        <div style="font-size:12px; font-weight:600;">${UI.esc(i.dimension)}</div>
        <div class="subtle">${UI.esc(i.keywords || "—")}</div>
      </td>
      <td>${UI.badge(i.priority)}</td>
      <td class="subtle">${i.usage_count}×</td>
      <td>
        <div class="flex gap-2">
          <button class="btn btn-sm" data-lib-edit="${i.id}">Edit</button>
          <button class="btn btn-danger btn-sm" data-lib-del="${i.id}">Delete</button>
        </div>
      </td>
    </tr>
  `;
}

function openLibModal(existing, onDone) {
  UI.openModal({
    title: existing ? "Edit Saved Question" : "Add Saved Question",
    bodyHtml: `
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Short Name *</label>
          <input class="input" id="lqShort" value="${UI.esc(existing?.short_name || "")}" placeholder="e.g., Payment Terms" />
        </div>
        <div class="form-group">
          <label class="form-label">Priority</label>
          <select class="select" id="lqPrio">
            ${["Blocker", "Important", "Optional"].map((p) => `<option ${existing?.priority === p ? "selected" : ""}>${p}</option>`).join("")}
          </select>
        </div>
      </div>
      <div class="form-group">
        <label class="form-label">Dimension</label>
        <select class="select" id="lqDim">
          ${State.dimensions.map((d) => `<option ${existing?.dimension === d ? "selected" : ""}>${UI.esc(d)}</option>`).join("")}
        </select>
      </div>
      <div class="form-group">
        <label class="form-label">Question Text *</label>
        <textarea class="textarea" id="lqText">${UI.esc(existing?.question_text || "")}</textarea>
      </div>
      <div class="form-group">
        <label class="form-label">Matching Keywords (comma-separated)</label>
        <input class="input" id="lqKeys" value="${UI.esc(existing?.keywords || "")}" placeholder="budget, payment, milestone, website" />
      </div>
      <div class="form-group">
        <label class="form-label">Why It Matters</label>
        <input class="input" id="lqWhy" value="${UI.esc(existing?.why_it_matters || "")}" placeholder="Protects cash flow and prevents rework" />
      </div>
    `,
    footHtml: `
      <button class="btn" id="lqCancel">Cancel</button>
      <button class="btn btn-primary" id="lqSave">Save Question</button>
    `,
    onBind: (_, close) => {
      document.getElementById("lqCancel").onclick = close;
      document.getElementById("lqSave").onclick = async () => {
        const data = {
          short_name: document.getElementById("lqShort").value.trim(),
          priority: document.getElementById("lqPrio").value,
          dimension: document.getElementById("lqDim").value,
          question_text: document.getElementById("lqText").value.trim(),
          keywords: document.getElementById("lqKeys").value.trim(),
          why_it_matters: document.getElementById("lqWhy").value.trim(),
        };
        if (!data.short_name || !data.question_text) return UI.toast("Short name and question are required.", "error");
        if (existing) await API.updateLibrary(existing.id, data);
        else await API.addLibrary(data);
        close();
        UI.toast("Library question saved!", "success");
        onDone();
      };
    },
  });
}

/* =========================================================================
   5. SETTINGS
   ========================================================================= */

async function renderSettings(root) {
  const s = await API.getSettings();
  root.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Settings</h1>
        <p class="page-subtitle">Configure your profile and optional AI analysis provider. The built-in engine works offline with zero setup.</p>
      </div>
    </div>

    <div class="grid-2" style="align-items:start;">
      <div class="card">
        <div class="card-title">Freelancer Profile</div>
        <div class="form-group">
          <label class="form-label">Freelancer / Lead Name</label>
          <input class="input" id="stName" value="${UI.esc(s.freelancer_name || "")}" />
        </div>
        <div class="form-group">
          <label class="form-label">Studio / Team Name</label>
          <input class="input" id="stStudio" value="${UI.esc(s.studio_name || "")}" />
        </div>
        <div class="callout-emerald">
          <strong>Human-Controlled Approval Policy</strong><br/>
          Client approval is always recorded manually against a specific brief version. Sending, opening, or exporting a PDF never implies approval.
        </div>
      </div>

      <div class="card">
        <div class="card-title">AI Analysis Engine</div>
        <div class="form-group">
          <label class="form-label">Provider</label>
          <select class="select" id="stProvider">
            <option value="gemini" ${s.llm_provider === "gemini" ? "selected" : ""}>Google Gemini</option>
            <option value="groq" ${s.llm_provider === "groq" ? "selected" : ""}>Groq</option>
            <option value="openai" ${s.llm_provider === "openai" ? "selected" : ""}>OpenAI</option>
            <option value="ollama" ${s.llm_provider === "ollama" ? "selected" : ""}>Local Ollama</option>
          </select>
        </div>

        <div class="form-group">
          <label class="form-label">Gemini API Key ${s.gemini_api_key_set === "true" ? "✅ saved " + s.gemini_api_key_hint : "❌ not saved"}</label>
          <input class="input" type="password" id="stGeminiKey" placeholder="Paste key (blank keeps the saved one)" autocomplete="new-password" />
          <input class="input" id="stGeminiModel" value="${UI.esc(s.gemini_model || "gemini-3.8-flash")}" aria-label="Gemini model" style="margin-top:6px" />
        </div>
        <div class="form-group">
          <label class="form-label">Groq API Key ${s.groq_api_key_set === "true" ? "✅ saved " + s.groq_api_key_hint : "❌ not saved"}</label>
          <input class="input" type="password" id="stGroqKey" placeholder="Paste key (blank keeps the saved one)" autocomplete="new-password" />
          <input class="input" id="stGroqModel" value="${UI.esc(s.groq_model || "openai/gpt-oss-120b")}" aria-label="Groq model" style="margin-top:6px" />
        </div>
        <div class="form-group">
          <label class="form-label">OpenAI API Key ${s.openai_api_key_set === "true" ? "✅ saved " + s.openai_api_key_hint : "❌ not saved"}</label>
          <input class="input" type="password" id="stOpenaiKey" placeholder="Paste key (blank keeps the saved one)" autocomplete="new-password" />
          <input class="input" id="stOpenaiModel" value="${UI.esc(s.openai_model || "gpt-4o-mini")}" aria-label="OpenAI model" style="margin-top:6px" />
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label">Ollama URL</label>
            <input class="input" id="stOllamaUrl" value="${UI.esc(s.ollama_url || "http://localhost:11434")}" />
          </div>
          <div class="form-group">
            <label class="form-label">Ollama Model</label>
            <input class="input" id="stOllamaModel" value="${UI.esc(s.ollama_model || "llama3.2")}" />
          </div>
        </div>
        <button class="btn btn-primary" id="saveSettingsBtn">Save Settings</button>
        <button class="btn" id="testLlmBtn">Test AI connection</button>
      </div>
    </div>
  `;

  document.getElementById("testLlmBtn").onclick = async () => {
    try {
      const r = await API.req("/api/settings/test", { method: "POST" });
      UI.toast("AI connected: " + r.engine, "success");
    } catch (error) {
      UI.toast(error.message, "error");
    }
  };

  document.getElementById("saveSettingsBtn").onclick = async () => {
    const button = document.getElementById("saveSettingsBtn");
    button.disabled = true;
    try {
      await API.saveSettings({
        freelancer_name: document.getElementById("stName").value.trim(),
        studio_name: document.getElementById("stStudio").value.trim(),
        llm_provider: document.getElementById("stProvider").value,
        openai_model: document.getElementById("stOpenaiModel").value.trim(),
        groq_api_key: document.getElementById("stGroqKey").value.trim(),
        groq_model: document.getElementById("stGroqModel").value.trim(),
        openai_api_key: document.getElementById("stOpenaiKey").value.trim(),
        gemini_api_key: document.getElementById("stGeminiKey").value.trim(),
        gemini_model: document.getElementById("stGeminiModel").value.trim(),
        ollama_url: document.getElementById("stOllamaUrl").value.trim(),
        ollama_model: document.getElementById("stOllamaModel").value.trim(),
      });
      UI.toast("Settings saved successfully. Leave API key fields blank to keep saved keys.", "success");
      await renderSettings(root);
    } catch (error) {
      UI.toast(error.message || "Could not save settings.", "error");
    } finally {
      button.disabled = false;
    }
  };
}

/* =========================================================================
   6. PROJECT WORKSPACE (9 TABS!)
   ========================================================================= */

function renderWorkspace(root) {
  const p = State.project;
  const openQs = p.questions.filter((q) => q.status === "open").length;
  const tabs = [
    ["overview", "Overview", null],
    ["requirements", "Requirements", p.findings.length],
    ["questions", "Questions", openQs],
    ["brief", "Brief", p.brief_versions.length ? `v${p.latest_brief_version}` : null],
    ["checklist", "Checklist", `${p.checklist_items.filter((c) => c.completed).length}/${p.checklist_items.length}`],
    ["scope", "Scope", p.scope_items.length],
    ["depmap", "Dependency Map", p.dependencies.length],
    ["changes", "Changes", p.scope_changes.length],
    ["history", "History", null],
  ];

  root.innerHTML = `
    <div class="ws-header">
      <div class="ws-header-top">
        <div>
          <div class="flex items-center gap-2 wrap mb-3" style="margin-bottom:4px;">
            <button class="btn btn-ghost btn-sm" id="wsBackBtn">← Back</button>
            <span class="badge badge-blue">${UI.esc(p.project_type)}</span>
            ${UI.badge(p.latest_approval_status === "Approved" ? "Approved" : (p.status === "draft" ? "Draft" : p.latest_approval_status))}
            <span class="subtle">Engine: ${UI.esc(p.analysis_engine)}</span>
          </div>
          <h1 class="page-title">${UI.esc(p.title)}</h1>
          <p class="page-subtitle">Client: ${UI.esc(p.client_name || "To be confirmed")} · ${p.pii_masked_count} sensitive contact item(s) masked</p>
        </div>
        <div class="header-actions">
          <button class="btn" id="wsReanalyzeBtn">↻ Re-analyze</button>
          <a class="btn btn-primary" href="/api/projects/${p.id}/brief/pdf${State.selectedBriefVersion ? `?version=${State.selectedBriefVersion}` : ""}" target="_blank">⤓ Export PDF</a>
          <button class="btn btn-danger btn-sm" id="wsDeleteBtn">Delete</button>
        </div>
      </div>

      <div class="tabs">
        ${tabs.map(([id, label, count]) => `
          <button class="tab-btn ${State.wsTab === id ? "active" : ""}" data-tab="${id}">
            <span>${label}</span>
            ${count !== null ? `<span class="tab-count">${count}</span>` : ""}
          </button>
        `).join("")}
      </div>
    </div>

    <div id="wsBody"></div>
  `;

  document.getElementById("wsBackBtn").onclick = () => navigate("dashboard");
  document.getElementById("wsReanalyzeBtn").onclick = async () => {
    const btn = document.getElementById("wsReanalyzeBtn");
    btn.disabled = true;
    btn.textContent = "Re-analyzing...";
    try {
      await API.reanalyze(p.id);
      UI.toast("Project re-analyzed with latest client responses!", "success");
      await refreshProject();
    } catch (e) {
      UI.toast(e.message, "error");
      btn.disabled = false;
      btn.textContent = "↻ Re-analyze";
    }
  };
  document.getElementById("wsDeleteBtn").onclick = async () => {
    if (!confirm(`Delete "${p.title}" and all its records?`)) return;
    await API.deleteProject(p.id);
    UI.toast("Project deleted.");
    navigate("dashboard");
  };
  root.querySelectorAll(".tab-btn").forEach((b) => {
    b.onclick = () => {
      State.wsTab = b.dataset.tab;
      renderWorkspace(root);
    };
  });

  const body = document.getElementById("wsBody");
  if (State.wsTab === "overview") renderTabOverview(body, p);
  else if (State.wsTab === "requirements") renderTabRequirements(body, p);
  else if (State.wsTab === "questions") renderTabQuestions(body, p);
  else if (State.wsTab === "brief") renderTabBrief(body, p);
  else if (State.wsTab === "checklist") renderTabChecklist(body, p);
  else if (State.wsTab === "scope") renderTabScope(body, p);
  else if (State.wsTab === "depmap") renderTabDepMap(body, p);
  else if (State.wsTab === "changes") renderTabChanges(body, p);
  else if (State.wsTab === "history") renderTabHistory(body, p);
}

/* ---- Tab 1: Overview ---- */
function renderTabOverview(body, p) {
  const rd = p.readiness;
  body.innerHTML = `
    <div class="grid-4 mb-4">
      ${State.stages.map((st) => {
        const info = rd.stages[st];
        const cls = info.status === "Ready" ? "emerald" : (info.status === "Blocked" ? "rose" : "amber");
        return `
          <div class="stat-card">
            <div class="flex items-center justify-between gap-2">
              <div class="stat-label">${st} Readiness</div>
              ${UI.badge(info.status)}
            </div>
            <div class="flex items-center justify-between" style="margin-top:4px;">
              <div class="stat-value" style="margin-top:0;">${info.score}%</div>
              ${UI.badge(info.risk_level ? `${info.risk_level} risk` : "Low risk")}
            </div>
            <div class="progress-track mt-2"><div class="progress-fill ${cls}" style="width:${info.score}%"></div></div>
            <div class="subtle mt-2">${UI.esc(info.reason)}</div>
            <div class="subtle mt-2" style="padding-top:6px; border-top:1px solid var(--border); color:var(--text-muted);">
              <strong>Next:</strong> ${UI.esc(info.next_action || "Continue review.")}
            </div>
            ${info.total ? `<div class="subtle mt-2">${info.confirmed}/${info.total} confirmed · ${info.human_verified || 0} human-verified</div>` : ""}
          </div>
        `;
      }).join("")}
    </div>

    <div class="grid-2" style="align-items:start;">
      <div class="card">
        <div class="card-title">
          <span>Client Request Record</span>
          <div class="flex gap-2">
            <button class="btn btn-sm" id="ovToggleMask">${State.showMasked ? "Show Original" : "Show Masked"}</button>
            <button class="btn btn-sm btn-primary" id="ovAddInfoBtn">＋ Add Notes</button>
          </div>
        </div>
        <div class="mono-box">${UI.esc(State.showMasked ? p.masked_request : p.original_request)}</div>
        <div class="subtle mt-2">Original wording is always preserved in History. ${p.pii_masked_count} contact item(s) masked for AI analysis.</div>
      </div>

      <div class="stack">
        <div class="card">
          <div class="card-title">Trust Model Summary</div>
          ${UI.trustBar(p.counts)}
          <div class="grid-4 mt-3" style="text-align:center;">
            <div><strong style="font-size:20px;color:#047857">${p.counts.Confirmed}</strong><div class="subtle">Confirmed</div></div>
            <div><strong style="font-size:20px;color:#b45309">${p.counts.Unclear}</strong><div class="subtle">Unclear</div></div>
            <div><strong style="font-size:20px;color:#be123c">${p.counts.Missing}</strong><div class="subtle">Missing</div></div>
            <div><strong style="font-size:20px;color:#4338ca">${p.counts.Inferred}</strong><div class="subtle">Inferred</div></div>
          </div>
        </div>

        <div class="card">
          <div class="card-title">Analysis Summary</div>
          <p style="margin:0; font-size:13.5px; color:var(--text-muted);">${UI.esc(p.summary || "Click Re-analyze to extract findings.")}</p>
          <div class="flex gap-2 wrap mt-3">
            <button class="btn btn-sm btn-primary" id="ovGoReq">Review Requirements →</button>
            <button class="btn btn-sm" id="ovGoQ">Clarification Questions (${p.open_questions})</button>
            <button class="btn btn-sm" id="ovGoBrief">Open Brief &amp; Approval</button>
          </div>
        </div>
      </div>
    </div>
  `;

  document.getElementById("ovToggleMask").onclick = () => {
    State.showMasked = !State.showMasked;
    renderTabOverview(body, p);
  };
  document.getElementById("ovGoReq").onclick = () => { State.wsTab = "requirements"; renderWorkspace(document.getElementById("viewRoot")); };
  document.getElementById("ovGoQ").onclick = () => { State.wsTab = "questions"; renderWorkspace(document.getElementById("viewRoot")); };
  document.getElementById("ovGoBrief").onclick = () => { State.wsTab = "brief"; renderWorkspace(document.getElementById("viewRoot")); };
  document.getElementById("ovAddInfoBtn").onclick = () => {
    UI.openModal({
      title: "Add Client Information",
      bodyHtml: `
        <p class="subtle" style="margin-top:0;">Your original client request stays untouched as a preserved revision.</p>
        <div class="form-group">
          <label class="form-label">Revision Label</label>
          <input class="input" id="addRevLabel" value="Follow-up call / message notes" />
        </div>
        <div class="form-group">
          <label class="form-label">Additional Client Info</label>
          <textarea class="textarea" id="addRevText" placeholder="Paste new details received from the client..."></textarea>
        </div>
      `,
      footHtml: `<button class="btn" id="revCancel">Cancel</button><button class="btn btn-primary" id="revSave">Append &amp; Preserve</button>`,
      onBind: (_, close) => {
        document.getElementById("revCancel").onclick = close;
        document.getElementById("revSave").onclick = async () => {
          const txt = document.getElementById("addRevText").value.trim();
          if (!txt) return UI.toast("Please enter details.", "error");
          await API.updateProject(p.id, {
            raw_request: txt,
            revision_label: document.getElementById("addRevLabel").value.trim(),
            mask_pii: true,
          });
          close();
          UI.toast("Notes appended! Click Re-analyze to update findings.", "success");
          await refreshProject();
        };
      },
    });
  };
}

/* ---- Tab 2: Requirements (Module 2) ---- */
function renderTabRequirements(body, p) {
  const filtered = p.findings.filter((f) => {
    if (State.reqFilterClass !== "All" && f.classification !== State.reqFilterClass) return false;
    if (State.reqFilterDim !== "All" && f.dimension !== State.reqFilterDim) return false;
    return true;
  });

  body.innerHTML = `
    <div class="flex items-center justify-between wrap gap-2 mb-3">
      <div class="filter-bar" style="margin-bottom:0;">
        ${["All", "Confirmed", "Unclear", "Missing", "Inferred"].map((c) => `
          <button class="chip ${State.reqFilterClass === c ? "active" : ""}" data-fc="${c}">${c}</button>
        `).join("")}
        <select class="select" id="reqDimSelect" style="width:auto; padding:5px 10px; font-size:12px;">
          <option value="All">All 8 Dimensions</option>
          ${State.dimensions.map((d) => `<option value="${UI.esc(d)}" ${State.reqFilterDim === d ? "selected" : ""}>${UI.esc(d)}</option>`).join("")}
        </select>
      </div>
      <button class="btn btn-primary btn-sm" id="addFindingBtn">＋ Add Finding</button>
    </div>

    <div class="stack">
      ${filtered.length ? filtered.map((f) => `
        <div class="finding-card">
          <div class="finding-head">
            <div>
              <div class="finding-dim">${UI.esc(f.dimension)} · Stage: ${UI.esc(f.stage)}${f.verified_by_human ? " · ✓ Verified by you" : ""}</div>
              <div class="finding-title">${UI.esc(f.title)}</div>
            </div>
            <div class="flex gap-2 wrap">
              ${UI.badge(f.classification)}
              ${UI.badge(f.priority)}
              <button class="btn btn-sm" data-verify-f="${f.id}">${f.classification === "Confirmed" ? "Unconfirm" : "✓ Verify"}</button>
              <button class="btn btn-sm" data-edit-f="${f.id}">Edit</button>
              <button class="btn btn-danger btn-sm" data-del-f="${f.id}">✕</button>
            </div>
          </div>
          <div style="font-size:13px; color:var(--text-muted); margin-top:6px;">${UI.esc(f.description)}</div>
          ${f.source_excerpt ? `<div class="excerpt-box">“${UI.esc(f.source_excerpt)}” <span class="subtle" style="font-style:normal;">(${UI.esc(f.source_type.replace("_", " "))})</span></div>` : ""}
          ${f.conflict_note ? `<div class="conflict-box">⚠ Potential Conflict: ${UI.esc(f.conflict_note)}</div>` : ""}
        </div>
      `).join("") : `<div class="empty-state">No findings match the current filter.</div>`}
    </div>
  `;

  body.querySelectorAll("[data-fc]").forEach((ch) => {
    ch.onclick = () => { State.reqFilterClass = ch.dataset.fc; renderTabRequirements(body, p); };
  });
  document.getElementById("reqDimSelect").onchange = (e) => {
    State.reqFilterDim = e.target.value;
    renderTabRequirements(body, p);
  };
  document.getElementById("addFindingBtn").onclick = () => openFindingModal(null, p.id);

  body.querySelectorAll("[data-verify-f]").forEach((btn) => {
    btn.onclick = async () => {
      const f = p.findings.find((x) => x.id === Number(btn.dataset.verifyF));
      const nextCls = f.classification === "Confirmed" ? "Unclear" : "Confirmed";
      await API.updateFinding(f.id, { classification: nextCls, verified_by_human: nextCls === "Confirmed" });
      UI.toast(`Marked "${f.title}" as ${nextCls}.`, "success");
      await refreshProject();
    };
  });
  body.querySelectorAll("[data-edit-f]").forEach((btn) => {
    btn.onclick = () => {
      const f = p.findings.find((x) => x.id === Number(btn.dataset.editF));
      openFindingModal(f, p.id);
    };
  });
  body.querySelectorAll("[data-del-f]").forEach((btn) => {
    btn.onclick = async () => {
      await API.deleteFinding(Number(btn.dataset.delF));
      UI.toast("Finding removed.");
      await refreshProject();
    };
  });
}

function openFindingModal(existing, projectId) {
  UI.openModal({
    title: existing ? "Edit Requirement Finding" : "Add Requirement Finding",
    bodyHtml: `
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Dimension</label>
          <select class="select" id="fDim">${State.dimensions.map((d) => `<option ${existing?.dimension === d ? "selected" : ""}>${UI.esc(d)}</option>`).join("")}</select>
        </div>
        <div class="form-group">
          <label class="form-label">Classification (Trust Label)</label>
          <select class="select" id="fCls">${["Confirmed", "Unclear", "Missing", "Inferred"].map((c) => `<option ${existing?.classification === c ? "selected" : ""}>${c}</option>`).join("")}</select>
        </div>
      </div>
      <div class="form-group">
        <label class="form-label">Title *</label>
        <input class="input" id="fTitle" value="${UI.esc(existing?.title || "")}" />
      </div>
      <div class="form-group">
        <label class="form-label">Description</label>
        <textarea class="textarea" id="fDesc">${UI.esc(existing?.description || "")}</textarea>
      </div>
      <div class="form-group">
        <label class="form-label">Source Excerpt (Exact Client Wording)</label>
        <input class="input" id="fSrc" value="${UI.esc(existing?.source_excerpt || "")}" />
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Project Stage</label>
          <select class="select" id="fStage">${State.stages.map((s) => `<option ${existing?.stage === s ? "selected" : ""}>${s}</option>`).join("")}</select>
        </div>
        <div class="form-group">
          <label class="form-label">Priority</label>
          <select class="select" id="fPrio">${["Blocker", "Important", "Optional"].map((s) => `<option ${existing?.priority === s ? "selected" : ""}>${s}</option>`).join("")}</select>
        </div>
      </div>
      <label class="flex items-center gap-2" style="font-size:13px;">
        <input type="checkbox" id="fVer" ${existing?.verified_by_human ? "checked" : ""} /> Verified manually by freelancer
      </label>
    `,
    footHtml: `<button class="btn" id="fCancel">Cancel</button><button class="btn btn-primary" id="fSave">Save</button>`,
    onBind: (_, close) => {
      document.getElementById("fCancel").onclick = close;
      document.getElementById("fSave").onclick = async () => {
        const data = {
          dimension: document.getElementById("fDim").value,
          classification: document.getElementById("fCls").value,
          title: document.getElementById("fTitle").value.trim(),
          description: document.getElementById("fDesc").value.trim(),
          source_excerpt: document.getElementById("fSrc").value.trim(),
          stage: document.getElementById("fStage").value,
          priority: document.getElementById("fPrio").value,
          verified_by_human: document.getElementById("fVer").checked,
        };
        if (!data.title) return UI.toast("Title is required.", "error");
        if (existing) await API.updateFinding(existing.id, data);
        else await API.addFinding(projectId, data);
        close();
        UI.toast("Finding saved!", "success");
        await refreshProject();
      };
    },
  });
}

/* ---- Tab 3: Questions (Module 3 & 4 suggestions) ---- */
function renderTabQuestions(body, p) {
  const prioRank = { Blocker: 0, Important: 1, Optional: 2 };
  const sorted = [...p.questions].sort((a, b) => (prioRank[a.priority] ?? 9) - (prioRank[b.priority] ?? 9));
  const filtered = sorted.filter((q) => State.qFilterPriority === "All" || q.priority === State.qFilterPriority);
  const openQs = sorted.filter((q) => q.status === "open");

  const emailTemplate =
    `Hi ${p.client_name || "there"},\n\n` +
    `Thank you for sharing your project request for "${p.title}". Before I prepare a final brief and estimate, could you please clarify a few details?\n\n` +
    openQs.map((q, i) => `${i + 1}. [${q.priority}] ${q.text}`).join("\n") +
    `\n\nOnce confirmed, I'll update the project brief and share next steps.\n\nBest regards,`;

  const chatTemplate =
    `Hey ${p.client_name || "there"}! Quick questions so I can finalize the scope for ${p.title}:\n` +
    openQs.map((q, i) => `${i + 1}) ${q.text}`).join("\n");

  const shareUrl = p.share_enabled && p.share_token
    ? `${window.location.origin}/respond/${p.share_token}`
    : "";

  body.innerHTML = `
    <div class="card mb-4" style="border-color: var(--blue-border); background: linear-gradient(135deg, #ffffff 0%, #eff6ff 100%);">
      <div class="flex items-center justify-between wrap gap-2">
        <div>
          <div style="font-weight:700; font-size:14px; color:var(--navy);">
            🔗 Direct Client Question Link
            ${p.share_enabled && p.share_token ? `<span class="badge badge-confirmed" style="margin-left:6px;">Active</span>` : `<span class="badge badge-neutral" style="margin-left:6px;">Off</span>`}
          </div>
          <div class="subtle" style="margin-top:2px;">
            ${p.share_enabled && p.share_token
              ? `Send this single link to your client — their answers appear automatically below and confirm linked requirements.${p.share_submitted_at ? ` <strong>Last submitted:</strong> ${UI.formatDateTime(p.share_submitted_at)}.` : ""}`
              : "Instead of copying questions back and forth, generate one link for your client to fill out and submit directly into BriefReady."}
          </div>
        </div>
        <div class="flex gap-2 wrap">
          ${p.share_enabled && p.share_token ? `
            <button class="btn btn-sm btn-primary" id="copyShareLinkBtn">⧉ Copy Link</button>
            <a class="btn btn-sm" href="${UI.esc(shareUrl)}" target="_blank">Open Form ↗</a>
            <button class="btn btn-sm" id="regenShareLinkBtn">↻ New Link</button>
            <button class="btn btn-danger btn-sm" id="revokeShareLinkBtn">Revoke</button>
          ` : `
            <button class="btn btn-primary" id="createShareLinkBtn">Generate Client Share Link</button>
          `}
        </div>
      </div>
      ${p.share_enabled && p.share_token ? `
        <div class="mono-box mt-3" style="padding:8px 12px; background:#fff; color:#1e40af; font-weight:600;">${UI.esc(shareUrl)}</div>
      ` : ""}
    </div>

    <div class="flex items-center justify-between wrap gap-2 mb-3">
      <div class="filter-bar" style="margin-bottom:0;">
        ${["All", "Blocker", "Important", "Optional"].map((pr) => `
          <button class="chip ${State.qFilterPriority === pr ? "active" : ""}" data-qp="${pr}">${pr}</button>
        `).join("")}
      </div>
      <div class="flex gap-2 wrap">
        <button class="btn btn-sm" id="copyEmailBtn">⧉ Copy All (Email)</button>
        <button class="btn btn-sm" id="copyChatBtn">⧉ Copy All (Chat)</button>
        <button class="btn btn-primary btn-sm" id="addQBtn">＋ Add Question</button>
      </div>
    </div>

    <div class="grid-2" style="grid-template-columns: 1.85fr 1fr; align-items:start;">
      <div class="stack">
        ${filtered.length ? filtered.map((q) => `
          <div class="finding-card">
            <div class="finding-head">
              <div>
                <div class="finding-dim">${UI.esc(q.dimension)}</div>
                <div class="finding-title" style="margin-top:2px;">${UI.esc(q.text)}</div>
              </div>
              <div class="flex gap-2 wrap">
                ${UI.badge(q.priority)}
                ${UI.badge(q.status)}
              </div>
            </div>
            ${q.why_it_matters ? `<div class="subtle mt-2"><strong>Why it matters:</strong> ${UI.esc(q.why_it_matters)}</div>` : ""}
            ${q.client_response ? `
              <div class="callout-emerald mt-2">
                <strong>Client Response:</strong> ${UI.esc(q.client_response)}
                <div class="subtle">Mapped to requirement finding · ${UI.formatDateTime(q.responded_at)}</div>
              </div>
            ` : ""}
            <div class="flex gap-2 wrap mt-3">
              <button class="btn btn-sm btn-primary" data-ans-q="${q.id}">${q.client_response ? "Edit Response" : "Record Client Response"}</button>
              <button class="btn btn-sm" data-copy-q="${q.id}">Copy</button>
              <button class="btn btn-danger btn-sm" data-del-q="${q.id}">✕</button>
            </div>
          </div>
        `).join("") : `<div class="empty-state">No questions match this filter.</div>`}
      </div>

      <div class="card">
        <div class="card-title">Suggested from Question Library</div>
        <p class="subtle" style="margin-top:0;">Matched automatically based on keywords and missing dimensions.</p>
        <div class="stack">
          ${p.suggested_library_questions.length ? p.suggested_library_questions.map((lq) => `
            <div style="border:1px solid var(--border); border-radius:8px; padding:10px; background:var(--bg);">
              <div class="flex items-center justify-between gap-2">
                <strong style="font-size:12.5px;">${UI.esc(lq.short_name)}</strong>
                ${UI.badge(lq.priority)}
              </div>
              <div style="font-size:12px; color:var(--text-muted); margin:5px 0 8px;">${UI.esc(lq.question_text)}</div>
              <button class="btn btn-sm btn-primary" data-use-lq="${lq.id}">＋ Add to Project</button>
            </div>
          `).join("") : `<div class="subtle">No additional suggestions right now.</div>`}
        </div>
      </div>
    </div>
  `;

  body.querySelectorAll("[data-qp]").forEach((ch) => {
    ch.onclick = () => { State.qFilterPriority = ch.dataset.qp; renderTabQuestions(body, p); };
  });
  const createShareBtn = document.getElementById("createShareLinkBtn");
  if (createShareBtn) {
    createShareBtn.onclick = async () => {
      const res = await API.createShareLink(p.id, false);
      UI.toast("Shareable client link created!", "success");
      await refreshProject();
      if (res.share_url) UI.copy(res.share_url, "Client link created & copied!");
    };
  }
  const copyShareBtn = document.getElementById("copyShareLinkBtn");
  if (copyShareBtn) {
    copyShareBtn.onclick = () => UI.copy(shareUrl, "Client questionnaire link copied!");
  }
  const regenShareBtn = document.getElementById("regenShareLinkBtn");
  if (regenShareBtn) {
    regenShareBtn.onclick = async () => {
      if (!confirm("Generate a new link? The previous link will stop working.")) return;
      const res = await API.createShareLink(p.id, true);
      UI.toast("New share link generated!", "success");
      await refreshProject();
      if (res.share_url) UI.copy(res.share_url, "New client link copied!");
    };
  }
  const revokeShareBtn = document.getElementById("revokeShareLinkBtn");
  if (revokeShareBtn) {
    revokeShareBtn.onclick = async () => {
      if (!confirm("Revoke this link? The client will no longer be able to open it.")) return;
      await API.revokeShareLink(p.id);
      UI.toast("Client share link revoked.");
      await refreshProject();
    };
  }
  document.getElementById("copyEmailBtn").onclick = () => UI.copy(emailTemplate, "Copied email format!");
  document.getElementById("copyChatBtn").onclick = () => UI.copy(chatTemplate, "Copied short-chat format!");

  body.querySelectorAll("[data-copy-q]").forEach((b) => {
    b.onclick = () => {
      const q = p.questions.find((x) => x.id === Number(b.dataset.copyQ));
      if (q) UI.copy(q.text, "Question copied!");
    };
  });
  body.querySelectorAll("[data-del-q]").forEach((b) => {
    b.onclick = async () => {
      await API.deleteQuestion(Number(b.dataset.delQ));
      UI.toast("Question removed.");
      await refreshProject();
    };
  });
  body.querySelectorAll("[data-use-lq]").forEach((b) => {
    b.onclick = async () => {
      const lq = p.suggested_library_questions.find((x) => x.id === Number(b.dataset.useLq));
      if (!lq) return;
      await API.addQuestion(p.id, {
        library_question_id: lq.id,
        dimension: lq.dimension,
        text: lq.question_text,
        priority: lq.priority,
        why_it_matters: lq.why_it_matters,
      });
      UI.toast(`Added "${lq.short_name}" to project!`, "success");
      await refreshProject();
    };
  });
  body.querySelectorAll("[data-ans-q]").forEach((b) => {
    b.onclick = () => {
      const q = p.questions.find((x) => x.id === Number(b.dataset.ansQ));
      UI.openModal({
        title: "Record Client Response",
        bodyHtml: `
          <div class="callout-blue mb-3"><strong>Question:</strong> ${UI.esc(q.text)}</div>
          <div class="form-group">
            <label class="form-label">Client's Answer *</label>
            <textarea class="textarea" id="respText" placeholder="Paste or type what the client replied...">${UI.esc(q.client_response || "")}</textarea>
          </div>
          <p class="subtle">Saving this response automatically marks the linked requirement as <strong>Confirmed</strong> and records the client wording as evidence.</p>
        `,
        footHtml: `<button class="btn" id="rCancel">Cancel</button><button class="btn btn-primary" id="rSave">Save Response</button>`,
        onBind: (_, close) => {
          document.getElementById("rCancel").onclick = close;
          document.getElementById("rSave").onclick = async () => {
            const ans = document.getElementById("respText").value.trim();
            if (!ans) return UI.toast("Please enter the client's response.", "error");
            await API.respondQuestion(q.id, { client_response: ans, status: "answered" });
            close();
            UI.toast("Client response recorded & mapped!", "success");
            await refreshProject();
          };
        },
      });
    };
  });
  document.getElementById("addQBtn").onclick = () => {
    UI.openModal({
      title: "Add Custom Clarification Question",
      bodyHtml: `
        <div class="form-row">
          <div class="form-group">
            <label class="form-label">Dimension</label>
            <select class="select" id="nqDim">${State.dimensions.map((d) => `<option>${UI.esc(d)}</option>`).join("")}</select>
          </div>
          <div class="form-group">
            <label class="form-label">Priority</label>
            <select class="select" id="nqPrio"><option>Blocker</option><option selected>Important</option><option>Optional</option></select>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Question *</label>
          <textarea class="textarea" id="nqText"></textarea>
        </div>
        <div class="form-group">
          <label class="form-label">Why It Matters</label>
          <input class="input" id="nqWhy" />
        </div>
      `,
      footHtml: `<button class="btn" id="nqCancel">Cancel</button><button class="btn btn-primary" id="nqSave">Add Question</button>`,
      onBind: (_, close) => {
        document.getElementById("nqCancel").onclick = close;
        document.getElementById("nqSave").onclick = async () => {
          const text = document.getElementById("nqText").value.trim();
          if (!text) return UI.toast("Question text is required.", "error");
          await API.addQuestion(p.id, {
            dimension: document.getElementById("nqDim").value,
            priority: document.getElementById("nqPrio").value,
            text,
            why_it_matters: document.getElementById("nqWhy").value.trim(),
          });
          close();
          UI.toast("Question added!", "success");
          await refreshProject();
        };
      },
    });
  };
}

/* ---- Tab 4: Brief & Manual Approval (Module 5 & 8) ---- */
function renderTabBrief(body, p) {
  if (!p.brief_versions.length) {
    body.innerHTML = `<div class="empty-state">No brief generated yet. <button class="btn btn-primary mt-3" id="genFirstBrief">Generate Brief v1</button></div>`;
    document.getElementById("genFirstBrief").onclick = async () => {
      await API.generateBrief(p.id);
      await refreshProject();
    };
    return;
  }

  const bv = p.brief_versions.find((b) => b.version_number === State.selectedBriefVersion) || p.brief_versions[0];
  const sections = bv.sections || {};

  body.innerHTML = `
    <div class="flex items-center justify-between wrap gap-2 mb-3">
      <div class="flex items-center gap-2 wrap">
        <select class="select" id="briefVerSel" style="width:auto;">
          ${p.brief_versions.map((b) => `<option value="${b.version_number}" ${b.version_number === bv.version_number ? "selected" : ""}>Brief v${b.version_number} (${b.approval_status})</option>`).join("")}
        </select>
        ${UI.badge(bv.approval_status)}
        <span class="subtle">${UI.esc(bv.change_summary)}</span>
      </div>
      <div class="flex gap-2 wrap">
        <button class="btn btn-sm" id="genNewBriefBtn">＋ Generate New Version</button>
        <button class="btn btn-sm btn-primary" id="saveBriefBtn">Save Edits</button>
        <a class="btn btn-sm btn-success" href="/api/projects/${p.id}/brief/pdf?version=${bv.version_number}" target="_blank">⤓ Export PDF</a>
      </div>
    </div>

    <div class="grid-2" style="grid-template-columns: 1.85fr 1fr; align-items:start;">
      <div class="card">
        <div class="form-group">
          <label class="form-label">Brief Title</label>
          <input class="input" id="briefTitleInput" value="${UI.esc(bv.title)}" />
        </div>
        ${Object.entries(sections).map(([k, v], idx) => `
          <div class="form-group">
            <label class="form-label">${UI.esc(k)}</label>
            <textarea class="textarea" data-brief-sec="${UI.esc(k)}" style="min-height:${idx === 0 ? 96 : 84}px;">${UI.esc(v)}</textarea>
          </div>
        `).join("")}
      </div>

      <div class="stack">
        <div class="card">
          <div class="card-title">Manual Client Approval (v${bv.version_number})</div>
          <p class="subtle" style="margin-top:0;">Sending, opening, or exporting this brief <strong>never</strong> implies approval. Record the client's explicit decision below.</p>
          <div class="form-group">
            <label class="form-label">Status</label>
            <select class="select" id="appStatus">
              <option ${bv.approval_status === "Pending" ? "selected" : ""}>Pending</option>
              <option ${bv.approval_status === "Approved" ? "selected" : ""}>Approved</option>
              <option ${bv.approval_status === "Rejected" ? "selected" : ""}>Rejected</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Approved / Reviewed By</label>
            <input class="input" id="appBy" value="${UI.esc(bv.approved_by || p.client_name || "")}" placeholder="Client contact name" />
          </div>
          <div class="form-group">
            <label class="form-label">Decision Note</label>
            <textarea class="textarea" id="appNote" style="min-height:66px;" placeholder="e.g., Approved via email on Jan 5">${UI.esc(bv.approval_note || "")}</textarea>
          </div>
          <button class="btn btn-primary" id="saveApprovalBtn" style="width:100%;">Record Approval Decision</button>
          ${bv.approved_at ? `<div class="subtle mt-2">Recorded: ${UI.formatDateTime(bv.approved_at)}</div>` : ""}
        </div>

        <div class="card">
          <div class="card-title">Outstanding Client Questions (${(bv.outstanding_questions || []).length})</div>
          <div class="stack">
            ${(bv.outstanding_questions || []).length ? bv.outstanding_questions.map((oq) => `
              <div style="font-size:12.5px; border-bottom:1px solid var(--border); padding-bottom:6px;">
                ${UI.badge(oq.priority)} <span class="subtle">${UI.esc(oq.dimension)}</span>
                <div class="mt-2">${UI.esc(oq.text)}</div>
              </div>
            `).join("") : `<div class="subtle">No open questions attached to this brief version.</div>`}
          </div>
        </div>
      </div>
    </div>
  `;

  document.getElementById("briefVerSel").onchange = (e) => {
    State.selectedBriefVersion = Number(e.target.value);
    renderTabBrief(body, p);
  };
  document.getElementById("genNewBriefBtn").onclick = async () => {
    await API.generateBrief(p.id);
    State.selectedBriefVersion = null;
    UI.toast("Generated a new brief version!", "success");
    await refreshProject();
  };
  document.getElementById("saveBriefBtn").onclick = async () => {
    const updatedSections = {};
    body.querySelectorAll("[data-brief-sec]").forEach((ta) => {
      updatedSections[ta.dataset.briefSec] = ta.value;
    });
    await API.updateBrief(bv.id, {
      title: document.getElementById("briefTitleInput").value.trim(),
      sections: updatedSections,
    });
    UI.toast(`Saved edits to Brief v${bv.version_number}!`, "success");
    await refreshProject();
  };
  document.getElementById("saveApprovalBtn").onclick = async () => {
    await API.recordApproval(bv.id, {
      approval_status: document.getElementById("appStatus").value,
      approved_by: document.getElementById("appBy").value.trim(),
      approval_note: document.getElementById("appNote").value.trim(),
    });
    UI.toast(`Recorded "${document.getElementById("appStatus").value}" for Brief v${bv.version_number}.`, "success");
    await refreshProject();
  };
}

/* ---- Tab 5: Checklist (Module 6) ---- */
function renderTabChecklist(body, p) {
  const items = p.checklist_items.filter((c) => State.clFilterStage === "All" || c.stage === State.clFilterStage);
  const doneCount = p.checklist_items.filter((c) => c.completed).length;

  body.innerHTML = `
    <div class="flex items-center justify-between wrap gap-2 mb-3">
      <div class="filter-bar" style="margin-bottom:0;">
        ${["All", ...State.stages].map((s) => `
          <button class="chip ${State.clFilterStage === s ? "active" : ""}" data-cls="${s}">${s}</button>
        `).join("")}
      </div>
      <div class="flex gap-2 items-center">
        <span class="subtle">${doneCount} / ${p.checklist_items.length} completed</span>
        <button class="btn btn-primary btn-sm" id="addClBtn">＋ Add Deliverable</button>
      </div>
    </div>

    <div class="stack">
      ${items.length ? items.map((c) => `
        <div class="checklist-row ${c.completed ? "done" : ""}">
          <input type="checkbox" ${c.completed ? "checked" : ""} data-cl-toggle="${c.id}" style="margin-top:4px; cursor:pointer;" />
          <div style="flex:1; min-width:0;">
            <div class="flex items-center justify-between wrap gap-2">
              <strong class="cl-title">${UI.esc(c.title)}</strong>
              <div class="flex gap-2 wrap">
                ${c.is_blocker ? `<span class="badge badge-blocker">Blocker</span>` : ""}
                ${UI.badge(c.status_label)}
                <span class="badge badge-neutral">${UI.esc(c.stage)}</span>
                <button class="btn btn-danger btn-sm" data-cl-del="${c.id}">✕</button>
              </div>
            </div>
            <div class="subtle mt-2">Origin: <strong>${UI.esc(c.origin)}</strong> · ${UI.esc(c.dimension)}${c.notes ? ` · ${UI.esc(c.notes)}` : ""}</div>
          </div>
        </div>
      `).join("") : `<div class="empty-state">No deliverables in this stage.</div>`}
    </div>
  `;

  body.querySelectorAll("[data-cls]").forEach((b) => {
    b.onclick = () => { State.clFilterStage = b.dataset.cls; renderTabChecklist(body, p); };
  });
  body.querySelectorAll("[data-cl-toggle]").forEach((cb) => {
    cb.onchange = async () => {
      await API.updateChecklist(Number(cb.dataset.clToggle), { completed: cb.checked });
      await refreshProject();
    };
  });
  body.querySelectorAll("[data-cl-del]").forEach((btn) => {
    btn.onclick = async () => {
      await API.deleteChecklist(Number(btn.dataset.clDel));
      await refreshProject();
    };
  });
  document.getElementById("addClBtn").onclick = () => {
    UI.openModal({
      title: "Add Deliverable Checklist Item",
      bodyHtml: `
        <div class="form-group">
          <label class="form-label">Deliverable Title *</label>
          <input class="input" id="clTitle" placeholder="e.g., Responsive homepage design" />
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label">Stage</label>
            <select class="select" id="clStage">${State.stages.map((s) => `<option>${s}</option>`).join("")}</select>
          </div>
          <div class="form-group">
            <label class="form-label">Origin</label>
            <select class="select" id="clOrigin"><option>Original request</option><option>Client confirmation</option><option selected>Manual</option></select>
          </div>
        </div>
      `,
      footHtml: `<button class="btn" id="clCancel">Cancel</button><button class="btn btn-primary" id="clSave">Add</button>`,
      onBind: (_, close) => {
        document.getElementById("clCancel").onclick = close;
        document.getElementById("clSave").onclick = async () => {
          const title = document.getElementById("clTitle").value.trim();
          if (!title) return UI.toast("Title is required.", "error");
          await API.addChecklist(p.id, {
            title,
            stage: document.getElementById("clStage").value,
            origin: document.getElementById("clOrigin").value,
          });
          close();
          await refreshProject();
        };
      },
    });
  };
}

/* ---- Tab 6: Scope Boundaries (Module 6) ---- */
function renderTabScope(body, p) {
  const cols = [
    ["included", "Included Work", "confirmed"],
    ["excluded", "Excluded Work", "missing"],
    ["unapproved", "Unapproved / Inferred", "inferred"],
  ];

  body.innerHTML = `
    <div class="flex items-center justify-between wrap gap-2 mb-3">
      <p class="subtle" style="margin:0;">Explicitly define what is in scope, out of scope, and still waiting on client confirmation.</p>
      <button class="btn btn-primary btn-sm" id="addScopeBtn">＋ Add Scope Boundary</button>
    </div>

    <div class="grid-3">
      ${cols.map(([cat, label, tone]) => {
        const items = p.scope_items.filter((s) => s.category === cat);
        return `
          <div class="card">
            <div class="card-title">
              <span>${label}</span>
              <span class="badge badge-${tone}">${items.length}</span>
            </div>
            <div class="stack">
              ${items.length ? items.map((s) => `
                <div style="border:1px solid var(--border); border-radius:8px; padding:10px; background:var(--bg);">
                  <div class="flex items-center justify-between gap-2">
                    <strong style="font-size:13px;">${UI.esc(s.title)}</strong>
                    <button class="btn btn-ghost btn-sm" data-del-sc="${s.id}">✕</button>
                  </div>
                  ${s.details ? `<div class="subtle mt-2">${UI.esc(s.details)}</div>` : ""}
                  <div class="subtle mt-2">Source: ${UI.esc(s.source_label)}</div>
                </div>
              `).join("") : `<div class="subtle">No items recorded yet.</div>`}
            </div>
          </div>
        `;
      }).join("")}
    </div>
  `;

  body.querySelectorAll("[data-del-sc]").forEach((b) => {
    b.onclick = async () => {
      await API.deleteScope(Number(b.dataset.delSc));
      await refreshProject();
    };
  });
  document.getElementById("addScopeBtn").onclick = () => {
    UI.openModal({
      title: "Add Scope Boundary Item",
      bodyHtml: `
        <div class="form-group">
          <label class="form-label">Category</label>
          <select class="select" id="scCat">
            <option value="included">Included Work</option>
            <option value="excluded">Excluded Work</option>
            <option value="unapproved">Unapproved / Inferred</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Title *</label>
          <input class="input" id="scTitle" placeholder="e.g., Copywriting services" />
        </div>
        <div class="form-group">
          <label class="form-label">Details</label>
          <textarea class="textarea" id="scDetails" placeholder="Clarify why it is included, excluded, or pending approval..."></textarea>
        </div>
      `,
      footHtml: `<button class="btn" id="scCancel">Cancel</button><button class="btn btn-primary" id="scSave">Add</button>`,
      onBind: (_, close) => {
        document.getElementById("scCancel").onclick = close;
        document.getElementById("scSave").onclick = async () => {
          const title = document.getElementById("scTitle").value.trim();
          if (!title) return UI.toast("Title is required.", "error");
          await API.addScope(p.id, {
            category: document.getElementById("scCat").value,
            title,
            details: document.getElementById("scDetails").value.trim(),
          });
          close();
          await refreshProject();
        };
      },
    });
  };
}

/* ---- Tab 7: Advanced Interactive Dependency Map (Module 7) ---- */
function renderTabDepMap(body, p) {
  const fMap = Object.fromEntries(p.findings.map((f) => [f.id, f]));
  const selNode = State.selectedDepNode ? fMap[State.selectedDepNode] : null;
  const selEdges = selNode
    ? p.dependencies.filter((e) => e.source_finding_id === selNode.id || e.target_finding_id === selNode.id)
    : p.dependencies;

  body.innerHTML = `
    <div class="flex items-center justify-between wrap gap-2 mb-3">
      <p class="subtle" style="margin:0;">Drag nodes to arrange · Hover for wait stats · Click any node to trace full upstream &amp; downstream ripple impact.</p>
      <button class="btn btn-primary btn-sm" id="addDepBtn">＋ Link Dependency</button>
    </div>

    <div class="depmap-toolbar">
      <div class="flex gap-2 wrap">
        <button class="chip ${DepMap.showCritical ? "active" : ""}" id="depToggleCrit">Critical Path</button>
        <button class="chip ${DepMap.onlyBlockers ? "active" : ""}" id="depToggleBlockers">Unresolved &amp; Blockers Only</button>
      </div>
      <div class="flex gap-2 items-center">
        <button class="btn btn-sm" id="depZoomOut">−</button>
        <span class="subtle" id="depZoomLbl">${Math.round(DepMap.scale * 100)}%</span>
        <button class="btn btn-sm" id="depZoomIn">＋</button>
        <button class="btn btn-sm" id="depResetBtn">Reset Layout</button>
      </div>
    </div>

    <div class="depmap-wrap mb-4" id="depSvgHost"></div>

    <div class="card">
      <div class="card-title">
        <span>${selNode ? `Dependencies for "${UI.esc(selNode.title)}"` : `All Dependency Relationships (${p.dependencies.length})`}</span>
        ${selNode ? `<button class="btn btn-sm" id="clearDepSel">Show All</button>` : ""}
      </div>
      <div class="stack">
        ${selEdges.length ? selEdges.map((e) => {
          const sf = fMap[e.source_finding_id];
          const tf = fMap[e.target_finding_id];
          if (!sf || !tf) return "";
          return `
            <div style="border:1px solid var(--border); border-radius:6px; padding:10px 12px;" class="flex items-center justify-between wrap gap-2">
              <div>
                <strong>${UI.esc(sf.title)}</strong> ${UI.badge(sf.classification)}
                <span class="muted"> → blocks / informs → </span>
                <strong>${UI.esc(tf.title)}</strong> ${UI.badge(tf.classification)}
                ${e.reason ? `<div class="subtle mt-2">${UI.esc(e.reason)}</div>` : ""}
              </div>
              <button class="btn btn-danger btn-sm" data-del-dep="${e.id}">Remove</button>
            </div>
          `;
        }).join("") : `<div class="subtle">No dependencies linked yet.</div>`}
      </div>
    </div>
  `;

  DepMap.render(document.getElementById("depSvgHost"), p.findings, p.dependencies, State.selectedDepNode, (nodeId) => {
    State.selectedDepNode = nodeId;
    renderTabDepMap(body, p);
  });

  document.getElementById("depToggleCrit").onclick = () => {
    DepMap.showCritical = !DepMap.showCritical;
    renderTabDepMap(body, p);
  };
  document.getElementById("depToggleBlockers").onclick = () => {
    DepMap.onlyBlockers = !DepMap.onlyBlockers;
    DepMap.positions = {};
    renderTabDepMap(body, p);
  };
  document.getElementById("depZoomIn").onclick = () => {
    DepMap.scale = Math.min(1.6, +(DepMap.scale + 0.15).toFixed(2));
    renderTabDepMap(body, p);
  };
  document.getElementById("depZoomOut").onclick = () => {
    DepMap.scale = Math.max(0.7, +(DepMap.scale - 0.15).toFixed(2));
    renderTabDepMap(body, p);
  };
  document.getElementById("depResetBtn").onclick = () => {
    DepMap.resetLayout();
    renderTabDepMap(body, p);
  };

  if (selNode) {
    document.getElementById("clearDepSel").onclick = () => {
      State.selectedDepNode = null;
      renderTabDepMap(body, p);
    };
  }
  body.querySelectorAll("[data-del-dep]").forEach((b) => {
    b.onclick = async () => {
      await API.deleteDependency(Number(b.dataset.delDep));
      await refreshProject();
    };
  });
  document.getElementById("addDepBtn").onclick = () => {
    if (p.findings.length < 2) return UI.toast("Add at least two findings first.", "error");
    const opts = p.findings.map((f) => `<option value="${f.id}">${UI.esc(f.title)} (${f.stage})</option>`).join("");
    UI.openModal({
      title: "Link Requirement Dependency",
      bodyHtml: `
        <div class="form-group">
          <label class="form-label">Upstream Decision (Must be confirmed first)</label>
          <select class="select" id="depSrc">${opts}</select>
        </div>
        <div class="form-group">
          <label class="form-label">Downstream Requirement (Waits on upstream)</label>
          <select class="select" id="depTgt">${opts}</select>
        </div>
        <div class="form-group">
          <label class="form-label">Why does it wait?</label>
          <input class="input" id="depReason" placeholder="e.g., Design mockup depends on receiving final copy." />
        </div>
      `,
      footHtml: `<button class="btn" id="depCancel">Cancel</button><button class="btn btn-primary" id="depSave">Link</button>`,
      onBind: (_, close) => {
        document.getElementById("depCancel").onclick = close;
        document.getElementById("depSave").onclick = async () => {
          const src = Number(document.getElementById("depSrc").value);
          const tgt = Number(document.getElementById("depTgt").value);
          if (src === tgt) return UI.toast("Choose two different findings.", "error");
          await API.addDependency(p.id, {
            source_finding_id: src,
            target_finding_id: tgt,
            reason: document.getElementById("depReason").value.trim(),
          });
          close();
          await refreshProject();
        };
      },
    });
  };
}

/* ---- Tab 8: Advanced Scope Change Detection, Comparison & Impact (Module 8) ---- */
function renderTabChanges(body, p) {
  body.innerHTML = `
    <div class="card mb-4">
      <div class="card-title">Compare a New Client Message Against Agreed Brief v${p.latest_brief_version}</div>
      <p class="subtle" style="margin-top:0;">Detects added work, removed/deferred scope, modified requirements, and contradictions with quantified pricing, deadline, and deliverable impact.</p>
      <div class="form-group" style="margin-bottom:10px;">
        <textarea class="textarea" id="scMsgInput" style="min-height:90px;" placeholder="e.g., Can we also add multi-language support, an admin dashboard, and a payment gateway? Also need to launch next week for the same budget."></textarea>
      </div>
      <div class="flex items-center justify-between wrap gap-2">
        <span class="subtle">All detected changes are logged as <strong>Proposed</strong> until you explicitly accept or reject them.</span>
        <button class="btn btn-primary" id="runScopeDiffBtn">Analyze Scope &amp; Compare Against Brief</button>
      </div>
    </div>

    <div class="stack">
      ${p.scope_changes.length ? p.scope_changes.map((sc) => {
        const detail = sc.impact_detail || {};
        const compRows = sc.comparison_rows || [];
        return `
          <div class="card">
            <div class="flex items-center justify-between wrap gap-2 mb-3">
              <div>
                <div class="flex items-center gap-2 wrap">
                  <strong style="font-size:14.5px;">Compared against Brief v${sc.base_brief_version}</strong>
                  ${UI.badge(sc.severity || detail.severity || "Medium")}
                  ${detail.risk_score ? `<span class="badge badge-neutral">Risk ${detail.risk_score}/100</span>` : ""}
                </div>
                <div class="subtle mt-2">${UI.formatDateTime(sc.created_at)}</div>
              </div>
              ${UI.badge(sc.status)}
            </div>

            <div class="excerpt-box" style="margin-top:0; margin-bottom:14px;">“${UI.esc(sc.message_text)}”</div>

            <div class="impact-grid">
              <div class="impact-metric">
                <div class="impact-metric-label">Pricing &amp; Effort Impact</div>
                <div class="impact-metric-val">${UI.esc(detail.est_hours || "To be assessed")}</div>
                <div class="subtle">${UI.esc(detail.est_cost_range || sc.impact_cost)}</div>
              </div>
              <div class="impact-metric">
                <div class="impact-metric-label">Deadline Impact</div>
                <div class="impact-metric-val">${UI.esc(detail.est_schedule || "Review buffer")}</div>
                <div class="subtle">${UI.esc(sc.impact_timeline)}</div>
              </div>
              <div class="impact-metric">
                <div class="impact-metric-label">Affected Deliverables</div>
                <div class="impact-metric-val">${(detail.affected_deliverables || []).length || (sc.detected_items || []).length} area(s)</div>
                <div class="subtle">${UI.esc(sc.impact_deliverables)}</div>
              </div>
            </div>

            ${compRows.length ? `
              <div class="card-title" style="margin-top:14px; margin-bottom:8px;">Detailed Brief Comparison</div>
              <div class="table-wrap" style="border:1px solid var(--border); border-radius:6px;">
                <table>
                  <thead>
                    <tr>
                      <th style="width:18%;">Brief Section</th>
                      <th style="width:28%;">Agreed Brief Says</th>
                      <th style="width:30%;">New Client Request</th>
                      <th style="width:14%;">Delta Type</th>
                      <th style="width:10%;">Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${compRows.map((r) => `
                      <tr>
                        <td><strong>${UI.esc(r.section)}</strong></td>
                        <td class="muted">${UI.esc(r.agreed_brief)}</td>
                        <td>${UI.esc(r.new_request)}</td>
                        <td>${UI.badge(r.delta_type)}</td>
                        <td>${UI.badge(r.risk || "Medium")}</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            ` : ""}

            ${(detail.recommended_options || []).length ? `
              <div class="callout-blue mt-3">
                <strong>Recommended Response Options:</strong>
                <ul style="margin:6px 0 0 18px; padding:0;">
                  ${detail.recommended_options.map((opt) => `<li>${UI.esc(opt)}</li>`).join("")}
                </ul>
              </div>
            ` : ""}

            <div class="flex items-center justify-between wrap gap-2 mt-3" style="padding-top:12px; border-top:1px solid var(--border);">
              <input class="input" data-sc-note="${sc.id}" style="max-width:360px;" placeholder="Optional decision note..." value="${UI.esc(sc.decision_note || "")}" />
              <div class="flex gap-2 wrap">
                <button class="btn btn-sm btn-success" data-sc-dec="${sc.id}" data-st="Accepted">${sc.status === "Accepted" ? "✓ Accepted" : "Accept & Sync"}</button>
                <button class="btn btn-sm" data-sc-dec="${sc.id}" data-st="Pending">Mark Pending</button>
                <button class="btn btn-sm btn-danger" data-sc-dec="${sc.id}" data-st="Rejected">Reject</button>
              </div>
            </div>
            ${sc.status === "Accepted" ? `<div class="callout-emerald mt-2" style="padding:7px 10px; font-size:12px;">✓ Synced across <strong>Requirements</strong>, <strong>Checklist</strong>, <strong>Scope</strong>, <strong>Dependency Map</strong>, <strong>New Brief Version</strong> &amp; <strong>History</strong>.</div>` : ""}
          </div>
        `;
      }).join("") : `<div class="empty-state">No scope changes logged yet. Paste a follow-up client message above to run a detailed comparison against the agreed brief.</div>`}
    </div>
  `;

  document.getElementById("runScopeDiffBtn").onclick = async () => {
    const msg = document.getElementById("scMsgInput").value.trim();
    if (msg.length < 3) return UI.toast("Paste a client message first.", "error");
    await API.addChange(p.id, { message_text: msg });
    UI.toast("Scope change comparison & impact analysis complete!", "success");
    await refreshProject();
  };
  body.querySelectorAll("[data-sc-dec]").forEach((btn) => {
    btn.onclick = async () => {
      const id = Number(btn.dataset.scDec);
      const noteEl = body.querySelector(`[data-sc-note="${id}"]`);
      await API.decideChange(id, { status: btn.dataset.st, decision_note: noteEl ? noteEl.value.trim() : "" });
      UI.toast(
        btn.dataset.st === "Accepted"
          ? "Accepted! Synced Requirements, Checklist, Scope, Dependency Map, Brief & History."
          : `Scope change marked ${btn.dataset.st}.`,
        btn.dataset.st === "Accepted" ? "success" : "default"
      );
      await refreshProject();
    };
  });
}

/* ---- Tab 9: Full Decision & Brief Version History with Comparison ---- */
function renderTabHistory(body, p) {
  const vers = [...p.brief_versions].sort((a, b) => a.version_number - b.version_number);
  const canCompare = vers.length >= 2;
  const defV1 = canCompare ? vers[vers.length - 2].version_number : (vers[0]?.version_number || 1);
  const defV2 = vers[vers.length - 1]?.version_number || 1;

  body.innerHTML = `
    <div class="card mb-4">
      <div class="card-title">
        <span>Brief Version Comparison</span>
        <span class="subtle">${vers.length} version(s) recorded</span>
      </div>
      ${canCompare ? `
        <div class="flex items-center gap-2 wrap mb-3">
          <select class="select" id="cmpV1" style="width:auto;">
            ${vers.map((b) => `<option value="${b.version_number}" ${b.version_number === defV1 ? "selected" : ""}>Brief v${b.version_number} (${b.approval_status})</option>`).join("")}
          </select>
          <span class="muted" style="font-weight:700;">vs</span>
          <select class="select" id="cmpV2" style="width:auto;">
            ${vers.map((b) => `<option value="${b.version_number}" ${b.version_number === defV2 ? "selected" : ""}>Brief v${b.version_number} (${b.approval_status})</option>`).join("")}
          </select>
          <button class="btn btn-primary btn-sm" id="runBriefCmpBtn">Compare Versions</button>
        </div>
        <div id="briefCmpHost"><div class="subtle">Select two versions and click <strong>Compare Versions</strong> to see section-by-section changes.</div></div>
      ` : `
        <div class="subtle">Only one brief version exists so far. Generate a new version in the <strong>Brief</strong> tab after updating requirements to compare changes side by side.</div>
      `}
    </div>

    <div class="grid-2" style="align-items:start;">
      <div class="stack">
        <div class="card">
          <div class="card-title">Brief Version History</div>
          <div class="stack">
            ${p.brief_versions.map((b) => `
              <div style="border:1px solid var(--border); border-radius:6px; padding:10px 12px;">
                <div class="flex items-center justify-between wrap gap-2">
                  <strong>Brief v${b.version_number}</strong>
                  ${UI.badge(b.approval_status)}
                </div>
                <div class="subtle mt-2">${UI.esc(b.change_summary)} · ${UI.formatDateTime(b.created_at)}</div>
                ${b.approved_by ? `<div class="subtle mt-2">Reviewed by: <strong>${UI.esc(b.approved_by)}</strong></div>` : ""}
                ${b.approval_note ? `<div class="subtle mt-2">Note: ${UI.esc(b.approval_note)}</div>` : ""}
              </div>
            `).join("")}
          </div>
        </div>

        <div class="card">
          <div class="card-title">Preserved Request Revisions</div>
          <div class="stack">
            ${p.revisions.map((r) => `
              <div style="border:1px solid var(--border); border-radius:6px; padding:10px 12px;">
                <div class="flex items-center justify-between">
                  <strong style="font-size:13px;">${UI.esc(r.label)}</strong>
                  ${r.is_original ? `<span class="badge badge-blue">Original</span>` : `<span class="badge badge-neutral">Revision</span>`}
                </div>
                <div class="mono-box mt-2">${UI.esc(r.raw_text)}</div>
                <div class="subtle mt-2">${UI.formatDateTime(r.created_at)}</div>
              </div>
            `).join("")}
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">Continuous Decision &amp; Activity Log</div>
        <div class="stack">
          ${p.activities.map((a) => `
            <div style="border-bottom:1px solid var(--border); padding-bottom:8px;">
              <strong style="font-size:13px;">${UI.esc(a.action)}</strong>
              <div class="subtle">${UI.formatDateTime(a.created_at)}</div>
              ${a.details ? `<div style="font-size:12.5px; color:var(--text-muted); margin-top:2px;">${UI.esc(a.details)}</div>` : ""}
            </div>
          `).join("")}
        </div>
      </div>
    </div>
  `;

  if (canCompare) {
    const runCompare = async () => {
      const v1 = Number(document.getElementById("cmpV1").value);
      const v2 = Number(document.getElementById("cmpV2").value);
      const host = document.getElementById("briefCmpHost");
      host.innerHTML = `<div class="subtle">Comparing Brief v${v1} vs v${v2}...</div>`;
      const diff = await API.compareBriefs(p.id, v1, v2);
      const changed = diff.sections.filter((s) => s.status !== "unchanged");
      if (!changed.length) {
        host.innerHTML = `<div class="callout-emerald">No text differences between Brief v${v1} and Brief v${v2}.</div>`;
        return;
      }
      host.innerHTML = `
        <div class="subtle mb-3"><strong>${diff.changed_sections}</strong> of ${diff.total_sections} sections changed between v${v1} and v${v2}.</div>
        <div class="stack">
          ${changed.map((s) => `
            <div style="border:1px solid var(--border); border-radius:6px; padding:10px 12px;">
              <div class="flex items-center justify-between mb-3" style="margin-bottom:6px;">
                <strong>${UI.esc(s.section)}</strong>
                ${UI.badge(s.status)}
              </div>
              ${(s.removed_lines || []).map((l) => `<div class="diff-line diff-rem">− ${UI.esc(l)}</div>`).join("")}
              ${(s.added_lines || []).map((l) => `<div class="diff-line diff-add">+ ${UI.esc(l)}</div>`).join("")}
            </div>
          `).join("")}
        </div>
      `;
    };
    document.getElementById("runBriefCmpBtn").onclick = runCompare;
    runCompare();
  }
}

boot();
