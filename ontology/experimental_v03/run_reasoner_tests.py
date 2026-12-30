"""Actual Pellet tests. Execute in isolated environment; never uses original or production KG.
Outputs new validation files only. Missing dependencies are not counted as a pass.
"""
import argparse, hashlib, json, sys, traceback
from pathlib import Path
from rdflib import Graph, URIRef, RDF
from build_and_test import N, COSTS

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--generated',type=Path,default=Path(__file__).resolve().parent/'generated');ap.add_argument('--out',type=Path,required=True);args=ap.parse_args();root=args.generated.resolve();out=args.out.resolve()
    if out.exists():raise SystemExit('Use a new --out directory; validation snapshots must not be overwritten.')
    out.mkdir(parents=True);manifest=json.loads((root/'reasoner_manifest.json').read_text(encoding='utf8'));results=[]
    try:
        from owlready2 import World, sync_reasoner_pellet, OwlReadyInconsistentOntologyError
    except ImportError as exc:
        (out/'reasoner_results.json').write_text(json.dumps({'status':'BLOCKED','reason':str(exc),'passed':0},indent=2));print('BLOCKED:',exc);return 2
    import importlib.metadata as md, os, owlready2.reasoning as _r
    if os.name=='nt':
        _r._PELLET_CLASSPATH=os.pathsep.join(os.path.relpath(p) for p in _r._PELLET_CLASSPATH.split(os.pathsep))
    for key,case in manifest.items():
        path=root/case['file'];before=sha(path);world=World();record={'case':key,'status':'FAIL'}
        try:
            onto=world.get_ontology(str(path)).load()
            components=set(map(URIRef,case['components']));expected={(URIRef(s),URIRef(t)) for s,t in case['expected']}
            def cost_types(g):return {(s,o) for s,_,o in g.triples((None,RDF.type,None)) if s in components and o in COSTS}
            assert not cost_types(Graph().parse(path)), 'Fixture must not contain preassigned cost labels'
            # The ontology context is intentional: inferred triples must be materialized in the saved ontology.
            try:
                with onto:
                    sync_reasoner_pellet([onto],infer_property_values=True,infer_data_property_values=True,debug=2)
            except OwlReadyInconsistentOntologyError:
                if not case['inconsistent']:raise
                record['status']='PASS';record['result']='Expected OWL inconsistency detected by Pellet';record['classification_status']='REJECTED_INCONSISTENT';continue
            if case['inconsistent']:raise AssertionError('Expected disjointness conflict, but reasoner did not reject graph')
            actual=cost_types(world.as_rdflib_graph());assert actual==expected,(actual,expected)
            output=out/(key+'_inferred.owl');onto.save(file=str(output),format='rdfxml')
            disk=Graph().parse(output);assert cost_types(disk)==expected,'Inference missing or incorrect after serialization'
            if 'trace' in case:
                t=case['trace'];e=URIRef(t['estimate']);c=disk.value(e,N.estimatesComponent);param=disk.value(e,N.usesCostParameter);p=next(disk.subjects(N.hasCostComponent,c));prov=disk.value(p,N.derivedFromProvision)
                assert str(c)==t['component'] and str(prov)==t['provision'] and str(next(disk.subjects(N.containsProvision,prov)))==t['law']
                assert str(disk.value(e,N.calculationRunId))==t['run'] and str(disk.value(e,N.knowledgeRevisionId))==t['revision']
                assert disk.value(param,N.hourlyWage).toPython()==t['wage'] and disk.value(e,N.costAmount).toPython()==t['amount']
            # Reopen in fresh OWL world; no reasoner invocation here, to test persistence.
            reopened=World()
            try:
                reopened.get_ontology(str(output)).load();assert cost_types(reopened.as_rdflib_graph())==expected
            finally:reopened.close()
            record['components']=[{'component':str(c),'types':sorted(str(t) for x,t in actual if x==c),'status':'CLASSIFIED' if any(x==c for x,t in actual) else 'UNRESOLVED'} for c in sorted(components)]
            record['status']='PASS';record['result']='Exact expected materialized cost types after save and reopen';record['types']=sorted([list(map(str,x)) for x in actual]);record['output_sha256']=sha(output)
        except Exception as exc:
            record['error']=repr(exc);traceback.print_exc()
        finally:
            world.close()
            if sha(path)!=before:record['status']='FAIL';record['error']='Asserted fixture changed unexpectedly'
            results.append(record);print(key,record['status'],flush=True)
    passed=sum(x['status']=='PASS' for x in results);report={'status':'PASS' if passed==len(results) else 'FAIL','passed':passed,'total':len(results),'owlready2_version':md.version('owlready2'),'cases':results,'scope':'Synthetic fixture validation only; not dataset accuracy or system acceptance'}
    (out/'reasoner_results.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(passed,'/',len(results),'actual Pellet cases passed');return 0 if report['status']=='PASS' else 1
if __name__=='__main__':sys.exit(main())
