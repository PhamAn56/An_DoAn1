/** Screen 09 — Cytoscape.js Knowledge Graph Explorer (Live RDF/OWL Business Subgraph) */
(function () {
  "use strict";

  const TYPE_COLOR_MAP = {
    RegulatoryDocument: "#0B1F33",
    LegalProvision: "#1D4ED8",
    Procedure: "#7C3AED",
    ComplianceObligation: "#7C3AED",
    Subject: "#475569", Enterprise: "#475569", GovernmentAgency: "#475569", Individual: "#475569", Organization: "#475569", Hybrid: "#475569",
    AdministrativeAction: "#D97706", FilingAction: "#D97706", ReportingAction: "#D97706", RegistrationAction: "#D97706",
    DisclosureAction: "#D97706", RecordKeepingAction: "#D97706", PermitApplicationAction: "#D97706", InspectionAction: "#D97706",
    TrainingAction: "#D97706", FeePaymentAction: "#D97706", InvestmentAction: "#D97706",
    Document: "#0891B2",
    CostComponent: "#0D9488", AdministrativeCost: "#0D9488", InvestmentCost: "#0D9488", FeeCost: "#0D9488",
    CostEstimate: "#16A34A",
    CostParameter: "#6D28D9",
    ExtractionRecord: "#64748B",
    Frequency: "#0284C7", AnnualFrequency: "#0284C7", QuarterlyFrequency: "#0284C7", MonthlyFrequency: "#0284C7", OneTimeFrequency: "#0284C7", AdHocFrequency: "#0284C7",
    SubmissionMethod: "#0E7490",
  };

  const LEGEND_ITEMS = [
    { label: "RegulatoryDocument", color: "#0B1F33" },
    { label: "LegalProvision", color: "#1D4ED8" },
    { label: "Procedure", color: "#7C3AED" },
    { label: "Subject", color: "#475569" },
    { label: "Action", color: "#D97706" },
    { label: "Document", color: "#0891B2" },
    { label: "CostComponent", color: "#0D9488" },
    { label: "CostEstimate", color: "#16A34A" },
    { label: "CostParameter", color: "#6D28D9" },
    { label: "ExtractionRecord", color: "#64748B" },
  ];

  let cy = null;
  let activeCalcId = "";
  let activeRootUri = "";
  let rawGraphPayload = null;

  function renderLegend() {
    document.getElementById("graph-legend").innerHTML = LEGEND_ITEMS.map((item) => `
      <span class="d-inline-flex align-items-center gap-1">
        <span class="cces-legend-dot" style="background:${item.color};"></span>
        <span>${item.label}</span>
      </span>`).join("");
  }

  function colorForType(et) {
    return TYPE_COLOR_MAP[et] || "#475569";
  }

  function runLayout(name) {
    if (!cy) return;
    const opts = name === "breadthfirst"
      ? { name: "breadthfirst", directed: true, spacingFactor: 1.35, padding: 36, animate: false }
      : name === "circle"
        ? { name: "circle", padding: 36, animate: false }
        : { name: "cose", idealEdgeLength: 120, nodeRepulsion: 9000, padding: 36, animate: false };
    cy.layout(opts).run();
    cy.fit(undefined, 36);
  }

  function showNodeDetail(node) {
    const d = node.data();
    const props = d.properties || {};
    const outEdges = node.outgoers("edge").map((e) => ({ rel: e.data("label"), target: e.target().data("label") }));
    const inEdges = node.incomers("edge").map((e) => ({ rel: e.data("label"), source: e.source().data("label") }));

    document.getElementById("entity-detail-body").innerHTML = `
      <div class="mb-3">
        <span class="cces-badge" style="background:${colorForType(d.entity_type)};color:#FFFFFF;">${CCES.escapeHtml(d.entity_type)}</span>
        <h3 class="mt-2 mb-1 fw-bold" style="font-size:15.5px;word-break:break-word;">${CCES.escapeHtml(d.label)}</h3>
        <div class="cces-mono text-muted" style="font-size:11px;word-break:break-all;">${CCES.escapeHtml(d.id)}</div>
      </div>

      <button type="button" class="btn-cces-outline w-100 justify-content-center mb-3 py-1" id="btn-explore-sub" style="font-size:12.5px;">
        <i class="bi bi-bullseye"></i> Khám phá đồ thị con từ thực thể này
      </button>

      <div class="mb-3">
        <div class="fw-bold mb-1" style="font-size:12px;text-transform:uppercase;color:var(--cces-text-secondary);">Thuộc tính RDF</div>
        ${Object.keys(props).length ? `
          <div class="d-flex flex-column gap-1" style="font-size:12.5px;max-height:200px;overflow-y:auto;">
            ${Object.entries(props).map(([k, v]) => `
              <div class="p-2 rounded-2 border bg-light">
                <div class="cces-mono fw-semibold" style="font-size:11px;color:var(--cces-blue);">${CCES.escapeHtml(k)}</div>
                <div style="word-break:break-word;">${CCES.escapeHtml(v)}</div>
              </div>`).join("")}
          </div>` : `<div class="text-muted" style="font-size:12.5px;">Không có thuộc tính dữ liệu trực tiếp.</div>`}
      </div>

      <div style="font-size:12.5px;">
        <div class="fw-bold mb-1" style="font-size:12px;text-transform:uppercase;color:var(--cces-text-secondary);">Quan hệ (${inEdges.length + outEdges.length})</div>
        <div class="d-flex flex-column gap-1" style="max-height:170px;overflow-y:auto;">
          ${outEdges.map((e) => `<div><span class="cces-mono text-primary">${CCES.escapeHtml(e.rel)}</span> → ${CCES.escapeHtml(e.target)}</div>`).join("")}
          ${inEdges.map((e) => `<div>${CCES.escapeHtml(e.source)} → <span class="cces-mono text-success">${CCES.escapeHtml(e.rel)}</span></div>`).join("")}
        </div>
      </div>`;

    document.getElementById("btn-explore-sub").addEventListener("click", () => {
      loadGraph(activeCalcId, d.id);
    });
  }

  function renderCytoscape(payload) {
    const nodes = (payload.nodes || []).map((n) => ({
      data: {
        id: n.id,
        label: n.label || CCES.localName(n.id),
        entity_type: n.entity_type || "Entity",
        color: colorForType(n.entity_type),
        properties: n.properties || {},
      },
    }));
    const edges = (payload.edges || []).map((e) => ({
      data: {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label || e.relation || "",
      },
    }));

    if (cy) cy.destroy();
    cy = cytoscape({
      container: document.getElementById("cy-canvas"),
      elements: { nodes, edges },
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            label: "data(label)",
            color: "#172B4D",
            "font-family": "Be Vietnam Pro, sans-serif",
            "font-size": 10.5,
            "font-weight": 600,
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-wrap": "ellipsis",
            "text-max-width": 110,
            width: 30,
            height: 30,
            "border-width": 2,
            "border-color": "#FFFFFF",
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.8,
            "line-color": "#CBD5E1",
            "target-arrow-color": "#94A3B8",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            label: "",
            "font-size": 9.5,
            color: "#475569",
            "text-background-color": "#FFFFFF",
            "text-background-opacity": 0.9,
            "text-background-padding": 2,
          },
        },
        {
          selector: "node.highlighted",
          style: { "border-width": 4, "border-color": "#06B6D4", "z-index": 20 },
        },
        {
          selector: "edge.highlighted",
          style: { "line-color": "#0D9488", "target-arrow-color": "#0D9488", width: 2.6, label: "data(label)" },
        },
        {
          selector: ".faded",
          style: { opacity: 0.2 },
        },
      ],
    });

    cy.on("tap", "node", (evt) => {
      const node = evt.target;
      cy.elements().removeClass("highlighted faded");
      const hood = node.closedNeighborhood();
      cy.elements().not(hood).addClass("faded");
      hood.addClass("highlighted");
      showNodeDetail(node);
    });

    cy.on("tap", (evt) => {
      if (evt.target === cy) {
        cy.elements().removeClass("highlighted faded");
      }
    });

    runLayout(document.getElementById("graph-layout-select").value || "cose");
  }

  function applyFilters() {
    if (!cy) return;
    const q = (document.getElementById("graph-search").value || "").trim().toLowerCase();
    const typeFlt = document.getElementById("graph-type-filter").value;
    cy.elements().removeClass("highlighted faded");
    if (!q && !typeFlt) return;

    const matched = cy.nodes().filter((n) => {
      const d = n.data();
      const okType = !typeFlt || d.entity_type === typeFlt;
      const okQ = !q || (d.label || "").toLowerCase().includes(q) || (d.id || "").toLowerCase().includes(q);
      return okType && okQ;
    });
    if (matched.length) {
      const hood = matched.closedNeighborhood();
      cy.elements().not(hood).addClass("faded");
      matched.addClass("highlighted");
      cy.fit(hood, 48);
    }
  }

  async function loadGraph(calcId, rootUri) {
    activeCalcId = calcId;
    activeRootUri = rootUri || "";
    const resetFullBtn = document.getElementById("btn-reset-full-graph");
    resetFullBtn.classList.toggle("d-none", !activeRootUri);

    const url = `/api/calculation-runs/${encodeURIComponent(calcId)}/graph/`
      + (activeRootUri ? `?root_uri=${encodeURIComponent(activeRootUri)}` : "");
    document.getElementById("graph-stats").textContent = "Đang tải đồ thị từ Backend...";

    try {
      const payload = await CCES.api(url);
      rawGraphPayload = payload;
      const md = payload.metadata || {};
      document.getElementById("graph-stats").textContent =
        `${md.node_count || 0} thực thể · ${md.edge_count || 0} quan hệ · Phiên bản ${md.version_id || "—"}`
        + (activeRootUri ? ` (Đồ thị con từ ${CCES.localName(activeRootUri)})` : "");

      const warns = payload.warnings || [];
      document.getElementById("graph-warnings-slot").innerHTML = warns.length ? `
        <div class="cces-preview-alert">
          <i class="bi bi-exclamation-triangle-fill mt-1"></i>
          <div>${warns.map((w) => CCES.escapeHtml(w)).join("<br>")}</div>
        </div>` : "";

      const types = Array.from(new Set((payload.nodes || []).map((n) => n.entity_type))).sort();
      const tf = document.getElementById("graph-type-filter");
      tf.innerHTML = `<option value="">Tất cả loại thực thể (${types.length})</option>`
        + types.map((t) => `<option value="${CCES.escapeHtml(t)}">${CCES.escapeHtml(t)}</option>`).join("");

      if (!(payload.nodes || []).length) {
        if (cy) { cy.destroy(); cy = null; }
        document.getElementById("cy-canvas").innerHTML = `<div class="cces-empty-state pt-5"><i class="bi bi-diagram-3"></i><div>Đồ thị trống — phiên bản này chưa có thực thể nghiệp vụ nào (ví dụ Insufficient Data).</div></div>`;
        return;
      }
      renderCytoscape(payload);
    } catch (err) {
      CCES.showToast("Không thể tải đồ thị: " + err.message, "error");
    }
  }

  document.addEventListener("DOMContentLoaded", async () => {
    renderLegend();
    const layoutEl = document.querySelector("[data-initial-calc]");
    const initialCalc = layoutEl ? layoutEl.getAttribute("data-initial-calc") : "";
    const initialRoot = layoutEl ? layoutEl.getAttribute("data-initial-root") : "";

    document.getElementById("btn-zoom-in").addEventListener("click", () => { if (cy) cy.zoom(cy.zoom() * 1.2); });
    document.getElementById("btn-zoom-out").addEventListener("click", () => { if (cy) cy.zoom(cy.zoom() * 0.8); });
    document.getElementById("btn-fit").addEventListener("click", () => { if (cy) cy.fit(undefined, 36); });
    document.getElementById("btn-reset-layout").addEventListener("click", () => runLayout(document.getElementById("graph-layout-select").value));
    document.getElementById("graph-layout-select").addEventListener("change", (e) => runLayout(e.target.value));
    document.getElementById("graph-search").addEventListener("input", applyFilters);
    document.getElementById("graph-type-filter").addEventListener("change", applyFilters);
    document.getElementById("btn-reset-full-graph").addEventListener("click", () => loadGraph(activeCalcId, ""));

    try {
      const res = await CCES.api("/api/calculation-runs/");
      const calcs = res.calculation_runs || [];
      const sel = document.getElementById("graph-calc-selector");
      if (!calcs.length) {
        sel.innerHTML = `<option value="">Chưa có phiên tính toán nào</option>`;
        document.getElementById("graph-stats").textContent = "Chưa có dữ liệu đồ thị.";
        return;
      }
      sel.innerHTML = calcs.map((c) =>
        `<option value="${CCES.escapeHtml(c.calculation_run_id)}">${CCES.escapeHtml(c.calculation_run_id)} · ${CCES.escapeHtml(c.version_id)} (${CCES.escapeHtml(c.result_status)})</option>`
      ).join("");
      const target = initialCalc && calcs.some((x) => x.calculation_run_id === initialCalc) ? initialCalc : calcs[0].calculation_run_id;
      sel.value = target;
      sel.addEventListener("change", () => loadGraph(sel.value, ""));
      await loadGraph(target, initialRoot);
    } catch (err) {
      CCES.showToast("Lỗi tải danh sách phiên tính toán: " + err.message, "error");
    }
  });
})();
