"""Render reviewed JSON results as Markdown and a LaTeX table; never edit the paper."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'result/baselines_reviewed'
NAMES = {'keyword': 'Keyword-Based', 'tfidf_svm': 'TF-IDF+SVM',
         'llm_direct': 'LLM-Direct', 'phobert_svm': 'PhoBERT+SVM', 'viecce': 'VieCCE'}


def main():
    report = json.loads((OUT / 'results.json').read_text(encoding='utf-8'))
    md = ['# Model comparison', '',
          'Generated from `result/baselines_reviewed/results.json`. Do not edit scores by hand.',
          f"Run timestamp (UTC): {report['created_utc']}",
          f"Dataset: {report['n']} provisions; {report['positive']} reference-positive provisions.",
          'Cost classes: ' + ', '.join(report['classes']) + '.', '',
          '| Method | Bin. F1 | Type EM | Type macro-F1 | E2E EM | E2E macro-F1 |',
          '|---|---:|---:|---:|---:|---:|']
    rows = []
    for name, label in NAMES.items():
        m = report['methods'][name]
        values = [m['binary']['binary_f1'], m['type']['exact_match'], m['type']['macro_f1'],
                  m['e2e']['exact_match'], m['e2e']['macro_f1']]
        formatted = [f'{value:.2f}' for value in values]
        md.append('| ' + label + ' | ' + ' | '.join(formatted) + ' |')
        rows.append(label + ' & ' + ' & '.join(formatted) + r' \\')
    md += ['', 'All scores are percentages. Type scores use reference-positive provisions; E2E uses all provisions.',
           'Exact Match requires an identical label set. Macro-F1 is the unweighted mean over the three cost classes.',
           'A negative binary prediction gives an empty E2E label set. E2E measures classification, not monetary accuracy.',
           '', '## Protocol', '',
           'Binary SVM: five stratified folds, seed 42. Type SVM: two folds stratified by FeeCost presence.',
           'E2E SVM stages share the outer five-fold split; type classifiers use positive training records only.',
           'Scores use pooled out-of-fold predictions. TF-IDF is fitted inside each training fold; PhoBERT is frozen.',
           'LLM-Direct uses zero-shot requests or their exact request cache. VieCCE is scored from saved extraction and KG outputs.',
           '', '## Binary scores', '',
           '| Method | Accuracy | Precision | Recall | F1 |', '|---|---:|---:|---:|---:|']
    for name, label in NAMES.items():
        b = report['methods'][name]['binary']
        md.append('| ' + label + ' | ' + ' | '.join(f"{b['binary_'+key]:.2f}" for key in ['accuracy','precision','recall','f1']) + ' |')
    md += ['', '## Per-class scores', '',
           '| Method | Task | Class | Support | Precision | Recall | F1 |', '|---|---|---|---:|---:|---:|---:|']
    for name, label in NAMES.items():
        for task in ['type', 'e2e']:
            for cls, m in report['methods'][name][task]['per_class'].items():
                md.append(f"| {label} | {task} | {cls} | {m['support']} | {m['precision']:.2f} | {m['recall']:.2f} | {m['f1']:.2f} |")
    md += ['', '## Confidence intervals', '', report['bootstrap'], '',
           '| Method | Metric | 95% interval |', '|---|---|---|']
    for name, label in NAMES.items():
        for metric, (lo, hi) in report['methods'][name]['ci95'].items():
            md.append(f'| {label} | {metric} | [{lo:.2f}, {hi:.2f}] |')
    md += ['', '## Document-held-out sensitivity check', '',
           'Train on two documents and test on the third; pooled predictions. This is separate from the main table.', '',
           '| Method | Binary F1 | E2E macro-F1 |', '|---|---:|---:|']
    for name, m in report.get('leave_one_document_out_supervised', {}).items():
        md.append(f"| {NAMES[name]} | {m['binary_f1']:.2f} | {m['macro_f1']:.2f} |")
    md += ['', '## Limitations', ''] + ['- ' + line for line in report['limitations']]
    md += ['', 'This report describes the recorded run. Rerun the evaluator after changing inputs; rendering alone does not recompute scores.']
    (ROOT / 'result/Model_Comparison.md').write_text('\n'.join(md)+'\n', encoding='utf-8')
    tex = r'''% Generated table only; not a standalone document. Do not edit scores by hand.
\begin{table}[t]
\centering
\caption{Baseline results (\%). EM: Exact Match; E2E: end-to-end. Type F1 and E2E F1 are macro-F1 over three cost classes.}
\label{tab:model-comparison}
\scriptsize
\setlength{\tabcolsep}{2pt}
\resizebox{\textwidth}{!}{%
\begin{tabular}{@{}lccccc@{}}
\hline
Method & Bin. F1 & Type EM & Type F1 & E2E EM & E2E F1 \\
\hline
''' + '\n'.join(rows) + '\n' + r'''\hline
\end{tabular}%
}
\end{table}
'''
    (OUT / 'baseline_section.tex').write_text(tex, encoding='utf-8')
    print('Generated Model_Comparison.md and baseline_section.tex from reviewed results. Paper unchanged.')


if __name__ == '__main__':
    main()
