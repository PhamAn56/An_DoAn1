"""Independently check saved fold coverage, labels, and reported point scores."""
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'result/baselines_reviewed'


def main():
    result=json.loads((OUT/'results.json').read_text(encoding='utf-8'))
    folds=json.loads((OUT/'folds.json').read_text(encoding='utf-8'))
    rows=list(csv.DictReader((OUT/'predictions.csv').open(encoding='utf-8-sig')))
    classes=result['classes']
    b=np.array([int(r['gt_binary']) for r in rows])
    def matrix(column):
        return np.array([[int(c in r[column].split('|')) for c in classes] for r in rows])
    y=matrix('gt_types'); pos=np.flatnonzero(b)
    assert len(rows)==179 and b.sum()==84 and len({(r['document_id'],r['provision_id']) for r in rows})==179
    for group,universe in [('outer',set(range(179))),('type',set(pos))]:
        test=[]
        for fold in folds[group]:
            tr,te=set(fold['train']),set(fold['test'])
            assert not tr&te and tr|te==universe
            test.extend(te)
            assert y[list(tr)].sum(0).tolist()==fold['train_support']
            assert y[list(te)].sum(0).tolist()==fold['test_support']
            if group=='type':
                assert fold['train_support'][2]==fold['test_support'][2]==1
        assert len(test)==len(universe) and set(test)==universe
    for method,m in result['methods'].items():
        p=np.array([int(r[method+'_binary']) for r in rows]); pt=matrix(method+'_type'); pe=matrix(method+'_e2e')
        assert not pe[p==0].any(), method
        assert abs(100*f1_score(b,p)-m['binary']['binary_f1'])<1e-9
        for section,truth,pred in [('type',y[pos],pt[pos]),('e2e',y,pe)]:
            assert abs(100*f1_score(truth,pred,average='macro',zero_division=0)-m[section]['macro_f1'])<1e-9
            assert abs(100*accuracy_score(truth,pred)-m[section]['exact_match'])<1e-9
    cache=json.loads((OUT/'llm_zero_shot_responses.json').read_text(encoding='utf-8'))
    for h, entry in cache.items():
        assert hashlib.sha256(json.dumps(entry['request'],ensure_ascii=False,sort_keys=True).encode()).hexdigest()==h
    # Old prompt/model variants may coexist in the cache. Check the active requests,
    # not an assumed total cache size, and compare their predictions with the CSV.
    from run_reviewed_baselines import dataset, llm_predictions
    records = dataset()
    assert [(r['doc'], r['prov']) for r in records] == [(r['document_id'], r['provision_id']) for r in rows]
    assert np.array_equal(b, [int(r['binary']) for r in records])
    assert np.array_equal(y, [[int(c in r['labels']) for c in classes] for r in records])
    lb, lt, le = llm_predictions(records, False, result['model_requested'])
    assert np.array_equal(lb, [int(r['llm_direct_binary']) for r in rows])
    assert np.array_equal(lt, matrix('llm_direct_type'))
    assert np.array_equal(le, matrix('llm_direct_e2e'))
    print('PASS: records, reference labels, folds, E2E gating, point scores and active cached LLM predictions.')


if __name__=='__main__':
    main()
