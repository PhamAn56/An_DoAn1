"""Cytoscape.js-Compatible Knowledge Graph Explorer Payload Builder (Task 13).

Extracts clean business subgraphs (excluding TBox axioms, RDF lists, SWRL atoms,
and technical blank nodes), guaranteeing unique node/edge IDs and zero dangling edges.
"""
from __future__ import annotations

from collections import deque
from typing import Any, Optional

from rdflib import BNode, Graph, Namespace, RDF, RDFS, URIRef

CCES_NS = Namespace("https://example.org/cces/ontology#")

BUSINESS_ENTITY_TYPES = frozenset({
    "RegulatoryDocument",
    "LegalProvision",
    "Procedure",
    "ComplianceObligation",
    "Subject",
    "Enterprise",
    "GovernmentAgency",
    "Individual",
    "Organization",
    "Hybrid",
    "AdministrativeAction",
    "ReportingAction",
    "FilingAction",
    "RegistrationAction",
    "DisclosureAction",
    "RecordKeepingAction",
    "PermitApplicationAction",
    "InspectionAction",
    "TrainingAction",
    "FeePaymentAction",
    "InvestmentAction",
    "Frequency",
    "AnnualFrequency",
    "QuarterlyFrequency",
    "MonthlyFrequency",
    "OneTimeFrequency",
    "AdHocFrequency",
    "Document",
    "SubmissionMethod",
    "CostComponent",
    "AdministrativeCost",
    "InvestmentCost",
    "FeeCost",
    "LegalRiskCost",
    "InformalCost",
    "CostEstimate",
    "CostParameter",
    "ExtractionRecord",
})

BUSINESS_OBJECT_PROPERTIES = frozenset({
    "containsProvision",
    "createsObligation",
    "derivedFromProvision",
    "extractedBy",
    "hasSubject",
    "hasAction",
    "hasFrequency",
    "usesDocument",
    "hasSubmissionMethod",
    "hasCostComponent",
    "hasCostEstimate",
    "costBasisDocument",
    "costBasisAction",
    "estimatesComponent",
    "usesCostParameter",
    "managedBy",
})


def _local(uri: Any) -> str:
    s = str(uri)
    return s.split("#")[-1] if "#" in s else s.rsplit("/", 1)[-1]


def _pick_entity_type(classes: set[str]) -> Optional[str]:
    specific = [
        c for c in sorted(classes)
        if c in BUSINESS_ENTITY_TYPES
        and c not in {"ComplianceObligation", "Subject", "AdministrativeAction", "Frequency", "CostComponent"}
    ]
    if specific:
        return specific[0]
    generic = [c for c in sorted(classes) if c in BUSINESS_ENTITY_TYPES]
    return generic[0] if generic else None


class GraphExplorerBuilder:
    """Builds Cytoscape.js-ready business subgraph JSON from a CCES RDF Graph."""

    def __init__(self, graph: Graph) -> None:
        self.graph = graph

    def _business_nodes_map(self) -> dict[URIRef, str]:
        node_types: dict[URIRef, set[str]] = {}
        for s, _, o in self.graph.triples((None, RDF.type, None)):
            if isinstance(s, BNode) or isinstance(o, BNode):
                continue
            if str(o).startswith(str(CCES_NS)):
                cls_name = _local(o)
                if cls_name in BUSINESS_ENTITY_TYPES:
                    node_types.setdefault(s, set()).add(cls_name)
        result: dict[URIRef, str] = {}
        for uri, classes in node_types.items():
            et = _pick_entity_type(classes)
            if et:
                result[uri] = et
        return result

    def _node_payload(self, uri: URIRef, entity_type: str) -> dict[str, Any]:
        props: dict[str, Any] = {}
        for p, o in self.graph.predicate_objects(uri):
            if isinstance(o, BNode) or isinstance(o, URIRef):
                continue
            if str(p).startswith(str(CCES_NS)) or p == RDFS.comment:
                key = _local(p) if str(p).startswith(str(CCES_NS)) else "comment"
                props[key] = str(o)

        label = (
            props.get("provisionCode")
            or props.get("documentNumber")
            or props.get("costAmount")
            or props.get("actionText")
            or props.get("subjectText")
            or props.get("comment")
            or _local(uri)
        )
        return {
            "id": str(uri),
            "label": str(label)[:80],
            "entity_type": entity_type,
            "properties": props,
        }

    def build_subgraph(
        self,
        *,
        root_uri: Optional[str] = None,
        version_id: str = "",
        review_status: str = "DRAFT_PENDING_REVIEW",
        is_preview: bool = True,
    ) -> dict[str, Any]:
        biz_map = self._business_nodes_map()
        warnings: list[str] = []
        if is_preview:
            warnings.append("PREVIEW_UNCONFIRMED: Graph reflects unconfirmed draft/preview knowledge.")

        # Collect all valid business edges (both endpoints in biz_map)
        all_edges: list[tuple[URIRef, str, URIRef]] = []
        adj: dict[URIRef, set[URIRef]] = {}
        for s, p, o in self.graph:
            if isinstance(s, BNode) or isinstance(o, BNode):
                continue
            if s in biz_map and o in biz_map and str(p).startswith(str(CCES_NS)):
                rel = _local(p)
                if rel in BUSINESS_OBJECT_PROPERTIES:
                    all_edges.append((s, rel, o))
                    adj.setdefault(s, set()).add(o)
                    adj.setdefault(o, set()).add(s)

        if root_uri is not None:
            r_ref = URIRef(root_uri)
            if r_ref not in biz_map:
                raise ValueError(f"Root URI is not a business entity in this KG: {root_uri}")
            visited: set[URIRef] = {r_ref}
            q: deque[URIRef] = deque([r_ref])
            while q:
                curr = q.popleft()
                for nxt in adj.get(curr, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        q.append(nxt)
            selected_nodes = visited
        else:
            selected_nodes = set(biz_map.keys())

        nodes = [
            self._node_payload(u, biz_map[u])
            for u in sorted(selected_nodes, key=str)
        ]
        node_ids = {n["id"] for n in nodes}

        seen_edge_ids: set[str] = set()
        edges: list[dict[str, Any]] = []
        for s, rel, o in sorted(all_edges, key=lambda x: (str(x[0]), x[1], str(x[2]))):
            s_id, o_id = str(s), str(o)
            if s_id in node_ids and o_id in node_ids:
                eid = f"{s_id}|{rel}|{o_id}"
                if eid not in seen_edge_ids:
                    seen_edge_ids.add(eid)
                    edges.append({
                        "id": eid,
                        "source": s_id,
                        "target": o_id,
                        "relationship": rel,
                    })

        return {
            "nodes": nodes,
            "edges": edges,
            "metadata": {
                "version_id": version_id,
                "root_uri": root_uri,
                "review_status": review_status,
                "is_preview_unconfirmed": is_preview,
                "node_count": len(nodes),
                "edge_count": len(edges),
            },
            "warnings": warnings,
        }
