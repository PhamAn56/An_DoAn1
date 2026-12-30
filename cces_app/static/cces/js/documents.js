/** Screen 03 — Legal Document Selection & Single-Version Scope AnalysisRun Creation */
(function () {
  "use strict";

  let documents = [];
  let activeDoc = null;
  let provisions = [];
  let selectedIds = new Set();

  function updateCreateButton() {
    const btn = document.getElementById("btn-create-run");
    document.getElementById("selected-count").textContent = selectedIds.size;
    btn.disabled = !activeDoc || selectedIds.size === 0;
  }

  function renderDocs() {
    const host = document.getElementById("doc-versions-list");
    if (!documents.length) {
      host.innerHTML = `<div class="cces-empty-state"><i class="bi bi-journal-x"></i><div>Chưa có văn bản pháp luật nào được nạp.</div></div>`;
      return;
    }
    host.innerHTML = documents.map((d) => `
      <div class="cces-list-item ${activeDoc && activeDoc.document_version_id === d.document_version_id ? "selected" : ""}"
           role="button" tabindex="0" data-doc-ver="${CCES.escapeHtml(d.document_version_id)}">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
          <div class="fw-semibold" style="font-size:14px;white-space:nowrap;">${CCES.escapeHtml(d.document_number)}</div>
          <span class="cces-badge cces-badge-info">${CCES.escapeHtml(d.version_id)}</span>
        </div>
        <div class="mt-2" style="font-size:12.5px;color:var(--cces-text-secondary);line-height:1.45;">${CCES.escapeHtml(d.title)}</div>
        <div class="mt-2 d-flex justify-content-between align-items-center" style="font-size:12px;color:var(--cces-text-secondary);">
          <span><i class="bi bi-list-ol me-1"></i>${d.provision_count} điều khoản</span>
          <span class="cces-mono">${CCES.escapeHtml(d.document_id)}</span>
        </div>
      </div>`).join("");

    host.querySelectorAll("[data-doc-ver]").forEach((el) => {
      const handler = () => selectDocument(el.getAttribute("data-doc-ver"));
      el.addEventListener("click", handler);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); handler(); } });
    });
  }

  async function selectDocument(docVerId) {
    activeDoc = documents.find((d) => d.document_version_id === docVerId) || null;
    selectedIds = new Set();
    renderDocs();
    updateCreateButton();
    if (!activeDoc) return;

    document.getElementById("selected-doc-title").innerHTML = `<i class="bi bi-file-text"></i> ${CCES.escapeHtml(activeDoc.document_number)} (${CCES.escapeHtml(activeDoc.version_id)})`;
    document.getElementById("selected-doc-meta").textContent = activeDoc.title;
    document.getElementById("provisions-tbody").innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">Đang tải điều khoản...</td></tr>`;

    try {
      const res = await CCES.api(`/api/documents/${encodeURIComponent(docVerId)}/provisions/`);
      provisions = res.provisions || [];
      const statuses = Array.from(new Set(provisions.map((p) => p.provision_status).filter(Boolean))).sort();
      const sel = document.getElementById("prov-status-filter");
      sel.innerHTML = `<option value="">Tất cả trạng thái</option>` + statuses.map((s) => `<option value="${CCES.escapeHtml(s)}">${CCES.escapeHtml(s)}</option>`).join("");
      renderProvisions();
    } catch (err) {
      CCES.showToast("Lỗi tải điều khoản: " + err.message, "error");
    }
  }

  function filteredProvisions() {
    const q = (document.getElementById("prov-search").value || "").trim().toLowerCase();
    const st = document.getElementById("prov-status-filter").value;
    return provisions.filter((p) => {
      if (st && p.provision_status !== st) return false;
      if (!q) return true;
      return (p.provision_id || "").toLowerCase().includes(q)
        || (p.provision_code || "").toLowerCase().includes(q)
        || (p.provision_text || "").toLowerCase().includes(q);
    });
  }

  function renderProvisions() {
    const tbody = document.getElementById("provisions-tbody");
    const rows = filteredProvisions();
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">Không tìm thấy điều khoản phù hợp.</td></tr>`;
      return;
    }
    tbody.innerHTML = rows.map((p) => {
      const checked = selectedIds.has(p.provision_id) ? "checked" : "";
      const snippet = (p.provision_text || "").slice(0, 140) + ((p.provision_text || "").length > 140 ? "…" : "");
      return `
        <tr>
          <td>
            <input type="checkbox" class="form-check-input prov-chk" value="${CCES.escapeHtml(p.provision_id)}" ${checked} aria-label="Chọn ${CCES.escapeHtml(p.provision_id)}">
          </td>
          <td>
            <div class="fw-semibold">${CCES.escapeHtml(p.provision_code)}</div>
            <div class="cces-mono text-muted" style="font-size:11.5px;">${CCES.escapeHtml(p.provision_id)}</div>
          </td>
          <td style="max-width:460px;font-size:13px;">${CCES.escapeHtml(snippet)}</td>
          <td><span class="cces-badge cces-badge-neutral">${CCES.escapeHtml(p.provision_status || "—")}</span></td>
          <td class="text-end">
            <button type="button" class="btn-cces-outline py-1 px-2 btn-view-prov" data-pid="${CCES.escapeHtml(p.provision_id)}" style="font-size:12px;">
              <i class="bi bi-eye"></i> Xem
            </button>
          </td>
        </tr>`;
    }).join("");

    tbody.querySelectorAll(".prov-chk").forEach((chk) => {
      chk.addEventListener("change", () => {
        if (chk.checked) selectedIds.add(chk.value);
        else selectedIds.delete(chk.value);
        updateCreateButton();
      });
    });

    tbody.querySelectorAll(".btn-view-prov").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = provisions.find((x) => x.provision_id === btn.getAttribute("data-pid"));
        if (!p) return;
        document.getElementById("provisionModalLabel").textContent = `${p.provision_code} — Nội dung nguyên văn`;
        document.getElementById("modal-prov-sub").textContent = `${p.provision_id} · Trạng thái: ${p.provision_status || "—"}`;
        document.getElementById("modal-prov-text").textContent = p.provision_text || "(Không có nội dung)";
        new bootstrap.Modal(document.getElementById("provisionModal")).show();
      });
    });
  }

  async function createRun() {
    if (!activeDoc || !selectedIds.size) return;
    const btn = document.getElementById("btn-create-run");
    btn.disabled = true;
    try {
      const res = await CCES.api("/api/analysis-runs/", {
        method: "POST",
        body: {
          document_version_id: activeDoc.document_version_id,
          provision_ids: Array.from(selectedIds),
          source_mode: "CACHE_ONLY",
        },
      });
      CCES.showToast(`Đã tạo phiên phân tích ${res.analysis_run_id}.`, "success");
      window.location.href = `/analyses/${encodeURIComponent(res.analysis_run_id)}/`;
    } catch (err) {
      CCES.showToast("Không thể tạo phiên phân tích: " + err.message, "error");
      updateCreateButton();
    }
  }

  document.addEventListener("DOMContentLoaded", async () => {
    document.getElementById("prov-search").addEventListener("input", renderProvisions);
    document.getElementById("prov-status-filter").addEventListener("change", renderProvisions);
    document.getElementById("btn-select-all-valid").addEventListener("click", () => {
      filteredProvisions().forEach((p) => {
        const st = (p.provision_status || "").toLowerCase();
        if (!st.includes("repeal") && !st.includes("bãi bỏ")) {
          selectedIds.add(p.provision_id);
        }
      });
      renderProvisions();
      updateCreateButton();
    });
    document.getElementById("btn-clear-sel").addEventListener("click", () => {
      selectedIds.clear();
      renderProvisions();
      updateCreateButton();
    });
    document.getElementById("btn-create-run").addEventListener("click", createRun);

    try {
      const res = await CCES.api("/api/documents/");
      documents = res.documents || [];
      renderDocs();
      if (documents.length) selectDocument(documents[0].document_version_id);
    } catch (err) {
      const box = document.getElementById("docs-alert");
      box.className = "alert alert-danger mb-3";
      box.textContent = "Không thể tải danh mục văn bản: " + err.message;
    }
  });
})();
