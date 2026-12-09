"""CCES Task 09 — LLM Information Extraction package (Stage 1, Stage 2 & Validation).

Refactored from VieCCE src/core/step2_extract.py and src/utils/step2_5_split_data.py.
Designed to be called directly from Backend services (no CLI dependency).
"""
from .dataset_loader import (
    OFFICIAL_DATASET_SHA256,
    DatasetIntegrityError,
    DatasetLoader,
    LegalDocumentRecord,
    LegalProvisionRecord,
)
from .schema import (
    EXTRACTION_SCHEMA_VERSION,
    ONTOLOGY_SCHEMA_VERSION,
    ControlledVocabulary,
    build_llm_output_schema,
    load_controlled_vocabulary,
)
from .prompt import PROMPT_VERSION, build_system_prompt, build_user_prompt
from .validator import (
    STATUS_FAILED,
    STATUS_REVIEW_REQUIRED,
    STATUS_VALID,
    ExtractionValidator,
    ValidationResult,
)
from .client import (
    ExtractionCache,
    ExtractionClientConfig,
    GeminiExtractionClient,
    LLMClientError,
    LLMCompletionResult,
    OpenAICompatibleExtractionClient,
    adapt_schema_for_gemini,
    compute_cache_key,
    create_extraction_client,
)
from .service import ExtractionService

__all__ = [
    "OFFICIAL_DATASET_SHA256",
    "DatasetIntegrityError",
    "DatasetLoader",
    "LegalDocumentRecord",
    "LegalProvisionRecord",
    "EXTRACTION_SCHEMA_VERSION",
    "ONTOLOGY_SCHEMA_VERSION",
    "ControlledVocabulary",
    "build_llm_output_schema",
    "load_controlled_vocabulary",
    "PROMPT_VERSION",
    "build_system_prompt",
    "build_user_prompt",
    "STATUS_VALID",
    "STATUS_REVIEW_REQUIRED",
    "STATUS_FAILED",
    "ExtractionValidator",
    "ValidationResult",
    "ExtractionCache",
    "ExtractionClientConfig",
    "GeminiExtractionClient",
    "LLMClientError",
    "LLMCompletionResult",
    "OpenAICompatibleExtractionClient",
    "adapt_schema_for_gemini",
    "compute_cache_key",
    "create_extraction_client",
    "ExtractionService",
]
