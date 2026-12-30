/** Screen 07 — Cost Estimation & Results (Honest Decimal Display & Non-Aggregatable Safety) */
(function () {
  "use strict";

  let calcRuns = [];
  let configs = [];

  function syncProductionModeAvailability() {
    const cfgSel = document.getElementById("new-calc-config");
    const modeSel = document.getElementById("new-calc-mode");
    const prodOpt = modeSel ? modeSel.querySelector('option[value="PRODUCTION"]') : null;
    if (!cfgSel || !modeSel || !prodOpt) return;
    const cfg = configs.find((c) => c.configuration_id === cfgSel.value);
    const isConfirmed = Boolean(cfg && cfg.review_status === "CONFIRMED");
    prodOpt.disabled = !isConfirmed;
    prodOpt.textContent = isConfirmed
      ? "Production (Revision đã CONFIRMED)"
      : "Production (Bị khóa — Revision chưa CONFIRMED)";
    if (!isConfirmed && modeSel.value === "PRODUCTION") {
      modeSel.value = "TECHNICAL_PREVIEW";
    }
  }

  async function loadInitial(preferCalcId) {
    const urlParams = new URLSearchParams(window.location.search);
    const prefillCfg = urlParams.get("configuration_id") || "";

    const [calcsRes, cfgsRes] = await Promise.all([
      CCES.api("/api/calculation-runs/"),
      CCES.api("/api/parameter-configurations/"),
    ]);
    calcRuns = calcsRes.calculation_runs || [];
    configs = cfgsRes.parameter_configurations || [];

    const cfgSel = document.getElementById("new-calc-config");
    if (!configs.length) {
      cfgSel.innerHTML = `<option value="">Chưa có cấu hình tham số nào</option>`;
    } else {
      cfgSel.innerHTML = configs.map((c) =>
        `<option value="${CCES.escapeHtml(c.configuration_id)}">${CCES.escapeHtml(c.scenario_name)} · ${CCES.escapeHtml(c.version_id)} (${CCES.escapeHtml(c.review_status)})</option>`
      ).join("");
      if (prefillCfg && configs.some((x) => x.configuration_id === prefillCfg)) {
        cfgSel.value = prefillCfg;
      }
    }
    syncProductionModeAvailability();
    cfgSel.onchange = syncProductionModeAvailability;

    const calcSel = document.getElementById("calc-run-selector");
    if (!calcRuns.length) {
      calcSel.innerHTML = `<option value="">Chưa có phiên tính toán nào</option>`;
      document.getElementById("results-main").innerHTML = `<div class="cces-card"><div class="cces-empty-state"><i class="bi bi-calculator"></i><div>Chưa có kết quả ước tính chi phí nào. Hãy chọn cấu hình tham số và nhấn Tính chi phí.</div></div></div>`;
      return;
    }
    calcSel.innerHTML = calcRuns.map((c) =>
      `<option value="${CCES.escapeHtml(c.calculation_run_id)}">${CCES.escapeHtml(c.calculation_run_id)} · ${CCES.escapeHtml(c.version_id)} (${CCES.escapeHtml(c.result_status)})</option>`
    ).join("");

    const target = preferCalcId && calcRuns.some((x) => x.calculation_run_id === preferCalcId)
      ? preferCalcId
      : calcRuns[0].calculation_run_id;
    calcSel.value = target;
    await loadReport(target);
  }

  async function loadReport(calcId) {
    const host = document.getElementById("results-main");
    host.innerHTML = `<div class="cces-card text-center py-5 text-muted"><div class="spinner-border spinner-border-sm me-2"></div>Đang tải báo cáo kết quả từ Backend...</div>`;
    try {
      const rep = await CCES.api(`/api/calculation-runs/${encodeURIComponent(calcId)}/report/`);
      renderReport(calcId, rep);
    } catch (err) {
      host.innerHTML = `<div class="alert alert-danger">Không thể tải báo cáo: ${CCES.escapeHtml(err.message)}</div>`;
    }
  }

  function renderReport(calcId, rep) {
    const host = document.getElementById("results-main");
    const meta = rep.report_metadata || {};
    const ests = rep.cost_estimates || [];
    const missingEntries = Array.isArray(rep.missing_parameters)
      ? rep.missing_parameters.map((m) => [m.parameter_key || "—", 1])
      : Object.entries(rep.missing_parameters || {});
    const unresolved = rep.unresolved_components || rep.unresolved_cases || [];
    const allocWarns = rep.shared_basis_allocation_warnings || [];
    const agg = rep.aggregation || {};
    const subtotals = agg.comparable_subtotals || {};
    const nonAgg = agg.non_aggregatable_estimates || [];

    const previewBanner = meta.is_preview_unconfirmed ? `
      <div class="cces-preview-alert mb-3">
        <i class="bi bi-exclamation-triangle mt-1" style="font-size:16px;"></i>
        <div>
          <strong>Kết quả thử nghiệm — chưa được Analyst xác nhận (Technical Preview).</strong>
          Không sử dụng số liệu này như báo cáo chính thức cho đến khi KnowledgeRevision được rà soát và chuyển sang trạng thái <code>CONFIRMED</code>.
        </div>
      </div>` : "";

    const estimatesRows = ests.length ? ests.map((e) => {
      const provCode = (e.legal_provision && e.legal_provision.provision_code) || e.provision_code || "—";
      const provUri = (e.legal_provision && e.legal_provision.uri) || "";
      const provLocal = CCES.localName(provUri);
      const compUri = (e.cost_component && e.cost_component.uri) || e.component_uri || "";
      const compLocal = CCES.localName(compUri);
      const costType = e.cost_type || e.cost_class || "UNRESOLVED";
      const basis = e.calculation_basis || e.actual_calculation_basis || "—";
      return `
      <tr>
        <td style="min-width:110px;">
          <div class="fw-semibold">${CCES.escapeHtml(provCode)}</div>
          <span class="cces-sub-id" title="${CCES.escapeHtml(provLocal)}">${CCES.escapeHtml(provLocal)}</span>
        </td>
        <td class="cces-id-cell" style="max-width:215px;" title="${CCES.escapeHtml(compLocal)}">${CCES.escapeHtml(compLocal).replace(/_/g, "_<wbr>")}</td>
        <td>${CCES.statusBadge(costType)}</td>
        <td class="fw-semibold tabular-nums text-end" style="font-size:14.5px;white-space:nowrap;">${CCES.formatDecimalVN(e.amount)}</td>
        <td style="white-space:nowrap;">${CCES.escapeHtml(e.currency || "VND")}</td>
        <td class="cces-mono" style="font-size:12px;white-space:nowrap;">${CCES.escapeHtml(basis)}</td>
        <td>${CCES.statusBadge(meta.result_status)}</td>
        <td class="text-end" style="white-space:nowrap;">
          <a href="/trace/${encodeURIComponent(calcId)}/?estimate_uri=${encodeURIComponent(e.estimate_uri)}" class="btn-cces-outline py-1 px-2" style="font-size:12.5px;">
            <i class="bi bi-link-45deg"></i> Truy vết
          </a>
        </td>
      </tr>`;
    }).join("")
      : `<tr><td colspan="8" class="text-center py-4 text-muted">
          ${meta.result_status === "Insufficient Data"
            ? "<strong>Chưa đủ dữ liệu (Insufficient Data)</strong> — Không có khoản chi phí nào đủ căn cứ định lượng (không hiển thị 0 VNĐ)."
            : (meta.result_status === "No Cost"
                ? "<strong>Không phát sinh chi phí (No Cost)</strong> — Đã xác nhận không có nghĩa vụ chịu chi phí."
                : "Không có ước tính chi phí nào trong phiên tính toán này.")}
        </td></tr>`;

    const subtotalEntries = Object.entries(subtotals);

    host.innerHTML = `
      ${previewBanner}

      <!-- Metadata, Export Actions & Estimates Table -->
      <section class="cces-card mb-3">
        <div class="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-3">
          <div>
            <div class="d-flex align-items-center gap-2 flex-wrap">
              <h2 class="cces-run-heading">${CCES.escapeHtml(calcId)}</h2>
              ${CCES.statusBadge(meta.result_status)}
              <span class="cces-badge cces-badge-info">${CCES.escapeHtml(meta.version_id || "—")}</span>
            </div>
            <div class="cces-meta-strip">
              <span>Revision: <strong class="cces-mono text-dark">${CCES.escapeHtml(meta.knowledge_revision_id || meta.review_status || "—")}</strong></span>
              <span class="cces-meta-sep">|</span>
              <span>Config: <strong class="cces-mono text-dark">${CCES.escapeHtml(meta.parameter_config_id || "—")}</strong></span>
              <span class="cces-meta-sep">|</span>
              <span>Công thức: <strong class="cces-mono text-dark">${CCES.escapeHtml(meta.formula_version || "SCM")}</strong></span>
            </div>
          </div>
          <div class="d-flex gap-2 flex-wrap">
            ${(() => {
              const curCalc = calcRuns.find((c) => c.calculation_run_id === calcId);
              const revTarget = (curCalc && curCalc.revision_id) || meta.knowledge_revision_id || "";
              return revTarget
                ? `<a href="/parameters/${encodeURIComponent(revTarget)}/" class="btn-cces-outline"><i class="bi bi-sliders"></i> Cấu hình tham số Revision này</a>`
                : "";
            })()}
            <a href="/graph/${encodeURIComponent(calcId)}/" class="btn-cces-outline">
              <i class="bi bi-diagram-3"></i> Khám phá đồ thị
            </a>
            <a href="/api/calculation-runs/${encodeURIComponent(calcId)}/export/?format=json" target="_blank" class="btn-cces-outline">
              <i class="bi bi-filetype-json"></i> Xuất JSON
            </a>
            <a href="/api/calculation-runs/${encodeURIComponent(calcId)}/export/?format=csv" class="btn-cces-outline">
              <i class="bi bi-filetype-csv"></i> Xuất CSV
            </a>
          </div>
        </div>

        <!-- Estimates Table -->
        <div class="cces-table-wrap">
          <table class="cces-table">
            <thead>
              <tr>
                <th>Điều khoản</th>
                <th>CostComponent</th>
                <th>Loại chi phí</th>
                <th class="text-end">Số tiền</th>
                <th>Đơn vị</th>
                <th>Cơ sở tính toán</th>
                <th>Trạng thái</th>
                <th class="text-end">Truy vết</th>
              </tr>
            </thead>
            <tbody>${estimatesRows}</tbody>
          </table>
        </div>

        <!-- Honest Aggregation Note -->
        <div class="cces-info-box mt-3">
          <div class="fw-semibold mb-1"><i class="bi bi-info-circle me-1" style="color:var(--cces-text-secondary);"></i> Tổng hợp chi phí (Aggregation Safety)</div>
          ${subtotalEntries.length ? subtotalEntries.map(([k, v]) => `
            <div>Nhóm tương thích <span class="cces-mono">${CCES.escapeHtml(k)}</span>: <strong class="tabular-nums">${CCES.formatDecimalVN(v)} VND</strong></div>`).join("")
            : `<div style="color:var(--cces-text-secondary);">Backend không cộng gộp thành một tổng duy nhất vì các khoản ước tính có phạm vi chủ thể, điều kiện áp dụng hoặc cơ sở kỳ tính chưa tương thích (${nonAgg.length} khoản tách biệt).</div>`}
        </div>
      </section>

      <!-- Warnings, Missing Parameters & Unresolved Cases -->
      <div class="row g-3">
        <div class="col-12 col-lg-6">
          <section class="cces-panel h-100">
            <div class="cces-panel-header">
              <h3 class="cces-panel-title"><i class="bi bi-info-circle"></i> Tham số còn thiếu (${missingEntries.length})</h3>
            </div>
            <div class="cces-panel-body">
              ${missingEntries.length ? `
                <ul class="list-group list-group-flush" style="font-size:13px;">
                  ${missingEntries.map(([paramKey, cnt]) => `
                    <li class="list-group-item px-0 py-2 d-flex justify-content-between align-items-center">
                      <span class="cces-mono fw-semibold">${CCES.escapeHtml(paramKey)}</span>
                      <span class="cces-badge cces-badge-warning">${cnt} thành phần thiếu</span>
                    </li>`).join("")}
                </ul>` : `<div class="text-muted" style="font-size:13px;">Không có tham số thiếu được ghi nhận.</div>`}
            </div>
          </section>
        </div>

        <div class="col-12 col-lg-6">
          <section class="cces-panel h-100">
            <div class="cces-panel-header">
              <h3 class="cces-panel-title"><i class="bi bi-flag"></i> Cảnh báo phân bổ &amp; Trường hợp chưa phân loại</h3>
            </div>
            <div class="cces-panel-body">
              ${allocWarns.length ? allocWarns.map((w) => `
                <div class="alert alert-warning py-2 px-3 mb-2" style="font-size:12.5px;border-radius:4px;">
                  <strong>ALLOCATION_REQUIRED:</strong> ${CCES.escapeHtml(typeof w === "string" ? w : (w.message || w.note || JSON.stringify(w)))}
                </div>`).join("") : ""}
              ${unresolved.length ? unresolved.map((u) => `
                <div class="alert alert-secondary py-2 px-3 mb-2" style="font-size:12.5px;border-radius:4px;">
                  <strong>UNRESOLVED:</strong> <span class="cces-mono">${CCES.escapeHtml(CCES.localName(u.component_uri || u.uri || u.provision_id))}</span> — ${CCES.escapeHtml(u.reason || "Chưa đủ căn cứ phân loại SWRL")}
                </div>`).join("") : ""}
              ${(!allocWarns.length && !unresolved.length) ? `<div class="text-muted" style="font-size:13px;">Không có cảnh báo phân bổ hoặc trường hợp UNRESOLVED.</div>` : ""}
            </div>
          </section>
        </div>
      </div>`;
  }

  async function runCalculation() {
    const cfgId = document.getElementById("new-calc-config").value;
    const mode = document.getElementById("new-calc-mode").value;
    const basis = document.getElementById("new-calc-basis").value;
    const errBox = document.getElementById("new-calc-error");
    errBox.classList.add("d-none");
    if (!cfgId) {
      errBox.textContent = "Vui lòng chọn một ParameterConfiguration trước khi tính chi phí.";
      errBox.classList.remove("d-none");
      return;
    }
    const btn = document.getElementById("btn-run-calc");
    btn.disabled = true;
    try {
      const res = await CCES.api("/api/calculation-runs/", {
        method: "POST",
        body: { configuration_id: cfgId, mode, requested_basis: basis },
      });
      CCES.showToast(`Hoàn thành tính toán ${res.calculation_run_id} (${res.result_status}).`, "success");
      await loadInitial(res.calculation_run_id);
    } catch (err) {
      errBox.innerHTML = `<strong>${CCES.escapeHtml(err.code)}:</strong> ${CCES.escapeHtml(err.message)}`;
      errBox.classList.remove("d-none");
    } finally {
      btn.disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const main = document.getElementById("results-main");
    const initialCalc = main ? main.getAttribute("data-initial-calc") : "";
    document.getElementById("calc-run-selector").addEventListener("change", (e) => {
      if (e.target.value) loadReport(e.target.value);
    });
    document.getElementById("btn-run-calc").addEventListener("click", runCalculation);
    loadInitial(initialCalc);
  });
})();
