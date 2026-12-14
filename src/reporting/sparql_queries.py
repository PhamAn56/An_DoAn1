"""SPARQL Query & Cost Traceability Service on CCES OWL/RDF Graphs (RDFLib).

Reuses SPARQL query patterns from VieCCE `demo_sparql.py`, `demo_chay_query.py`,
and `step7_8_report_traceability.py`, modernized to:
- Official CCES namespace (`https://example.org/cces/ontology#`).
- Parameterized `initBindings` (safe fixed templates; no string injection).
- Full traceability chain: CostEstimate -> CostComponent <- Procedure ->
  LegalProvision <- RegulatoryDocument, plus CostParameter & ExtractionRecord.
- Explicit `missing_links` reporting whenever any link in the chain is absent.
"""
from __future__ import annotations

from typing import Any, Optional

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef

CCES_NS = Namespace("https://example.org/cces/ontology#")
COST_SUBCLASSES = (
    "AdministrativeCost",
    "InvestmentCost",
    "FeeCost",
    "LegalRiskCost",
    "InformalCost",
)

_PREFIX = "PREFIX cces: <https://example.org/cces/ontology#>\nPREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\nPREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"


def _local_name(uri: Any) -> str:
    s = str(uri)
    return s.split("#")[-1] if "#" in s else s.rsplit("/", 1)[-1]


def _lit_str(val: Any) -> Optional[str]:
    return str(val) if val is not None else None


