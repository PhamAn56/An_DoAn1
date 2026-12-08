"""CCES Production TBox Ontology Builder (v1.0.0) and 14 RDF Structural/Rule-Matching Tests.

Ontology IRI : https://example.org/cces/ontology
Namespace    : https://example.org/cces/ontology#
Schema Ver   : 1.0.0
SWRL Scope   : C01-C03 (experimental-approved; UNRESOLVED != No Cost)
Archive      : Preserves VieCCE original 49 classes & 16 SWRL rules separately in inherited_schema_rules_archive.owl

NOTE: The RDF rule matcher in this script is NOT an OWL DL Reasoner.
Actual Pellet reasoning must be verified using run_cces_reasoner_tests.py.
"""
import argparse, csv, hashlib, json
from pathlib import Path
from decimal import Decimal
from rdflib import Graph, Namespace, RDF, RDFS, OWL, XSD, URIRef, BNode, Literal
from rdflib.collection import Collection
from rdflib.compare import isomorphic

OLD_IRI = 'https://example.org/viecce.owl'
OLD_NS  = 'https://example.org/viecce.owl#'

IRI = URIRef('https://example.org/cces/ontology')
N   = Namespace('https://example.org/cces/ontology#')
S   = Namespace('http://www.w3.org/2003/11/swrl#')
B   = Namespace('http://www.w3.org/2003/11/swrlb#')
T   = Namespace('urn:cces:test:')

SCHEMA_VERSION = '1.0.0'
COSTS = {N[x] for x in ['AdministrativeCost', 'InvestmentCost', 'FeeCost', 'LegalRiskCost', 'InformalCost']}
HERE = Path(__file__).resolve().parent

PROPERTY_ANNOTATIONS = {
    'extractionRunId': 'Identifier of an individual LLM extraction attempt (distinct from analysisRunId).',
    'analysisRunId': 'Reference to Application DB AnalysisRun.analysis_run_id (not an OWL class).',
    'extractionDecision': 'Initial raw LLM extraction classifier decision (immutable provenance; distinct from reviewed isImpactful).',
    'isImpactful': 'Current reviewed compliance-cost relevance flag on ComplianceObligation after Analyst review.',
}

def readlist(g, n):
    return list(Collection(g, n))

def rdf_list(g, items):
    if not items:
        return RDF.nil
    n = BNode()
    Collection(g, n, items)
    return n

def copy_subject(g, out, s, seen):
    if s in seen:
        return
    seen.add(s)
    for t in g.triples((s, None, None)):
        out.add(t)
        if isinstance(t[2], BNode):
            copy_subject(g, out, t[2], seen)

def remap_term(term):
    if isinstance(term, URIRef):
        s = str(term)
        if s == OLD_IRI:
            return IRI
        if s.startswith(OLD_NS):
            return URIRef(str(N) + s[len(OLD_NS):])
    return term

def remap_graph(g):
    out = Graph()
    out.bind('cces', N)
    out.bind('owl', OWL)
    out.bind('rdf', RDF)
    out.bind('rdfs', RDFS)
    out.bind('xsd', XSD)
    out.bind('swrl', S)
    out.bind('swrlb', B)
    for s, p, o in g:
        out.add((remap_term(s), remap_term(p), remap_term(o)))
    return out

def assert_no_legacy_viecce_iris(g, label=''):
    bad = []
    for s, p, o in g:
        for term in (s, p, o):
            if isinstance(term, URIRef) and 'viecce.owl' in str(term):
                bad.append(str(term))
    assert not bad, f'Legacy VieCCE IRI(s) found in {label}: {sorted(set(bad))[:10]}'

def atom(g, kind, pred, *args):
    a = BNode()
    g.add((a, RDF.type, S[kind]))
    if kind == 'BuiltinAtom':
        g.add((a, S.builtin, pred))
        g.add((a, S.arguments, rdf_list(g, args)))
    else:
        g.add((a, S.classPredicate if kind == 'ClassAtom' else S.propertyPredicate, pred))
        for i, v in enumerate(args, 1):
            g.add((a, S[f'argument{i}'], v))
    return a

