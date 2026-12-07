"""Canonical three-class baseline evaluation. Replaces result/baselines_reviewed outputs.

SVMs are re-fitted; PhoBERT embeddings are generated in eval mode from local
weights. LLM requests are cached by the complete request specification.
VieCCE's existing predictions are frozen inputs, NOT fresh held-out predictions.
Run with --allow-api to populate missing zero-shot responses.
"""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import openpyxl
from pyvi import ViTokenizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix
from sklearn.model_selection import StratifiedKFold, LeaveOneGroupOut
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'result/baselines_reviewed'
CLASSES = ['AdministrativeCost', 'InvestmentCost', 'FeeCost']
SEED = 42
BINARY_PROMPT = """You are a legal compliance expert. Given a Vietnamese legal provision, classify whether it imposes a compliance cost burden on businesses.
A provision imposes a compliance cost if it requires businesses to perform specific tasks, investments, or pay fees/charges to comply with the regulation.

Definitions of compliance tasks/burdens:
- Administrative obligations: preparing or submitting reports, dossiers, registrations, keeping records, disclosure of information, undergoing inspections.
- Investment obligations: purchasing safety equipment, installing machinery, training staff, modifying physical infrastructure.
- Fee/charge obligations: paying licensing fees, custom duties, official charges.

Return only a JSON object: {"is_compliance_cost": true} or {"is_compliance_cost": false}. Do not include any other text, explanations, or code block backticks."""

TYPE_PROMPT = """You are a legal compliance expert. Given a Vietnamese legal provision that is known to impose compliance costs, classify the types of compliance costs it imposes on businesses.
Choose one or more categories from:
- AdministrativeCost: Administrative obligations like preparing or submitting reports, dossiers, registrations, keeping records, disclosure of information, undergoing inspections, or obtaining licensing approvals/permits.
- InvestmentCost: Capital investment obligations like purchasing/installing machinery/equipment, constructing facilities, modifying physical infrastructure, or training staff.
- FeeCost: Paying licensing fees, official charges, custom duties, or official tax/payment obligations.

Return only a JSON list of strings from ["AdministrativeCost", "InvestmentCost", "FeeCost"]. If none, return []. Do not include any other text, explanations, or code block backticks."""


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def key(doc, prov):
    d = re.sub(r'^(tt_|qd_|qđ_)', '', str(doc).strip().lower())
    return re.sub(r'[^a-z0-9]', '', d) + '|' + re.sub(r'[^0-9]', '', str(prov))


def dataset():
    wb = openpyxl.load_workbook(ROOT/'data/input/dataset.xlsx', read_only=True, data_only=True)
    it = iter(wb.active.values)
    header = list(next(it))
    records = []
    for row in it:
        r = dict(zip(header, row))
        if r.get('Mã_Điều_Khoản') is None:
            continue
        labels = {v.strip() for v in str(r['Loại_Chi_Phí (Chuẩn 5 loại)']).split(',')}
        records.append({'doc': str(r['Mã_Văn_Bản']), 'prov': str(r['Mã_Điều_Khoản']),
                        'text': str(r['Nội_Dung_Văn_Bản']),
                        'binary': str(r['Có_Chi_Phí_Tuân_Thủ']).strip().lower() in {'true','1','yes','có'},
                        'labels': sorted(labels & set(CLASSES))})
    assert len({key(r['doc'], r['prov']) for r in records}) == len(records)
    return records


def xml_nodes(path):
    rdf = '{http://www.w3.org/1999/02/22-rdf-syntax-ns#}'
    nodes = {}
    for n in ET.parse(path).getroot():
        if not n.tag.endswith('NamedIndividual'):
            continue
        props = {}
        for p in n:
            v = p.get(rdf+'resource')
            props.setdefault(p.tag.split('}')[-1], []).append(v.split('#')[-1] if v else p.text)
        nodes[n.get(rdf+'about').split('#')[-1]] = props
    return nodes


def frozen_viecce(records):
    raw = json.loads((ROOT/'data/output/evaluation_data.json').read_text(encoding='utf-8'))
    index = {key(r['document_id'], r['provision_id']): r for r in raw}
    assert len(index) == len(raw), 'Duplicate extraction keys'
    nodes = xml_nodes(ROOT/'data/output/step4_labeled_kg.owl')
    pred = {}
    for name, p in nodes.items():
        if 'Procedure' not in p.get('type', []):
            continue
        parts = name.removeprefix('Obl_').split('_')
        k = key('_'.join(parts[:-4]), '.'.join(parts[-4:]))
        assert k not in pred
        pred[k] = {t for c in p.get('hasCostComponent', []) for t in nodes[c].get('type', [])} & set(CLASSES)
    b, y = [], []
    for r in records:
        k = key(r['doc'], r['prov'])
        if k not in index:
            raise ValueError('Missing frozen prediction: '+k)
        flag = index[k]['is_compliance_cost']
        if not isinstance(flag, bool):
            raise ValueError('Non-boolean extraction flag: '+k)
        if flag and k not in pred:
            raise ValueError('Positive extraction lacks graph procedure: '+k)
        b.append(int(flag))
        y.append([int(c in pred.get(k, set())) for c in CLASSES])
    return np.array(b), np.array(y)


