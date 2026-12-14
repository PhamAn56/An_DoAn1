/** Screen 06 — Cost Parameter Configuration (UC04 — Zero SCM Math in JS) */
(function () {
  "use strict";

  const PARAM_META = {
    hourly_wage: { label: "Tiền lương giờ (w)", unit: "VND/hour" },
    preparation_time_hours: { label: "Thời gian chuẩn bị (t_prep)", unit: "hours" },
    travel_time_hours: { label: "Thời gian di chuyển (t_travel)", unit: "hours" },
    service_cost: { label: "Chi phí dịch vụ ngoài (C_service)", unit: "VND" },
    investment_amount: { label: "Chi phí đầu tư (C_investment)", unit: "VND" },
    official_fee: { label: "Phí / Lệ phí chính thức (C_fee)", unit: "VND" },
    frequency_per_year: { label: "Tần suất / năm (f)", unit: "times/year" },
    affected_entities: { label: "Số đối tượng chịu tác động (N)", unit: "entities" },
  };

  let allRevisions = [];
  let activeRevId = "";
  let recData = null;

  async function loadRevisions(preferRevId) {
    const runsRes = await CCES.api("/api/analysis-runs/");
    const list = [];
    for (const r of (runsRes.analysis_runs || [])) {
      try {
        const revRes = await CCES.api(`/api/analysis-runs/${encodeURIComponent(r.analysis_run_id)}/revisions/`);
        (revRes.revisions || []).forEach((rv) => {
          list.push(Object.assign({}, rv, { version_id: r.version_id, analysis_run_id: r.analysis_run_id }));
        });
      } catch (_e) { /* skip */ }
    }
    allRevisions = list;
    const sel = document.getElementById("param-rev-selector");
    if (!allRevisions.length) {
      sel.innerHTML = `<option value="">Chưa có KnowledgeRevision nào</option>`;
      document.getElementById("components-param-container").innerHTML = `<div class="cces-empty-state"><i class="bi bi-sliders"></i><div>Chưa có phiên bản tri thức nào để cấu hình tham số.</div></div>`;
      return;
    }
    sel.innerHTML = allRevisions.map((rv) =>
      `<option value="${CCES.escapeHtml(rv.revision_id)}">${CCES.escapeHtml(rv.revision_id)} · ${CCES.escapeHtml(rv.version_id)} (${CCES.escapeHtml(rv.review_status)})</option>`
    ).join("");
    const target = preferRevId && allRevisions.some((x) => x.revision_id === preferRevId) ? preferRevId : allRevisions[0].revision_id;
    sel.value = target;
    await selectRevision(target);
  }

  async function selectRevision(revId) {
    activeRevId = revId;
    const alertBox = document.getElementById("param-alert");
    alertBox.classList.add("d-none");
    document.getElementById("components-param-container").innerHTML = `<div class="text-muted text-center py-4"><div class="spinner-border spinner-border-sm me-2"></div>Đang tải đề xuất tham số...</div>`;

    try {
      const [recs, cfgsRes] = await Promise.all([
        CCES.api(`/api/knowledge-revisions/${encodeURIComponent(revId)}/parameter-recommendations/`),
        CCES.api(`/api/parameter-configurations/?revision_id=${encodeURIComponent(revId)}`),
      ]);
      recData = recs;
      renderComponents(recs);
      renderSavedConfigs(cfgsRes.parameter_configurations || []);
      renderDefaultParams(recs.default_parameters || []);
      document.getElementById("btn-save-config").disabled = !(recs.components && recs.components.length);
    } catch (err) {
      alertBox.className = "alert alert-danger mb-3";
      alertBox.textContent = "Không thể tải tham số đề xuất: " + err.message;
    }
  }

  function renderComponents(recs) {
    const host = document.getElementById("components-param-container");
    const comps = recs.components || [];
    if (!comps.length) {
      host.innerHTML = `<div class="cces-empty-state"><i class="bi bi-question-circle"></i><div>Phiên bản tri thức này chưa có CostComponent nào để cấu hình tham số.</div></div>`;
      return;
    }

    host.innerHTML = comps.map((c, cIdx) => {
      const allKeys = [...(c.required_unit_parameters || []), ...(c.optional_scaling_parameters || [])];
      const wbMap = {};
      (c.workbook_reference_values || []).forEach((w) => { wbMap[w.parameter_key] = w; });

      return `
        <div class="p-3 rounded-3 mb-3" style="border:1px solid var(--cces-border);background:var(--cces-surface-subtle);" data-comp-idx="${cIdx}" data-comp-uri="${CCES.escapeHtml(c.component_uri)}">
          <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
            <div>
              <span class="cces-mono fw-bold" style="color:var(--cces-blue);">${CCES.escapeHtml(CCES.localName(c.component_uri))}</span>
              <span class="text-muted ms-2" style="font-size:12.5px;">Điều khoản: <strong>${CCES.escapeHtml(c.provision_id || "—")}</strong></span>
            </div>
            <div class="d-flex gap-2 align-items-center">
              ${CCES.statusBadge(c.inferred_cost_class || "UNRESOLVED")}
              ${(c.workbook_reference_values || []).length ? `<button type="button" class="btn-cces-outline py-1 px-2 btn-apply-wb" data-comp-idx="${cIdx}" style="font-size:12px;"><i class="bi bi-magic"></i> Áp dụng tham chiếu workbook</button>` : ""}
            </div>
          </div>

          ${(c.warnings || []).length ? `
            <div class="cces-preview-alert py-2 px-3 mb-3" style="font-size:12.5px;">
              <i class="bi bi-exclamation-triangle-fill mt-1"></i>
              <div>${c.warnings.map((w) => CCES.escapeHtml(w)).join("<br>")}</div>
            </div>` : ""}

          ${allKeys.length ? `
            <div class="cces-table-wrap bg-white rounded-3 border">
              <table class="cces-table mb-0">
                <thead>
                  <tr>
                    <th>Tham số</th>
                    <th>Giá trị (để trống = Chưa xác định)</th>
                    <th>Đơn vị</th>
                    <th>Nguồn căn cứ</th>
                    <th>Tham chiếu Workbook</th>
                  </tr>
                </thead>
                <tbody>
                  ${allKeys.map((key) => {
                    const meta = PARAM_META[key] || { label: key, unit: "" };
                    const wb = wbMap[key];
                    const isReq = (c.required_unit_parameters || []).includes(key);
                    return `
                      <tr data-param-row="${CCES.escapeHtml(key)}">
                        <td>
                          <div class="fw-semibold" style="font-size:13px;">${CCES.escapeHtml(meta.label)}</div>
                          <div class="cces-mono text-muted" style="font-size:11px;">${CCES.escapeHtml(key)} ${isReq ? '<span class="text-danger">*</span>' : '(tùy chọn)'}</div>
                        </td>
                        <td style="width:180px;">
                          <input type="text" class="form-control form-control-sm param-val-input tabular-nums"
                                 data-key="${CCES.escapeHtml(key)}" placeholder="Chưa xác định">
                        </td>
                        <td style="width:110px;">
                          <input type="text" class="form-control form-control-sm param-unit-input"
                                 value="${CCES.escapeHtml(wb ? wb.unit : meta.unit)}">
                        </td>
                        <td style="width:180px;">
                          <input type="text" class="form-control form-control-sm param-src-input"
                                 value="" placeholder="Nguồn tham số...">
                        </td>
                        <td style="font-size:12px;color:var(--cces-text-secondary);">
                          ${wb ? `<span class="fw-semibold text-dark tabular-nums">${CCES.formatDecimalVN(wb.value)}</span> ${CCES.escapeHtml(wb.unit)}` : '<span class="text-muted">Chưa xác định</span>'}
                        </td>
                      </tr>`;
                  }).join("")}
                </tbody>
              </table>
            </div>` : `<div class="text-muted" style="font-size:13px;">Component chưa được phân loại (UNRESOLVED) — chưa đủ căn cứ để nhập tham số định lượng.</div>`}
        </div>`;
    }).join("");

    host.querySelectorAll(".btn-apply-wb").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-comp-idx"));
        const comp = comps[idx];
        const card = host.querySelector(`[data-comp-idx="${idx}"]`);
        (comp.workbook_reference_values || []).forEach((w) => {
          const row = card.querySelector(`[data-param-row="${w.parameter_key}"]`);
          if (!row) return;
          row.querySelector(".param-val-input").value = w.value;
          row.querySelector(".param-unit-input").value = w.unit || "";
          row.querySelector(".param-src-input").value = w.source || "Workbook Cost_Parameters";
        });
        CCES.showToast(`Đã điền tham chiếu workbook cho ${CCES.localName(comp.component_uri)}.`, "info");
      });
    });
  }

  function renderSavedConfigs(configs) {
    const host = document.getElementById("saved-configs-list");
    if (!configs.length) {
      host.innerHTML = `<div class="text-muted text-center py-3" style="font-size:13px;">Chưa có cấu hình tham số nào cho revision này.</div>`;
      return;
    }
    host.innerHTML = configs.map((cfg) => `
      <div class="p-3 rounded-3 border" style="background:var(--cces-surface-subtle);">
        <div class="d-flex justify-content-between align-items-center gap-2">
          <span class="fw-bold" style="font-size:13px;">${CCES.escapeHtml(cfg.scenario_name)}</span>
          ${cfg.is_locked ? '<span class="cces-badge cces-badge-neutral"><i class="bi bi-lock-fill"></i>Đã khóa</span>' : '<span class="cces-badge cces-badge-info">Mới</span>'}
        </div>
        <div class="cces-mono text-muted mt-1" style="font-size:11.5px;">${CCES.escapeHtml(cfg.configuration_id)} · ${cfg.value_count} tham số</div>
        <div class="mt-2">
          <a href="/results/?configuration_id=${encodeURIComponent(cfg.configuration_id)}" class="btn-cces-outline py-1 px-2" style="font-size:12px;">
            <i class="bi bi-calculator"></i> Chạy ước tính chi phí
          </a>
        </div>
      </div>`).join("");
  }

  function renderDefaultParams(defaults) {
    const host = document.getElementById("default-params-list");
    if (!defaults.length) {
      host.innerHTML = `<div class="text-muted text-center py-2">Chưa có DefaultParameter trong hệ thống (Admin có thể thêm trong Quản trị).</div>`;
      return;
    }
    host.innerHTML = defaults.map((d) => `
      <div class="py-2 border-bottom d-flex justify-content-between gap-2">
        <div>
          <div class="fw-semibold">${CCES.escapeHtml(d.parameter_key)}</div>
          <div class="text-muted" style="font-size:11.5px;">${CCES.escapeHtml(d.source)}</div>
        </div>
        <div class="text-end tabular-nums fw-semibold">${CCES.formatDecimalVN(d.value)} ${CCES.escapeHtml(d.unit)}</div>
      </div>`).join("");
  }

  async function saveConfiguration() {
    if (!activeRevId || !recData) return;
    const scenarioName = (document.getElementById("scenario-name").value || "").trim() || "Kịch bản tham số";
    const cards = document.querySelectorAll("#components-param-container [data-comp-uri]");
    const values = [];
    cards.forEach((card) => {
      const targetUri = card.getAttribute("data-comp-uri");
      card.querySelectorAll("[data-param-row]").forEach((row) => {
        const key = row.getAttribute("data-param-row");
        const valRaw = row.querySelector(".param-val-input").value.trim();
        const unit = row.querySelector(".param-unit-input").value.trim();
        const src = row.querySelector(".param-src-input").value.trim() || (valRaw ? "Analyst input" : "Unknown");
        if (valRaw !== "") {
          values.push({
            target_uri: targetUri,
            parameter_key: key,
            value: valRaw,
            unit,
            source: src,
          });
        }
      });
    });

    const btn = document.getElementById("btn-save-config");
    const alertBox = document.getElementById("param-alert");
    alertBox.classList.add("d-none");
    btn.disabled = true;
    try {
      const res = await CCES.api("/api/parameter-configurations/", {
        method: "POST",
        body: { revision_id: activeRevId, scenario_name: scenarioName, values },
      });
      CCES.showToast(`Đã lưu cấu hình ${res.configuration_id} (${res.value_count} tham số).`, "success");
      await selectRevision(activeRevId);
    } catch (err) {
      alertBox.className = "alert alert-danger mb-3";
      alertBox.textContent = "Lỗi lưu cấu hình tham số: " + err.message;
    } finally {
      btn.disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const grid = document.querySelector("[data-initial-revision]");
    const initialRev = grid ? grid.getAttribute("data-initial-revision") : "";
    document.getElementById("param-rev-selector").addEventListener("change", (e) => {
      if (e.target.value) selectRevision(e.target.value);
    });
    document.getElementById("btn-save-config").addEventListener("click", saveConfiguration);
    loadRevisions(initialRev);
  });
})();