def add_rules(g):
    p, c, d, a, v = [N['var_' + x] for x in ['p', 'c', 'd', 'a', 'v']]
    for x in [p, c, d, a, v]:
        g.add((x, RDF.type, S.Variable))
    def cl(k, x): return atom(g, 'ClassAtom', N[k], x)
    def op(k, x, y): return atom(g, 'IndividualPropertyAtom', N[k], x, y)
    def dp(k, x, y): return atom(g, 'DatavaluedPropertyAtom', N[k], x, y)
    def common(): return [cl('Procedure', p), op('hasCostComponent', p, c), cl('CostComponent', c)]
    defs = [
        ('C01', common() + [op('usesDocument', p, d), cl('Document', d), op('costBasisDocument', c, d)], 'AdministrativeCost'),
        ('C02', common() + [op('hasAction', p, a), cl('InvestmentAction', a), op('costBasisAction', c, a)], 'InvestmentCost'),
        ('C03', common() + [dp('officialFeeVND', c, v), atom(g, 'BuiltinAtom', B.greaterThan, v, Literal('0', datatype=XSD.decimal))], 'FeeCost'),
    ]
    for key, body, head in defs:
        r = N[key]
        g.add((r, RDF.type, S.Imp))
        g.add((r, S.body, rdf_list(g, body)))
        g.add((r, S.head, rdf_list(g, [cl(head, c)])))
        g.add((r, RDFS.label, Literal(key)))

def load_csv(name):
    with (HERE / name).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def build(source, out):
    src = Graph().parse(source)
    old_n = Namespace(OLD_NS)
    base_old = Graph()
    base_old.bind('viecce', old_n)
    base_old.bind('swrl', S)
    base_old.bind('swrlb', B)
    seen = set()
    for kind in [OWL.Ontology, OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AllDisjointClasses]:
        for s in src.subjects(RDF.type, kind):
            copy_subject(src, base_old, s, seen)
    assert not list(base_old.subjects(RDF.type, OWL.NamedIndividual))

    # Preserve VieCCE archive with original namespace & 16 inherited SWRL rules
    archive = Graph()
    archive.bind('viecce', old_n)
    archive.bind('swrl', S)
    archive.bind('swrlb', B)
    archive += base_old
    seen = set()
    for kind in [S.Imp, S.Variable]:
        for s in src.subjects(RDF.type, kind):
            copy_subject(src, archive, s, seen)
    assert len(set(archive.subjects(RDF.type, S.Imp))) == 16
    archive.serialize(out / 'inherited_schema_rules_archive.owl', format='xml')

    # Remap base TBox to CCES production namespace
    base = remap_graph(base_old)
    base.add((IRI, OWL.versionInfo, Literal(SCHEMA_VERSION)))
    base.add((IRI, RDFS.label, Literal(f'CCES Production TBox Ontology v{SCHEMA_VERSION}')))
    base.add((IRI, RDFS.comment, Literal('Compliance Cost Estimation System (CCES) TBox ontology migrated from VieCCE schema to https://example.org/cces/ontology#. Keeps 49 classes, 16 object properties, 46 datatype properties, 5-way CostComponent disjointness, and active SWRL rules C01-C03.')))
    base.remove((N.hasCostEstimate, RDFS.domain, N.Procedure))

    for fname, kind, range_field in [
        ('new_object_properties.csv', OWL.ObjectProperty, 'range'),
        ('new_data_properties.csv', OWL.DatatypeProperty, 'range_xsd'),
    ]:
        for r in load_csv(fname):
            p = N[r['property']]
            base.add((p, RDF.type, kind))
            base.add((p, RDFS.domain, N[r['domain']]))
            base.add((p, RDFS.range, (N if kind == OWL.ObjectProperty else XSD)[r[range_field]]))

    for prop_name, note in PROPERTY_ANNOTATIONS.items():
        base.add((N[prop_name], RDFS.comment, Literal(note)))

    add_rules(base)
    assert_no_legacy_viecce_iris(base, 'cces_tbox.owl')
    base.serialize(out / 'cces_tbox.owl', format='xml')
    return src, base, archive

