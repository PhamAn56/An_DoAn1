# AGENTS.md — CCES Repository Working Rules

## 1. Repository Safety (Mandatory — Highest Priority)
- **Reference repository (READ-ONLY):** `D:\Đồ án 1\REPO CCES\VieCCE_Original` (cloned from `https://github.com/CygnuS2610/Doan_1`, branch `main`, commit `a4849ac476a8fb05737529daacae94b085c606b2`). Never modify, delete, or commit anything in `VieCCE_Original`.
- **Active development repository:** `D:\Đồ án 1\REPO CCES\CCES` (independent local Git repository, baseline commit `9a37478`, no remote configured).
- **Preflight check before any edit:** Always verify `git rev-parse --show-toplevel`, `git remote -v`, `git status --short`, and `git log -1 --oneline` inside `CCES`. Stop and report if Git root is not `CCES` or if any unexpected remote exists.
- **Git & GitHub restrictions:**
  - Never push to any GitHub repository or URL.
  - Never create, modify, or delete Git remotes or Git configuration without explicit user approval.
  - Never create GitHub repos, forks, PRs, or run write operations via GitHub API / `gh`.
  - Never force push, reset/rewrite Git history, delete `.git`, or auto-commit without explicit user request.
  - Preserve `LICENSE` and upstream VieCCE attribution at all times.
  - Preserve any uncommitted user changes.

## 2. Data & Source Preservation
- **Official dataset:** `Legal_Compliance_Dataset_v2(3).xlsx` (SHA-256: `00666de1721c65d73892851f0dc1da8c2bbd0e851ff3995ed840d2a05e0cf51b`). Never modify source workbooks or reference PDFs/OWLs.
- Never use experimental results or cost figures from the legacy VieCCE dataset as CCES results.
- Never store API keys, tokens, passwords, or credentials in `AGENTS.md`, source files, or Git history.

## 3. Research Scope & Non-Goals
- **Project:** Compliance Cost Estimation System (CCES) — Web Application prototype (Django/Python + SQLite + RDFLib/Owlready2/SPARQL/SWRL + HTML/CSS/JS/Bootstrap/Chart.js/Cytoscape.js) inheriting VieCCE core methodology.
- **BPM scope:** BPM is strictly for modeling CCES information system business workflows.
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
- Keep 49 Ontology Classes; do NOT add `LegalVersion`, `AnalysisRun`, `CalculationRun`, or BPM classes to OWL.
- Distinguish legal versions via `versionId`; manage runs, immutable revisions, and parameter snapshots in SQLite (`DS-APP`), while KG (`DS-KG`) stores obligations, `CostComponent`, `CostEstimate`, and legal evidence.
- Never use Ground Truth labels as SWRL classification inputs.
- Never default missing cost parameters to `0` or `1`; missing values remain `NULL` / `Unknown`.
- Never treat missing classification evidence as `No Cost` (mark `UNRESOLVED` in diagnostics).
- Never fabricate official fee values to trigger SWRL rules.
- Never load archive ontology (`inherited_schema_rules_archive.owl`) and experimental ontology (`cces_tbox_experimental.owl`) into the same Owlready2 World.
- Never substitute Python rule-matching for actual OWL/SWRL Reasoner (Pellet) validation.
- Never alter expected test results, remove disjointness, or pre-assert inferred types to force tests to pass.

## 5. General Working Principles
- Prefer minimal virtual environments inside `CCES` (do not install heavy ML/baseline packages like `torch`, `transformers`, `pyvi` unless explicitly required).
- Do not modify system-wide Python or Java installations without approval.
- Do not call LLM APIs or run full legacy `run_all.py` during ontology validation tasks.
- Clearly distinguish verified facts, technical observations, and recommendations. Report `BLOCKED` honestly when blocked.
- Stop at phase/task review gates and wait for explicit user approval before advancing to the next task.
