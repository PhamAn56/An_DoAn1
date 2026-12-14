/** Screen 05 — Knowledge Review Split-View Workspace (P02 Full Structured Editing & P03 XSS-Safe) */
(function () {
  "use strict";

  const SUBJECT_STANDARDS = ["", "Enterprise", "GovernmentAgency", "Hybrid", "Individual", "Organization"];
  const ACTION_STANDARDS = [
    "", "DisclosureAction", "FeePaymentAction", "FilingAction", "InspectionAction",
    "InvestmentAction", "PermitApplicationAction", "RecordKeepingAction",
    "RegistrationAction", "ReportingAction", "TrainingAction",
  ];
  const FREQ_STANDARDS = [
    "", "AdHocFrequency", "AnnualFrequency", "MonthlyFrequency", "OneTimeFrequency", "QuarterlyFrequency",
  ];
  const ACTOR_ROLES = ["", "REGULATED_ENTITY", "GOVERNMENT_ENFORCEMENT", "MIXED"];

  let allRevisions = [];
  let activeRevId = "";
  let activeData = null;
  let activeRunScopeProvs = [];
  let editableRecords = [];
  let selectedPid = "";
  let decisionsByPid = {};
  let provisionTextsByPid = {};
  let hasUnsavedEdits = false;

  function markDirty() {
    hasUnsavedEdits = true;
    const badge = document.getElementById("unsaved-edits-badge");
    if (badge) badge.classList.remove("d-none");
    updateConfirmButtonState();
  }

  function clearDirty() {
    hasUnsavedEdits = false;
    const badge = document.getElementById("unsaved-edits-badge");
    if (badge) badge.classList.add("d-none");
    updateConfirmButtonState();
  }

  function optionList(values, selected) {
    return values.map((v) => {
      const lbl = v === "" ? "-- Chưa xác định --" : v;
      const sel = (selected || "") === v ? "selected" : "";
      return `<option value="${CCES.escapeHtml(v)}" ${sel}>${CCES.escapeHtml(lbl)}</option>`;
    }).join("");
  }

  async function loadAllRevisions(preferRevId) {
    const runsRes = await CCES.api("/api/analysis-runs/");
    const runs = runsRes.analysis_runs || [];
    const list = [];
    for (const r of runs) {
      try {
        const revRes = await CCES.api(`/api/analysis-runs/${encodeURIComponent(r.analysis_run_id)}/revisions/`);
        (revRes.revisions || []).forEach((rv) => {
          list.push(Object.assign({}, rv, {
            analysis_run_id: r.analysis_run_id,
            version_id: r.version_id,
            document_version_id: r.document_version_id,
            scope_provisions: (r.analysis_scope && r.analysis_scope.provision_ids) || [],
          }));
        });
      } catch (_e) { /* skip */ }
    }
    allRevisions = list;
    const sel = document.getElementById("revision-selector");
    if (!allRevisions.length) {
      sel.innerHTML = `<option value="">Chưa có KnowledgeRevision nào</option>`;
      document.getElementById("review-provisions-list").innerHTML = `<div class="cces-empty-state py-3"><i class="bi bi-inbox"></i><div>Hãy chuẩn bị tri thức ở màn hình Phiên phân tích trước.</div></div>`;
      return;
    }
    sel.innerHTML = allRevisions.map((rv) =>
      `<option value="${CCES.escapeHtml(rv.revision_id)}">${CCES.escapeHtml(rv.revision_id)} · ${CCES.escapeHtml(rv.version_id)} (${CCES.escapeHtml(rv.review_status)})</option>`
    ).join("");

    const target = preferRevId && allRevisions.some((x) => x.revision_id === preferRevId)
      ? preferRevId
      : allRevisions[0].revision_id;
    sel.value = target;
    await selectRevision(target);
  }

  async function selectRevision(revId) {
    activeRevId = revId;
    const errBox = document.getElementById("review-error-box");
    errBox.classList.add("d-none");
    document.getElementById("btn-goto-params").href = `/parameters/${encodeURIComponent(revId)}/`;
    decisionsByPid = {};
    selectedPid = "";
    hasUnsavedEdits = false;

    const meta = allRevisions.find((x) => x.revision_id === revId);
    activeRunScopeProvs = (meta && meta.scope_provisions) ? meta.scope_provisions.slice() : [];

    provisionTextsByPid = {};
    if (meta && meta.document_version_id) {
      try {
        const pRes = await CCES.api(`/api/documents/${encodeURIComponent(meta.document_version_id)}/provisions/`);
        (pRes.provisions || []).forEach((p) => { provisionTextsByPid[p.provision_id] = p; });
      } catch (_e) { /* fallback */ }
    }

    try {
      activeData = await CCES.api(`/api/knowledge-revisions/${encodeURIComponent(revId)}/obligations/`);
      // P02: Prefer reviewed_corrections.reviewed_records if revision already contains analyst edits
      const hasReviewed = Boolean(
        activeData.reviewed_corrections &&
        Array.isArray(activeData.reviewed_corrections.reviewed_records) &&
        activeData.reviewed_corrections.reviewed_records.length
      );
      const sourceRecords = hasReviewed
        ? activeData.reviewed_corrections.reviewed_records
        : (activeData.extraction_records || []);
      editableRecords = JSON.parse(JSON.stringify(sourceRecords));

      if (!activeRunScopeProvs.length) {
        activeRunScopeProvs = editableRecords.map((r) => r.metadata && r.metadata.provision_id).filter(Boolean);
      }

      const bannerSlot = document.getElementById("review-banner-slot");
      bannerSlot.innerHTML = `
        <div class="cces-card py-3 d-flex flex-wrap align-items-center justify-content-between gap-2">
          <div class="d-flex align-items-center gap-2 flex-wrap">
            <span class="cces-mono fw-bold" style="color:var(--cces-blue);">${CCES.escapeHtml(activeData.revision_id)}</span>
            ${CCES.statusBadge(activeData.review_status)}
            <span class="cces-badge ${activeData.reasoned_with_pellet ? "cces-badge-success" : "cces-badge-error"}">
              <i class="bi ${activeData.reasoned_with_pellet ? "bi-cpu-fill" : "bi-exclamation-triangle-fill"}"></i>
              ${activeData.reasoned_with_pellet ? "Đã suy luận Pellet 2.3.1" : "Chưa chạy Pellet (Không thể xác nhận)"}
            </span>
            ${hasReviewed ? `<span class="cces-badge cces-badge-info"><i class="bi bi-pencil-square"></i>Đang hiển thị dữ kiện đã hiệu chỉnh (bảo toàn raw extraction)</span>` : ""}
            <span id="unsaved-edits-badge" class="cces-badge cces-badge-warning d-none"><i class="bi bi-exclamation-circle"></i>Có thay đổi chưa lưu &amp; chạy lại Pellet</span>
          </div>
          <div style="font-size:12.5px;color:var(--cces-text-secondary);">
            Phiên bản: <strong>${CCES.escapeHtml(activeData.version_id)}</strong> · ${activeRunScopeProvs.length} điều khoản trong phạm vi
          </div>
        </div>`;

      renderProvisionsList();
      updateConfirmButtonState();
      if (activeRunScopeProvs.length) {
        selectProvision(activeRunScopeProvs[0]);
      } else {
        document.getElementById("review-detail-panel").innerHTML = `<div class="cces-empty-state"><i class="bi bi-inbox"></i><div>Không có điều khoản nào trong phiên bản tri thức này.</div></div>`;
      }
    } catch (err) {
      errBox.textContent = "Không thể tải dữ liệu rà soát: " + err.message;
      errBox.classList.remove("d-none");
    }
  }

  function renderProvisionsList() {
    const host = document.getElementById("review-provisions-list");
    const q = (document.getElementById("rev-search").value || "").trim().toLowerCase();
    const flt = document.getElementById("rev-filter").value;

    const items = activeRunScopeProvs.filter((pid) => {
      const dec = decisionsByPid[pid];
      if (flt === "PENDING" && dec && dec.decision) return false;
      if (flt === "DECIDED" && (!dec || !dec.decision)) return false;
      if (flt === "NEEDS_MORE_INFO" && (!dec || dec.decision !== "NEEDS_MORE_INFO")) return false;
      if (flt === "EXCLUDED_OUT_OF_SCOPE" && (!dec || dec.decision !== "EXCLUDED_OUT_OF_SCOPE")) return false;
      if (!q) return true;
      const pObj = provisionTextsByPid[pid] || {};
      return pid.toLowerCase().includes(q) || (pObj.provision_code || "").toLowerCase().includes(q);
    });

    if (!items.length) {
      host.innerHTML = `<div class="text-muted text-center py-3" style="font-size:13px;">Không có điều khoản phù hợp bộ lọc.</div>`;
      return;
    }

    host.innerHTML = items.map((pid) => {
      const pObj = provisionTextsByPid[pid] || {};
      const rec = editableRecords.find((r) => r.metadata && r.metadata.provision_id === pid);
      const obCount = rec && rec.extraction && rec.extraction.obligations ? rec.extraction.obligations.length : 0;
      const dec = decisionsByPid[pid];
      return `
        <div class="cces-list-item ${selectedPid === pid ? "selected" : ""}" role="button" tabindex="0" data-pid="${CCES.escapeHtml(pid)}">
          <div class="d-flex justify-content-between align-items-center gap-2">
            <span class="fw-bold" style="font-size:13px;">${CCES.escapeHtml(pObj.provision_code || pid)}</span>
            ${dec && dec.decision ? CCES.statusBadge(dec.decision) : '<span class="cces-badge cces-badge-warning"><i class="bi bi-hourglass"></i>Chờ rà soát</span>'}
          </div>
          <div class="cces-mono text-muted mt-1" style="font-size:11.5px;">${CCES.escapeHtml(pid)} · ${obCount} nghĩa vụ</div>
        </div>`;
    }).join("");

    host.querySelectorAll("[data-pid]").forEach((el) => {
      const fn = () => selectProvision(el.getAttribute("data-pid"));
      el.addEventListener("click", fn);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); } });
    });
  }

  function renderObligationEditor(ob, idx, isDraft) {
    const dis = isDraft ? "" : "disabled";
    const subjects = ob.subjects || [];
    const actions = ob.actions || [];
    const docsJoined = (ob.documents || []).join("; ");
    const methodsJoined = (ob.submission_methods || []).join("; ");

    return `
      <div class="p-3 rounded-3 mb-3" style="border:1px solid var(--cces-border);background:var(--cces-surface-subtle);" data-ob-card="${idx}">
        <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-2">
          <span class="fw-bold" style="font-size:13.5px;">
            Nghĩa vụ #${idx + 1}
            ${ob.obligation_id ? `<span class="cces-mono text-muted">(${CCES.escapeHtml(ob.obligation_id)})</span>` : ""}
          </span>
          <span class="cces-badge cces-badge-neutral">${CCES.escapeHtml(ob.frequency_standard || "Tần suất: Chưa xác định")}</span>
        </div>

        <div class="cces-evidence-box mb-3">
          <div style="font-size:11.5px;font-weight:700;text-transform:uppercase;margin-bottom:4px;">Bằng chứng trích xuất nguyên văn (Evidence)</div>
          <div>"${CCES.escapeHtml(ob.evidence_text || "")}"</div>
        </div>

        <!-- Subjects Editor -->
        <div class="mb-3">
          <div class="d-flex justify-content-between align-items-center mb-1">
            <label class="form-label fw-semibold mb-0" style="font-size:12px;">Chủ thể (Subjects — Controlled Vocabulary)</label>
            ${isDraft ? `<button type="button" class="btn-cces-outline py-0 px-2 btn-add-subj" data-ob-idx="${idx}" style="font-size:11.5px;">+ Thêm chủ thể</button>` : ""}
          </div>
          <div class="d-flex flex-column gap-1">
            ${subjects.map((s, sIdx) => `
              <div class="d-flex gap-2 align-items-center">
                <input type="text" class="form-control form-control-sm edit-subj-raw" data-ob-idx="${idx}" data-item-idx="${sIdx}" value="${CCES.escapeHtml(s.raw || "")}" placeholder="Tên chủ thể nguyên văn" ${dis}>
                <select class="form-select form-select-sm edit-subj-std" data-ob-idx="${idx}" data-item-idx="${sIdx}" style="max-width:190px;" ${dis}>
                  ${optionList(SUBJECT_STANDARDS, s.standard)}
                </select>
                ${isDraft && subjects.length > 1 ? `<button type="button" class="btn btn-sm btn-outline-danger btn-del-subj" data-ob-idx="${idx}" data-item-idx="${sIdx}" aria-label="Xóa chủ thể">&times;</button>` : ""}
              </div>`).join("") || '<div class="text-muted" style="font-size:12px;">Chưa có chủ thể</div>'}
          </div>
        </div>

        <!-- Actions Editor -->
        <div class="mb-3">
          <div class="d-flex justify-content-between align-items-center mb-1">
            <label class="form-label fw-semibold mb-0" style="font-size:12px;">Hành động tuân thủ (Actions — Controlled Vocabulary)</label>
            ${isDraft ? `<button type="button" class="btn-cces-outline py-0 px-2 btn-add-act" data-ob-idx="${idx}" style="font-size:11.5px;">+ Thêm hành động</button>` : ""}
          </div>
          <div class="d-flex flex-column gap-1">
            ${actions.map((a, aIdx) => `
              <div class="d-flex gap-2 align-items-center">
                <input type="text" class="form-control form-control-sm edit-act-raw" data-ob-idx="${idx}" data-item-idx="${aIdx}" value="${CCES.escapeHtml(a.raw || "")}" placeholder="Hành động nguyên văn" ${dis}>
                <select class="form-select form-select-sm edit-act-std" data-ob-idx="${idx}" data-item-idx="${aIdx}" style="max-width:210px;" ${dis}>
                  ${optionList(ACTION_STANDARDS, a.standard)}
                </select>
                ${isDraft && actions.length > 1 ? `<button type="button" class="btn btn-sm btn-outline-danger btn-del-act" data-ob-idx="${idx}" data-item-idx="${aIdx}" aria-label="Xóa hành động">&times;</button>` : ""}
              </div>`).join("") || '<div class="text-muted" style="font-size:12px;">Chưa có hành động</div>'}
          </div>
        </div>

        <div class="row g-2" style="font-size:13px;">
          <div class="col-md-6">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Tần suất chuẩn (Frequency)</label>
            <select class="form-select form-select-sm edit-freq-std" data-ob-idx="${idx}" ${dis}>
              ${optionList(FREQ_STANDARDS, ob.frequency_standard)}
            </select>
          </div>
          <div class="col-md-6">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Tần suất nguyên văn</label>
            <input type="text" class="form-control form-control-sm edit-freq-raw" data-ob-idx="${idx}" value="${CCES.escapeHtml(ob.frequency_raw || "")}" placeholder="Chưa xác định" ${dis}>
          </div>
          <div class="col-md-6">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Hồ sơ / Biểu mẫu (phân tách bằng dấu <code>;</code>)</label>
            <input type="text" class="form-control form-control-sm edit-docs" data-ob-idx="${idx}" value="${CCES.escapeHtml(docsJoined)}" placeholder="Ví dụ: Mẫu số 04; Sơ đồ lắp đặt" ${dis}>
          </div>
          <div class="col-md-6">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Hình thức nộp (phân tách bằng dấu <code>;</code>)</label>
            <input type="text" class="form-control form-control-sm edit-methods" data-ob-idx="${idx}" value="${CCES.escapeHtml(methodsJoined)}" placeholder="Ví dụ: Online; Hybrid" ${dis}>
          </div>
          <div class="col-md-4">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Vai trò chủ thể (Actor Role)</label>
            <select class="form-select form-select-sm edit-actor-role" data-ob-idx="${idx}" ${dis}>
              ${optionList(ACTOR_ROLES, ob.actor_role)}
            </select>
          </div>
          <div class="col-md-4">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Phí chính thức (VND, nếu có căn cứ)</label>
            <input type="text" class="form-control form-control-sm edit-fee tabular-nums" data-ob-idx="${idx}" value="${CCES.escapeHtml(ob.official_fee_vnd !== null && ob.official_fee_vnd !== undefined ? String(ob.official_fee_vnd) : "")}" placeholder="Chưa xác định" ${dis}>
          </div>
          <div class="col-md-4">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Thời hạn (Deadline)</label>
            <input type="text" class="form-control form-control-sm edit-deadline" data-ob-idx="${idx}" value="${CCES.escapeHtml(ob.deadline || "")}" placeholder="Chưa xác định" ${dis}>
          </div>
          <div class="col-12">
            <label class="form-label fw-semibold mb-1" style="font-size:12px;">Điều kiện pháp lý (Legal Conditions)</label>
            <input type="text" class="form-control form-control-sm edit-cond" data-ob-idx="${idx}" value="${CCES.escapeHtml(ob.legal_conditions || "")}" ${dis}>
          </div>
        </div>
      </div>`;
  }

  function selectProvision(pid) {
    selectedPid = pid;
    renderProvisionsList();

    const panel = document.getElementById("review-detail-panel");
    const pObj = provisionTextsByPid[pid] || {};
    const recIdx = editableRecords.findIndex((r) => r.metadata && r.metadata.provision_id === pid);
    const rec = recIdx >= 0 ? editableRecords[recIdx] : null;
    const comps = ((activeData && activeData.diagnostics && activeData.diagnostics.components) || [])
      .filter((c) => c.provision_id === pid);
    const curDec = decisionsByPid[pid] || { provision_id: pid, decision: "", notes: "" };
    const isDraft = activeData && activeData.review_status === "DRAFT_PENDING_REVIEW";

    const obligationsHtml = (rec && rec.extraction && rec.extraction.obligations && rec.extraction.obligations.length)
      ? rec.extraction.obligations.map((ob, idx) => renderObligationEditor(ob, idx, isDraft)).join("")
      : `<div class="alert alert-light border" style="font-size:13px;">Điều khoản này không có nghĩa vụ trích xuất (${rec ? CCES.escapeHtml(rec.validation_status || "—") : "Chưa có bản ghi trích xuất"}).</div>`;

    const contextHtml = (rec && rec.extraction) ? `
      <div class="p-3 rounded-3 mb-3 border bg-white" style="font-size:12.5px;">
        <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
          <div class="form-check mb-0">
            <input type="checkbox" class="form-check-input" id="edit-needs-context" ${rec.extraction.needs_context ? "checked" : ""} ${isDraft ? "" : "disabled"}>
            <label class="form-check-label fw-semibold" for="edit-needs-context">Cần ngữ cảnh dẫn chiếu bổ sung (<code>needs_context</code>)</label>
          </div>
          <div class="text-muted">Dẫn chiếu: <span class="cces-mono">${CCES.escapeHtml((rec.extraction.cross_references || []).join(", ") || "Không có")}</span></div>
        </div>
      </div>` : "";

    const diagHtml = comps.length
      ? comps.map((c) => `
          <div class="p-3 rounded-3 mb-2" style="border:1px solid var(--cces-border);background:#FFFFFF;">
            <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
              <span class="cces-mono fw-semibold" style="font-size:12.5px;">${CCES.escapeHtml(CCES.localName(c.component_uri))}</span>
              <div class="d-flex gap-1 flex-wrap">
                ${(c.inferred_cost_classes || []).length
                  ? c.inferred_cost_classes.map((cls) => CCES.statusBadge(cls)).join("")
                  : CCES.statusBadge("UNRESOLVED")}
              </div>
            </div>
            <div class="mt-1" style="font-size:12px;color:var(--cces-text-secondary);">
              Trạng thái phân loại Pellet: <strong>${CCES.escapeHtml(c.classification_status || "—")}</strong>
              ${c.review_flags && c.review_flags.length ? ` · Cảnh báo: <span class="text-warning-emphasis">${CCES.escapeHtml(c.review_flags.join("; "))}</span>` : ""}
            </div>
          </div>`).join("")
      : `<div class="text-muted" style="font-size:13px;">Không có CostComponent nào gắn với điều khoản này.</div>`;

    panel.innerHTML = `
      <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
        <div>
          <h2 class="cces-card-title" style="font-size:17px;">${CCES.escapeHtml(pObj.provision_code || pid)}</h2>
          <div class="cces-mono text-muted" style="font-size:12px;">${CCES.escapeHtml(pid)}</div>
        </div>
        ${isDraft && rec ? `<button type="button" class="btn-cces-primary py-2 px-3" id="btn-save-edits"><i class="bi bi-arrow-repeat"></i> Lưu hiệu chỉnh &amp; Chạy lại Pellet</button>` : ""}
      </div>

      <div class="p-3 rounded-3 mb-4" style="background:#F8FAFC;border:1px solid var(--cces-border);">
        <div class="fw-bold mb-1" style="font-size:12px;text-transform:uppercase;color:var(--cces-text-secondary);">Nguyên văn điều khoản pháp luật</div>
        <div style="white-space:pre-wrap;font-size:13.5px;line-height:1.65;">${CCES.escapeHtml(pObj.provision_text || "(Không tìm thấy văn bản nguồn)")}</div>
      </div>

      <h3 class="cces-card-title mb-2" style="font-size:14.5px;"><i class="bi bi-diagram-2"></i> Dữ kiện trích xuất có cấu trúc (Hiệu chỉnh theo Controlled Vocabulary)</h3>
      ${contextHtml}
      ${obligationsHtml}

      <div class="mt-4 mb-4">
        <div class="d-flex justify-content-between align-items-center mb-2">
          <h3 class="cces-card-title" style="font-size:14.5px;"><i class="bi bi-cpu"></i> Chẩn đoán phân loại Pellet SWRL (Chỉ đọc)</h3>
          <span style="font-size:11.5px;color:var(--cces-text-secondary);">Không sửa trực tiếp loại chi phí suy luận hoặc SWRL</span>
        </div>
        ${diagHtml}
      </div>

      <div class="p-3 rounded-3" style="background:#F0F9FF;border:1px solid #BAE6FD;">
        <div class="fw-bold mb-2" style="font-size:13.5px;color:#0369A1;"><i class="bi bi-person-check-fill me-1"></i> Quyết định rà soát cho điều khoản ${CCES.escapeHtml(pid)}</div>
        <div class="row g-2">
          <div class="col-md-6">
            <label for="prov-decision-select" class="form-label fw-semibold" style="font-size:12.5px;">Quyết định của Chuyên viên</label>
            <select id="prov-decision-select" class="form-select form-select-sm" ${isDraft ? "" : "disabled"}>
              <option value="">-- Chưa chọn quyết định --</option>
              <option value="CONFIRMED_COST" ${curDec.decision === "CONFIRMED_COST" ? "selected" : ""}>CONFIRMED_COST — Xác nhận có chi phí tuân thủ</option>
              <option value="CONFIRMED_NO_COST" ${curDec.decision === "CONFIRMED_NO_COST" ? "selected" : ""}>CONFIRMED_NO_COST — Xác nhận không phát sinh chi phí</option>
              <option value="EXCLUDED_OUT_OF_SCOPE" ${curDec.decision === "EXCLUDED_OUT_OF_SCOPE" ? "selected" : ""}>EXCLUDED_OUT_OF_SCOPE — Ngoài phạm vi ước tính</option>
              <option value="NEEDS_MORE_INFO" ${curDec.decision === "NEEDS_MORE_INFO" ? "selected" : ""}>NEEDS_MORE_INFO — Cần bổ sung ngữ cảnh/thông tin</option>
            </select>
          </div>
          <div class="col-md-6">
            <label for="prov-decision-notes" class="form-label fw-semibold" style="font-size:12.5px;">Ghi chú điều khoản</label>
            <input type="text" id="prov-decision-notes" class="form-control form-control-sm"
                   value="${CCES.escapeHtml(curDec.notes || "")}" placeholder="Căn cứ pháp lý hoặc lý do..." ${isDraft ? "" : "disabled"}>
          </div>
        </div>
      </div>`;

    // Bind structured obligation edits
    if (rec && rec.extraction) {
      const ncChk = document.getElementById("edit-needs-context");
      if (ncChk) {
        ncChk.addEventListener("change", () => {
          rec.extraction.needs_context = ncChk.checked;
          markDirty();
        });
      }
      const obs = rec.extraction.obligations || [];
      panel.querySelectorAll(".edit-subj-raw").forEach((el) => {
        el.addEventListener("input", () => { obs[+el.dataset.obIdx].subjects[+el.dataset.itemIdx].raw = el.value; markDirty(); });
      });
      panel.querySelectorAll(".edit-subj-std").forEach((el) => {
        el.addEventListener("change", () => { obs[+el.dataset.obIdx].subjects[+el.dataset.itemIdx].standard = el.value || null; markDirty(); });
      });
      panel.querySelectorAll(".btn-add-subj").forEach((el) => {
        el.addEventListener("click", () => {
          obs[+el.dataset.obIdx].subjects.push({ raw: "Chủ thể mới", standard: "Individual" });
          markDirty();
          selectProvision(pid);
        });
      });
      panel.querySelectorAll(".btn-del-subj").forEach((el) => {
        el.addEventListener("click", () => {
          obs[+el.dataset.obIdx].subjects.splice(+el.dataset.itemIdx, 1);
          markDirty();
          selectProvision(pid);
        });
      });
      panel.querySelectorAll(".edit-act-raw").forEach((el) => {
        el.addEventListener("input", () => { obs[+el.dataset.obIdx].actions[+el.dataset.itemIdx].raw = el.value; markDirty(); });
      });
      panel.querySelectorAll(".edit-act-std").forEach((el) => {
        el.addEventListener("change", () => { obs[+el.dataset.obIdx].actions[+el.dataset.itemIdx].standard = el.value || null; markDirty(); });
      });
      panel.querySelectorAll(".btn-add-act").forEach((el) => {
        el.addEventListener("click", () => {
          obs[+el.dataset.obIdx].actions.push({ raw: "Hành động mới", standard: "FilingAction" });
          markDirty();
          selectProvision(pid);
        });
      });
      panel.querySelectorAll(".btn-del-act").forEach((el) => {
        el.addEventListener("click", () => {
          obs[+el.dataset.obIdx].actions.splice(+el.dataset.itemIdx, 1);
          markDirty();
          selectProvision(pid);
        });
      });
      panel.querySelectorAll(".edit-freq-std").forEach((el) => {
        el.addEventListener("change", () => { obs[+el.dataset.obIdx].frequency_standard = el.value || null; markDirty(); });
      });
      panel.querySelectorAll(".edit-freq-raw").forEach((el) => {
        el.addEventListener("input", () => { obs[+el.dataset.obIdx].frequency_raw = el.value.trim() || null; markDirty(); });
      });
      panel.querySelectorAll(".edit-docs").forEach((el) => {
        el.addEventListener("input", () => {
          obs[+el.dataset.obIdx].documents = el.value.split(";").map((x) => x.trim()).filter(Boolean);
          markDirty();
        });
      });
      panel.querySelectorAll(".edit-methods").forEach((el) => {
        el.addEventListener("input", () => {
          obs[+el.dataset.obIdx].submission_methods = el.value.split(";").map((x) => x.trim()).filter(Boolean);
          markDirty();
        });
      });
      panel.querySelectorAll(".edit-actor-role").forEach((el) => {
        el.addEventListener("change", () => { obs[+el.dataset.obIdx].actor_role = el.value || null; markDirty(); });
      });
      panel.querySelectorAll(".edit-fee").forEach((el) => {
        el.addEventListener("input", () => {
          const v = el.value.trim();
          obs[+el.dataset.obIdx].official_fee_vnd = v === "" ? null : v;
          markDirty();
        });
      });
      panel.querySelectorAll(".edit-cond").forEach((el) => {
        el.addEventListener("input", () => { obs[+el.dataset.obIdx].legal_conditions = el.value.trim() || null; markDirty(); });
      });
      panel.querySelectorAll(".edit-deadline").forEach((el) => {
        el.addEventListener("input", () => { obs[+el.dataset.obIdx].deadline = el.value.trim() || null; markDirty(); });
      });
    }

    const decSel = document.getElementById("prov-decision-select");
    const decNotes = document.getElementById("prov-decision-notes");
    const syncDec = () => {
      decisionsByPid[pid] = {
        provision_id: pid,
        decision: decSel.value,
        notes: decNotes.value.trim(),
      };
      renderProvisionsList();
      updateConfirmButtonState();
    };
    decSel.addEventListener("change", syncDec);
    decNotes.addEventListener("input", syncDec);

    const saveBtn = document.getElementById("btn-save-edits");
    if (saveBtn) {
      saveBtn.addEventListener("click", saveReviewEdits);
    }
  }

  function updateConfirmButtonState() {
    const btn = document.getElementById("btn-confirm-revision");
    const hint = document.getElementById("confirm-progress-hint");
    const total = activeRunScopeProvs.length;
    const decided = activeRunScopeProvs.filter((p) => decisionsByPid[p] && decisionsByPid[p].decision).length;
    const isDraft = activeData && activeData.review_status === "DRAFT_PENDING_REVIEW";
    const reasoned = activeData && activeData.reasoned_with_pellet;

    if (hasUnsavedEdits) {
      hint.innerHTML = `<span class="text-warning-emphasis fw-semibold">Bạn có hiệu chỉnh chưa lưu. Hãy bấm "Lưu hiệu chỉnh &amp; Chạy lại Pellet" trước khi xác nhận.</span>`;
      btn.disabled = true;
      return;
    }
    hint.textContent = `Đã chọn quyết định: ${decided}/${total} điều khoản trong phạm vi.`;
    btn.disabled = !(isDraft && reasoned && total > 0 && decided === total);
  }

  async function saveReviewEdits() {
    const btn = document.getElementById("btn-save-edits");
    const errBox = document.getElementById("review-error-box");
    errBox.classList.add("d-none");
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>Đang dựng KG &amp; chạy Pellet...`;
    try {
      const res = await CCES.api(`/api/knowledge-revisions/${encodeURIComponent(activeRevId)}/review/`, {
        method: "POST",
        body: {
          updated_records: editableRecords,
          review_notes: document.getElementById("confirm-notes").value.trim() || "Analyst updated extracted facts",
        },
      });
      clearDirty();
      CCES.showToast(`Đã tạo revision mới ${res.new_revision_id} sau khi chạy lại Pellet.`, "success");
      await loadAllRevisions(res.new_revision_id);
    } catch (err) {
      errBox.textContent = "Lỗi lưu hiệu chỉnh: " + err.message;
      errBox.classList.remove("d-none");
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-arrow-repeat"></i> Lưu hiệu chỉnh &amp; Chạy lại Pellet`;
    }
  }

  async function confirmRevision() {
    if (hasUnsavedEdits) {
      CCES.showToast("Vui lòng lưu hiệu chỉnh và chạy lại Pellet trước khi xác nhận.", "warning");
      return;
    }
    const btn = document.getElementById("btn-confirm-revision");
    const errBox = document.getElementById("review-error-box");
    errBox.classList.add("d-none");
    btn.disabled = true;
    try {
      const decisions = activeRunScopeProvs.map((p) => decisionsByPid[p]);
      await CCES.api(`/api/knowledge-revisions/${encodeURIComponent(activeRevId)}/confirm/`, {
        method: "POST",
        body: {
          review_decisions: decisions,
          scope_complete: document.getElementById("chk-scope-complete").checked,
          explicit_no_cost_verified: document.getElementById("chk-explicit-no-cost").checked,
          review_notes: document.getElementById("confirm-notes").value.trim(),
        },
      });
      CCES.showToast(`Đã xác nhận phiên bản tri thức ${activeRevId} (CONFIRMED).`, "success");
      await loadAllRevisions(activeRevId);
    } catch (err) {
      errBox.textContent = "Không thể xác nhận revision: " + err.message;
      errBox.classList.remove("d-none");
      updateConfirmButtonState();
    }
  }

  window.addEventListener("beforeunload", (e) => {
    if (hasUnsavedEdits) {
      e.preventDefault();
      e.returnValue = "";
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    const grid = document.querySelector("[data-initial-revision]");
    const initialRev = grid ? grid.getAttribute("data-initial-revision") : "";
    const revSel = document.getElementById("revision-selector");
    revSel.addEventListener("change", (e) => {
      if (hasUnsavedEdits && !window.confirm("Bạn có thay đổi chưa lưu. Chuyển sang revision khác sẽ làm mất các chỉnh sửa hiện tại?")) {
        revSel.value = activeRevId;
        return;
      }
      if (e.target.value) selectRevision(e.target.value);
    });
    document.getElementById("rev-search").addEventListener("input", renderProvisionsList);
    document.getElementById("rev-filter").addEventListener("change", renderProvisionsList);
    document.getElementById("btn-confirm-revision").addEventListener("click", confirmRevision);
    loadAllRevisions(initialRev);
  });
})();