def individual(g, x, k):
    g.add((x, RDF.type, OWL.NamedIndividual))
    g.add((x, RDF.type, N[k]))
    return x

def fixture(kinds, rev='r1'):
    g = Graph()
    g.bind('cces', N)
    root = Namespace(f'urn:cces:test:{rev}:')
    p = individual(g, root.p, 'Procedure')
    expected = set()
    for i, k in enumerate(kinds):
        c = individual(g, root[f'c{i}'], 'CostComponent')
        g.add((p, N.hasCostComponent, c))
        g.add((c, N.evidenceText, Literal('Synthetic test evidence: ' + k)))
        if k in ('admin', 'unlinked', 'conflict'):
            d = individual(g, root[f'd{i}'], 'Document')
            g.add((p, N.usesDocument, d))
            if k != 'unlinked':
                g.add((c, N.costBasisDocument, d))
                expected.add((c, RDF.type, N.AdministrativeCost))
        if k in ('investment', 'wrong_procedure'):
            a = individual(g, root[f'a{i}'], 'InvestmentAction')
            q = p if k == 'investment' else individual(g, root.other, 'Procedure')
            g.add((q, N.hasAction, a))
            g.add((c, N.costBasisAction, a))
            if k == 'investment':
                expected.add((c, RDF.type, N.InvestmentCost))
        if k in ('fee', 'zero', 'conflict'):
            g.add((c, N.officialFeeVND, Literal('0' if k == 'zero' else '100000', datatype=XSD.decimal)))
            if k != 'zero':
                expected.add((c, RDF.type, N.FeeCost))
    return g, expected, root

def match(g, schema):
    variables = set(schema.subjects(RDF.type, S.Variable))
    out = set()
    def bind(env, arg, value):
        if arg not in variables:
            return env if arg == value else None
        if arg in env:
            return env if env[arg] == value else None
        return {**env, arg: value}
    for r in schema.subjects(RDF.type, S.Imp):
        envs = [{}]
        for a in readlist(schema, schema.value(r, S.body)):
            kind = schema.value(a, RDF.type)
            new = []
            if kind == S.BuiltinAtom:
                args = readlist(schema, schema.value(a, S.arguments))
                assert schema.value(a, S.builtin) == B.greaterThan
                for e in envs:
                    vals = [e.get(x, x) for x in args]
                    if all(isinstance(x, Literal) and x.datatype == XSD.decimal for x in vals) and Decimal(str(vals[0])) > Decimal(str(vals[1])):
                        new.append(e)
            else:
                x = schema.value(a, S.argument1)
                y = schema.value(a, S.argument2)
                if kind == S.ClassAtom:
                    pred = RDF.type
                    y = schema.value(a, S.classPredicate)
                else:
                    pred = schema.value(a, S.propertyPredicate)
                for e in envs:
                    for ss, _, oo in g.triples((e.get(x, None) if x in variables else x, pred, e.get(y, None) if y in variables else y)):
                        ee = bind(e, x, ss)
                        if ee is not None:
                            ee = bind(ee, y, oo)
                        if ee is not None:
                            new.append(ee)
            envs = new
        for a in readlist(schema, schema.value(r, S.head)):
            for e in envs:
                out.add((e[schema.value(a, S.argument1)], RDF.type, schema.value(a, S.classPredicate)))
    return out

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def write_graph(schema, facts, path):
    g = Graph()
    g.bind('cces', N)
    g.bind('swrl', S)
    g.bind('swrlb', B)
    g += schema
    g += facts
    assert_no_legacy_viecce_iris(g, str(path.name))
    g.serialize(path, format='xml')
    assert isomorphic(g, Graph().parse(path))

