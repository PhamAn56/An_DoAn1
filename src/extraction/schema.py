"""Controlled Vocabulary (loaded directly from CCES TBox v1.0.0) & JSON Schema Contract."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from rdflib import Graph, Namespace, RDFS

CCES_NAMESPACE = Namespace("https://example.org/cces/ontology#")
ONTOLOGY_SCHEMA_VERSION = "1.0.0"
EXTRACTION_SCHEMA_VERSION = "1.0.0"

DEFAULT_TBOX_PATH = (
    Path(__file__).resolve().parents[2]
    / "ontology"
    / "cces_tbox_v1"
    / "generated"
    / "cces_tbox.owl"
)

ACTOR_ROLES = ("REGULATED_ENTITY", "GOVERNMENT_ENFORCEMENT", "MIXED")
VALIDATION_STATUSES = ("VALID", "REVIEW_REQUIRED", "FAILED")


@dataclass(frozen=True)
class ControlledVocabulary:
    subjects: tuple[str, ...]
    actions: tuple[str, ...]
    frequencies: tuple[str, ...]
    forbidden_cost_classes: tuple[str, ...]
    ontology_path: str
    ontology_schema_version: str = ONTOLOGY_SCHEMA_VERSION


def load_controlled_vocabulary(tbox_path: Path | str = DEFAULT_TBOX_PATH) -> ControlledVocabulary:
    """Load valid OWL class names directly from cces_tbox.owl (never invent classes)."""
    path = Path(tbox_path)
    if not path.is_file():
        raise FileNotFoundError(f"CCES TBox not found: {path}")

    g = Graph().parse(path)

    def subclasses_of(parent_name: str) -> tuple[str, ...]:
        return tuple(
            sorted(
                str(s).split("#")[-1]
                for s in g.subjects(RDFS.subClassOf, CCES_NAMESPACE[parent_name])
            )
        )

    subjects = subclasses_of("Subject")
    actions = subclasses_of("AdministrativeAction")
    frequencies = subclasses_of("Frequency")
    costs = subclasses_of("CostComponent")

    if not subjects or not actions or not frequencies:
        raise ValueError(f"Failed to load Controlled Vocabulary from {path}")

    return ControlledVocabulary(
        subjects=subjects,
        actions=actions,
        frequencies=frequencies,
        forbidden_cost_classes=costs,
        ontology_path=str(path),
    )


def build_llm_output_schema(vocab: ControlledVocabulary) -> dict:
    """JSON Schema for raw LLM extraction response (forbids SWRL cost_types & CostEstimate)."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "CCES_LLM_Extraction_Output_v1",
        "type": "object",
        "additionalProperties": False,
        "required": [
            "is_compliance_cost",
            "justification",
            "needs_context",
            "cross_references",
            "obligations",
        ],
        "properties": {
            "is_compliance_cost": {"type": ["boolean", "null"]},
            "justification": {"type": "string", "minLength": 1},
            "needs_context": {"type": "boolean"},
            "cross_references": {
                "type": "array",
                "items": {"type": "string", "minLength": 1},
            },
            "obligations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "subjects",
                        "actions",
                        "frequency_raw",
                        "frequency_standard",
                        "documents",
                        "submission_methods",
                        "deadline",
                        "legal_conditions",
                        "official_fee_vnd",
                        "evidence_text",
                        "is_compliance_cost",
                    ],
                    "properties": {
                        "subjects": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": ["raw", "standard"],
                                "properties": {
                                    "raw": {"type": "string", "minLength": 1},
                                    "standard": {
                                        "type": ["string", "null"],
                                        "enum": list(vocab.subjects) + [None],
                                    },
                                },
                            },
                        },
                        "actions": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": ["raw", "standard"],
                                "properties": {
                                    "raw": {"type": "string", "minLength": 1},
                                    "standard": {
                                        "type": ["string", "null"],
                                        "enum": list(vocab.actions) + [None],
                                    },
                                },
                            },
                        },
                        "frequency_raw": {"type": ["string", "null"]},
                        "frequency_standard": {
                            "type": ["string", "null"],
                            "enum": list(vocab.frequencies) + [None],
                        },
                        "documents": {
                            "type": "array",
                            "items": {"type": "string", "minLength": 1},
                        },
                        "submission_methods": {
                            "type": "array",
                            "items": {"type": "string", "minLength": 1},
                        },
                        "deadline": {"type": ["string", "null"]},
                        "legal_conditions": {"type": ["string", "null"]},
                        "official_fee_vnd": {
                            "type": ["number", "string", "null"],
                        },
                        "evidence_text": {"type": "string", "minLength": 1},
                        "is_compliance_cost": {"type": ["boolean", "null"]},
                        "actor_role": {
                            "type": ["string", "null"],
                            "enum": list(ACTOR_ROLES) + [None],
                        },
                    },
                },
            },
        },
    }


def make_snapshot_obligation_id(provision_id: str, index: int) -> str:
    """Deterministic obligation_id within a single extraction snapshot (1-based index).

    NOTE: Stable only within one extraction snapshot; cross-revision alignment is
    deferred to Task 10/14.
    """
    return f"{provision_id}__OBL_{index:02d}"