def embeddings(texts):
    import torch
    from transformers import AutoModel, AutoTokenizer
    torch.manual_seed(SEED)
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained('vinai/phobert-base', local_files_only=True)
    model = AutoModel.from_pretrained('vinai/phobert-base', local_files_only=True)
    model.eval()
    output = []
    for start in range(0, len(texts), 8):
        batch = tokenizer(texts[start:start+8], padding=True, truncation=True, max_length=256, return_tensors='pt')
        with torch.inference_mode():
            hidden = model(**batch).last_hidden_state
            mask = batch['attention_mask'].unsqueeze(-1)
            output.append(((hidden*mask).sum(1)/mask.sum(1)).cpu().numpy())
        print(f'PhoBERT {min(start+8,len(texts))}/{len(texts)}', flush=True)
    np.save(OUT/'phobert_embeddings.npy', np.vstack(output))
    dump(OUT/'phobert_metadata.json', {'model':'vinai/phobert-base', 'config':model.config.to_dict(),
                                     'eval_mode':True, 'max_length':256, 'pooling':'attention-masked mean',
                                     'segmented_text_sha256':hashlib.sha256('\n'.join(texts).encode()).hexdigest()})
    return np.vstack(output)


def fit_predict(xtrain, ytrain, xtest):
    if len(np.unique(ytrain)) < 2:
        return np.full(xtest.shape[0], ytrain[0] if len(ytrain) else 0, dtype=int)
    model = LinearSVC(C=1.0, random_state=SEED, max_iter=20000)
    model.fit(xtrain, ytrain)
    return model.predict(xtest)


def supervised(texts, embs, b, y, splits, type_splits):
    methods = {}
    texts = np.array(texts)
    for method in ['tfidf_svm', 'phobert_svm']:
        pb, pe, pt = np.zeros(len(b),int), np.zeros_like(y), np.zeros_like(y)
        pos = np.flatnonzero(b)
        def features(train, test):
            if method == 'phobert_svm':
                return embs[train], embs[test]
            vec = TfidfVectorizer(max_features=500)
            return vec.fit_transform(texts[train]), vec.transform(texts[test])
        for tr, te in splits:
            assert not set(tr)&set(te)
            xtr, xte = features(tr, te)
            pb[te] = fit_predict(xtr, b[tr], xte)
            positive_mask = b[tr].astype(bool)
            raw = np.column_stack([fit_predict(xtr[positive_mask], y[tr][positive_mask,j], xte) for j in range(3)])
            pe[te] = raw * pb[te,None]
        for tr, te in type_splits:
            tr, te = pos[tr], pos[te]
            assert not set(tr)&set(te)
            xtr, xte = features(tr, te)
            pt[te] = np.column_stack([fit_predict(xtr, y[tr,j], xte) for j in range(3)])
        methods[method] = (pb, pt, pe)
    return methods


def llm_predictions(records, allow_api, model):
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT/'.env')
    cache_file = OUT/'llm_zero_shot_responses.json'
    cache = json.loads(cache_file.read_text(encoding='utf-8')) if cache_file.exists() else {}
    client = OpenAI(api_key=os.environ.get('DEEPSEEK_API_KEY'), base_url='https://api.deepseek.com', timeout=90) if allow_api else None
    jobs = []
    def spec(prompt, text):
        return {'model':model, 'temperature':0, 'max_tokens':200,
                'messages':[{'role':'system','content':prompt},{'role':'user','content':text}]}
    for i,r in enumerate(records):
        for task,prompt in [('binary',BINARY_PROMPT),('type',TYPE_PROMPT)]:
            request = spec(prompt,r['text'])
            h = hashlib.sha256(json.dumps(request,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            jobs.append((i,task,h,request))
    missing = {h:request for _,_,h,request in jobs if h not in cache}
    if missing and not allow_api:
        raise RuntimeError(f'{len(missing)} uncached LLM calls; rerun with --allow-api')
    def fetch(h,request):
        response = client.chat.completions.create(**request)
        return h, {'request':request, 'response':response.choices[0].message.content,
                   'response_model':response.model, 'response_id':response.id,
                   'retrieved_utc':datetime.now(timezone.utc).isoformat()}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fetch,h,r) for h,r in missing.items()]
        for i,f in enumerate(as_completed(futures),1):
            h,value=f.result()
            cache[h]=value
            dump(cache_file,cache)
            if i%20==0 or i==len(futures):
                print(f'LLM {i}/{len(futures)} new requests',flush=True)
    b, y = np.zeros(len(records),int), np.zeros((len(records),3),int)
    for i,task,h,_ in jobs:
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', cache[h]['response'].strip())
        value=json.loads(text)
        if task=='binary':
            assert isinstance(value,dict) and type(value.get('is_compliance_cost')) is bool
            b[i]=value['is_compliance_cost']
        else:
            assert isinstance(value,list) and set(value)<=set(CLASSES), value
            y[i]=[int(c in value) for c in CLASSES]
    return b,y,y*b[:,None]


