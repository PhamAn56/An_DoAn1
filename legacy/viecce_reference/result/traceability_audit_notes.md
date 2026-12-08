# Traceability audit

The audit reads the existing `step6_calculated_kg.owl` and
`affected_entities.json`; it does not run or modify the production pipeline.
Input SHA-256 hashes and per-record checks are stored in `traceability_audit.json`.

| Check | Result | Meaning |
|---|---:|---|
| Structural completeness | 98/101 (97.03%) | Three procedures lack subject links; the other required links and source identifiers exist for all 101 |
| Action-parameter coverage | 171/171 | Each action has an explicitly typed action class with a matching parameter record linked to its estimate |
| Formula text present | 101/101 | Calculation formula is stored; this alone is not proof of correctness |
| Arithmetic reproducibility | 101/101 | Independent Decimal calculation matches saved amount within 1 VND, using graph parameters plus external population configuration |

The denominator is 101 generated estimates, not the 84 ground-truth positive
provisions or all 179 input provisions. The audit does not assess omitted
obligations, erroneous extractions, legal interpretation, double counting,
annualization assumptions, or the empirical validity of parameter values.
Structural checks are evidence of coverage, not evidence that the links are legally correct.

The current graph totals **3,874,709,920,000 VND**. The manuscript has been
updated to approximately **3,874.71 billion VND** using this snapshot.
The three procedures without subjects use the calculator's default population
of one: `Obl_21_2020_TT_BCT_1_11_3_0`, `Obl_21_2020_TT_BCT_1_8_1_0`,
and `Obl_QD_13_2020_TTg_3_9_1_0`. Reproducing their amounts does not repair
the missing subject information. The original graph was restored after reverting the self-managed service-cost scenario.

Population counts are read from an external JSON file. The graph contains a
human-readable calculation trace, but this audit does not establish a fully
self-contained, versioned population-parameter provenance chain inside the KG.
Independent human review of source-link correctness remains outstanding.

The existing `compute_traceability_metrics` in the report generator checks
link presence and action-parameter names; it does not independently recompute
amounts or validate legal evidence. The new audit adds identifier checks,
resolvable endpoints, reproducibility checks, input hashes and per-record results.

LaTeX insertion: `traceability_evaluation.tex`, after the case study and before
the limitations paragraph. The active manuscript in `CSoNet_2026_Huy__Copy_ (1)`
now contains these same counts. This audit was rerun on 2026-09-28.
