"""Controlled ablation on frozen extraction; writes only result/ablation_trial.

Runs the original reasoner in isolated processes, with and without its
document-to-administrative-obligation rule. Also replaces reasoning with
equivalent Python mappings. No LLM requests or changes to production graphs.
"""
import argparse
import ast
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'result/ablation_trial'
ADMIN = {'ReportingAction', 'FilingAction', 'RegistrationAction',
         'DisclosureAction', 'RecordKeepingAction', 'PermitApplicationAction',
         'InspectionAction', 'TrainingAction'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def worker(variant):
    path = ROOT / 'src/core/step4_labeling.py'
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    if variant == 'without_document_rule':
        class RemoveDocumentRule(ast.NodeTransformer):
            count = 0

            def visit_Assign(self, node):
                if any(isinstance(t, ast.Name) and t.id == 'r_teacher_doc' for t in node.targets):
                    self.count += 1
                    return None
                return self.generic_visit(node)

            def visit_Expr(self, node):
                if any(isinstance(n, ast.Name) and n.id == 'r_teacher_doc' for n in ast.walk(node)):
                    self.count += 1
                    return None
                return self.generic_visit(node)
        remover = RemoveDocumentRule()
        tree = remover.visit(tree)
        assert remover.count == 2, 'Source changed: document rule must be reviewed'
        ast.fix_missing_locations(tree)
    namespace = {'__file__': str(path), '__name__': 'ablation_worker'}
    exec(compile(tree, str(path), 'exec'), namespace)
    namespace['OUTPUT_OWL'] = OUT / (variant + '.owl')
    namespace['calculate_accuracy'] = lambda onto: None
    namespace['run_labeling']()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', choices=['full_rules', 'without_document_rule'])
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.worker:
        worker(args.worker)
        return
    import numpy as np
    import run_reviewed_baselines as ev
    inputs = [ROOT / p for p in ['data/input/dataset.xlsx',
              'data/output/ontology_data.json', 'data/output/evaluation_data.json',
              'data/output/step3_raw_kg.owl', 'data/output/step4_labeled_kg.owl',
              'data/output/step5_stored_kg.owl', 'data/output/step6_calculated_kg.owl',
              'src/core/step4_labeling.py', 'src/baselines/run_reviewed_baselines.py']]
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in inputs}
    for variant in ['full_rules', 'without_document_rule']:
        with (OUT / (variant + '.log')).open('w', encoding='utf-8') as log:
            subprocess.run([sys.executable, '-X', 'utf8', str(Path(__file__).resolve()),
                            '--worker', variant], cwd=ROOT, stdout=log,
                           stderr=subprocess.STDOUT, check=True)
    records = ev.dataset()
    b = np.array([int(r['binary']) for r in records])
    y = np.array([[int(c in r['labels']) for c in ev.CLASSES] for r in records])
    positive = b.astype(bool)
    pb, saved = ev.frozen_viecce(records)
    def from_graph(path):
        nodes = ev.xml_nodes(path)
        index = {}
        for name, props in nodes.items():
            if 'Procedure' not in props.get('type', []):
                continue
            parts = name.removeprefix('Obl_').split('_')
            key = ev.key('_'.join(parts[:-4]), '.'.join(parts[-4:]))
            assert key not in index
            index[key] = {t for c in props.get('hasCostComponent', [])
                          for t in nodes[c].get('type', [])}
        return np.array([[int(c in index.get(ev.key(r['doc'], r['prov']), set()))
                          for c in ev.CLASSES] for r in records]) * pb[:, None]
    extraction = json.loads((ROOT / 'data/output/ontology_data.json').read_text(encoding='utf-8'))
    index = {ev.key(r['document_id'], r['provision_id']): r for r in extraction}
    assert len(index) == len(extraction) == len(records)
    direct = []
    for i, r in enumerate(records):
        x = index[ev.key(r['doc'], r['prov'])]
        assert isinstance(x['is_compliance_cost'], bool)
        assert int(x['is_compliance_cost']) == pb[i]
        actions = {a.get('standard') for a in x.get('actions', [])}
        direct.append([int(bool(actions & ADMIN) or bool(x.get('document'))),
                       int('InvestmentAction' in actions), int('FeePaymentAction' in actions)])
    direct = np.array(direct) * pb[:, None]
    variants = {'Full ontology/SWRL (rerun)': from_graph(OUT / 'full_rules.owl'),
                'Without document rule': from_graph(OUT / 'without_document_rule.owl'),
                'Direct Python mapping (actions + documents)': direct}
    assert np.array_equal(variants['Full ontology/SWRL (rerun)'], saved), 'Full rerun differs from saved graph'
    report = {'classes': ev.CLASSES, 'n': len(records), 'gold_positive': int(b.sum()),
              'input_sha256': hashes, 'binary_predictions_fixed': True,
              'fresh_llm_calls': 0, 'variants': {}}
    table = ['| Configuration | Binary F1 | Type EM | Type macro-F1 | E2E EM | E2E macro-F1 |',
             '|---|---:|---:|---:|---:|---:|']
    differences = []
    for name, pred in variants.items():
        full = ev.metrics(b, pb, y, pred)
        typ = ev.metrics(b[positive], pb[positive], y[positive], pred[positive])
        changed = np.flatnonzero(np.any(pred != saved, axis=1))
        report['variants'][name] = {'type': typ, 'e2e': full, 'changed_records': len(changed)}
        table.append('| ' + name + ' | ' + ' | '.join(f'{x:.2f}' for x in
                     [full['binary_f1'], typ['exact_match'], typ['macro_f1'],
                      full['exact_match'], full['macro_f1']]) + ' |')
        for i in changed:
            differences.append({'variant': name, 'document': records[i]['doc'],
                                'provision': records[i]['prov'], 'gold': records[i]['labels'],
                                'full': [c for j,c in enumerate(ev.CLASSES) if saved[i,j]],
                                'ablated': [c for j,c in enumerate(ev.CLASSES) if pred[i,j]]})
    assert all(sha(p) == hashes[str(p.relative_to(ROOT))] for p in inputs), 'Input modified'
    report['differences'] = differences
    (OUT / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    with (OUT / 'predictions.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['document', 'provision', 'gold_binary', 'pred_binary', 'gold_types'] + list(variants))
        for i,r in enumerate(records):
            writer.writerow([r['doc'],r['prov'],b[i],pb[i],'|'.join(r['labels'])] +
                            ['|'.join(c for j,c in enumerate(ev.CLASSES) if pred[i,j]) for pred in variants.values()])
    text = '\n'.join(table)
    notes = '''# Controlled ablation trial

Frozen extraction and binary predictions, identical records, three evaluated classes.
Type: 84 gold-positive records; E2E: all 179. Macro-F1 uses equal class weights.
The original HermiT rule pipeline was rerun in separate processes, once unchanged
and once removing ONLY the usesDocument -> AdministrativeObligation rule.
The full rerun must match the saved graph. Raw inputs and production graphs are
verified unchanged. No LLM API requests, retraining, or prompt tuning were done.

The Python mapping reproduces action/document label rules without OWL or SWRL.
This is an implementation substitution, not removal of domain knowledge. It does
not measure extraction's causal contribution or prove KG/SWRL increases accuracy.
The monetary stage and provenance quality are not evaluated by these scores.
The LLM-direct baseline uses different prompts/task definitions and is not a
controlled ablation of this extraction output. Do not attribute its score gap
solely to ontology or structured extraction. Predictions may reflect corpus-based
development. The trial is descriptive and does not establish generalization.

'''
    (OUT / 'README.md').write_text(notes + text + '\n', encoding='utf-8')
    print(text)
    print('Changed records:', json.dumps({k:v['changed_records'] for k,v in report['variants'].items()}))


if __name__ == '__main__':
    main()
