/**
 * CCES Shared Frontend API Client & UI Utilities
 * Centralizes CSRF handling, Django Session Auth requests, Vietnamese number/date
 * formatting, semantic status badges, and safe DOM escaping.
 */
window.CCES = (function () {
  "use strict";

  function getCookie(name) {
    const cookies = document.cookie ? document.cookie.split(";") : [];
    for (let i = 0; i < cookies.length; i++) {
      const c = cookies[i].trim();
      if (c.startsWith(name + "=")) {
        return decodeURIComponent(c.slice(name.length + 1));
      }
    }
    return "";
  }

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return getCookie("csrftoken") || (meta ? meta.getAttribute("content") : "") || "";
  }

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  async function apiRequest(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = Object.assign({ Accept: "application/json" }, options.headers || {});
    const fetchOpts = { method, credentials: "same-origin", headers };

    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      fetchOpts.body = typeof options.body === "string" ? options.body : JSON.stringify(options.body);
    }
    if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
      headers["X-CSRFToken"] = getCsrfToken();
    }

    const resp = await fetch(url, fetchOpts);
    const contentType = resp.headers.get("content-type") || "";
    let payload = null;
    if (contentType.includes("application/json")) {
      payload = await resp.json();
    } else {
      payload = await resp.text();
    }

    if (resp.status === 401 && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login/?next=" + encodeURIComponent(window.location.pathname + window.location.search);
      throw new Error("Phiên đăng nhập đã hết hạn.");
    }

    if (!resp.ok) {
      const msg = (payload && typeof payload === "object" && (payload.message || payload.error))
        ? (payload.message || payload.error)
        : `Lỗi máy chủ (HTTP ${resp.status})`;
      const err = new Error(msg);
      err.status = resp.status;
      err.code = payload && payload.error_code ? payload.error_code : "HTTP_ERROR";
      err.payload = payload;
      throw err;
    }
    return payload;
  }

  /** Format a Decimal string from Backend into Vietnamese grouping WITHOUT float precision loss */
  function formatDecimalVN(decimalStr) {
    if (decimalStr === null || decimalStr === undefined || decimalStr === "") {
      return "Chưa xác định";
    }
    const raw = String(decimalStr).trim();
    const neg = raw.startsWith("-");
    const clean = neg ? raw.slice(1) : raw;
    const parts = clean.split(".");
    const intPart = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    const fracPart = parts[1] ? parts[1].replace(/0+$/, "") : "";
    return (neg ? "-" : "") + (fracPart ? `${intPart},${fracPart}` : intPart);
  }

  function formatDateTimeVN(isoStr) {
    if (!isoStr) return "—";
    try {
      const d = new Date(isoStr);
      return d.toLocaleString("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (_e) {
      return isoStr;
    }
  }

  const STATUS_MAP = {
    // AnalysisRun processing_status
    PENDING: { label: "Chờ xử lý", cls: "cces-badge-neutral", icon: "bi-clock" },
    RUNNING: { label: "Đang xử lý", cls: "cces-badge-info", icon: "bi-arrow-repeat" },
    READY: { label: "Sẵn sàng", cls: "cces-badge-success", icon: "bi-check-circle-fill" },
    FAILED: { label: "Thất bại", cls: "cces-badge-error", icon: "bi-x-circle-fill" },
    // KnowledgeRevision review_status
    DRAFT_PENDING_REVIEW: { label: "Chờ rà soát", cls: "cces-badge-warning", icon: "bi-hourglass-split" },
    CONFIRMED: { label: "Đã xác nhận", cls: "cces-badge-success", icon: "bi-patch-check-fill" },
    SUPERSEDED: { label: "Đã thay thế", cls: "cces-badge-neutral", icon: "bi-layers" },
    REJECTED_INCONSISTENT: { label: "Không nhất quán", cls: "cces-badge-error", icon: "bi-exclamation-octagon-fill" },
    // CalculationRun execution_status
    SUCCEEDED: { label: "Hoàn thành", cls: "cces-badge-success", icon: "bi-check-circle-fill" },
    // CalculationRun result_status
    Complete: { label: "Đầy đủ", cls: "cces-badge-success", icon: "bi-check-circle-fill" },
    Partial: { label: "Một phần", cls: "cces-badge-warning", icon: "bi-pie-chart-fill" },
    "No Cost": { label: "Không phát sinh chi phí", cls: "cces-badge-info", icon: "bi-dash-circle-fill" },
    "Insufficient Data": { label: "Chưa đủ dữ liệu", cls: "cces-badge-neutral", icon: "bi-question-circle-fill" },
    // Review decisions
    CONFIRMED_COST: { label: "Xác nhận có chi phí", cls: "cces-badge-success", icon: "bi-check2-circle" },
    CONFIRMED_NO_COST: { label: "Xác nhận không chi phí", cls: "cces-badge-info", icon: "bi-dash-circle" },
    EXCLUDED_OUT_OF_SCOPE: { label: "Ngoài phạm vi", cls: "cces-badge-neutral", icon: "bi-slash-circle" },
    NEEDS_MORE_INFO: { label: "Cần bổ sung thông tin", cls: "cces-badge-warning", icon: "bi-exclamation-circle" },
    // Cost classes
    AdministrativeCost: { label: "Chi phí hành chính", cls: "cces-badge-info", icon: "bi-file-earmark-text" },
    InvestmentCost: { label: "Chi phí đầu tư", cls: "cces-badge-warning", icon: "bi-building-gear" },
    FeeCost: { label: "Phí / Lệ phí", cls: "cces-badge-success", icon: "bi-cash-coin" },
    UNRESOLVED: { label: "Chưa phân loại", cls: "cces-badge-neutral", icon: "bi-question-diamond" },
  };

  function statusBadge(code) {
    const info = STATUS_MAP[code] || { label: code || "—", cls: "cces-badge-neutral", icon: "bi-dot" };
    return `<span class="cces-badge ${info.cls}"><i class="bi ${info.icon}"></i>${escapeHtml(info.label)}</span>`;
  }

  function localName(uri) {
    if (!uri) return "—";
    const s = String(uri);
    return s.includes("#") ? s.split("#").pop() : s.split("/").pop();
  }

  function showToast(message, type = "info") {
    let container = document.getElementById("cces-toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "cces-toast-container";
      container.style.cssText = "position:fixed;bottom:24px;right:24px;z-index:1090;display:flex;flex-direction:column;gap:8px;max-width:420px;";
      document.body.appendChild(container);
    }
    const palette = {
      success: "background:#ECFDF3;border:1px solid #BBF7D0;color:#15803D;",
      error: "background:#FEF2F2;border:1px solid #FECACA;color:#B91C1C;",
      warning: "background:#FFFBEB;border:1px solid #FDE68A;color:#B45309;",
      info: "background:#F0F9FF;border:1px solid #BAE6FD;color:#0369A1;",
    };
    const el = document.createElement("div");
    el.setAttribute("role", "alert");
    el.style.cssText = `${palette[type] || palette.info}padding:11px 14px;border-radius:4px;box-shadow:0 2px 8px rgba(38,38,38,0.12);font-size:13.5px;font-weight:500;display:flex;align-items:center;gap:10px;`;
    el.innerHTML = `<span style="flex:1">${escapeHtml(message)}</span><button type="button" aria-label="Đóng" style="border:none;background:none;cursor:pointer;color:inherit;font-size:16px;line-height:1;">&times;</button>`;
    el.querySelector("button").addEventListener("click", () => el.remove());
    container.appendChild(el);
    setTimeout(() => { if (el.parentNode) el.remove(); }, 5500);
  }

  async function logout() {
    try {
      await apiRequest("/api/auth/logout/", { method: "POST" });
    } finally {
      window.location.href = "/login/";
    }
  }

  function syncSelectTooltip(sel) {
    if (!sel || sel.tagName !== "SELECT") return;
    const opt = sel.options[sel.selectedIndex];
    const txt = opt ? opt.textContent.trim() : "";
    if (txt) sel.setAttribute("title", txt);
  }

  function initSelectTooltips() {
    document.querySelectorAll("select").forEach(syncSelectTooltip);
    document.addEventListener("change", (e) => {
      if (e.target && e.target.tagName === "SELECT") {
        syncSelectTooltip(e.target);
      }
    });
    if (typeof MutationObserver !== "undefined" && document.body) {
      const obs = new MutationObserver(() => {
        document.querySelectorAll("select").forEach(syncSelectTooltip);
      });
      obs.observe(document.body, { childList: true, subtree: true });
    }
  }

  function initShell() {
    const shell = document.getElementById("cces-shell");
    const toggle = document.getElementById("cces-sidebar-toggle");
    if (shell && toggle) {
      toggle.addEventListener("click", () => {
        if (window.innerWidth <= 900) {
          shell.classList.toggle("mobile-open");
        } else {
          shell.classList.toggle("sidebar-collapsed");
        }
      });
    }
    const logoutBtn = document.getElementById("cces-logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", (e) => {
        e.preventDefault();
        logout();
      });
    }
    initSelectTooltips();
  }

  document.addEventListener("DOMContentLoaded", initShell);

  return {
    api: apiRequest,
    escapeHtml,
    formatDecimalVN,
    formatDateTimeVN,
    statusBadge,
    localName,
    showToast,
    getCsrfToken,
    logout,
  };
})();
