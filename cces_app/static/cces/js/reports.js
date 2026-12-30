/** Screen 10 — Reports & Analysis History (Historical Retrieval & JSON/CSV Export) */
(function () {
  "use strict";

  let calcs = [];
  let runs = [];
  let cfgs = [];

  function renderTables() {
    const q = (document.getElementById("hist-search").value || "").trim().toLowerCase();
    const ver = document.getElementById("hist-version-filter").value;
    const st = document.getElementById("hist-status-filter").value;

    const fCalcs = calcs.filter((c) => {
      if (ver && c.version_id !== ver) return false;
      if (st && c.result_status !== st && c.execution_status !== st) return false;
      if (!q) return true;
      return (c.calculation_run_id || "").toLowerCase().includes(q)
        || (c.revision_id || "").toLowerCase().includes(q)
        || (c.version_id || "").toLowerCase().includes(q);
    });
    document.getElementById("cnt-calcs").textContent = fCalcs.length;
    document.getElementById("hist-calcs-tbody").innerHTML = fCalcs.length ? fCalcs.map((c) => `
      <tr>
        <td class="cces-id-cell fw-semibold" style="max-width:225px;" title="${CCES.escapeHtml(c.calculation_run_id)}">${CCES.escapeHtml(c.calculation_run_id).replace(/_/g, "_<wbr>")}</td>
        <td><span class="cces-badge cces-badge-info">${CCES.escapeHtml(c.version_id)}</span></td>
        <td class="cces-id-cell text-muted" style="max-width:175px;" title="${CCES.escapeHtml(c.revision_id)}">${CCES.escapeHtml(c.revision_id).replace(/_/g, "_<wbr>")}</td>
        <td>${CCES.statusBadge(c.execution_status)}</td>
        <td>${CCES.statusBadge(c.result_status)}</td>
        <td style="font-size:12.5px;color:var(--cces-text-secondary);white-space:nowrap;">${CCES.formatDateTimeVN(c.created_at)}</td>
        <td class="text-end" style="white-space:nowrap;">
          <div class="d-inline-flex gap-1">
            <a href="/results/${encodeURIComponent(c.calculation_run_id)}/" class="btn-cces-outline py-1 px-2" style="font-size:12px;">Báo cáo</a>
            <a href="/graph/${encodeURIComponent(c.calculation_run_id)}/" class="btn-cces-outline py-1 px-2" style="font-size:12px;">Đồ thị</a>
            <a href="/api/calculation-runs/${encodeURIComponent(c.calculation_run_id)}/export/?format=csv" class="btn-cces-outline py-1 px-2" style="font-size:12px;" title="Xuất CSV">CSV</a>
            <a href="/api/calculation-runs/${encodeURIComponent(c.calculation_run_id)}/export/?format=json" target="_blank" class="btn-cces-outline py-1 px-2" style="font-size:12px;" title="Xuất JSON">JSON</a>
          </div>
        </td>
      </tr>`).join("") : `<tr><td colspan="7" class="text-center text-muted py-4">Không tìm thấy phiên tính toán phù hợp.</td></tr>`;

    const fRuns = runs.filter((r) => {
      if (ver && r.version_id !== ver) return false;
      if (st && r.processing_status !== st) return false;
      if (!q) return true;
      return (r.analysis_run_id || "").toLowerCase().includes(q)
        || (r.version_id || "").toLowerCase().includes(q);
    });
    document.getElementById("cnt-runs").textContent = fRuns.length;
    document.getElementById("hist-runs-tbody").innerHTML = fRuns.length ? fRuns.map((r) => `
      <tr>
        <td class="cces-id-cell fw-semibold" style="max-width:240px;" title="${CCES.escapeHtml(r.analysis_run_id)}">${CCES.escapeHtml(r.analysis_run_id).replace(/_/g, "_<wbr>")}</td>
        <td><span class="cces-badge cces-badge-info">${CCES.escapeHtml(r.version_id)}</span></td>
        <td>${CCES.statusBadge(r.processing_status)}</td>
        <td>${r.revision_count}</td>
        <td style="font-size:12.5px;color:var(--cces-text-secondary);">${CCES.formatDateTimeVN(r.created_at)}</td>
        <td class="text-end">
          <a href="/analyses/${encodeURIComponent(r.analysis_run_id)}/" class="btn-cces-outline py-1 px-2" style="font-size:12px;">Mở workspace</a>
        </td>
      </tr>`).join("") : `<tr><td colspan="6" class="text-center text-muted py-4">Không tìm thấy phiên phân tích phù hợp.</td></tr>`;

    const fCfgs = cfgs.filter((cfg) => {
      if (ver && cfg.version_id !== ver) return false;
      if (!q) return true;
      return (cfg.configuration_id || "").toLowerCase().includes(q)
        || (cfg.scenario_name || "").toLowerCase().includes(q)
        || (cfg.revision_id || "").toLowerCase().includes(q);
    });
    document.getElementById("cnt-cfgs").textContent = fCfgs.length;
    document.getElementById("hist-cfgs-tbody").innerHTML = fCfgs.length ? fCfgs.map((cfg) => `
      <tr>
        <td class="cces-id-cell fw-semibold" style="max-width:220px;" title="${CCES.escapeHtml(cfg.configuration_id)}">${CCES.escapeHtml(cfg.configuration_id).replace(/_/g, "_<wbr>")}</td>
        <td class="fw-semibold">${CCES.escapeHtml(cfg.scenario_name)}</td>
        <td>
          <span class="cces-badge cces-badge-info">${CCES.escapeHtml(cfg.version_id)}</span>
          <span class="cces-mono text-muted ms-1" style="font-size:11.5px;">${CCES.escapeHtml(cfg.revision_id)}</span>
        </td>
        <td>${cfg.value_count}</td>
        <td>${cfg.is_locked ? '<span class="cces-badge cces-badge-neutral"><i class="bi bi-lock-fill"></i>Đã khóa</span>' : '<span class="cces-badge cces-badge-info">Mở</span>'}</td>
        <td style="font-size:12.5px;color:var(--cces-text-secondary);">${CCES.formatDateTimeVN(cfg.created_at)}</td>
      </tr>`).join("") : `<tr><td colspan="6" class="text-center text-muted py-4">Không tìm thấy cấu hình tham số phù hợp.</td></tr>`;
  }

  document.addEventListener("DOMContentLoaded", async () => {
    ["hist-search", "hist-version-filter", "hist-status-filter"].forEach((id) => {
      document.getElementById(id).addEventListener("input", renderTables);
      document.getElementById(id).addEventListener("change", renderTables);
    });
    document.getElementById("btn-hist-reset").addEventListener("click", () => {
      document.getElementById("hist-search").value = "";
      document.getElementById("hist-version-filter").value = "";
      document.getElementById("hist-status-filter").value = "";
      renderTables();
    });

    try {
      const [cRes, rRes, cfgRes] = await Promise.all([
        CCES.api("/api/calculation-runs/"),
        CCES.api("/api/analysis-runs/"),
        CCES.api("/api/parameter-configurations/"),
      ]);
      calcs = cRes.calculation_runs || [];
      runs = rRes.analysis_runs || [];
      cfgs = cfgRes.parameter_configurations || [];

      const vers = Array.from(new Set([
        ...calcs.map((x) => x.version_id),
        ...runs.map((x) => x.version_id),
      ].filter(Boolean))).sort();
      const vsel = document.getElementById("hist-version-filter");
      vsel.innerHTML = `<option value="">Tất cả phiên bản văn bản</option>`
        + vers.map((v) => `<option value="${CCES.escapeHtml(v)}">${CCES.escapeHtml(v)}</option>`).join("");

      renderTables();
    } catch (err) {
      CCES.showToast("Lỗi tải lịch sử báo cáo: " + err.message, "error");
    }
  });
})();
