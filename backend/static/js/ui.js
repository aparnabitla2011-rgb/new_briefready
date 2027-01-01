/* BriefReady UI Helpers: escaping, badges, modals, toasts, clipboard */

const UI = {
  esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  badge(label) {
    const cls = String(label || "neutral").toLowerCase().replace(/\s+/g, "-");
    return `<span class="badge badge-${UI.esc(cls)}">${UI.esc(label)}</span>`;
  },

  formatDate(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
    } catch (_) {
      return iso;
    }
  },

  formatDateTime(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
    } catch (_) {
      return iso;
    }
  },

  trustBar(counts = {}) {
    const c = counts.Confirmed || 0;
    const u = counts.Unclear || 0;
    const m = counts.Missing || 0;
    const inf = counts.Inferred || 0;
    const total = c + u + m + inf || 1;
    return `
      <div class="trust-bar" title="Confirmed: ${c}, Unclear: ${u}, Missing: ${m}, Inferred: ${inf}">
        ${c ? `<div class="trust-seg confirmed" style="width:${(c / total) * 100}%"></div>` : ""}
        ${u ? `<div class="trust-seg unclear" style="width:${(u / total) * 100}%"></div>` : ""}
        ${m ? `<div class="trust-seg missing" style="width:${(m / total) * 100}%"></div>` : ""}
        ${inf ? `<div class="trust-seg inferred" style="width:${(inf / total) * 100}%"></div>` : ""}
      </div>
    `;
  },

  toast(msg, type = "default") {
    const root = document.getElementById("toastRoot");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 3200);
  },

  async copy(text, label = "Copied to clipboard") {
    try {
      await navigator.clipboard.writeText(text);
      UI.toast(label, "success");
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      UI.toast(label, "success");
    }
  },

  openModal({ title, bodyHtml, footHtml = "", onBind }) {
    const root = document.getElementById("modalRoot");
    root.innerHTML = `
      <div class="modal" role="dialog" aria-modal="true">
        <div class="modal-head">
          <h3 class="modal-title">${UI.esc(title)}</h3>
          <button class="btn btn-ghost btn-sm" id="modalCloseBtn">✕</button>
        </div>
        <div class="modal-body">${bodyHtml}</div>
        ${footHtml ? `<div class="modal-foot">${footHtml}</div>` : ""}
      </div>
    `;
    root.classList.remove("hidden");
    const close = () => {
      root.classList.add("hidden");
      root.innerHTML = "";
    };
    document.getElementById("modalCloseBtn").onclick = close;
    root.onclick = (e) => {
      if (e.target === root) close();
    };
    if (onBind) onBind(root, close);
  },

  closeModal() {
    const root = document.getElementById("modalRoot");
    root.classList.add("hidden");
    root.innerHTML = "";
  },
};
