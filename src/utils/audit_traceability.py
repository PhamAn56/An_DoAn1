"""Read-only structural and arithmetic audit of a saved VieCCE RDF/XML snapshot.

Does not call the pipeline, change the graph, or validate legal interpretations.
Population counts require the external configuration used by the calculation.
"""
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
GRAPH = ROOT / 'data/output/step6_calculated_kg.owl'
CONFIG = ROOT / 'data/config/affected_entities.json'
RDF = '{http://www.w3.org/1999/02/22-rdf-syntax-ns#}'
OWL = '{http://www.w3.org/2002/07/owl#}'
ADMIN = {'AdministrativeAction', 'ReportingAction', 'FilingAction',
         'RegistrationAction', 'DisclosureAction', 'RecordKeepingAction',
         'PermitApplicationAction', 'InspectionAction', 'TrainingAction'}


def audit():
    tree = ET.parse(GRAPH).getroot()
    nodes = {}
    for node in tree:
        if node.tag != OWL + 'NamedIndividual':
            continue
        name = node.attrib[RDF + 'about'].split('#')[-1]
        props = {}
        for child in node:
            key = child.tag.split('}')[-1]
            value = child.attrib.get(RDF + 'resource')
            value = value.split('#')[-1] if value else child.text
            props.setdefault(key, []).append(value)
        nodes[name] = props
    config = json.loads(CONFIG.read_text(encoding='utf-8'))

    def vals(name, prop):
        return nodes.get(name, {}).get(prop, [])

    def num(name, prop, default=None):
        values = vals(name, prop)
        if len(values) == 1:
            return Decimal(values[0])
        if not values and default is not None:
            return Decimal(str(default))
        raise ValueError(f'{name}: expected one {prop}, got {values}')

    def links(name, prop):
        values = vals(name, prop)
        return bool(values) and all(v in nodes for v in values)

    def population(subject):
        key = subject.removeprefix('Subj_')
        if key in config['specific_subjects']:
            return Decimal(str(config['specific_subjects'][key]))
        for cls in ['Enterprise', 'GovernmentAgency', 'Individual', 'Organization', 'Hybrid']:
            if cls in vals(subject, 'type'):
                return Decimal(str(config['default'].get(cls, 1)))
        return Decimal(str(config['default'].get('Enterprise', 1000)))

    rows = []
    for proc in sorted(nodes):
        if 'Procedure' not in vals(proc, 'type'):
            continue
        if vals(proc, 'isImpactful') not in (['true'], ['1']):
            continue
        estimates = vals(proc, 'hasCostEstimate')
        checks = {p: links(proc, p) for p in ['derivedFromProvision',
                  'hasSubject', 'hasAction', 'hasFrequency', 'hasCostComponent',
                  'hasCostEstimate']}
        checks['estimate_parameters'] = bool(estimates) and all(
            links(e, 'usesCostParameter') for e in estimates)
        sources = vals(proc, 'derivedFromProvision')
        checks['source_identifiers'] = bool(sources) and all(
            vals(s, 'provisionCode') and any(
                s in vals(d, 'containsProvision') and vals(d, 'documentNumber')
                for d in nodes) for s in sources)
        row = {'procedure': proc, 'checks': checks,
               'complete_structure': all(checks.values()),
               'action_parameter_matches': 0,
               'actions': len(vals(proc, 'hasAction'))}
        try:
            if len(estimates) != 1:
                raise ValueError('Expected one cost estimate')
            est = estimates[0]
            params = set(vals(est, 'usesCostParameter'))
            global_p = 'GlobalParam_2026'
            if global_p not in params:
                raise ValueError('Missing linked global parameters')
            types = {t for c in vals(proc, 'hasCostComponent') for t in vals(c, 'type')}
            admin = Decimal(0)
            for action in vals(proc, 'hasAction'):
                action_types = set(vals(action, 'type')) - {'NamedIndividual'}
                matched = [t for t in action_types if 'Param_' + t in params]
                row['action_parameter_matches'] += bool(matched)
                relevant = action_types & ADMIN
                if 'AdministrativeCost' in types and relevant:
                    if len(relevant) != 1:
                        raise ValueError(f'Ambiguous action type: {action}')
                    ap = 'Param_' + next(iter(relevant))
                    if ap not in params:
                        raise ValueError(f'Missing {ap}')
                    admin += ((num(ap, 'preparationTimeHours') + num(global_p, 'travelTimeHours'))
                              * num(global_p, 'hourlyWage') + num(ap, 'serviceCost', 0))
            fee = num(global_p, 'feeAmount', 0) if 'FeeCost' in types else Decimal(0)
            risk = num(global_p, 'riskAmount', 0) if 'LegalRiskCost' in types else Decimal(0)
            informal = num(global_p, 'informalAmount', 0) if 'InformalCost' in types else Decimal(0)
            investment = Decimal(0)
            if 'InvestmentCost' in types:
                ip = 'Param_InvestmentAction'
                if ip not in params or not vals(ip, 'investmentAmount'):
                    ip = global_p
                investment = num(ip, 'investmentAmount')
            freqs = vals(proc, 'hasFrequency')
            frequency = num(freqs[0], 'frequencyPerYear', 1) if freqs else Decimal(1)
            subjects = vals(proc, 'hasSubject')
            population_n = sum((population(s) for s in subjects), Decimal(0)) or Decimal(1)
            calculated = ((admin + fee) * frequency + investment + risk + informal) * population_n
            stored = num(est, 'annualCostAmount')
            row.update(stored_vnd=str(stored), recomputed_vnd=str(calculated),
                       difference_vnd=str(abs(stored-calculated)),
                       arithmetic_match=abs(stored-calculated) <= Decimal('1'),
                       formula_present=bool(vals(est, 'calculationFormula')))
        except (ValueError, KeyError, ArithmeticError) as exc:
            row.update(arithmetic_match=False, error=str(exc))
        rows.append(row)
    return {
        'scope': 'All saved impactful Procedure instances; not all reference-positive provisions.',
        'inputs': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in [GRAPH, CONFIG]},
        'tolerance_vnd': 1,
        'procedures': len(rows),
        'structurally_complete': sum(r['complete_structure'] for r in rows),
        'checks_passed': dict(Counter(k for r in rows for k,v in r['checks'].items() if v)),
        'actions': sum(r['actions'] for r in rows),
        'action_parameter_matches': sum(r['action_parameter_matches'] for r in rows),
        'arithmetic_matches': sum(r['arithmetic_match'] for r in rows),
        'formulas_present': sum(r.get('formula_present', False) for r in rows),
        'stored_total_vnd': str(sum((Decimal(r.get('stored_vnd', '0')) for r in rows), Decimal(0))),
        'limitations': ['No independent legal or parameter-source validation.',
                        'Population configuration is external to the graph; hashes identify current inputs, not historical provenance.',
                        'Arithmetic check tests implemented equations, not economic validity or annualization.'],
        'records': rows,
    }


if __name__ == '__main__':
    result = audit()
    output = ROOT / 'result/traceability_audit.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k != 'records'}, ensure_ascii=False, indent=2))