class SPARQLQueryService:
    """Executes fixed, parameterized SPARQL queries over an RDFLib Graph."""

    def __init__(self, graph: Graph) -> None:
        self.graph = graph

    def query_documents(self) -> list[dict[str, Any]]:
        q = _PREFIX + """
        SELECT ?doc ?docNum ?docTitle ?sourceURL
        WHERE {
          ?doc rdf:type cces:RegulatoryDocument .
          OPTIONAL { ?doc cces:documentNumber ?docNum . }
          OPTIONAL { ?doc cces:documentTitle ?docTitle . }
          OPTIONAL { ?doc cces:sourceURL ?sourceURL . }
        }
        ORDER BY ?docNum
        """
        return [
            {
                "document_uri": str(r.doc),
                "document_number": _lit_str(r.docNum),
                "document_title": _lit_str(r.docTitle),
                "source_url": _lit_str(r.sourceURL),
            }
            for r in self.graph.query(q)
        ]

    def query_provisions(
        self,
        *,
        provision_code: Optional[str] = None,
        version_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        filters = []
        bindings: dict[str, Any] = {}
        if provision_code is not None:
            filters.append("FILTER(BOUND(?code) && STR(?code) = STR(?filterCode))")
            bindings["filterCode"] = Literal(provision_code)
        if version_id is not None:
            filters.append("FILTER(BOUND(?ver) && STR(?ver) = STR(?filterVer))")
            bindings["filterVer"] = Literal(version_id)
        filter_block = "\n          ".join(filters)
        q = _PREFIX + f"""
        SELECT ?prov ?code ?ver ?ref ?status ?text ?doc ?docNum
        WHERE {{
          ?prov rdf:type cces:LegalProvision .
          OPTIONAL {{ ?prov cces:provisionCode ?code . }}
          OPTIONAL {{ ?prov cces:versionId ?ver . }}
          OPTIONAL {{ ?prov cces:legalReference ?ref . }}
          OPTIONAL {{ ?prov cces:provisionStatus ?status . }}
          OPTIONAL {{ ?prov cces:provisionText ?text . }}
          OPTIONAL {{
            ?doc cces:containsProvision ?prov .
            OPTIONAL {{ ?doc cces:documentNumber ?docNum . }}
          }}
          {filter_block}
        }}
        ORDER BY ?code
        """
        return [
            {
                "provision_uri": str(r.prov),
                "provision_code": _lit_str(r.code),
                "version_id": _lit_str(r.ver),
                "legal_reference": _lit_str(r.ref),
                "provision_status": _lit_str(r.status),
                "provision_text": _lit_str(r.text),
                "document_uri": _lit_str(r.doc),
                "document_number": _lit_str(r.docNum),
            }
            for r in self.graph.query(q, initBindings=bindings)
        ]

    def query_cost_components(
        self,
        *,
        cost_type: Optional[str] = None,
        procedure_uri: Optional[str] = None,
        component_uri: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        q = _PREFIX + """
        SELECT ?comp ?proc ?prov ?provCode ?ev ?fee
        WHERE {
          ?comp rdf:type cces:CostComponent .
          OPTIONAL { ?proc cces:hasCostComponent ?comp . }
          OPTIONAL { ?proc cces:derivedFromProvision ?prov . }
          OPTIONAL { ?prov cces:provisionCode ?provCode . }
          OPTIONAL { ?comp cces:evidenceText ?ev . }
          OPTIONAL { ?comp cces:officialFeeVND ?fee . }
        }
        ORDER BY ?comp
        """
        bindings: dict[str, Any] = {}
        if procedure_uri is not None:
            bindings["proc"] = URIRef(procedure_uri)
        if component_uri is not None:
            bindings["comp"] = URIRef(component_uri)

        rows: list[dict[str, Any]] = []
        for r in self.graph.query(q, initBindings=bindings):
            c_ref = r.comp
            inferred = sorted(
                _local_name(o)
                for _, _, o in self.graph.triples((c_ref, RDF.type, None))
                if _local_name(o) in COST_SUBCLASSES
            )
            if cost_type is not None and cost_type not in inferred:
                continue
            rows.append({
                "component_uri": str(c_ref),
                "procedure_uri": _lit_str(r.proc),
                "provision_uri": _lit_str(r.prov),
                "provision_code": _lit_str(r.provCode),
                "inferred_cost_classes": inferred,
                "evidence_text": _lit_str(r.ev),
                "official_fee_vnd": _lit_str(r.fee),
                "cost_basis_documents": [str(o) for o in self.graph.objects(c_ref, CCES_NS.costBasisDocument)],
                "cost_basis_actions": [str(o) for o in self.graph.objects(c_ref, CCES_NS.costBasisAction)],
            })
        return rows

    def query_cost_estimates(
        self,
        *,
        calculation_run_id: Optional[str] = None,
        cost_type: Optional[str] = None,
        estimate_uri: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        filters = []
        bindings: dict[str, Any] = {}
        if calculation_run_id is not None:
            filters.append("FILTER(BOUND(?runId) && STR(?runId) = STR(?filterRunId))")
            bindings["filterRunId"] = Literal(calculation_run_id)
        if estimate_uri is not None:
            bindings["est"] = URIRef(estimate_uri)
        filter_block = "\n          ".join(filters)
        q = _PREFIX + f"""
        SELECT ?est ?comp ?proc ?prov ?provCode ?amount ?annual ?once ?curr ?basis ?status ?formula ?fVer ?runId ?revId
        WHERE {{
          ?est rdf:type cces:CostEstimate .
          OPTIONAL {{ ?est cces:estimatesComponent ?comp . }}
          OPTIONAL {{ ?proc cces:hasCostEstimate ?est . }}
          OPTIONAL {{ ?proc cces:derivedFromProvision ?prov . }}
          OPTIONAL {{ ?prov cces:provisionCode ?provCode . }}
          OPTIONAL {{ ?est cces:costAmount ?amount . }}
          OPTIONAL {{ ?est cces:annualCostAmount ?annual . }}
          OPTIONAL {{ ?est cces:onceCostAmount ?once . }}
          OPTIONAL {{ ?est cces:currency ?curr . }}
          OPTIONAL {{ ?est cces:calculationBasis ?basis . }}
          OPTIONAL {{ ?est cces:calculationStatus ?status . }}
          OPTIONAL {{ ?est cces:calculationFormula ?formula . }}
          OPTIONAL {{ ?est cces:formulaVersion ?fVer . }}
          OPTIONAL {{ ?est cces:calculationRunId ?runId . }}
          OPTIONAL {{ ?est cces:knowledgeRevisionId ?revId . }}
          {filter_block}
        }}
        ORDER BY ?est
        """
        out: list[dict[str, Any]] = []
        for r in self.graph.query(q, initBindings=bindings):
            inferred: list[str] = []
            if r.comp is not None:
                inferred = sorted(
                    _local_name(o)
                    for _, _, o in self.graph.triples((r.comp, RDF.type, None))
                    if _local_name(o) in COST_SUBCLASSES
                )
            if cost_type is not None and cost_type not in inferred:
                continue
            out.append({
                "estimate_uri": str(r.est),
                "component_uri": _lit_str(r.comp),
                "procedure_uri": _lit_str(r.proc),
                "provision_uri": _lit_str(r.prov),
                "provision_code": _lit_str(r.provCode),
                "cost_type": inferred[0] if len(inferred) == 1 else (",".join(inferred) if inferred else None),
                "amount": _lit_str(r.amount),
                "annual_cost_amount": _lit_str(r.annual),
                "once_cost_amount": _lit_str(r.once),
                "currency": _lit_str(r.curr),
                "calculation_basis": _lit_str(r.basis),
                "calculation_status": _lit_str(r.status),
                "formula": _lit_str(r.formula),
                "formula_version": _lit_str(r.fVer),
                "calculation_run_id": _lit_str(r.runId),
                "knowledge_revision_id": _lit_str(r.revId),
            })
        return out

    def trace_cost_estimate(
        self,
        estimate_uri: str,
        *,
        summary_estimate: Optional[dict[str, Any]] = None,
        classification_diag: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Full traceability chain from CostEstimate to RegulatoryDocument, CostParameter & ExtractionRecord."""
        est_ref = URIRef(estimate_uri)
        missing_links: list[str] = []

        if (est_ref, RDF.type, CCES_NS.CostEstimate) not in self.graph:
            raise ValueError(f"CostEstimate URI not found in graph: {estimate_uri}")

        comp_ref = self.graph.value(est_ref, CCES_NS.estimatesComponent)
        if comp_ref is None:
            missing_links.append("MISSING_LINK:CostEstimate->estimatesComponent->CostComponent")

        proc_ref = next(self.graph.subjects(CCES_NS.hasCostEstimate, est_ref), None)
        if proc_ref is None and comp_ref is not None:
            proc_ref = next(self.graph.subjects(CCES_NS.hasCostComponent, comp_ref), None)
        if proc_ref is None:
            missing_links.append("MISSING_LINK:Procedure->hasCostEstimate/hasCostComponent")

        prov_ref = self.graph.value(proc_ref, CCES_NS.derivedFromProvision) if proc_ref else None
        if prov_ref is None:
            missing_links.append("MISSING_LINK:Procedure->derivedFromProvision->LegalProvision")

        doc_ref = next(self.graph.subjects(CCES_NS.containsProvision, prov_ref), None) if prov_ref else None
        if doc_ref is None:
            missing_links.append("MISSING_LINK:RegulatoryDocument->containsProvision->LegalProvision")

        param_refs = list(self.graph.objects(est_ref, CCES_NS.usesCostParameter))
        if not param_refs:
            missing_links.append("MISSING_LINK:CostEstimate->usesCostParameter->CostParameter")

        ext_ref = self.graph.value(proc_ref, CCES_NS.extractedBy) if proc_ref else None
        if ext_ref is None:
            missing_links.append("MISSING_LINK:Procedure->extractedBy->ExtractionRecord")

        inferred_classes = (
            sorted(
                _local_name(o)
                for _, _, o in self.graph.triples((comp_ref, RDF.type, None))
                if _local_name(o) in COST_SUBCLASSES
            )
            if comp_ref is not None
            else []
        )

        # Read CostParameter OWL snapshot properties
        owl_params: list[dict[str, Any]] = []
        for p_ref in param_refs:
            props: dict[str, str] = {}
            for prop_name in (
                "hourlyWage",
                "preparationTimeHours",
                "travelTimeHours",
                "serviceCost",
                "feeAmount",
                "investmentAmount",
                "frequencyUsed",
                "affectedEntities",
                "parameterType",
                "parameterSource",
                "parameterNotes",
            ):
                val = self.graph.value(p_ref, CCES_NS[prop_name])
                if val is not None:
                    props[prop_name] = str(val)
            owl_params.append({"parameter_uri": str(p_ref), "properties": props})

        # Subjects, actions, frequency, documents, submission methods on Procedure
        subjects = []
        actions = []
        frequency = None
        documents = []
        submission_methods = []
        if proc_ref is not None:
            for s in self.graph.objects(proc_ref, CCES_NS.hasSubject):
                s_cls = [_local_name(t) for _, _, t in self.graph.triples((s, RDF.type, None)) if str(t).startswith(str(CCES_NS))]
                subjects.append({"uri": str(s), "classes": sorted(s_cls), "text": _lit_str(self.graph.value(s, CCES_NS.subjectText))})
            for a in self.graph.objects(proc_ref, CCES_NS.hasAction):
                a_cls = [_local_name(t) for _, _, t in self.graph.triples((a, RDF.type, None)) if str(t).startswith(str(CCES_NS))]
                actions.append({"uri": str(a), "classes": sorted(a_cls), "text": _lit_str(self.graph.value(a, CCES_NS.actionText))})
            f_ref = self.graph.value(proc_ref, CCES_NS.hasFrequency)
            if f_ref is not None:
                f_cls = [_local_name(t) for _, _, t in self.graph.triples((f_ref, RDF.type, None)) if str(t).startswith(str(CCES_NS))]
                frequency = {
                    "uri": str(f_ref),
                    "classes": sorted(f_cls),
                    "frequency_per_year": _lit_str(self.graph.value(f_ref, CCES_NS.frequencyPerYear)),
                }
            for d in self.graph.objects(proc_ref, CCES_NS.usesDocument):
                documents.append({"uri": str(d), "label": _lit_str(self.graph.value(d, RDFS.comment)) or _local_name(d)})
            for sm in self.graph.objects(proc_ref, CCES_NS.hasSubmissionMethod):
                submission_methods.append({"uri": str(sm), "label": _lit_str(self.graph.value(sm, RDFS.comment)) or _local_name(sm)})

        extraction_prov = None
        if ext_ref is not None:
            extraction_prov = {
                "extraction_record_uri": str(ext_ref),
                "model_name": _lit_str(self.graph.value(ext_ref, CCES_NS.modelName)),
                "analysis_run_id": _lit_str(self.graph.value(ext_ref, CCES_NS.analysisRunId)),
                "extraction_run_id": _lit_str(self.graph.value(ext_ref, CCES_NS.extractionRunId)),
                "prompt_version": _lit_str(self.graph.value(ext_ref, CCES_NS.promptVersion)),
                "extraction_decision": _lit_str(self.graph.value(ext_ref, CCES_NS.extractionDecision)),
                "justification_text": _lit_str(self.graph.value(ext_ref, CCES_NS.justificationText)),
            }

        amount_str = _lit_str(self.graph.value(est_ref, CCES_NS.costAmount))
        formula_str = _lit_str(self.graph.value(est_ref, CCES_NS.calculationFormula))
        prov_code_str = _lit_str(self.graph.value(prov_ref, CCES_NS.provisionCode)) if prov_ref else None
        doc_num_str = _lit_str(self.graph.value(doc_ref, CCES_NS.documentNumber)) if doc_ref else None
        provenance_warnings: list[str] = []
        if not amount_str:
            provenance_warnings.append("MISSING_PROVENANCE:costAmount")
        if not formula_str:
            provenance_warnings.append("MISSING_PROVENANCE:calculationFormula")
        if not prov_code_str:
            provenance_warnings.append("MISSING_PROVENANCE:provisionCode")
        if not doc_num_str:
            provenance_warnings.append("MISSING_PROVENANCE:documentNumber")

        return {
            "estimate_uri": estimate_uri,
            "trace_complete": (len(missing_links) == 0 and len(provenance_warnings) == 0),
            "missing_links": missing_links,
            "provenance_warnings": provenance_warnings,
            "warnings": summary_estimate.get("warnings", []) if summary_estimate else [],
            "missing_parameters": summary_estimate.get("missing_parameters", []) if summary_estimate else [],
            "cost_type": inferred_classes[0] if len(inferred_classes) == 1 else (",".join(inferred_classes) if inferred_classes else None),
            "amount": amount_str,
            "annual_cost_amount": _lit_str(self.graph.value(est_ref, CCES_NS.annualCostAmount)),
            "once_cost_amount": _lit_str(self.graph.value(est_ref, CCES_NS.onceCostAmount)),
            "currency": _lit_str(self.graph.value(est_ref, CCES_NS.currency)),
            "calculation_basis": _lit_str(self.graph.value(est_ref, CCES_NS.calculationBasis)),
            "time_basis": summary_estimate.get("time_basis") if summary_estimate else None,
            "population_scope": summary_estimate.get("population_scope") if summary_estimate else None,
            "applicability_conditions": _lit_str(self.graph.value(proc_ref, CCES_NS.legalConditionText)) if proc_ref else None,
            "formula": _lit_str(self.graph.value(est_ref, CCES_NS.calculationFormula)),
            "formula_version": _lit_str(self.graph.value(est_ref, CCES_NS.formulaVersion)),
            "calculation_status": _lit_str(self.graph.value(est_ref, CCES_NS.calculationStatus)),
            "calculation_run_id": _lit_str(self.graph.value(est_ref, CCES_NS.calculationRunId)),
            "knowledge_revision_id": _lit_str(self.graph.value(est_ref, CCES_NS.knowledgeRevisionId)),
            "analysis_run_id": extraction_prov["analysis_run_id"] if extraction_prov else None,
            "parameters_used": summary_estimate.get("parameters_used", []) if summary_estimate else [],
            "owl_parameter_snapshots": owl_params,
            "cost_component": {
                "uri": str(comp_ref) if comp_ref else None,
                "inferred_classes": inferred_classes,
                "evidence_text": _lit_str(self.graph.value(comp_ref, CCES_NS.evidenceText)) if comp_ref else None,
                "official_fee_vnd": _lit_str(self.graph.value(comp_ref, CCES_NS.officialFeeVND)) if comp_ref else None,
                "cost_basis_documents": [str(o) for o in self.graph.objects(comp_ref, CCES_NS.costBasisDocument)] if comp_ref else [],
                "cost_basis_actions": [str(o) for o in self.graph.objects(comp_ref, CCES_NS.costBasisAction)] if comp_ref else [],
            },
            "procedure": {
                "uri": str(proc_ref) if proc_ref else None,
                "deadline": _lit_str(self.graph.value(proc_ref, CCES_NS.deadline)) if proc_ref else None,
                "legal_condition_text": _lit_str(self.graph.value(proc_ref, CCES_NS.legalConditionText)) if proc_ref else None,
                "subjects": subjects,
                "actions": actions,
                "frequency": frequency,
                "documents": documents,
                "submission_methods": submission_methods,
            },
            "legal_provision": {
                "uri": str(prov_ref) if prov_ref else None,
                "provision_code": _lit_str(self.graph.value(prov_ref, CCES_NS.provisionCode)) if prov_ref else None,
                "version_id": _lit_str(self.graph.value(prov_ref, CCES_NS.versionId)) if prov_ref else None,
                "legal_reference": _lit_str(self.graph.value(prov_ref, CCES_NS.legalReference)) if prov_ref else None,
                "provision_status": _lit_str(self.graph.value(prov_ref, CCES_NS.provisionStatus)) if prov_ref else None,
                "provision_text": _lit_str(self.graph.value(prov_ref, CCES_NS.provisionText)) if prov_ref else None,
            },
            "regulatory_document": {
                "uri": str(doc_ref) if doc_ref else None,
                "document_number": _lit_str(self.graph.value(doc_ref, CCES_NS.documentNumber)) if doc_ref else None,
                "document_title": _lit_str(self.graph.value(doc_ref, CCES_NS.documentTitle)) if doc_ref else None,
                "source_url": _lit_str(self.graph.value(doc_ref, CCES_NS.sourceURL)) if doc_ref else None,
            },
            "extraction_provenance": extraction_prov,
            "classification_diagnostics": classification_diag,
            "classification_diagnostics_note": (
                "RDFLib structural rule-condition diagnostic only; NOT a formal Pellet proof."
                if classification_diag
                else None
            ),
        }
