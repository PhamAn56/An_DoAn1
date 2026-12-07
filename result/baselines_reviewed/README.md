# Reviewed baseline experiment

Supervised models were refitted. The 358 zero-shot API responses were replayed from the reviewed request cache; VieCCE was rescored from the current saved outputs.
No ablation table is included. The results are not a claim of performance on an untouched external test set.

| Method | Binary F1 | Type EM | Type macro-F1 | E2E EM | E2E macro-F1 |
|---|---:|---:|---:|---:|---:|
| Keyword-Based | 68.06 | 59.52 | 51.19 | 56.42 | 34.98 |
| TF-IDF+SVM | 84.02 | 83.33 | 45.92 | 79.33 | 41.01 |
| LLM-Direct | 87.25 | 64.29 | 65.31 | 82.68 | 72.38 |
| PhoBERT+SVM | 82.76 | 82.14 | 47.76 | 75.42 | 46.18 |
| VieCCE | 89.73 | 89.29 | 92.49 | 84.92 | 73.63 |

## Confidence intervals

Ordinary paired bootstrap, 2,000 resamples; intervals are conditional on fixed predictions. Absent-class F1 is zero.
| Method | Binary F1 CI | Type macro-F1 CI | E2E macro-F1 CI |
|---|---|---|---|
| Keyword-Based | [60.34, 75.26] | [37.79, 64.31] | [23.69, 46.24] |
| TF-IDF+SVM | [77.55, 89.29] | [35.59, 54.52] | [31.88, 49.35] |
| LLM-Direct | [81.08, 92.72] | [45.60, 83.87] | [43.44, 87.81] |
| PhoBERT+SVM | [76.25, 88.37] | [37.44, 55.43] | [37.45, 52.68] |
| VieCCE | [84.85, 94.12] | [56.61, 96.66] | [48.84, 87.73] |

## Per-class results

| Method | Task | Class | Support | Precision | Recall | F1 |
|---|---|---|---:|---:|---:|---:|
| Keyword-Based | type | AdministrativeCost | 77 | 96.67 | 75.32 | 84.67 |
| Keyword-Based | type | InvestmentCost | 15 | 46.67 | 46.67 | 46.67 |
| Keyword-Based | type | FeeCost | 2 | 14.29 | 50.00 | 22.22 |
| Keyword-Based | e2e | AdministrativeCost | 77 | 59.79 | 75.32 | 66.67 |
| Keyword-Based | e2e | InvestmentCost | 15 | 30.00 | 20.00 | 24.00 |
| Keyword-Based | e2e | FeeCost | 2 | 8.33 | 50.00 | 14.29 |
| TF-IDF+SVM | type | AdministrativeCost | 77 | 91.67 | 100.00 | 95.65 |
| TF-IDF+SVM | type | InvestmentCost | 15 | 100.00 | 26.67 | 42.11 |
| TF-IDF+SVM | type | FeeCost | 2 | 0.00 | 0.00 | 0.00 |
| TF-IDF+SVM | e2e | AdministrativeCost | 77 | 80.49 | 85.71 | 83.02 |
| TF-IDF+SVM | e2e | InvestmentCost | 15 | 50.00 | 33.33 | 40.00 |
| TF-IDF+SVM | e2e | FeeCost | 2 | 0.00 | 0.00 | 0.00 |
| LLM-Direct | type | AdministrativeCost | 77 | 98.15 | 68.83 | 80.92 |
| LLM-Direct | type | InvestmentCost | 15 | 100.00 | 60.00 | 75.00 |
| LLM-Direct | type | FeeCost | 2 | 33.33 | 50.00 | 40.00 |
| LLM-Direct | e2e | AdministrativeCost | 77 | 98.15 | 68.83 | 80.92 |
| LLM-Direct | e2e | InvestmentCost | 15 | 100.00 | 53.33 | 69.57 |
| LLM-Direct | e2e | FeeCost | 2 | 100.00 | 50.00 | 66.67 |
| PhoBERT+SVM | type | AdministrativeCost | 77 | 91.67 | 100.00 | 95.65 |
| PhoBERT+SVM | type | InvestmentCost | 15 | 83.33 | 33.33 | 47.62 |
| PhoBERT+SVM | type | FeeCost | 2 | 0.00 | 0.00 | 0.00 |
| PhoBERT+SVM | e2e | AdministrativeCost | 77 | 74.42 | 83.12 | 78.53 |
| PhoBERT+SVM | e2e | InvestmentCost | 15 | 60.00 | 60.00 | 60.00 |
| PhoBERT+SVM | e2e | FeeCost | 2 | 0.00 | 0.00 | 0.00 |
| VieCCE | type | AdministrativeCost | 77 | 100.00 | 97.40 | 98.68 |
| VieCCE | type | InvestmentCost | 15 | 72.22 | 86.67 | 78.79 |
| VieCCE | type | FeeCost | 2 | 100.00 | 100.00 | 100.00 |
| VieCCE | e2e | AdministrativeCost | 77 | 90.36 | 97.40 | 93.75 |
| VieCCE | e2e | InvestmentCost | 15 | 46.43 | 86.67 | 60.47 |
| VieCCE | e2e | FeeCost | 2 | 50.00 | 100.00 | 66.67 |

## Document-held-out sensitivity check

SVMs were also trained on two documents and tested on the third, pooled over all three documents. This is supplemental and uses the same fixed hyperparameters.
| Method | Binary F1 | E2E macro-F1 |
|---|---:|---:|
| TF-IDF+SVM | 49.60 | 25.78 |
| PhoBERT+SVM | 79.04 | 36.45 |

## Interpretation and reproducibility

- The four baselines cover keyword rules, lexical supervised learning, pretrained Vietnamese representations, and direct LLM labeling.
- The main run uses two cost-type folds stratified on FeeCost presence; it does not claim iterative multilabel stratification.
- Operational labels follow the existing implementation: government duties and mandatory training are included, and FeeCost includes taxes/electricity payments. This broad FeeCost definition needs to be stated consistently in the paper; changing it requires reannotation and rerunning all methods.
- The requested API alias was deepseek-chat; the service returned deepseek-flash. Both are recorded in the cache. The historical extraction model behind the frozen VieCCE outputs is not verified.
- A fixed model encoder is loaded locally and run in eval mode. The supervised classifier sees training labels only. Documents can occur in multiple random folds, so cross-document results are also reported separately.
- The output paper text does not claim that the corpus was never used to develop VieCCE prompts or rules, or that ontology alone caused a score increase.
- Old audited JSON files and the production KG were not overwritten. A separate read-only traceability audit checks the current saved graph and its monetary total.

Commands (PowerShell, project directory):

```powershell
.\.venv\Scripts\python.exe -X utf8 -u src\baselines\run_reviewed_baselines.py --allow-api
.\.venv\Scripts\python.exe -X utf8 src\baselines\validate_reviewed_results.py
```

After the first run, omit --allow-api to require cache-only LLM replay. SVMs and PhoBERT embeddings are recomputed. API prompt/config/text changes invalidate the request cache.
The legacy run_all.py still calls run_baselines.py. Use the explicit reviewed command above for the revised evaluation; do not substitute results from the legacy report.
Files: results.json, predictions.csv, folds.json, prompts.json, llm_zero_shot_responses.json, phobert_metadata.json, baseline_section.tex.
