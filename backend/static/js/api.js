/* BriefReady API Client */

const API = {
  async req(path, opts = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
    if (!res.ok) {
      let msg = `Request failed (${res.status})`;
      try {
        const err = await res.json();
        msg = err.detail || msg;
      } catch (_) {}
      throw new Error(msg);
    }
    const ct = res.headers.get("content-type") || "";
    return ct.includes("application/json") ? res.json() : res.text();
  },

  meta: () => API.req("/api/meta"),
  dashboard: () => API.req("/api/dashboard"),
  previewPii: (text) => API.req("/api/preview-pii", { method: "POST", body: JSON.stringify({ text }) }),

  listProjects: (status = "all", q = "") =>
    API.req(`/api/projects?status=${encodeURIComponent(status)}&q=${encodeURIComponent(q)}`),
  getProject: (id) => API.req(`/api/projects/${id}`),
  createProject: (data) => API.req("/api/projects", { method: "POST", body: JSON.stringify(data) }),
  updateProject: (id, data) => API.req(`/api/projects/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteProject: (id) => API.req(`/api/projects/${id}`, { method: "DELETE" }),
  reanalyze: (id) => API.req(`/api/projects/${id}/analyze`, { method: "POST" }),

  addFinding: (pid, data) => API.req(`/api/projects/${pid}/findings`, { method: "POST", body: JSON.stringify(data) }),
  updateFinding: (id, data) => API.req(`/api/findings/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteFinding: (id) => API.req(`/api/findings/${id}`, { method: "DELETE" }),

  addQuestion: (pid, data) => API.req(`/api/projects/${pid}/questions`, { method: "POST", body: JSON.stringify(data) }),
  updateQuestion: (id, data) => API.req(`/api/questions/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  respondQuestion: (id, data) => API.req(`/api/questions/${id}/respond`, { method: "POST", body: JSON.stringify(data) }),
  deleteQuestion: (id) => API.req(`/api/questions/${id}`, { method: "DELETE" }),
  createShareLink: (pid, regenerate = false) =>
    API.req(`/api/projects/${pid}/share-link?regenerate=${regenerate ? "true" : "false"}`, { method: "POST" }),
  revokeShareLink: (pid) => API.req(`/api/projects/${pid}/share-link`, { method: "DELETE" }),

  listLibrary: (q = "") => API.req(`/api/library?q=${encodeURIComponent(q)}`),
  addLibrary: (data) => API.req("/api/library", { method: "POST", body: JSON.stringify(data) }),
  updateLibrary: (id, data) => API.req(`/api/library/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteLibrary: (id) => API.req(`/api/library/${id}`, { method: "DELETE" }),

  generateBrief: (pid) => API.req(`/api/projects/${pid}/brief/generate`, { method: "POST" }),
  compareBriefs: (pid, v1, v2) => API.req(`/api/projects/${pid}/brief/compare?v1=${v1}&v2=${v2}`),
  updateBrief: (id, data) => API.req(`/api/briefs/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  recordApproval: (id, data) => API.req(`/api/briefs/${id}/approval`, { method: "POST", body: JSON.stringify(data) }),

  addChecklist: (pid, data) => API.req(`/api/projects/${pid}/checklist`, { method: "POST", body: JSON.stringify(data) }),
  updateChecklist: (id, data) => API.req(`/api/checklist/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteChecklist: (id) => API.req(`/api/checklist/${id}`, { method: "DELETE" }),

  addScope: (pid, data) => API.req(`/api/projects/${pid}/scope`, { method: "POST", body: JSON.stringify(data) }),
  deleteScope: (id) => API.req(`/api/scope/${id}`, { method: "DELETE" }),

  addDependency: (pid, data) => API.req(`/api/projects/${pid}/dependencies`, { method: "POST", body: JSON.stringify(data) }),
  deleteDependency: (id) => API.req(`/api/dependencies/${id}`, { method: "DELETE" }),

  addChange: (pid, data) => API.req(`/api/projects/${pid}/changes`, { method: "POST", body: JSON.stringify(data) }),
  decideChange: (id, data) => API.req(`/api/changes/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  getSettings: () => API.req("/api/settings"),
  saveSettings: (settings) => API.req("/api/settings", { method: "PUT", body: JSON.stringify({ settings }) }),
};
