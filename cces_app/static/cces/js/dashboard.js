/** Screen 02 — CCES Dashboard (Real Backend Summary + Chart.js Distribution) */
(function () {
  "use strict";

  const CLASS_LABELS = {
    AdministrativeCost: "Chi phí hành chính",
    InvestmentCost: "Chi phí đầu tư",
    FeeCost: "Phí / Lệ phí",
    UNRESOLVED: "Chưa phân loại",
  };
  const CLASS_COLORS = {
    AdministrativeCost: "#176B87",
    InvestmentCost: "#0D9488",
    FeeCost: "#06B6D4",
    UNRESOLVED: "#94A3B8",
  };

  function computeWorkflowSteps(run) {
    const prepDone = run.processing_status === "READY" && Boolean(run.latest_revision_id);
    const prepFail = run.processing_status === "FAILED";
    const reviewConfirmed = run.latest_review_status === "CONFIRMED";
    const hasParam = Boolean(run.has_parameter_config);
    const hasCalc = Boolean(run.latest_calculation_run_id);

    return [
      { label: "1. Chọn văn bản", state: "done" },
      { label: "2. Chuẩn bị tri thức", state: prepFail ? "failed" : (prepDone ? "done" : "current") },
      { label: "3. Rà soát", state: reviewConfirmed ? "done" : (prepDone ? "current" : "pending") },
      { label: "4. Tham số", state: hasParam ? "done" : (reviewConfirmed ? "current" : "pending") },
      { label: "5. Ước tính", state: hasCalc ? "done" : (hasParam ? "current" : "pending") },
      { label: "6. Báo cáo", state: hasCalc ? "done" : "pending" },
    ];
  }

  function renderActiveRun(run) {
    const host = document.getElementById("active-run-container");
    if (!run) {
      host.innerHTML = `
        <div class="d-flex flex-wrap align-items-center justify-content-between gap-3">
          <div>
            <h2 style="font-size:18px;font-weight:700;margin:0;">Chưa có phiên phân tích nào</h2>
            <p class="mb-0 mt-1" style="color:#CBD5E1;font-size:13.5px;">Chọn một phiên bản văn bản pháp luật để bắt đầu quy trình ước tính chi phí tuân thủ.</p>
          </div>
          <a href="/documents/" class="btn btn-light fw-semibold" style="border-radius:10px;color:var(--cces-navy);">
            <i class="bi bi-journal-text me-1"></i> Chọn văn bản pháp luật
          </a>
        </div>`;
      return;
    }

    const steps = computeWorkflowSteps(run);
    let nextHref = `/analyses/${encodeURIComponent(run.analysis_run_id)}/`;
    let nextLabel = "Tiếp tục phân tích";
    if (run.latest_revision_id && run.latest_review_status === "DRAFT_PENDING_REVIEW") {
      nextHref = `/review/${encodeURIComponent(run.latest_revision_id)}/`;
      nextLabel = "Tiếp tục rà soát tri thức";
    } else if (run.latest_calculation_run_id) {
      nextHref = `/results/${encodeURIComponent(run.latest_calculation_run_id)}/`;
      nextLabel = "Xem kết quả ước tính";
    }

    host.innerHTML = `
      <div class="cces-hero-top">
        <div class="d-flex align-items-center gap-3">
          <div class="cces-hero-icon"><i class="bi bi-file-earmark-check"></i></div>
          <div>
            <div style="font-size:16.5px;font-weight:700;">Phiên phân tích đang theo dõi</div>
            <div class="d-flex flex-wrap align-items-center gap-2 mt-1">
              <span class="cces-run-pill">${CCES.escapeHtml(run.analysis_run_id)}</span>
              <span style="color:#CBD5E1;font-size:13px;">
                <i class="bi bi-bookmark me-1"></i>${CCES.escapeHtml(run.document_number)} · <strong>${CCES.escapeHtml(run.version_id)}</strong>
                (${run.provision_count} điều khoản)
              </span>
            </div>
          </div>
        </div>
        <div class="d-flex align-items-center gap-2 flex-wrap">
          ${CCES.statusBadge(run.processing_status)}
          ${run.latest_review_status ? CCES.statusBadge(run.latest_review_status) : ""}
          <a href="${nextHref}" class="btn btn-light fw-semibold" style="border-radius:10px;font-size:13px;color:var(--cces-navy);">
            ${nextLabel} <i class="bi bi-arrow-right ms-1"></i>
          </a>
        </div>
      </div>

      <div class="cces-stepper-card">
        <div class="cces-stepper" role="list" aria-label="Tiến trình quy trình phân tích">
          ${steps.map((s, idx) => `
            <div class="cces-step ${s.state}" role="listitem">
              <div class="cces-step-dot">
                ${s.state === "done" ? '<i class="bi bi-check-lg"></i>' : (s.state === "failed" ? '<i class="bi bi-x-lg"></i>' : (idx + 1))}
              </div>
              <div class="cces-step-label">${CCES.escapeHtml(s.label)}</div>
            </div>
          `).join("")}
        </div>
      </div>`;
  }

  function renderRecentRuns(runs) {
    const tbody = document.getElementById("recent-runs-tbody");
    if (!runs || !runs.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">Chưa có phiên phân tích nào trong cơ sở dữ liệu.</td></tr>`;
      return;
    }
    tbody.innerHTML = runs.map((r) => `
      <tr>
        <td><a href="/analyses/${encodeURIComponent(r.analysis_run_id)}/" class="cces-mono fw-semibold text-decoration-none" style="color:var(--cces-blue);">${CCES.escapeHtml(r.analysis_run_id)}</a></td>
        <td>
          <div class="fw-semibold">${CCES.escapeHtml(r.document_number)}</div>
          <div style="font-size:12px;color:var(--cces-text-secondary);">${CCES.escapeHtml(r.version_id)} · ${r.provision_count} điều khoản</div>
        </td>
        <td>
          ${CCES.statusBadge(r.latest_result_status || r.latest_review_status || r.processing_status)}
        </td>
        <td style="font-size:12.5px;color:var(--cces-text-secondary);white-space:nowrap;">${CCES.formatDateTimeVN(r.created_at)}</td>
        <td class="text-end">
          <a href="/analyses/${encodeURIComponent(r.analysis_run_id)}/" class="btn-cces-outline py-1 px-2" style="font-size:12.5px;">Mở</a>
        </td>
      </tr>`).join("");
  }

  function renderChart(dist) {
    const entries = Object.entries(dist || {}).filter(([, v]) => Number(v) > 0);
    const wrap = document.getElementById("chart-wrap");
    const empty = document.getElementById("chart-empty");
    if (!entries.length) {
      wrap.classList.add("d-none");
      empty.classList.remove("d-none");
      return;
    }
    const labels = entries.map(([k]) => CLASS_LABELS[k] || k);
    const data = entries.map(([, v]) => Number(v));
    const colors = entries.map(([k]) => CLASS_COLORS[k] || "#64748B");

    const ctx = document.getElementById("cces-cost-class-chart").getContext("2d");
    new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [{
          label: "Số CostComponent",
          data,
          backgroundColor: colors,
          borderRadius: 8,
          maxBarThickness: 44,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (item) => ` ${item.raw} thành phần chi phí`,
            },
          },
        },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0, color: "#64748B" }, grid: { color: "#EEF2F6" } },
          x: { ticks: { color: "#172B4D", font: { size: 12 } }, grid: { display: false } },
        },
      },
    });
  }

  function renderTracePreview(latestCalc) {
    const body = document.getElementById("trace-preview-body");
    const btnHost = document.getElementById("trace-shortcut-btn");
    if (!latestCalc || !latestCalc.first_estimate) {
      body.innerHTML = `<div class="cces-empty-state py-3"><i class="bi bi-diagram-2"></i><div>Chưa có ước tính chi phí nào để truy vết. Hãy hoàn tất một phiên tính toán chi phí.</div></div>`;
      return;
    }
    const est = latestCalc.first_estimate;
    const provCode = (est.legal_provision && est.legal_provision.provision_code) || est.provision_code || "—";
    const compUri = (est.cost_component && est.cost_component.uri) || est.component_uri || "";
    const costType = est.cost_type || est.cost_class || "UNRESOLVED";
    const calcBasis = est.calculation_basis || est.actual_calculation_basis || "";
    const traceUrl = `/trace/${encodeURIComponent(latestCalc.calculation_run_id)}/?estimate_uri=${encodeURIComponent(est.estimate_uri)}`;
    btnHost.innerHTML = `<a href="${traceUrl}" class="btn-cces-primary py-2 px-3" style="font-size:13px;"><i class="bi bi-box-arrow-up-right"></i> Mở truy vết chi tiết</a>`;

    body.innerHTML = `
      ${latestCalc.is_preview_unconfirmed ? `
        <div class="cces-preview-alert mb-3">
          <i class="bi bi-exclamation-triangle-fill mt-1"></i>
          <div><strong>Kết quả thử nghiệm — chưa được Analyst xác nhận.</strong> Phiên tính toán <span class="cces-mono">${CCES.escapeHtml(latestCalc.calculation_run_id)}</span> thuộc phiên bản <strong>${CCES.escapeHtml(latestCalc.version_id)}</strong>.</div>
        </div>` : ""}
      <div class="cces-trace-chain">
        <div class="cces-trace-node">
          <div class="text-muted" style="font-size:11.5px;font-weight:600;text-transform:uppercase;">Điều khoản pháp lý</div>
          <div class="fw-bold mt-1">${CCES.escapeHtml(provCode)}</div>
          <div class="cces-mono text-muted mt-1" style="font-size:11.5px;">${CCES.escapeHtml(latestCalc.version_id)}</div>
        </div>
        <div class="cces-trace-arrow" aria-hidden="true"><i class="bi bi-arrow-right"></i></div>
        <div class="cces-trace-node">
          <div class="text-muted" style="font-size:11.5px;font-weight:600;text-transform:uppercase;">Thành phần chi phí</div>
          <div class="fw-bold mt-1 cces-mono">${CCES.escapeHtml(CCES.localName(compUri))}</div>
          <div class="mt-1">${CCES.statusBadge(costType)}</div>
        </div>
        <div class="cces-trace-arrow" aria-hidden="true"><i class="bi bi-arrow-right"></i></div>
        <div class="cces-trace-node" style="background:#ECFDF3;border-color:#BBF7D0;">
          <div style="font-size:11.5px;font-weight:600;text-transform:uppercase;color:#15803D;">Ước tính chi phí</div>
          <div class="fw-bold mt-1 tabular-nums" style="font-size:18px;color:#14532D;">${CCES.formatDecimalVN(est.amount)} ${CCES.escapeHtml(est.currency || "VND")}</div>
          <div class="text-muted mt-1" style="font-size:12px;">${CCES.escapeHtml(calcBasis)}</div>
        </div>
      </div>`;
  }

  async function loadDashboard() {
    try {
      const data = await CCES.api("/api/dashboard-summary/");
      const kpis = data.kpis || {};
      document.getElementById("kpi-docs").innerHTML = `${CCES.formatDecimalVN(kpis.legal_version_scopes)} <span style="font-size:12px;font-weight:500;color:var(--cces-text-secondary);">(${CCES.formatDecimalVN(kpis.document_version_records)} bản ghi)</span>`;
      document.getElementById("kpi-provs").textContent = CCES.formatDecimalVN(kpis.legal_provisions);
      document.getElementById("kpi-runs").textContent = CCES.formatDecimalVN(kpis.analysis_runs);
      document.getElementById("kpi-ests").textContent = CCES.formatDecimalVN(kpis.quantified_estimates);

      if (data.chart_scope && data.chart_scope.version_id) {
        const sub = document.querySelector("#chart-wrap")?.closest("section")?.querySelector(".text-muted");
        if (sub) {
          sub.textContent = `Phạm vi ${data.chart_scope.version_id} (${kpis.unique_cost_components_active_scope || 0} component duy nhất)`;
        }
      }

      if (data.artifact_errors && data.artifact_errors.length) {
        const box = document.getElementById("dashboard-error");
        box.className = "alert alert-warning mb-4";
        box.textContent = "Cảnh báo toàn vẹn artifact: " + data.artifact_errors.join(" | ");
      }

      renderActiveRun(data.active_run);
      renderRecentRuns(data.recent_runs);
      renderChart(data.cost_class_distribution);
      renderTracePreview(data.latest_calculation);
    } catch (err) {
      const box = document.getElementById("dashboard-error");
      box.textContent = "Không thể tải dữ liệu tổng quan: " + err.message;
      box.classList.remove("d-none");
    }
  }

  document.addEventListener("DOMContentLoaded", loadDashboard);
})();
