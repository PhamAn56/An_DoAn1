# AGENTS.md — CCES Repository Working Rules

## 1. Project Identity & Repository Safety
- **Project:** Compliance Cost Estimation System (CCES) — Đồ án 1, Hệ thống thông tin quản lý, Đại học Bách khoa Hà Nội.
- **Project owner:** Phạm Thùy An (`PhamAn56`).
- **Official development repository:** `https://github.com/PhamAn56/An_DoAn1` (branch `main`).
- **Reference upstream repository (READ-ONLY):** `https://github.com/CygnuS2610/Doan_1` (branch `main`, baseline commit `a4849ac476a8fb05737529daacae94b085c606b2`). Never modify, delete, or push to the upstream VieCCE repository.
- **Preflight check before any edit:** Run inside the CCES Git root:
  - `git rev-parse --show-toplevel`
  - `git remote -v`
  - `git remote get-url --push origin`
  - `git branch --show-current`
  - `git status --short`
  - `git log -1 --oneline`
  Verify `origin` (if configured) points **strictly** to `PhamAn56/An_DoAn1` (HTTPS or SSH) for both fetch and push. Stop and report immediately if any remote points to `CygnuS2610/Doan_1` or an unknown repository.
- **Git & GitHub restrictions:**
  - Never auto-commit or auto-push without explicit user confirmation.
  - Never push to `CygnuS2610/Doan_1`.
  - Never change Git configuration, create/modify remotes, create repos/forks/PRs, or change GitHub settings without explicit user approval.
  - Never force push, rewrite Git history, delete `.git`, or run destructive commands (`git clean -fd`, `git reset --hard`).
  - Always preserve uncommitted user changes, `LICENSE`, and VieCCE attribution.

## 2. Data, Security & Provenance
- **Official CCES dataset:** `Legal_Compliance_Dataset_v2(3).xlsx` (local path: `data/input/Legal_Compliance_Dataset_v2.xlsx`, SHA-256: `00666de1721c65d73892851f0dc1da8c2bbd0e851ff3995ed840d2a05e0cf51b`, versions `V1_ND135`, `V2_ND58_PRE`, `V3_ND58_POST243`). Never modify source workbooks, and do NOT publish/commit the workbook to GitHub without explicit confirmation of data publication rights.
- **Legacy VieCCE reference (`LEGACY_REFERENCE`):** Stored under `legacy/viecce_reference/` (`data/`, `result/`, `docs/`). Never present legacy VieCCE datasets, costs, or baseline scores as CCES experimental results.
- **Inherited source (`INHERITED_SOURCE`):** `src/`, `run_all.*`, `demo_*.py` — pending adaptation in Task 09–12.
- Never store API keys, access tokens, passwords, private keys, or `.env` files in `AGENTS.md`, source code, docs, or Git history. Never print secret values in logs or reports.
- Do not hard-code machine-specific absolute workspace paths as mandatory runtime requirements.

## 3. Research Scope & Non-Goals
- **Architecture:** Python/Django + SQLite (`DS-APP`), OWL/RDF Shared KG (`DS-KG`) via RDFLib/Owlready2/SPARQL/SWRL, External LLM API, and HTML/CSS/JS/Bootstrap/Chart.js/Cytoscape.js frontend.
- **BPM scope:** BPM models CCES information system business processes only.
- **Out of scope (do NOT implement):**
  - Legal Change-aware BPM
  - Legal Change Detection
  - Automated BPM Generation
  - Selective Cost Recalculation
  - BPM Execution Engine
  - Business Process Simulation
  - Process Mining
  - Enterprise Compliance Checking

## 4. Ontology & Engineering Guardrails
- **Production TBox:** `ontology/cces_tbox_v1/generated/cces_tbox.owl` (`https://example.org/cces/ontology`, namespace `https://example.org/cces/ontology#`, schema version `1.0.0`).
- Keep **49 Classes** (do NOT add `LegalVersion`, `AnalysisRun`, `CalculationRun`, or BPM classes), **16 Object Properties**, **46 Data Properties** (retaining `extractionRunId` vs `analysisRunId`, and `extractionDecision` vs `isImpactful`), and 5-way `CostComponent` disjointness.
- Distinguish legal states via `versionId` and never aggregate costs across mutually replacing legal versions.
- Manage `AnalysisRun`, `KnowledgeRevision`, `ParameterConfiguration`, `ParameterValue`, and `CalculationRun` in SQLite; store obligations, `CostComponent`, `CostEstimate`, and legal evidence in KG.
- Never use Ground Truth labels as SWRL inputs; never default missing parameters to `0` or `1`; never treat `UNRESOLVED` as `No Cost`; never fabricate official fee values to trigger SWRL.
- Never load `inherited_schema_rules_archive.owl` and `cces_tbox.owl` into the same Owlready2 World.
- Never substitute Python rule-matching for actual OWL/SWRL Reasoner (Pellet) validation; never alter expected test results, remove disjointness, or pre-assert inferred types to pass tests.

## 5. General Working Principles
- Prefer minimal virtual environments inside CCES (do not install heavy ML/baseline packages like `torch`, `transformers`, `pyvi` unless explicitly required; keep `owlready2==0.47` when running under OpenJDK 11).
- Do not modify system-wide Python or Java installations without approval.
- Do not call LLM APIs or run legacy `run_all.py` unless explicitly requested.
- **Official Task Workflow:** `Implementation → Testing → Security Check → Commit & Push → Review → Acceptance`.
- **Versioning & Artifacts:** Use GitHub (`PhamAn56/An_DoAn1`) for source code and approved deliverables; keep unapproved experimental outputs/datasets local in `.gitignore`'d paths (`tmp/`, `data/input/Legal_Compliance_Dataset_v2.xlsx`). From Task 12 onward, do **NOT** create Acceptance ZIP files automatically unless explicitly requested by the user.
- Clearly distinguish verified facts, technical observations, and recommendations. Stop at task review gates and wait for explicit user approval before advancing to the next task.
