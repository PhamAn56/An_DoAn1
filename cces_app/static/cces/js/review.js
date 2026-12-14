/** Screen 05 — Knowledge Review Split-View Workspace (UC03) */
(function () {
  "use strict";

  let allRevisions = [];
  let activeRevId = "";
  let activeData = null; // response from /obligations/
  let activeRunScopeProvs = [];
  let editableRecords = []; // deep copy of extraction_records for saving edits
  let selectedPid = "";
  let decisionsByPid = {}; // { pid: { provision_id, decision, notes } }
  let provisionTextsByPid = {};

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

    const meta = allRevisions.find((x) => x.revision_id === revId);
    activeRunScopeProvs = (meta && meta.scope_provisions) ? meta.scope_provisions.slice() : [];

    // Load verbatim provision texts for this document_version_id
    provisionTextsByPid = {};
    if (meta && meta.document_version_id) {
      try {
        const pRes = await CCES.api(`/api/documents/${encodeURIComponent(meta.document_version_id)}/provisions/`);
        (pRes.provisions || []).forEach((p) => { provisionTextsByPid[p.provision_id] = p; });
      } catch (_e) { /* fallback */ }
    }

    try {
      activeData = await CCES.api(`/api/knowledge-revisions/${encodeURIComponent(revId)}/obligations/`);
      editableRecords = JSON.parse(JSON.stringify(activeData.extraction_records || []));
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
      ? rec.extraction.obligations.map((ob, idx) => `
          <div class="p-3 rounded-3 mb-3" style="border:1px solid var(--cces-border);background:var(--cces-surface-subtle);">
            <div class="d-flex justify-content-between align-items-center mb-2">
              <span class="fw-bold" style="font-size:13.5px;">Nghĩa vụ #${idx + 1} ${ob.obligation_id ? `<span class="cces-mono text-muted">(${CCES.escapeHtml(ob.obligation_id)})</span>` : ""}</span>
              <span class="cces-badge cces-badge-neutral">${CCES.escapeHtml(ob.frequency_standard || "Tần suất: Chưa xác định")}</span>
            </div>

            <div class="cces-evidence-box mb-3">
              <div style="font-size:11.5px;font-weight:700;text-transform:uppercase;margin-bottom:4px;">Bằng chứng trích xuất (Evidence)</div>
              <div>"${CCES.escapeHtml(ob.evidence_text || "")}"</div>
            </div>

            <div class="row g-2" style="font-size:13px;">
              <div class="col-md-6">
                <strong>Chủ thể (Subjects):</strong>
                ${(ob.subjects || []).map((s) => `<span class="cces-badge cces-badge-neutral me-1">${CCES.escapeHtml(s.raw)} (${CCES.escapeHtml(s.standard || "—")})</span>`).join("") || "Chưa xác định"}
              </div>
              <div class="col-md-6">
                <strong>Hành động (Actions):</strong>
                ${(ob.actions || []).map((a) => `<span class="cces-badge cces-badge-info me-1">${CCES.escapeHtml(a.raw)} (${CCES.escapeHtml(a.standard || "—")})</span>`).join("") || "Chưa xác định"}
              </div>
              <div class="col-md-6">
                <strong>Hồ sơ / Biểu mẫu:</strong> ${(ob.documents || []).join(", ") || "Không có"}
              </div>
              <div class="col-md-6">
                <strong>Hình thức nộp:</strong> ${(ob.submission_methods || []).join(", ") || "Chưa xác định"}
              </div>
              <div class="col-md-6">
                <label class="form-label fw-semibold mb-1" style="font-size:12px;">Điều kiện pháp lý (hiệu chỉnh nếu cần)</label>
                <input type="text" class="form-control form-control-sm edit-cond" data-ob-idx="${idx}"
                       value="${CCES.escapeHtml(ob.legal_conditions || "")}" ${isDraft ? "" : "disabled"}>
              </div>
              <div class="col-md-6">
                <label class="form-label fw-semibold mb-1" style="font-size:12px;">Thời hạn (Deadline)</label>
                <input type="text" class="form-control form-control-sm edit-deadline" data-ob-idx="${idx}"
                       value="${CCES.escapeHtml(ob.deadline || "")}" ${isDraft ? "" : "disabled"}>
              </div>
            </div>
          </div>`).join("")
      : `<div class="alert alert-light border" style="font-size:13px;">Điều khoản này không có nghĩa vụ trích xuất (${rec ? CCES.escapeHtml(rec.validation_status || "—") : "Chưa có bản ghi trích xuất"}).</div>`;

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
        ${isDraft && rec ? `<button type="button" class="btn-cces-outline" id="btn-save-edits"><i class="bi bi-arrow-repeat"></i> Lưu hiệu chỉnh &amp; Chạy lại Pellet</button>` : ""}
      </div>

      <!-- Verbatim Legal Text -->
      <div class="p-3 rounded-3 mb-4" style="background:#F8FAFC;border:1px solid var(--cces-border);">
        <div class="fw-bold mb-1" style="font-size:12px;text-transform:uppercase;color:var(--cces-text-secondary);">Nguyên văn điều khoản pháp luật</div>
        <div style="white-space:pre-wrap;font-size:13.5px;line-height:1.65;">${CCES.escapeHtml(pObj.provision_text || "(Không tìm thấy văn bản nguồn)")}</div>
      </div>

      <!-- Extracted Obligations -->
      <h3 class="cces-card-title mb-2" style="font-size:14.5px;"><i class="bi bi-diagram-2"></i> Dữ kiện trích xuất có cấu trúc</h3>
      ${obligationsHtml}

      <!-- Pellet Classification Diagnostics (Read-Only — Cannot Override Directly) -->
      <div class="mt-4 mb-4">
        <div class="d-flex justify-content-between align-items-center mb-2">
          <h3 class="cces-card-title" style="font-size:14.5px;"><i class="bi bi-cpu"></i> Chẩn đoán phân loại Pellet SWRL (Chỉ đọc)</h3>
          <span style="font-size:11.5px;color:var(--cces-text-secondary);">Không sửa trực tiếp loại chi phí suy luận</span>
        </div>
        ${diagHtml}
      </div>

      <!-- Per-Provision Analyst Decision -->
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

    // Bind edits
    if (rec && rec.extraction && rec.extraction.obligations) {
      panel.querySelectorAll(".edit-cond").forEach((inp) => {
        inp.addEventListener("input", () => {
          const idx = Number(inp.getAttribute("data-ob-idx"));
          rec.extraction.obligations[idx].legal_conditions = inp.value.trim() || null;
        });
      });
      panel.querySelectorAll(".edit-deadline").forEach((inp) => {
        inp.addEventListener("input", () => {
          const idx = Number(inp.getAttribute("data-ob-idx"));
          rec.extraction.obligations[idx].deadline = inp.value.trim() || null;
        });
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

    hint.textContent = `Đã chọn quyết định: ${decided}/${total} điều khoản trong phạm vi.`;
    btn.disabled = !(isDraft && reasoned && total > 0 && decided === total);
  }

  async function saveReviewEdits() {
    const btn = document.getElementById("btn-save-edits");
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
      CCES.showToast(`Đã tạo revision mới ${res.new_revision_id} sau khi chạy lại Pellet.`, "success");
      await loadAllRevisions(res.new_revision_id);
    } catch (err) {
      CCES.showToast("Lỗi lưu hiệu chỉnh: " + err.message, "error");
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-arrow-repeat"></i> Lưu hiệu chỉnh &amp; Chạy lại Pellet`;
    }
  }

  async function confirmRevision() {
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

  document.addEventListener("DOMContentLoaded", () => {
    const grid = document.querySelector("[data-initial-revision]");
    const initialRev = grid ? grid.getAttribute("data-initial-revision") : "";
    document.getElementById("revision-selector").addEventListener("change", (e) => {
      if (e.target.value) selectRevision(e.target.value);
    });
    document.getElementById("rev-search").addEventListener("input", renderProvisionsList);
    document.getElementById("rev-filter").addEventListener("change", renderProvisionsList);
    document.getElementById("btn-confirm-revision").addEventListener("click", confirmRevision);
    loadAllRevisions(initialRev);
  });
})();