def metrics(b,p,y,q):
    pr,re_,f,_=precision_recall_fscore_support(b,p,average='binary',zero_division=0)
    pcls,rcls,fcls,support=precision_recall_fscore_support(y,q,average=None,zero_division=0)
    union=np.logical_or(y,q).sum(1)
    jac=np.divide(np.logical_and(y,q).sum(1),union,out=np.ones(len(y)),where=union!=0)
    return {'binary_f1':100*f,'binary_accuracy':100*accuracy_score(b,p),
            'binary_precision':100*pr,'binary_recall':100*re_,
            'confusion_tn_fp_fn_tp':confusion_matrix(b,p,labels=[0,1]).ravel().tolist(),
            'exact_match':100*np.all(y==q,axis=1).mean(),'macro_f1':100*fcls.mean(),
            'average_jaccard':100*jac.mean(),
            'per_class':{c:{'precision':100*pcls[j],'recall':100*rcls[j],'f1':100*fcls[j],
                            'support':int(support[j])} for j,c in enumerate(CLASSES)}}


def boot_metrics(b,p,y,q,indices):
    bb,pp=b[indices],p[indices]
    tp=((bb==1)&(pp==1)).sum(1); fp=((bb==0)&(pp==1)).sum(1); fn=((bb==1)&(pp==0)).sum(1)
    bf=np.divide(2*tp,2*tp+fp+fn,out=np.zeros(len(indices)),where=(2*tp+fp+fn)!=0)
    yy,qq=y[indices],q[indices]
    tp=(yy*qq).sum(1); fp=((1-yy)*qq).sum(1); fn=(yy*(1-qq)).sum(1)
    mf=np.divide(2*tp,2*tp+fp+fn,out=np.zeros_like(tp,dtype=float),where=(2*tp+fp+fn)!=0).mean(1)
    em=(yy==qq).all(2).mean(1)
    return {'binary_f1':bf*100,'macro_f1':mf*100,'exact_match':em*100}


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--allow-api',action='store_true'); ap.add_argument('--model',default='deepseek-chat'); args=ap.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    records=dataset(); n=len(records)
    b=np.array([r['binary'] for r in records],int)
    y=np.array([[int(c in r['labels']) for c in CLASSES] for r in records])
    assert n==179 and b.sum()==84
    assert not y[b==0].any()
    texts=[ViTokenizer.tokenize(r['text']) for r in records]
    outer=list(StratifiedKFold(5,shuffle=True,random_state=SEED).split(np.arange(n),b))
    positive=np.flatnonzero(b)
    # Explicit rare-label stratification: one FeeCost positive in each test fold.
    type_splits=list(StratifiedKFold(2,shuffle=True,random_state=SEED).split(positive,y[positive,2]))
    folds={'records':[{'doc':r['doc'],'prov':r['prov']} for r in records],
           'outer':[{'train':tr.tolist(),'test':te.tolist(),'train_support':y[tr].sum(0).tolist(),'test_support':y[te].sum(0).tolist()} for tr,te in outer],
           'type':[{'train':positive[tr].tolist(),'test':positive[te].tolist(),'train_support':y[positive[tr]].sum(0).tolist(),'test_support':y[positive[te]].sum(0).tolist()} for tr,te in type_splits]}
    dump(OUT/'folds.json',folds)
    dump(OUT/'prompts.json',{'model':args.model,'temperature':0,'binary':BINARY_PROMPT,'type':TYPE_PROMPT})
    print('Running zero-shot baseline',flush=True)
    llm=llm_predictions(records,args.allow_api,args.model)
    print('Extracting frozen PhoBERT features',flush=True)
    embs=embeddings(texts)
    methods=supervised(texts,embs,b,y,outer,type_splits)
    kb=np.array([int(any(k in r['text'].lower() for k in ['báo cáo','hồ sơ','đăng ký','giấy phép','phí'])) for r in records])
    ky=np.array([[int(any(k in r['text'].lower() for k in group)) for group in
                 [['báo cáo','hồ sơ','đăng ký','giấy phép'],['đầu tư'],['phí','lệ phí']]] for r in records])
    vb,vy=frozen_viecce(records)
    methods={'keyword':(kb,ky,ky*kb[:,None]),**methods,'llm_direct':llm,'viecce':(vb,vy,vy*vb[:,None])}
    rng=np.random.default_rng(SEED)
    draws=rng.integers(0,n,size=(2000,n)); type_draws=rng.integers(0,len(positive),size=(2000,len(positive)))
    results={}
    for name,(pb,pt,pe) in methods.items():
        e=metrics(b,pb,y,pe); t=metrics(b[positive],pb[positive],y[positive],pt[positive])
        eb=boot_metrics(b,pb,y,pe,draws); tb=boot_metrics(b[positive],pb[positive],y[positive],pt[positive],type_draws)
        results[name]={'binary':{k:v for k,v in e.items() if k.startswith('binary') or k.startswith('confusion')},
                       'type':{k:v for k,v in t.items() if not k.startswith('binary') and not k.startswith('confusion')},
                       'e2e':{k:v for k,v in e.items() if not k.startswith('binary') and not k.startswith('confusion')},
                       'ci95':{'binary_f1':np.percentile(eb['binary_f1'],[2.5,97.5]).tolist(),
                               'type_macro_f1':np.percentile(tb['macro_f1'],[2.5,97.5]).tolist(),
                               'e2e_macro_f1':np.percentile(eb['macro_f1'],[2.5,97.5]).tolist(),
                               'type_exact_match':np.percentile(tb['exact_match'],[2.5,97.5]).tolist(),
                               'e2e_exact_match':np.percentile(eb['exact_match'],[2.5,97.5]).tolist()}}
    # Additional supervised check for document overlap, not a new main baseline.
    grouped=list(LeaveOneGroupOut().split(np.arange(n),b,[r['doc'] for r in records]))
    group_methods=supervised(texts,embs,b,y,grouped,type_splits)
    group_results={name:metrics(b,pb,y,pe) for name,(pb,_,pe) in group_methods.items()}
    input_paths=[ROOT/'data/input/dataset.xlsx',ROOT/'data/output/evaluation_data.json',ROOT/'data/output/step4_labeled_kg.owl',Path(__file__)]
    report={'created_utc':datetime.now(timezone.utc).isoformat(),'n':n,'positive':int(b.sum()),'classes':CLASSES,
            'support':dict(zip(CLASSES,map(int,y.sum(0)))),'model_requested':args.model,
            'bootstrap':'2000 paired ordinary provision resamples; absent-class F1=0; no model refitting or API reruns',
            'versions':{p:importlib.metadata.version(p) for p in ['numpy','scikit-learn','torch','transformers','pyvi','openai']},
            'input_sha256':{str(p.relative_to(ROOT)):digest(p) for p in input_paths},
            'methods':results,'leave_one_document_out_supervised':group_results,
            'limitations':['Frozen VieCCE predictions may reflect prior corpus-based prompt/rule development.',
                           'No untouched external test set; random folds contain provisions from the same documents.',
                           'LLM-Direct uses exact cached requests or new API responses; historical VieCCE extraction provenance is not established.',
                           'Operational FeeCost includes payments/taxes; scope follows current pipeline and needs author confirmation.',
                           'Type CV is stratified on FeeCost presence, not claimed to be iterative multilabel stratification.',
                           'Bootstrap intervals describe fixed predictions and not repeated LLM sampling or training variability.']}
    dump(OUT/'results.json',report)
    columns=['document_id','provision_id','gt_binary','gt_types','outer_fold','type_fold']
    for name in methods: columns.extend([name+'_binary',name+'_type',name+'_e2e'])
    with (OUT/'predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
        for i,r in enumerate(records):
            row={'document_id':r['doc'],'provision_id':r['prov'],'gt_binary':int(b[i]),'gt_types':'|'.join(r['labels']),
                 'outer_fold':next(j for j,(_,te) in enumerate(outer) if i in te),
                 'type_fold':next((j for j,(_,te) in enumerate(type_splits) if i in positive[te]),'')}
            for name,(pb,pt,pe) in methods.items():
                row[name+'_binary']=int(pb[i]);row[name+'_type']='|'.join(c for j,c in enumerate(CLASSES) if pt[i,j]);row[name+'_e2e']='|'.join(c for j,c in enumerate(CLASSES) if pe[i,j])
            writer.writerow(row)
    print(json.dumps({k:{'binary_f1':v['binary']['binary_f1'],'type_em':v['type']['exact_match'],'type_f1':v['type']['macro_f1'],'e2e_em':v['e2e']['exact_match'],'e2e_f1':v['e2e']['macro_f1']} for k,v in results.items()},indent=2),flush=True)


if __name__=='__main__':
    main()
    from validate_reviewed_results import main as validate
    from write_reviewed_section import main as render
    validate()
    render()
