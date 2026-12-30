/** Screen 09 — Cytoscape.js Knowledge Graph Explorer (Live RDF/OWL Business Graph & Trace Subgraph) */
(function () {
  "use strict";

  const TYPE_COLOR_MAP = {
    RegulatoryDocument: "#A40923",
    LegalProvision: "#1D4ED8",
    Procedure: "#6D28D9",
    ComplianceObligation: "#6D28D9",
    Subject: "#475569", Enterprise: "#475569", GovernmentAgency: "#475569", Individual: "#475569", Organization: "#475569", Hybrid: "#475569",
    AdministrativeAction: "#B45309", FilingAction: "#B45309", ReportingAction: "#B45309", RegistrationAction: "#B45309",
    DisclosureAction: "#B45309", RecordKeepingAction: "#B45309", PermitApplicationAction: "#B45309", InspectionAction: "#B45309",
    TrainingAction: "#B45309", FeePaymentAction: "#B45309", InvestmentAction: "#B45309",
    Document: "#0369A1",
    CostComponent: "#0F766E", AdministrativeCost: "#0F766E", InvestmentCost: "#0F766E", FeeCost: "#0F766E",
    CostEstimate: "#15803D",
    CostParameter: "#7C3AED",
    ExtractionRecord: "#64748B",
    Frequency: "#0284C7", AnnualFrequency: "#0284C7", QuarterlyFrequency: "#0284C7", MonthlyFrequency: "#0284C7", OneTimeFrequency: "#0284C7", AdHocFrequency: "#0284C7",
    SubmissionMethod: "#0E7490",
  };

  const TYPE_SIZE_MAP = {
    RegulatoryDocument: 46,
    LegalProvision: 40,
    Procedure: 36,
    ComplianceObligation: 36,
    CostComponent: 38,
    AdministrativeCost: 38,
    InvestmentCost: 38,
    FeeCost: 38,
    CostEstimate: 42,
    CostParameter: 30,
  };

  const PRIMARY_SPINE_TYPES = new Set([
    "RegulatoryDocument", "LegalProvision", "Procedure", "ComplianceObligation",
    "CostComponent", "AdministrativeCost", "InvestmentCost", "FeeCost", "CostEstimate",
  ]);

  const COST_CLASS_VI = {
    AdministrativeCost: "Chi phí hành chính",
    InvestmentCost: "Chi phí đầu tư",
    FeeCost: "Phí / Lệ phí",
    CostComponent: "Thành phần chi phí",
  };

  const LEGEND_DEFS = [
    { key: "doc", label: "Văn bản", color: "#A40923", types: ["RegulatoryDocument"] },
    { key: "prov", label: "Điều khoản", color: "#1D4ED8", types: ["LegalProvision"] },
    { key: "proc", label: "Thủ tục", color: "#6D28D9", types: ["Procedure", "ComplianceObligation"] },
    { key: "subj", label: "Chủ thể", color: "#475569", types: ["Subject", "Enterprise", "GovernmentAgency", "Individual", "Organization", "Hybrid"] },
    { key: "act", label: "Hành động", color: "#B45309", types: ["AdministrativeAction", "FilingAction", "ReportingAction", "RegistrationAction", "DisclosureAction", "RecordKeepingAction", "PermitApplicationAction", "InspectionAction", "TrainingAction", "FeePaymentAction", "InvestmentAction"] },
    { key: "file", label: "Hồ sơ / Phương thức", color: "#0369A1", types: ["Document", "SubmissionMethod", "Frequency", "AnnualFrequency", "QuarterlyFrequency", "MonthlyFrequency", "OneTimeFrequency", "AdHocFrequency"] },
    { key: "comp", label: "Thành phần chi phí", color: "#0F766E", types: ["CostComponent", "AdministrativeCost", "InvestmentCost", "FeeCost"] },
    { key: "est", label: "Ước tính chi phí", color: "#15803D", types: ["CostEstimate"] },
    { key: "param", label: "Tham số", color: "#7C3AED", types: ["CostParameter"] },
    { key: "ext", label: "Trích xuất", color: "#64748B", types: ["ExtractionRecord"] },
  ];

  let cy = null;
  let activeCalcId = "";
  let activeRootUri = "";
  let fullGraphPayload = null;
  let baseStatsText = "";

  function colorForType(et) { return TYPE_COLOR_MAP[et] || "#475569"; }
  function sizeForType(et) { return TYPE_SIZE_MAP[et] || 28; }

  function shortenLabel(text, maxLen) {
    const s = String(text || "").trim();
    if (!s) return "";
    return s.length > maxLen ? s.slice(0, maxLen - 1) + "…" : s;
  }

  /** Build concise business label strictly from real RDF properties (zero fabrication). */
  function buildBusinessLabel(node) {
    const et = node.entity_type || "Entity";
    const props = node.properties || {};
    const raw = node.label || CCES.localName(node.id);

    if (et === "RegulatoryDocument") {
      return shortenLabel(props.documentNumber || raw, 24);
    }
    if (et === "LegalProvision") {
      const code = props.provisionCode || raw;
      return shortenLabel(code.startsWith("ĐK") || code.startsWith("Điều") ? code : `ĐK ${code}`, 20);
    }
    if (et === "CostEstimate") {
      const amt = props.costAmount ?? props.onceCostAmount ?? props.estimatedAmount;
      if (amt !== undefined && amt !== null && amt !== "") {
        return `${CCES.formatDecimalVN(amt)} ${props.currency || "VND"}`;
      }
      return shortenLabel(raw, 22);
    }
    if (COST_CLASS_VI[et]) {
      return COST_CLASS_VI[et];
    }
    if (et === "CostParameter") {
      const key = props.parameterName || props.parameterKey || CCES.localName(node.id);
      if (props.parameterValue !== undefined) {
        return shortenLabel(`${key}: ${CCES.formatDecimalVN(props.parameterValue)}`, 24);
      }
      return shortenLabel(key, 22);
    }
    if (et === "Procedure" || et === "ComplianceObligation") {
      const shortProc = props.procedureName || props.obligationSummary || raw;
      if (shortProc.startsWith("Proc_")) {
        const parts = shortProc.split("_");
        return `Thủ tục ${parts.slice(-1)[0].slice(0, 6)}`;
      }
      return shortenLabel(shortProc, 22);
    }
    if (et === "ExtractionRecord") {
      return props.modelName ? `Trích xuất (${shortenLabel(props.modelName, 14)})` : "Bản ghi trích xuất";
    }
    if (et === "SubmissionMethod") {
      return shortenLabel(props.submissionMethodName || props.methodType || "Phương thức nộp", 20);
    }
    if (et === "Document") {
      return shortenLabel(props.documentName || props.documentTitle || "Hồ sơ", 22);
    }
    return shortenLabel(raw, 22);
  }

  function renderLegend(visibleNodes) {
    const present = new Set((visibleNodes || []).map((n) => n.entity_type));
    const items = present.size
      ? LEGEND_DEFS.filter((d) => d.types.some((t) => present.has(t)))
      : LEGEND_DEFS;
    document.getElementById("graph-legend").innerHTML = items.map((item) => `
      <span class="d-inline-flex align-items-center gap-1">
        <span class="cces-legend-dot" style="background:${item.color};"></span>
        <span>${item.label}</span>
      </span>`).join("");
  }

  function setDetailPanelOpen(open) {
    const layoutEl = document.getElementById("cces-graph-layout");
    const toggleBtn = document.getElementById("btn-toggle-detail-panel");
    if (!layoutEl) return;
    layoutEl.classList.toggle("panel-collapsed", !open);
    if (toggleBtn) {
      toggleBtn.innerHTML = open
        ? `<i class="bi bi-layout-sidebar-inset-reverse"></i> <span class="d-none d-md-inline">Ẩn chi tiết</span>`
        : `<i class="bi bi-layout-sidebar-inset"></i> <span class="d-none d-md-inline">Chi tiết</span>`;
    }
    setTimeout(() => {
      if (cy) {
        cy.resize();
        const highlighted = cy.elements(".highlighted");
        if (highlighted.length) {
          cy.fit(highlighted, 70);
          if (cy.zoom() > 1.35) cy.zoom({ level: 1.35, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
        } else {
          cy.fit(undefined, 36);
        }
      }
    }, 60);
  }

  /**
   * Compute focused real RDF trace subgraph from root_uri WITHOUT crossing
   * through RegulatoryDocument hub into unrelated provisions.
   * Uses strictly real nodes & directed edges already returned by the Backend API.
   */
  function extractTraceSubgraph(payload, rootUri) {
    const nodes = payload.nodes || [];
    const edges = payload.edges || [];
    const nodeById = new Map(nodes.map((n) => [n.id, n]));
    if (!nodeById.has(rootUri)) return { nodes, edges, isFiltered: false };

    const adj = new Map();
    nodes.forEach((n) => adj.set(n.id, []));
    edges.forEach((e) => {
      if (adj.has(e.source)) adj.get(e.source).push(e.target);
      if (adj.has(e.target)) adj.get(e.target).push(e.source);
    });

    const visited = new Set([rootUri]);
    const queue = [rootUri];
    const rootType = nodeById.get(rootUri).entity_type;
    const SPINE_EXPANDER_TYPES = new Set([
      "CostEstimate", "CostComponent", "AdministrativeCost", "InvestmentCost", "FeeCost",
      "Procedure", "ComplianceObligation", "LegalProvision",
    ]);

    while (queue.length) {
      const currId = queue.shift();
      const currType = nodeById.get(currId).entity_type;
      // Only expand along the legal-to-cost spine (do not bounce through shared leaf nodes like Subject/SubmissionMethod/Document or RegulatoryDocument hub)
      if (currId !== rootUri && !SPINE_EXPANDER_TYPES.has(currType)) {
        continue;
      }
      for (const nxtId of (adj.get(currId) || [])) {
        if (visited.has(nxtId)) continue;
        const nxtType = nodeById.get(nxtId).entity_type;
        if (
          currType === "LegalProvision"
          && (rootType === "CostEstimate" || COST_CLASS_VI[rootType] || rootType === "Procedure")
          && nxtType !== "RegulatoryDocument"
          && nxtType !== "ExtractionRecord"
        ) {
          continue;
        }
        visited.add(nxtId);
        queue.push(nxtId);
      }
    }

    const subNodes = nodes.filter((n) => visited.has(n.id));
    const subEdges = edges.filter((e) => visited.has(e.source) && visited.has(e.target));
    return { nodes: subNodes, edges: subEdges, isFiltered: subNodes.length < nodes.length };
  }

  /**
   * Horizontal Legal-to-Cost Trace Layout:
   * Main spine left-to-right at y = 0:
   *   Col 0: RegulatoryDocument -> Col 1: LegalProvision -> Col 2: Procedure
   *   -> Col 3: CostComponent -> Col 4: CostEstimate -> Col 5: CostParameter
   * Supporting Procedure/Provision branches placed cleanly above & below Col 2!
   */
  function computeHorizontalTracePositions(nodes) {
    const spineBuckets = { 0: [], 1: [], 2: [], 3: [], 4: [], 5: [] };
    const topBranches = [];
    const bottomBranches = [];

    nodes.forEach((n) => {
      const et = n.data("entity_type");
      if (et === "RegulatoryDocument") spineBuckets[0].push(n);
      else if (et === "LegalProvision") spineBuckets[1].push(n);
      else if (et === "Procedure" || et === "ComplianceObligation") spineBuckets[2].push(n);
      else if (COST_CLASS_VI[et]) spineBuckets[3].push(n);
      else if (et === "CostEstimate") spineBuckets[4].push(n);
      else if (et === "CostParameter") spineBuckets[5].push(n);
      else if (["Subject", "Enterprise", "GovernmentAgency", "Individual", "Organization", "Hybrid", "ExtractionRecord"].includes(et)) {
        topBranches.push(n);
      } else {
        bottomBranches.push(n);
      }
    });

    const positions = {};
    const colX = [0, 210, 440, 680, 910, 1140];

    Object.entries(spineBuckets).forEach(([colKey, list]) => {
      const x = colX[Number(colKey)];
      const gapY = list.length > 3 ? 92 : 110;
      const totalH = (list.length - 1) * gapY;
      list.forEach((n, idx) => {
        positions[n.id()] = { x, y: idx * gapY - totalH / 2 };
      });
    });

    const placeBranchRow = (list, yVal) => {
      const gapX = 165;
      const startX = colX[2] - ((list.length - 1) * gapX) / 2;
      list.forEach((n, idx) => {
        positions[n.id()] = { x: startX + idx * gapX, y: yVal };
      });
    };

    if (topBranches.length) placeBranchRow(topBranches, -155);
    if (bottomBranches.length) placeBranchRow(bottomBranches, 155);

    return positions;
  }

  function updateEdgeLabelVisibility() {
    if (!cy) return;
    const isSubgraph = Boolean(activeRootUri);
    const z = cy.zoom();
    if (isSubgraph || z >= 0.88) {
      cy.edges().addClass("show-label");
    } else {
      cy.edges().removeClass("show-label");
    }
  }

  function runLayout(name) {
    if (!cy) return;
    if (name === "layered") {
      const pos = computeHorizontalTracePositions(cy.nodes());
      cy.layout({
        name: "preset",
        positions: (n) => pos[n.id()] || { x: 0, y: 0 },
        padding: 42,
        animate: false,
      }).run();
    } else if (name === "breadthfirst") {
      cy.layout({
        name: "breadthfirst",
        directed: true,
        spacingFactor: 1.55,
        avoidOverlap: true,
        padding: 36,
        animate: false,
      }).run();
    } else if (name === "circle") {
      cy.layout({
        name: "circle",
        avoidOverlap: true,
        spacingFactor: 1.35,
        padding: 36,
        animate: false,
      }).run();
    } else {
      // Compact, legible Force layout (prevents excessive zoom-out on 50-node graphs)
      cy.layout({
        name: "cose",
        idealEdgeLength: 92,
        nodeRepulsion: 58000,
        nodeOverlap: 26,
        componentSpacing: 55,
        edgeElasticity: 90,
        gravity: 1.15,
        numIter: 1200,
        randomize: false,
        padding: 30,
        animate: false,
      }).run();
    }
    cy.fit(undefined, 34);
    if (cy.zoom() > 1.25) {
      cy.zoom({ level: 1.25, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
    }
    updateEdgeLabelVisibility();
  }

  function showNodeDetail(node) {
    setDetailPanelOpen(true);
    const d = node.data();
    const props = d.properties || {};
    const outEdges = node.outgoers("edge").map((e) => ({ rel: e.data("label"), target: e.target().data("display_label") }));
    const inEdges = node.incomers("edge").map((e) => ({ rel: e.data("label"), source: e.source().data("display_label") }));

    document.getElementById("entity-detail-body").innerHTML = `
      <div class="mb-3">
        <span class="cces-badge" style="background:${colorForType(d.entity_type)};color:#FFFFFF;">${CCES.escapeHtml(d.entity_type)}</span>
        <h3 class="mt-2 mb-1 fw-semibold" style="font-size:15.5px;word-break:break-word;color:var(--cces-text);">${CCES.escapeHtml(d.display_label)}</h3>
        <div class="cces-id-cell text-muted" style="font-size:11.5px;" title="${CCES.escapeHtml(d.id)}">${CCES.escapeHtml(d.id).replace(/_/g, "_<wbr>")}</div>
      </div>

      <div class="d-flex gap-2 mb-3">
        <button type="button" class="btn-cces-primary flex-grow-1 justify-content-center py-1" id="btn-explore-sub" style="font-size:12.5px;">
          <i class="bi bi-bullseye"></i> Xem đồ thị con truy vết
        </button>
        <button type="button" class="btn-cces-outline py-1 px-2" id="btn-copy-uri" title="Sao chép URI đầy đủ" style="font-size:12.5px;">
          <i class="bi bi-clipboard"></i>
        </button>
      </div>

      <div class="mb-3">
        <div class="fw-semibold mb-1" style="font-size:12px;text-transform:uppercase;letter-spacing:0.04em;color:var(--cces-text-secondary);">Thuộc tính RDF (${Object.keys(props).length})</div>
        ${Object.keys(props).length ? `
          <div class="d-flex flex-column gap-1" style="font-size:12.5px;max-height:210px;overflow-y:auto;">
            ${Object.entries(props).map(([k, v]) => `
              <div class="p-2 border" style="border-radius:4px;background:var(--cces-surface-subtle);">
                <div class="cces-mono fw-semibold" style="font-size:11px;color:var(--hust-red-dark);">${CCES.escapeHtml(k)}</div>
                <div style="word-break:break-word;color:var(--cces-text);">${CCES.escapeHtml(v)}</div>
              </div>`).join("")}
          </div>` : `<div class="text-muted" style="font-size:12.5px;">Không có thuộc tính dữ liệu trực tiếp.</div>`}
      </div>

      <div style="font-size:12.5px;">
        <div class="fw-semibold mb-1" style="font-size:12px;text-transform:uppercase;letter-spacing:0.04em;color:var(--cces-text-secondary);">Quan hệ (${inEdges.length + outEdges.length})</div>
        <div class="d-flex flex-column gap-1" style="max-height:175px;overflow-y:auto;">
          ${outEdges.map((e) => `<div><span class="cces-mono" style="color:var(--hust-red);">${CCES.escapeHtml(e.rel)}</span> → ${CCES.escapeHtml(e.target)}</div>`).join("")}
          ${inEdges.map((e) => `<div>${CCES.escapeHtml(e.source)} → <span class="cces-mono text-success">${CCES.escapeHtml(e.rel)}</span></div>`).join("")}
        </div>
      </div>`;

    document.getElementById("btn-explore-sub").addEventListener("click", () => {
      applyRootSubgraph(d.id);
    });
    document.getElementById("btn-copy-uri").addEventListener("click", () => {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(d.id).then(() => CCES.showToast("Đã sao chép URI thực thể.", "info"));
      }
    });
  }

  function renderCytoscape(nodesRaw, edgesRaw) {
    renderLegend(nodesRaw);
    const nodes = nodesRaw.map((n) => ({
      data: {
        id: n.id,
        label: n.label || CCES.localName(n.id),
        display_label: buildBusinessLabel(n),
        entity_type: n.entity_type || "Entity",
        is_primary: PRIMARY_SPINE_TYPES.has(n.entity_type),
        color: colorForType(n.entity_type),
        size: sizeForType(n.entity_type),
        properties: n.properties || {},
      },
    }));
    const edges = edgesRaw.map((e) => ({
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
      wheelSensitivity: 0.25,
      minZoom: 0.25,
      maxZoom: 3.0,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            label: "data(display_label)",
            color: "#262626",
            "font-family": "Be Vietnam Pro, sans-serif",
            "font-size": 12,
            "font-weight": 500,
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-wrap": "ellipsis",
            "text-max-width": 140,
            "text-background-color": "#FFFFFF",
            "text-background-opacity": 0.94,
            "text-background-padding": 3,
            "text-background-shape": "roundrectangle",
            "text-border-width": 0.5,
            "text-border-color": "#E2E6EA",
            width: "data(size)",
            height: "data(size)",
            "border-width": 2.5,
            "border-color": "#FFFFFF",
          },
        },
        {
          selector: "node[?is_primary]",
          style: {
            "font-size": 13,
            "font-weight": 600,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.8,
            "line-color": "#BFC5CC",
            "target-arrow-color": "#64748B",
            "target-arrow-shape": "triangle",
            "arrow-scale": 1.0,
            "curve-style": "bezier",
            label: "",
            "font-family": "Be Vietnam Pro, sans-serif",
            "font-size": 10.5,
            color: "#475569",
            "text-rotation": "autorotate",
            "text-background-color": "#FFFFFF",
            "text-background-opacity": 0.95,
            "text-background-padding": 2,
          },
        },
        {
          selector: "edge.show-label",
          style: { label: "data(label)" },
        },
        {
          selector: "node.highlighted",
          style: {
            "border-width": 3.5,
            "border-color": "#C8102E",
            "font-weight": 700,
            "font-size": 13.5,
            "z-index": 20,
          },
        },
        {
          selector: "node.selected-center",
          style: {
            "border-width": 5,
            "border-color": "#A40923",
            "font-size": 14,
            "z-index": 30,
          },
        },
        {
          selector: "edge.highlighted",
          style: {
            "line-color": "#C8102E",
            "target-arrow-color": "#C8102E",
            width: 2.8,
            label: "data(label)",
            color: "#A40923",
            "font-size": 11,
            "font-weight": 600,
            "z-index": 25,
          },
        },
        {
          selector: ".faded",
          style: { opacity: 0.28 },
        },
      ],
    });

    cy.on("zoom", updateEdgeLabelVisibility);

    cy.on("tap", "node", (evt) => {
      const node = evt.target;
      cy.elements().removeClass("highlighted selected-center faded");
      const hood = node.closedNeighborhood();
      cy.elements().not(hood).addClass("faded");
      hood.addClass("highlighted");
      node.addClass("selected-center");
      showNodeDetail(node);
      const total = cy.nodes().length;
      document.getElementById("graph-stats").textContent =
        `${baseStatsText} · Đang chọn & tô sáng ${hood.nodes().length}/${total} thực thể lân cận`;
      // Auto-focus & zoom onto the selected neighborhood
      setTimeout(() => {
        if (!cy) return;
        cy.fit(hood, 75);
        if (cy.zoom() > 1.35) {
          cy.zoom({ level: 1.35, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
        }
      }, 80);
    });

    cy.on("tap", (evt) => {
      if (evt.target === cy) {
        cy.elements().removeClass("highlighted selected-center faded");
        document.getElementById("graph-stats").textContent = baseStatsText;
      }
    });

    window._ccesCy = cy;
    const layoutSel = document.getElementById("graph-layout-select");
    runLayout(layoutSel.value || "cose");
  }

  function applyRootSubgraph(rootUri) {
    if (!fullGraphPayload) return;
    activeRootUri = rootUri || "";
    const resetFullBtn = document.getElementById("btn-reset-full-graph");
    resetFullBtn.classList.toggle("d-none", !activeRootUri);

    const md = fullGraphPayload.metadata || {};
    const totalN = (fullGraphPayload.nodes || []).length;
    const totalE = (fullGraphPayload.edges || []).length;
    const layoutSel = document.getElementById("graph-layout-select");

    if (activeRootUri) {
      const sub = extractTraceSubgraph(fullGraphPayload, activeRootUri);
      layoutSel.value = "layered";
      const rootNode = (fullGraphPayload.nodes || []).find((n) => n.id === activeRootUri);
      const rootLabel = rootNode ? buildBusinessLabel(rootNode) : CCES.localName(activeRootUri);
      baseStatsText = `Đồ thị con truy vết: ${sub.nodes.length}/${totalN} thực thể · ${sub.edges.length}/${totalE} quan hệ · ${md.version_id || "—"} (từ ${rootLabel})`;
      document.getElementById("graph-stats").textContent = baseStatsText;
      setDetailPanelOpen(false);
      renderCytoscape(sub.nodes, sub.edges);
    } else {
      layoutSel.value = "cose";
      baseStatsText = `Đồ thị tổng thể: ${totalN} thực thể · ${totalE} quan hệ · ${md.version_id || "—"}`;
      document.getElementById("graph-stats").textContent = baseStatsText;
      setDetailPanelOpen(false);
      renderCytoscape(fullGraphPayload.nodes || [], fullGraphPayload.edges || []);
    }
  }

  function applyFilters() {
    if (!cy) return;
    const q = (document.getElementById("graph-search").value || "").trim().toLowerCase();
    const typeFlt = document.getElementById("graph-type-filter").value;
    const clearBtn = document.getElementById("btn-clear-filter");
    if (clearBtn) clearBtn.classList.toggle("d-none", !q && !typeFlt);

    cy.elements().removeClass("highlighted selected-center faded");
    if (!q && !typeFlt) {
      document.getElementById("graph-stats").textContent = baseStatsText;
      cy.fit(undefined, 34);
      return;
    }

    const matched = cy.nodes().filter((n) => {
      const d = n.data();
      const okType = !typeFlt || d.entity_type === typeFlt;
      const okQ = !q
        || (d.display_label || "").toLowerCase().includes(q)
        || (d.label || "").toLowerCase().includes(q)
        || (d.id || "").toLowerCase().includes(q);
      return okType && okQ;
    });

    if (matched.length) {
      const hood = matched.closedNeighborhood();
      cy.elements().not(hood).addClass("faded");
      matched.addClass("highlighted");
      hood.edges().addClass("highlighted");
      cy.fit(hood, 64);
      if (cy.zoom() > 1.35) cy.zoom({ level: 1.35, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
      document.getElementById("graph-stats").textContent =
        `${baseStatsText} · Khớp lọc: ${matched.length}/${cy.nodes().length} thực thể`;
    } else {
      cy.elements().addClass("faded");
      document.getElementById("graph-stats").textContent =
        `${baseStatsText} · Khớp lọc: 0/${cy.nodes().length} thực thể`;
    }
  }

  async function loadGraph(calcId, rootUri) {
    activeCalcId = calcId;
    document.getElementById("graph-stats").textContent = "Đang tải đồ thị từ Backend...";
    try {
      const payload = await CCES.api(`/api/calculation-runs/${encodeURIComponent(calcId)}/graph/`);
      fullGraphPayload = payload;

      const warns = payload.warnings || [];
      document.getElementById("graph-warnings-slot").innerHTML = warns.length ? `
        <div class="cces-preview-alert py-2 px-3" style="font-size:12.5px;">
          <i class="bi bi-exclamation-triangle mt-1"></i>
          <div>${warns.map((w) => CCES.escapeHtml(w)).join("<br>")}</div>
        </div>` : "";

      const types = Array.from(new Set((payload.nodes || []).map((n) => n.entity_type))).sort();
      const tf = document.getElementById("graph-type-filter");
      tf.innerHTML = `<option value="">Tất cả loại thực thể (${types.length})</option>`
        + types.map((t) => `<option value="${CCES.escapeHtml(t)}">${CCES.escapeHtml(t)}</option>`).join("");

      if (!(payload.nodes || []).length) {
        if (cy) { cy.destroy(); cy = null; }
        renderLegend([]);
        document.getElementById("cy-canvas").innerHTML = `<div class="cces-empty-state pt-5"><i class="bi bi-diagram-3"></i><div>Đồ thị trống — phiên bản này chưa có thực thể nghiệp vụ nào (ví dụ Insufficient Data).</div></div>`;
        return;
      }
      applyRootSubgraph(rootUri || "");
    } catch (err) {
      CCES.showToast("Không thể tải đồ thị: " + err.message, "error");
    }
  }

  document.addEventListener("DOMContentLoaded", async () => {
    renderLegend([]);
    const layoutEl = document.getElementById("cces-graph-layout");
    const initialCalc = layoutEl ? layoutEl.getAttribute("data-initial-calc") : "";
    const initialRoot = layoutEl ? layoutEl.getAttribute("data-initial-root") : "";

    document.getElementById("btn-zoom-in").addEventListener("click", () => { if (cy) cy.zoom(cy.zoom() * 1.25); });
    document.getElementById("btn-zoom-out").addEventListener("click", () => { if (cy) cy.zoom(cy.zoom() * 0.8); });
    document.getElementById("btn-fit").addEventListener("click", () => { if (cy) cy.fit(undefined, 34); });
    document.getElementById("btn-reset-layout").addEventListener("click", () => runLayout(document.getElementById("graph-layout-select").value));
    document.getElementById("graph-layout-select").addEventListener("change", (e) => runLayout(e.target.value));
    document.getElementById("graph-search").addEventListener("input", applyFilters);
    document.getElementById("graph-type-filter").addEventListener("change", applyFilters);

    const clearBtn = document.getElementById("btn-clear-filter");
    if (clearBtn) {
      clearBtn.addEventListener("click", () => {
        document.getElementById("graph-search").value = "";
        document.getElementById("graph-type-filter").value = "";
        applyFilters();
      });
    }
    document.getElementById("btn-reset-full-graph").addEventListener("click", () => applyRootSubgraph(""));

    const toggleBtn = document.getElementById("btn-toggle-detail-panel");
    if (toggleBtn && layoutEl) {
      toggleBtn.addEventListener("click", () => setDetailPanelOpen(layoutEl.classList.contains("panel-collapsed")));
    }
    const closeBtn = document.getElementById("btn-close-detail-panel");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => setDetailPanelOpen(false));
    }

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
