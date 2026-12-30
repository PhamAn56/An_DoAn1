/** Screen 08 — Full Research Cost Traceability View (UC06) */
(function () {
  "use strict";

  const root = document.getElementById("trace-root");
  const calcId = root.getAttribute("data-calc-id");
  const initialUri = root.getAttribute("data-initial-uri");

  async function init() {
    try {
      const rep = await CCES.api(`/api/calculation-runs/${encodeURIComponent(calcId)}/report/`);
      const ests = rep.cost_estimates || [];
      const sel = document.getElementById("trace-estimate-selector");
      if (!ests.length) {
        sel.innerHTML = `<option value="">Không có CostEstimate nào</option>`;
        root.innerHTML = `<div class="cces-card"><div class="cces-empty-state"><i class="bi bi-link-45deg"></i><div>Phiên tính toán này không có CostEstimate để truy vết (${CCES.escapeHtml(rep.report_metadata.result_status)}).</div></div></div>`;
        return;
      }
      sel.innerHTML = ests.map((e) =>
        `<option value="${CCES.escapeHtml(e.estimate_uri)}">${CCES.escapeHtml(e.provision_code || CCES.localName(e.estimate_uri))} · ${CCES.formatDecimalVN(e.amount)} ${CCES.escapeHtml(e.currency || "VND")}</option>`
      ).join("");
      const target = initialUri && ests.some((x) => x.estimate_uri === initialUri) ? initialUri : ests[0].estimate_uri;
      sel.value = target;
      sel.addEventListener("change", () => loadTrace(sel.value));
      await loadTrace(target);
    } catch (err) {
      root.innerHTML = `<div class="alert alert-danger">Lỗi tải danh sách ước tính: ${CCES.escapeHtml(err.message)}</div>`;
    }
  }

  async function loadTrace(estUri) {
    root.innerHTML = `<div class="cces-card text-center py-5 text-muted"><div class="spinner-border spinner-border-sm me-2"></div>Đang truy vấn SPARQL truy vết...</div>`;
    try {
      const t = await CCES.api(`/api/calculation-runs/${encodeURIComponent(calcId)}/trace/?estimate_uri=${encodeURIComponent(estUri)}`);
      renderTrace(t);
    } catch (err) {
      root.innerHTML = `<div class="alert alert-danger">Không thể truy vết: ${CCES.escapeHtml(err.message)}</div>`;
    }
  }

  function renderTrace(t) {
    const comp = t.cost_component || {};
    const proc = t.procedure || {};
    const prov = t.legal_provision || {};
    const doc = t.regulatory_document || {};
    const extProv = t.extraction_provenance || {};
    const params = t.parameters_used || [];
    const diag = t.classification_diagnostics || {};
    const provWarn = t.provenance_warnings || [];
    const isPreview = String(t.calculation_status || "").includes("PREVIEW_UNCONFIRMED");

    const actionTexts = (proc.actions || []).map((a) =>
      typeof a === "string" ? a : (a.text || a.action_text || CCES.localName(a.uri || ""))
    ).filter(Boolean);

    root.innerHTML = `
      ${isPreview ? `
        <div class="cces-preview-alert mb-4">
          <i class="bi bi-exclamation-triangle-fill mt-1"></i>
          <div><strong>Kết quả thử nghiệm — chưa được Analyst xác nhận.</strong> Chuỗi truy vết phản ánh trạng thái tri thức hiện tại của Knowledge Graph.</div>
        </div>` : ""}

      <!-- Estimate Summary Banner -->
      <section class="cces-card mb-4">
        <div class="row g-3 align-items-center">
          <div class="col-md-5">
            <div style="font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:0.04em;color:var(--cces-text-secondary);">Giá trị ước tính chi phí</div>
            <div class="fw-semibold tabular-nums mt-1" style="font-size:26px;color:var(--cces-text);">
              ${CCES.formatDecimalVN(t.amount)} <span style="font-size:15px;color:var(--hust-red);">${CCES.escapeHtml(t.currency || "VND")}</span>
            </div>
            <div class="mt-1" style="font-size:13px;color:var(--cces-text-secondary);">Cơ sở tính: <strong class="cces-mono text-dark">${CCES.escapeHtml(t.calculation_basis || "—")}</strong></div>
          </div>
          <div class="col-md-7 d-flex flex-wrap gap-2 justify-content-md-end">
            ${CCES.statusBadge(t.cost_type || "UNRESOLVED")}
            <span class="cces-badge ${t.trace_complete ? "cces-badge-success" : "cces-badge-warning"}">
              <i class="bi ${t.trace_complete ? "bi-check-circle-fill" : "bi-exclamation-triangle-fill"}"></i>
              ${t.trace_complete ? "Chuỗi truy vết đầy đủ" : "Chuỗi truy vết có cảnh báo"}
            </span>
            <a href="/graph/${encodeURIComponent(calcId)}/?root_uri=${encodeURIComponent(t.estimate_uri || "")}" class="btn-cces-outline py-1 px-3" style="font-size:12.5px;">
              <i class="bi bi-diagram-3"></i> Mở đồ thị con từ CostEstimate
            </a>
          </div>
        </div>
      </section>

      <!-- Visual 5-Node Legal-to-Cost Chain -->
      <section class="cces-card mb-4">
        <h2 class="cces-card-title mb-3"><i class="bi bi-signpost-split"></i> Chuỗi truy vết pháp lý → chi phí</h2>
        <div class="cces-trace-chain">
          <div class="cces-trace-node">
            <div class="text-muted fw-bold" style="font-size:11px;text-transform:uppercase;">1. Văn bản pháp luật</div>
            <div class="fw-bold mt-1">${CCES.escapeHtml(doc.document_number || CCES.localName(doc.uri))}</div>
            <div class="text-muted mt-1" style="font-size:11.5px;">${CCES.escapeHtml((doc.document_title || "").slice(0, 60))}…</div>
          </div>
          <div class="cces-trace-arrow"><i class="bi bi-arrow-right"></i></div>
          <div class="cces-trace-node">
            <div class="text-muted fw-bold" style="font-size:11px;text-transform:uppercase;">2. Điều khoản</div>
            <div class="fw-bold mt-1">${CCES.escapeHtml(prov.provision_code || "—")}</div>
            <div class="cces-mono text-muted mt-1" style="font-size:11px;">${CCES.escapeHtml(CCES.localName(prov.uri))}</div>
          </div>
          <div class="cces-trace-arrow"><i class="bi bi-arrow-right"></i></div>
          <div class="cces-trace-node">
            <div class="text-muted fw-bold" style="font-size:11px;text-transform:uppercase;">3. Thủ tục (Procedure)</div>
            <div class="fw-bold mt-1 cces-mono" style="font-size:12px;word-break:break-all;">${CCES.escapeHtml(CCES.localName(proc.uri))}</div>
            <div class="text-muted mt-1" style="font-size:12px;">${CCES.escapeHtml(actionTexts.join(", ") || "—")}</div>
          </div>
          <div class="cces-trace-arrow"><i class="bi bi-arrow-right"></i></div>
          <div class="cces-trace-node">
            <div class="text-muted fw-bold" style="font-size:11px;text-transform:uppercase;">4. CostComponent</div>
            <div class="fw-bold mt-1 cces-mono" style="font-size:12px;word-break:break-all;">${CCES.escapeHtml(CCES.localName(comp.uri))}</div>
            <div class="mt-1">${CCES.statusBadge(t.cost_type || "UNRESOLVED")}</div>
          </div>
          <div class="cces-trace-arrow"><i class="bi bi-arrow-right"></i></div>
          <div class="cces-trace-node" style="background:#ECFDF3;border-color:#BBF7D0;">
            <div class="fw-bold" style="font-size:11px;text-transform:uppercase;color:#15803D;">5. CostEstimate</div>
            <div class="fw-bold mt-1 tabular-nums" style="color:#14532D;">${CCES.formatDecimalVN(t.amount)} ${CCES.escapeHtml(t.currency || "VND")}</div>
            <div class="cces-mono text-muted mt-1" style="font-size:11px;">${CCES.escapeHtml(CCES.localName(t.estimate_uri))}</div>
          </div>
        </div>
      </section>

      <!-- Legal Source + Formula & Parameters -->
      <div class="row g-4">
        <div class="col-12 col-lg-6">
          <section class="cces-card h-100">
            <h3 class="cces-card-title mb-3"><i class="bi bi-journal-text"></i> Nguyên văn điều khoản &amp; Nguồn gốc trích xuất</h3>
            <div class="p-3 rounded-3 mb-3" style="background:var(--cces-surface-subtle);border:1px solid var(--cces-border);white-space:pre-wrap;font-size:13.5px;line-height:1.65;">${CCES.escapeHtml(prov.provision_text || "(Không có văn bản)")}</div>
            ${extProv.justification_text ? `<div class="cces-evidence-box mb-3"><strong>Giải trình trích xuất (${CCES.escapeHtml(extProv.model_name || "LLM")}):</strong> ${CCES.escapeHtml(extProv.justification_text)}</div>` : ""}
            <div style="font-size:12.5px;color:var(--cces-text-secondary);">
              <div><strong>Chẩn đoán điều kiện luật (Rule-Condition Diagnostics — không phải formal Pellet proof):</strong></div>
              <div class="mt-1 cces-mono">${CCES.escapeHtml((diag.matched_rule_conditions || []).join(", ") || "—")}</div>
              <div class="mt-1">${CCES.escapeHtml(t.classification_diagnostics_note || diag.diagnostic_note || "")}</div>
              <div class="mt-2">AnalysisRun: <span class="cces-mono">${CCES.escapeHtml(t.analysis_run_id || "—")}</span> · CalculationRun: <span class="cces-mono">${CCES.escapeHtml(calcId)}</span></div>
            </div>
            ${provWarn.length ? `<div class="alert alert-warning mt-3 mb-0 py-2 px-3" style="font-size:12.5px;">${provWarn.map((w) => CCES.escapeHtml(w)).join("<br>")}</div>` : ""}
          </section>
        </div>

        <div class="col-12 col-lg-6">
          <section class="cces-card h-100">
            <h3 class="cces-card-title mb-3"><i class="bi bi-calculator"></i> Công thức &amp; Tham số thực tế đã dùng</h3>
            <div class="cces-formula-box mb-3" title="Công thức tính toán chính thức từ Cost Engine">
              <div class="fw-semibold" style="font-size:13.5px;color:var(--cces-text);">
                ${CCES.escapeHtml((t.formula || "—").replace(/\b\d+\.\d+\b/g, (m) => CCES.formatDecimalVN(m)))}
              </div>
              <div class="mt-1 pt-1 border-top" style="font-size:11.5px;color:var(--cces-text-secondary);">
                Công thức gốc (Decimal): ${CCES.escapeHtml(t.formula || "—")}
              </div>
            </div>
            <div class="cces-table-wrap">
              <table class="cces-table">
                <thead>
                  <tr>
                    <th>Tham số</th>
                    <th class="text-end">Giá trị</th>
                    <th>Đơn vị</th>
                    <th>Nguồn căn cứ</th>
                  </tr>
                </thead>
                <tbody>
                  ${params.length ? params.map((p) => `
                    <tr>
                      <td class="cces-mono fw-semibold">${CCES.escapeHtml(p.key || "—")}</td>
                      <td class="text-end tabular-nums fw-bold">${CCES.formatDecimalVN(p.value)}</td>
                      <td>${CCES.escapeHtml(p.unit || "—")}</td>
                      <td style="font-size:12px;color:var(--cces-text-secondary);">${CCES.escapeHtml(p.source || p.source_type || "—")}</td>
                    </tr>`).join("") : `<tr><td colspan="4" class="text-center text-muted py-3">Không có CostParameter được liên kết.</td></tr>`}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>`;
  }

  document.addEventListener("DOMContentLoaded", init);
})();
