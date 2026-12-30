/** Screen 04 — Analysis Workspace (Prepare Legal Knowledge + Revision Tracking) */
(function () {
  "use strict";

  let runs = [];
  let activeRun = null;
  let pendingPrepareMode = "CACHE_ONLY";

  function renderRunsList() {
    const host = document.getElementById("runs-list");
    if (!runs.length) {
      host.innerHTML = `<div class="cces-empty-state"><i class="bi bi-inbox"></i><div>Chưa có phiên phân tích nào.</div></div>`;
      return;
    }
    host.innerHTML = runs.map((r) => `
      <div class="cces-list-item ${activeRun && activeRun.analysis_run_id === r.analysis_run_id ? "selected" : ""}"
           role="button" tabindex="0" data-run-id="${CCES.escapeHtml(r.analysis_run_id)}">
        <div class="d-flex justify-content-between align-items-start gap-2">
          <span class="cces-id-cell fw-semibold" style="color:var(--hust-red);min-width:0;" title="${CCES.escapeHtml(r.analysis_run_id)}">${CCES.escapeHtml(r.analysis_run_id).replace(/_/g, "_<wbr>")}</span>
          ${CCES.statusBadge(r.processing_status)}
        </div>
        <div class="mt-1 fw-medium" style="font-size:13px;">${CCES.escapeHtml(r.version_id)}</div>
        <div class="mt-1 d-flex justify-content-between gap-2" style="font-size:12px;color:var(--cces-text-secondary);">
          <span>${r.revision_count} phiên bản tri thức</span>
          <span style="white-space:nowrap;">${CCES.formatDateTimeVN(r.created_at)}</span>
        </div>
      </div>`).join("");

    host.querySelectorAll("[data-run-id]").forEach((el) => {
      const fn = () => selectRun(el.getAttribute("data-run-id"));
      el.addEventListener("click", fn);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); } });
    });
  }

  async function selectRun(runId) {
    const main = document.getElementById("workspace-main");
    main.innerHTML = `<div class="cces-card text-center py-5 text-muted"><div class="spinner-border spinner-border-sm me-2"></div>Đang tải chi tiết phiên phân tích...</div>`;
    try {
      activeRun = await CCES.api(`/api/analysis-runs/${encodeURIComponent(runId)}/`);
      renderRunsList();
      renderWorkspace(activeRun);
    } catch (err) {
      main.innerHTML = `<div class="alert alert-danger">${CCES.escapeHtml(err.message)}</div>`;
    }
  }

  function renderWorkspace(run) {
    const main = document.getElementById("workspace-main");
    const scopeProvs = (run.analysis_scope && run.analysis_scope.provision_ids) || [];
    const revs = run.revisions || [];

    main.innerHTML = `
      <!-- Header Summary -->
      <div class="cces-card">
        <div class="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-3">
          <div>
            <div class="d-flex align-items-center gap-2 flex-wrap">
              <h2 class="cces-card-title" style="font-size:18px;">${CCES.escapeHtml(run.analysis_run_id)}</h2>
              ${CCES.statusBadge(run.processing_status)}
            </div>
            <div class="mt-1" style="font-size:13px;color:var(--cces-text-secondary);">
              Phiên bản văn bản: <strong>${CCES.escapeHtml(run.version_id)}</strong> (<span class="cces-mono">${CCES.escapeHtml(run.document_version_id)}</span>) · Tạo lúc ${CCES.formatDateTimeVN(run.created_at)}
            </div>
          </div>
          <div class="d-flex gap-2">
            ${revs.length ? `<a href="/review/${encodeURIComponent(revs[0].revision_id)}/" class="btn-cces-primary"><i class="bi bi-layers"></i> Mở rà soát tri thức</a>` : ""}
          </div>
        </div>

        <div class="p-3 mb-3" style="background:var(--cces-surface-subtle);border:1px solid var(--cces-border);border-radius:4px;">
          <div class="d-flex justify-content-between align-items-center gap-2 mb-2">
            <div class="fw-semibold" style="font-size:13px;">Phạm vi điều khoản đã chọn (${scopeProvs.length})</div>
            ${scopeProvs.length > 12 ? `<button type="button" class="btn-cces-outline py-0 px-2" id="btn-toggle-scope" style="font-size:12px;">Xem tất cả ${scopeProvs.length} điều khoản</button>` : ""}
          </div>
          <div class="d-flex flex-wrap gap-1" id="scope-provs-wrap">
            ${scopeProvs.length ? scopeProvs.map((p, idx) => `<span class="cces-badge cces-badge-neutral cces-mono ${idx >= 12 ? "d-none scope-extra" : ""}">${CCES.escapeHtml(p)}</span>`).join("") : '<span class="text-muted">Không có danh sách điều khoản chi tiết.</span>'}
          </div>
        </div>

        <!-- Prepare Knowledge Panel -->
        <div class="p-3" style="border:1px solid var(--cces-border);border-radius:4px;background:#FFFFFF;">
          <div class="fw-semibold mb-2" style="font-size:14.5px;color:var(--cces-text);"><i class="bi bi-cpu me-1" style="color:var(--hust-red);"></i> Chuẩn bị tri thức pháp lý (Trích xuất → KG → Pellet SWRL)</div>
          <p class="mb-3" style="font-size:13px;color:var(--cces-text-secondary);">
            Backend luôn chạy <strong>Actual Pellet 2.3.1</strong> sau khi dựng Đồ thị Tri thức. Chế độ mặc định là <strong>CACHE_ONLY</strong> để bảo vệ API quota.
          </p>

          <div class="d-flex flex-wrap gap-4 mb-3">
            <label class="form-check" style="cursor:pointer;">
              <input class="form-check-input" type="radio" name="prep-mode" value="CACHE_ONLY" checked>
              <span class="form-check-label fw-semibold">CACHE_ONLY (Mặc định — chỉ dùng cache tương thích)</span>
            </label>
            <label class="form-check" style="cursor:pointer;">
              <input class="form-check-input" type="radio" name="prep-mode" value="LIVE_EXTRACTION">
              <span class="form-check-label fw-semibold text-warning-emphasis">LIVE_EXTRACTION (Gọi Gemini API khi thiếu cache)</span>
            </label>
          </div>

          <div id="prepare-error-box" class="alert alert-danger d-none py-2 px-3 mb-3" style="font-size:13px;"></div>
          <div id="prepare-loading-box" class="alert alert-info d-none py-2 px-3 mb-3" style="font-size:13px;">
            <span class="spinner-border spinner-border-sm me-2"></span>
            Đang thực hiện trích xuất dữ kiện, dựng Đồ thị Tri thức và suy luận Pellet Reasoner...
          </div>

          <button type="button" class="btn-cces-primary" id="btn-run-prepare">
            <i class="bi bi-play-circle-fill"></i> Chuẩn bị tri thức &amp; Chạy Pellet
          </button>
        </div>
      </div>

      <!-- Knowledge Revisions History -->
      <div class="cces-card">
        <div class="cces-card-header">
          <h3 class="cces-card-title"><i class="bi bi-git"></i> Các phiên bản tri thức (Knowledge Revisions)</h3>
        </div>
        <div class="cces-table-wrap">
          <table class="cces-table">
            <thead>
              <tr>
                <th>Revision ID</th>
                <th>Trạng thái rà soát</th>
                <th>Snapshot SHA-256</th>
                <th>Thời gian</th>
                <th class="text-end">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              ${revs.length ? revs.map((rv) => `
                <tr>
                  <td class="cces-mono fw-semibold">${CCES.escapeHtml(rv.revision_id)}</td>
                  <td>${CCES.statusBadge(rv.review_status)}</td>
                  <td class="cces-mono text-muted" style="font-size:11.5px;">${CCES.escapeHtml((rv.snapshot_hash || "").slice(0, 16))}…</td>
                  <td style="font-size:12.5px;color:var(--cces-text-secondary);">${CCES.formatDateTimeVN(rv.created_at)}</td>
                  <td class="text-end">
                    <div class="d-inline-flex gap-2">
                      <a href="/review/${encodeURIComponent(rv.revision_id)}/" class="btn-cces-outline py-1 px-2" style="font-size:12px;">Rà soát</a>
                      <a href="/parameters/${encodeURIComponent(rv.revision_id)}/" class="btn-cces-outline py-1 px-2" style="font-size:12px;">Tham số</a>
                    </div>
                  </td>
                </tr>`).join("") : `<tr><td colspan="5" class="text-center text-muted py-4">Chưa có KnowledgeRevision nào. Hãy chạy bước Chuẩn bị tri thức ở trên.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>`;

    const toggleScopeBtn = document.getElementById("btn-toggle-scope");
    if (toggleScopeBtn) {
      let expanded = false;
      toggleScopeBtn.addEventListener("click", () => {
        expanded = !expanded;
        document.querySelectorAll("#scope-provs-wrap .scope-extra").forEach((el) => {
          el.classList.toggle("d-none", !expanded);
        });
        toggleScopeBtn.textContent = expanded ? "Thu gọn danh sách" : `Xem tất cả ${scopeProvs.length} điều khoản`;
      });
    }

    document.getElementById("btn-run-prepare").addEventListener("click", () => {
      const checked = document.querySelector('input[name="prep-mode"]:checked');
      pendingPrepareMode = checked ? checked.value : "CACHE_ONLY";
      if (pendingPrepareMode === "LIVE_EXTRACTION") {
        new bootstrap.Modal(document.getElementById("liveConfirmModal")).show();
      } else {
        executePrepare(pendingPrepareMode);
      }
    });
  }

  async function executePrepare(mode) {
    if (!activeRun) return;
    const btn = document.getElementById("btn-run-prepare");
    const errBox = document.getElementById("prepare-error-box");
    const loadBox = document.getElementById("prepare-loading-box");
    errBox.classList.add("d-none");
    loadBox.classList.remove("d-none");
    btn.disabled = true;

    try {
      const res = await CCES.api(`/api/analysis-runs/${encodeURIComponent(activeRun.analysis_run_id)}/prepare/`, {
        method: "POST",
        body: { extraction_mode: mode },
      });
      CCES.showToast(`Chuẩn bị tri thức thành công — Revision ${res.revision_id}.`, "success");
      await loadRuns(activeRun.analysis_run_id);
    } catch (err) {
      errBox.innerHTML = `<strong>Không thể chuẩn bị tri thức (${CCES.escapeHtml(err.code)}):</strong> ${CCES.escapeHtml(err.message)}`;
      errBox.classList.remove("d-none");
      await loadRuns(activeRun.analysis_run_id);
    } finally {
      loadBox.classList.add("d-none");
      if (btn) btn.disabled = false;
    }
  }

  async function loadRuns(preferRunId) {
    try {
      const res = await CCES.api("/api/analysis-runs/");
      runs = res.analysis_runs || [];
      const targetId = preferRunId || (runs[0] && runs[0].analysis_run_id);
      renderRunsList();
      if (targetId) await selectRun(targetId);
    } catch (err) {
      CCES.showToast("Lỗi tải danh sách phiên phân tích: " + err.message, "error");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const grid = document.querySelector("[data-initial-run]");
    const initialRun = grid ? grid.getAttribute("data-initial-run") : "";
    document.getElementById("btn-confirm-live-exec").addEventListener("click", () => {
      const modalEl = document.getElementById("liveConfirmModal");
      const inst = bootstrap.Modal.getInstance(modalEl);
      if (inst) inst.hide();
      executePrepare("LIVE_EXTRACTION");
    });
    loadRuns(initialRun);
  });
})();