def trace_fixture(out, schema):
    g, exp, r = fixture(['admin'], 'revision1')
    doc = individual(g, r.law, 'RegulatoryDocument')
    prov = individual(g, r.provision, 'LegalProvision')
    sub = individual(g, r.actor, 'Enterprise')
    freq = individual(g, r.freq, 'OneTimeFrequency')
    for t in [
        (doc, N.containsProvision, prov),
        (prov, N.createsObligation, r.p),
        (r.p, N.derivedFromProvision, prov),
        (prov, N.versionId, Literal('TEST_V1')),
        (prov, N.provisionText, Literal('Synthetic obligation, not actual law')),
        (r.p, N.hasSubject, sub),
        (r.p, N.hasFrequency, freq),
        (r.p, N.legalConditionText, Literal('Synthetic condition')),
    ]:
        g.add(t)
    rev = g + Graph()
    for t in match(g, schema):
        rev.add(t)
    revpath = out / 'revision1.owl'
    write_graph(schema, rev, revpath)
    old = sha(revpath)
    for key, w in [('run1', 60000), ('run2', 80000)]:
        e = r[key]
        f = Graph()
        individual(f, e, 'CostEstimate')
        param = individual(f, r[key + '_param'], 'CostParameter')
        for t in [
            (r.p, N.hasCostEstimate, e),
            (e, N.estimatesComponent, r.c0),
            (e, N.usesCostParameter, param),
            (e, N.calculationRunId, Literal(key)),
            (e, N.knowledgeRevisionId, Literal('revision1')),
            (e, N.calculationStatus, Literal('COMPLETE_TEST')),
            (e, N.calculationBasis, Literal('PER_EVENT')),
            (e, N.currency, Literal('VND')),
            (e, N.calculationFormula, Literal('(4+0)*w+0')),
            (e, N.costAmount, Literal(str(4 * w), datatype=XSD.decimal)),
            (param, N.hourlyWage, Literal(str(w), datatype=XSD.decimal)),
            (param, N.preparationTimeHours, Literal('4', datatype=XSD.decimal)),
            (param, N.travelTimeHours, Literal('0', datatype=XSD.decimal)),
            (param, N.serviceCost, Literal('0', datatype=XSD.decimal)),
            (param, N.parameterSource, Literal('Synthetic test assumption')),
        ]:
            f.add(t)
        write_graph(schema, rev + f, out / (key + '.owl'))
        write_graph(schema, g + f, out / 'fixtures' / (key + '_asserted.owl'))
    fresh = g + Graph()
    fresh.remove((r.c0, N.costBasisDocument, None))
    assert not match(fresh, schema)
    write_graph(schema, fresh, out / 'revision2.owl')
    assert sha(revpath) == old
    return r

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=False)
    before = sha(a.source)
    src, schema, archive = build(a.source, out)
    schema = Graph().parse(out / 'cces_tbox.owl')
    archive = Graph().parse(out / 'inherited_schema_rules_archive.owl')
    cases = {
        'admin': ['admin'],
        'investment': ['investment'],
        'fee': ['fee'],
        'multi': ['admin', 'investment', 'fee'],
        'missing': ['missing'],
        'insufficient': ['zero', 'unlinked'],
        'cross_component': ['admin', 'investment', 'fee', 'missing'],
        'wrong_procedure': ['wrong_procedure'],
        'conflict': ['conflict'],
        'revision_removed': ['unlinked'],
    }
    fixtures = out / 'fixtures'
    fixtures.mkdir(exist_ok=True)
    manifest = {}
    results = []

    def check(name, fn):
        fn()
        results.append(name)
        print('PASS', name)

    def structural():
        for k, n in [(OWL.Class, 49), (OWL.ObjectProperty, 16), (OWL.DatatypeProperty, 46), (OWL.NamedIndividual, 0), (S.Imp, 3), (OWL.AllDisjointClasses, 1)]:
            assert len(set(schema.subjects(RDF.type, k))) == n, (k, n)
        assert list(schema.subjects(RDF.type, OWL.Ontology)) == [IRI]
        assert str(schema.value(IRI, OWL.versionInfo)) == SCHEMA_VERSION
        assert_no_legacy_viecce_iris(schema, 'cces_tbox.owl')
        expected_classes = {remap_term(c) for c in src.subjects(RDF.type, OWL.Class)}
        assert set(schema.subjects(RDF.type, OWL.Class)) == expected_classes
        assert list(schema.objects(N.hasCostEstimate, RDFS.domain)) == [N.ComplianceObligation]
        assert not set(schema.subjects(RDF.type, OWL.NamedIndividual))
        disj = next(schema.subjects(RDF.type, OWL.AllDisjointClasses))
        assert set(readlist(schema, schema.value(disj, OWL.members))) == COSTS
        for p in set(schema.subjects(RDF.type, OWL.ObjectProperty)) | set(schema.subjects(RDF.type, OWL.DatatypeProperty)):
            assert len(list(schema.objects(p, RDFS.domain))) == 1 and len(list(schema.objects(p, RDFS.range))) == 1, p
        assert len(set(archive.subjects(RDF.type, S.Imp))) == 16
        g1 = Graph()
        g2 = Graph()
        for g, dest in [(src, g1), (archive, g2)]:
            seen = set()
            for kind in [S.Imp, S.Variable]:
                for s in g.subjects(RDF.type, kind):
                    copy_subject(g, dest, s, seen)
        assert isomorphic(g1, g2)
        assert sha(a.source) == before

    check('schema_and_archive', structural)
    for name, kinds in cases.items():
        g, e, r = fixture(kinds, name)
        path = fixtures / (name + '.owl')
        write_graph(schema, g, path)
        combined = Graph().parse(path)
        actual = match(combined, schema)
        assert actual == e, (name, actual, e)
        assert not any((c, RDF.type, k) in combined for c, _, k in e)
        manifest[name] = {
            'file': str(path.relative_to(out)).replace('\\', '/'),
            'expected': [[str(s), str(k)] for s, _, k in sorted(e)],
            'inconsistent': name == 'conflict',
            'components': [str(c) for c in g.subjects(RDF.type, N.CostComponent)],
        }
        check('rule_matching_' + name, lambda: None)

    r = trace_fixture(out, schema)
    for key, w in [('run1', 60000), ('run2', 80000)]:
        manifest[key + '_trace'] = {
            'file': 'fixtures/' + key + '_asserted.owl',
            'expected': [[str(r.c0), str(N.AdministrativeCost)]],
            'inconsistent': False,
            'components': [str(r.c0)],
            'trace': {
                'estimate': str(r[key]),
                'component': str(r.c0),
                'provision': str(r.provision),
                'law': str(r.law),
                'run': key,
                'wage': w,
                'amount': 4 * w,
                'revision': 'revision1',
            },
        }

    def trace():
        a_g = Graph().parse(out / 'run1.owl')
        b_g = Graph().parse(out / 'run2.owl')
        c_g = Graph().parse(out / 'revision2.owl')
        for g, key, w in [(a_g, 'run1', 60000), (b_g, 'run2', 80000)]:
            e = r[key]
            param = g.value(e, N.usesCostParameter)
            comp = g.value(e, N.estimatesComponent)
            proc = next(g.subjects(N.hasCostComponent, comp))
            prov = g.value(proc, N.derivedFromProvision)
            law = next(g.subjects(N.containsProvision, prov))
            assert law == r.law and str(g.value(prov, N.versionId)) == 'TEST_V1'
            assert g.value(param, N.hourlyWage).toPython() == w
            assert g.value(e, N.costAmount).toPython() == 4 * w
            assert g.value(e, N.knowledgeRevisionId) == Literal('revision1')
        assert (r.c0, RDF.type, N.AdministrativeCost) in a_g and (r.c0, RDF.type, N.AdministrativeCost) not in c_g
        assert a_g.value(r.run2, N.usesCostParameter) is None and b_g.value(r.run1, N.usesCostParameter) is None

    check('revision_and_trace_roundtrip', trace)

    g, e, rr = fixture(['investment'], 'stable_revision')
    g2 = g + Graph()
    g2.remove((rr.c0, N.costBasisAction, None))
    for key, facts, expected in [('revision_before', g, e), ('revision_after', g2, set())]:
        path = fixtures / (key + '.owl')
        write_graph(schema, facts, path)
        manifest[key] = {
            'file': str(path.relative_to(out)).replace('\\', '/'),
            'expected': [[str(x), str(k)] for x, _, k in sorted(expected)],
            'inconsistent': False,
            'components': [str(rr.c0)],
        }

    def revision_input():
        assert match(g, schema) == e and match(g2, schema) == set() and (rr.c0, RDF.type, N.InvestmentCost) not in g2
        assert set(g.subjects(RDF.type, N.CostComponent)) == set(g2.subjects(RDF.type, N.CostComponent))

    check('asserted_revision_identity_and_recompute', revision_input)

    def multiple():
        g_m, e_m, r_m = fixture(['investment'], 'many')
        p2 = individual(g_m, r_m.p2, 'Procedure')
        pr = individual(g_m, r_m.provision, 'LegalProvision')
        s1 = individual(g_m, r_m.s1, 'Enterprise')
        s2 = individual(g_m, r_m.s2, 'GovernmentAgency')
        a2 = individual(g_m, r_m.a2, 'InspectionAction')
        f1 = individual(g_m, r_m.f1, 'OneTimeFrequency')
        f2 = individual(g_m, r_m.f2, 'AnnualFrequency')
        for t in [
            (pr, N.createsObligation, r_m.p),
            (pr, N.createsObligation, p2),
            (r_m.p, N.hasSubject, s1),
            (p2, N.hasSubject, s2),
            (p2, N.hasAction, a2),
            (r_m.p, N.hasFrequency, f1),
            (p2, N.hasFrequency, f2),
            (r_m.p, N.legalConditionText, Literal('A')),
            (p2, N.legalConditionText, Literal('B')),
        ]:
            g_m.add(t)
        write_graph(schema, g_m, fixtures / 'multiple_obligations.owl')
        h = Graph().parse(fixtures / 'multiple_obligations.owl')
        assert set(h.objects(pr, N.createsObligation)) == {r_m.p, p2}
        assert list(h.objects(p2, N.hasSubject)) == [s2]
        assert match(h, schema) == e_m

    check('multiple_obligations_scope', multiple)

    (out / 'reasoner_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    diagnostics = {}
    for key, case in manifest.items():
        graph = Graph().parse(out / case['file'])
        heads = match(graph, schema)
        diagnostics[key] = []
        for c in case['components']:
            types = sorted(str(k) for x, _, k in heads if str(x) == c)
            diagnostics[key].append({
                'component': c,
                'types': types,
                'status': 'CONFLICT' if len(types) > 1 else 'CLASSIFIED' if types else 'UNRESOLVED',
            })
    (out / 'matching_diagnostics.json').write_text(json.dumps(diagnostics, indent=2), encoding='utf8')
    (out / 'structural_results.json').write_text(json.dumps({
        'ontology_iri': str(IRI),
        'namespace': str(N),
        'schema_version': SCHEMA_VERSION,
        'passed': len(results),
        'tests': results,
        'source_sha256': before,
        'cces_tbox_sha256': sha(out / 'cces_tbox.owl'),
        'archive_sha256': sha(out / 'inherited_schema_rules_archive.owl'),
        'schema_triples': len(schema),
        'archive_triples': len(archive),
        'legacy_viecce_iris_in_tbox': 0,
        'reasoner_status': 'NOT_RUN',
    }, indent=2), encoding='utf8')
    print(f'{len(results)}/14 structural/matching checks passed; run run_cces_reasoner_tests.py for actual Pellet validation')

if __name__ == '__main__':
    main()
