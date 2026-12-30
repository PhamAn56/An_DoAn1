"""Task 09 — Offline Unit & Regression Tests (19 core + 10 Google Gemini tests = 29 scenarios).

All LLM responses in this suite are deterministic synthetic/mock fixtures.
Mock results are NOT actual LLM extraction results.
Zero real API calls; no GEMINI_API_KEY or DEEPSEEK_API_KEY required.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.extraction import (
    EXTRACTION_SCHEMA_VERSION,
    OFFICIAL_DATASET_SHA256,
    DatasetIntegrityError,
    DatasetLoader,
    ExtractionCache,
    ExtractionClientConfig,
    ExtractionService,
    ExtractionValidator,
    GeminiExtractionClient,
    LLMClientError,
    LegalProvisionRecord,
    OpenAICompatibleExtractionClient,
    PROMPT_VERSION,
    STATUS_FAILED,
    STATUS_REVIEW_REQUIRED,
    STATUS_VALID,
    adapt_schema_for_gemini,
    build_user_prompt,
    compute_cache_key,
    create_extraction_client,
    load_controlled_vocabulary,
)
from src.extraction.dataset_loader import FORBIDDEN_ANNOTATION_FIELDS, compute_text_sha256

WORKBOOK_PATH = PROJECT_ROOT / "data" / "input" / "Legal_Compliance_Dataset_v2.xlsx"
TBOX_PATH = PROJECT_ROOT / "ontology" / "cces_tbox_v1" / "generated" / "cces_tbox.owl"


class MockTransport:
    """Injectable mock transport mimicking OpenAI chat.completions.create."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        self.calls += 1
        item = self._responses[min(self.calls - 1, len(self._responses) - 1)]
        if isinstance(item, Exception):
            raise item
        msg = type("Msg", (), {"content": item})()
        choice = type("Choice", (), {"message": msg})()
        return type("Resp", (), {"choices": [choice]})()


class MockGeminiTransport:
    """Injectable mock transport mimicking Google Gemini REST v1beta transport."""

    def __init__(self, responses, models=None):
        self._responses = list(responses)
        self._models = list(models or [])
        self.calls = 0
        self.list_calls = 0
        self.recorded_requests = []

    def list_models(self, timeout=30.0):
        self.list_calls += 1
        return list(self._models)

    def generate_content(self, *, model, body, timeout=60.0):
        self.calls += 1
        self.recorded_requests.append({"model": model, "body": body, "timeout": timeout})
        item = self._responses[min(self.calls - 1, len(self._responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item


def make_gemini_payload(
    text: str,
    *,
    model_version: str = "gemini-2.5-flash",
    response_id: str = "resp_mock_01",
    prompt_tokens: int = 120,
    candidates_tokens: int = 85,
    total_tokens: int = 205,
) -> dict:
    return {
        "candidates": [
            {
                "content": {
                    "role": "model",
                    "parts": [{"text": text}],
                },
                "finishReason": "STOP",
            }
        ],
        "usageMetadata": {
            "promptTokenCount": prompt_tokens,
            "candidatesTokenCount": candidates_tokens,
            "totalTokenCount": total_tokens,
        },
        "modelVersion": model_version,
        "responseId": response_id,
    }


def make_synthetic_provision(prov_id: str, text: str, version_id: str = "V1_ND135") -> LegalProvisionRecord:
    return LegalProvisionRecord(
        provision_id=prov_id,
        document_id="DOC01",
        version_id=version_id,
        provision_code="1.0.0.0",
        provision_text=text,
        change_type="Baseline",
        related_provision_id=None,
        legal_reference="Synthetic test fixture",
        provision_status="Active",
        source_text_hash=compute_text_sha256(text),
    )


class TestTask09OfflineExtraction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vocab = load_controlled_vocabulary(TBOX_PATH)
        cls.validator = ExtractionValidator(cls.vocab)
        cls.loader = DatasetLoader(WORKBOOK_PATH, expected_sha256=OFFICIAL_DATASET_SHA256)

    # 1. Dataset hash & 4-sheet structure
    def test_01_dataset_hash_and_structure(self):
        self.assertEqual(self.loader.actual_sha256, OFFICIAL_DATASET_SHA256)
        self.assertEqual(self.loader.sheet_counts["Legal_Documents"], 4)
        self.assertEqual(self.loader.sheet_counts["Legal_Provisions"], 159)
        self.assertEqual(self.loader.sheet_counts["Data_Annotation"], 159)
        self.assertEqual(self.loader.sheet_counts["Cost_Parameters"], 56)
        with self.assertRaises(DatasetIntegrityError):
            DatasetLoader(WORKBOOK_PATH, expected_sha256="0" * 64)

    # 2. Select document & version; enforce single-version scope; Active vs Repealed vs Reference
    def test_02_select_document_version_and_status(self):
        self.assertEqual(self.loader.list_versions(), ["V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243"])
        non_ref_docs = self.loader.list_documents(include_reference=False)
        self.assertEqual([d.document_id for d in non_ref_docs], ["DOC01", "DOC02", "DOC03"])
        self.assertTrue(self.loader.documents["REF01"].is_reference_only)

        v1 = self.loader.select_provisions(version_id="V1_ND135")
        v2 = self.loader.select_provisions(version_id="V2_ND58_PRE")
        v3_active = self.loader.select_provisions(version_id="V3_ND58_POST243", include_repealed=False)
        v3_all = self.loader.select_provisions(version_id="V3_ND58_POST243", include_repealed=True)
        self.assertEqual(len(v1), 59)
        self.assertEqual(len(v2), 47)
        self.assertEqual(len(v3_all), 53)
        self.assertEqual(len(v3_active), 52)  # V3_ND58_3_22_0_0 is Repealed
        self.assertTrue(self.loader.get_provision("V3_ND58_3_22_0_0").is_repealed)

        # Multi-version scope blocked by default
        with self.assertRaises(ValueError):
            self.loader.select_provisions(provision_ids=["V1_ND135_2_6_1_0", "V2_ND58_3_12_1_0"])

    # 3. Single provision with one obligation
    def test_03_single_obligation_valid(self):
        src = "Tổ chức gửi thông báo công suất lắp đặt đến Sở Công Thương trước khi lắp đặt."
        resp = {
            "is_compliance_cost": True,
            "justification": "Quy định nghĩa vụ gửi thông báo đến Sở Công Thương.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "gửi thông báo công suất lắp đặt", "standard": "FilingAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": ["thông báo công suất lắp đặt"],
                    "submission_methods": [],
                    "deadline": "trước khi lắp đặt",
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Tổ chức gửi thông báo công suất lắp đặt đến Sở Công Thương trước khi lắp đặt.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_03", source_text=src)
        self.assertEqual(res.status, STATUS_VALID)
        self.assertEqual(len(res.normalized_data["obligations"]), 1)
        self.assertEqual(res.normalized_data["obligations"][0]["obligation_id"], "SYN_03__OBL_01")

    # 4. Multiple obligations with distinct subjects preserved separately
    def test_04_multiple_obligations_distinct_subjects(self):
        src = "Tổ chức gửi thông báo đến UBND cấp xã. UBND cấp xã tổng hợp, hằng năm báo cáo UBND cấp tỉnh."
        resp = {
            "is_compliance_cost": True,
            "justification": "Có hai nghĩa vụ tách biệt theo hai chủ thể khác nhau.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "gửi thông báo", "standard": "FilingAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": ["thông báo"],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Tổ chức gửi thông báo đến UBND cấp xã.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                },
                {
                    "subjects": [{"raw": "UBND cấp xã", "standard": "GovernmentAgency"}],
                    "actions": [{"raw": "tổng hợp, hằng năm báo cáo UBND cấp tỉnh", "standard": "ReportingAction"}],
                    "frequency_raw": "hằng năm",
                    "frequency_standard": "AnnualFrequency",
                    "documents": ["báo cáo"],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "UBND cấp xã tổng hợp, hằng năm báo cáo UBND cấp tỉnh.",
                    "is_compliance_cost": False,
                    "actor_role": "GOVERNMENT_ENFORCEMENT",
                },
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_04", source_text=src)
        self.assertEqual(res.status, STATUS_REVIEW_REQUIRED)  # due to GOVERNMENT_ENFORCEMENT warning
        self.assertEqual(len(res.normalized_data["obligations"]), 2)
        self.assertEqual(res.normalized_data["obligations"][0]["subjects"][0]["raw"], "Tổ chức")
        self.assertEqual(res.normalized_data["obligations"][1]["subjects"][0]["raw"], "UBND cấp xã")

    # 5. Multiple actions in one obligation without Cartesian product
    def test_05_multiple_actions_no_cartesian_product(self):
        src = "Chủ đầu tư phải đầu tư, lắp đặt công tơ đo đếm và thiết bị truyền dữ liệu từ xa."
        resp = {
            "is_compliance_cost": True,
            "justification": "Một chủ thể thực hiện hai hành động đầu tư liên kết trong cùng nghĩa vụ.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Chủ đầu tư", "standard": "Enterprise"}],
                    "actions": [
                        {"raw": "đầu tư, lắp đặt công tơ đo đếm", "standard": "InvestmentAction"},
                        {"raw": "lắp đặt thiết bị truyền dữ liệu từ xa", "standard": "InvestmentAction"},
                    ],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": [],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Chủ đầu tư phải đầu tư, lắp đặt công tơ đo đếm và thiết bị truyền dữ liệu từ xa.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_05", source_text=src)
        self.assertEqual(res.status, STATUS_VALID)
        self.assertEqual(len(res.normalized_data["obligations"]), 1)
        self.assertEqual(len(res.normalized_data["obligations"][0]["actions"]), 2)

    # 6. No explicit frequency -> kept as None (NOT defaulted to OneTimeFrequency)
    def test_06_missing_frequency_not_defaulted(self):
        src = "Doanh nghiệp lưu giữ hồ sơ kiểm định thiết bị tại cơ sở."
        resp = {
            "is_compliance_cost": True,
            "justification": "Nghĩa vụ lưu giữ hồ sơ không nêu rõ tần suất.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Doanh nghiệp", "standard": "Enterprise"}],
                    "actions": [{"raw": "lưu giữ hồ sơ kiểm định thiết bị", "standard": "RecordKeepingAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": ["hồ sơ kiểm định thiết bị"],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Doanh nghiệp lưu giữ hồ sơ kiểm định thiết bị tại cơ sở.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_06", source_text=src)
        self.assertEqual(res.status, STATUS_VALID)
        self.assertIsNone(res.normalized_data["obligations"][0]["frequency_standard"])

    # 7. Legal condition preserved
    def test_07_legal_condition_preserved(self):
        src = "Đối với nguồn điện có công suất lắp đặt từ 100 kW trở lên, tổ chức trang bị thiết bị kết nối giám sát."
        resp = {
            "is_compliance_cost": True,
            "justification": "Có điều kiện công suất từ 100 kW trở lên.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "trang bị thiết bị kết nối giám sát", "standard": "InvestmentAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": [],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": "nguồn điện có công suất lắp đặt từ 100 kW trở lên",
                    "official_fee_vnd": None,
                    "evidence_text": "Đối với nguồn điện có công suất lắp đặt từ 100 kW trở lên, tổ chức trang bị thiết bị kết nối giám sát.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_07", source_text=src)
        self.assertEqual(res.status, STATUS_VALID)
        self.assertIn("100 kW", res.normalized_data["obligations"][0]["legal_conditions"])

    # 8. Mandatory document extracted & self-regulation name flagged
    def test_08_mandatory_document_and_self_regulation_warning(self):
        src = "Tổ chức nộp Thông báo theo Mẫu số 01 theo Nghị định này."
        resp = {
            "is_compliance_cost": True,
            "justification": "Có hồ sơ Thông báo theo Mẫu số 01.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "nộp Thông báo theo Mẫu số 01", "standard": "FilingAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": ["Thông báo theo Mẫu số 01", "Nghị định này"],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Tổ chức nộp Thông báo theo Mẫu số 01 theo Nghị định này.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_08", source_text=src)
        self.assertEqual(res.status, STATUS_REVIEW_REQUIRED)
        self.assertTrue(any("SUSPECT_REGULATION_AS_DOCUMENT" in w for w in res.warnings))

    # 9. Cross-reference with insufficient context
    def test_09_cross_reference_needs_context(self):
        src = "Tổ chức thực hiện theo quy định tại khoản 1 Điều 12 Nghị định này."
        resp = {
            "is_compliance_cost": None,
            "justification": "Điều khoản chỉ dẫn chiếu sang khoản 1 Điều 12, thiếu ngữ cảnh đầy đủ.",
            "needs_context": True,
            "cross_references": ["khoản 1 Điều 12 Nghị định này"],
            "obligations": [],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_09", source_text=src)
        self.assertEqual(res.status, STATUS_REVIEW_REQUIRED)
        self.assertIsNone(res.normalized_data["is_compliance_cost"])  # never turned into False
        self.assertTrue(res.normalized_data["needs_context"])

    # 10. Fee obligation without known official fee -> null (NOT 0)
    def test_10_fee_obligation_unknown_amount_kept_null(self):
        src = "Tổ chức nộp lệ phí thẩm định cấp giấy phép hoạt động điện lực theo quy định của Bộ Tài chính."
        resp = {
            "is_compliance_cost": True,
            "justification": "Có nghĩa vụ nộp lệ phí nhưng chưa nêu số tiền cụ thể.",
            "needs_context": True,
            "cross_references": ["quy định của Bộ Tài chính"],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "nộp lệ phí thẩm định cấp giấy phép hoạt động điện lực", "standard": "FeePaymentAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": [],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": "Unknown",
                    "evidence_text": "Tổ chức nộp lệ phí thẩm định cấp giấy phép hoạt động điện lực",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_10", source_text=src)
        self.assertEqual(res.status, STATUS_REVIEW_REQUIRED)
        self.assertIsNone(res.normalized_data["obligations"][0]["official_fee_vnd"])
        # Non-positive fee (0) must FAIL
        resp["obligations"][0]["official_fee_vnd"] = 0
        res_zero = self.validator.validate_raw_response(resp, provision_id="SYN_10", source_text=src)
        self.assertEqual(res_zero.status, STATUS_FAILED)

    # 11. Non-cost provision with grounded explanation
    def test_11_no_cost_provision_valid(self):
        src = "Điện mặt trời mái nhà là điện được sản xuất từ các tấm quang điện."
        resp = {
            "is_compliance_cost": False,
            "justification": "Điều khoản chỉ giải thích từ ngữ, không đặt ra nghĩa vụ tuân thủ.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_11", source_text=src)
        self.assertEqual(res.status, STATUS_VALID)
        self.assertFalse(res.normalized_data["is_compliance_cost"])

    # 12. Invalid JSON -> FAILED (NOT No Cost)
    def test_12_invalid_json_fails(self):
        res = self.validator.validate_raw_response("{broken json", provision_id="SYN_12", source_text="abc")
        self.assertEqual(res.status, STATUS_FAILED)
        self.assertIsNone(res.normalized_data)
        self.assertTrue(any("INVALID_JSON" in e for e in res.errors))

    # 13. Missing required field -> FAILED
    def test_13_missing_required_field_fails(self):
        resp = {"justification": "Thiếu is_compliance_cost", "needs_context": False, "cross_references": [], "obligations": []}
        res = self.validator.validate_raw_response(resp, provision_id="SYN_13", source_text="abc")
        self.assertEqual(res.status, STATUS_FAILED)
        self.assertTrue(any("is_compliance_cost" in e for e in res.errors))

    # 14. Invalid Controlled Vocabulary enum -> FAILED (while null is allowed -> REVIEW_REQUIRED)
    def test_14_invalid_controlled_vocabulary_fails(self):
        src = "Tổ chức gửi báo cáo."
        bad = {
            "is_compliance_cost": True,
            "justification": "Test invalid enum.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "InventedSubjectClass"}],
                    "actions": [{"raw": "gửi báo cáo", "standard": "ReportingAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": [],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Tổ chức gửi báo cáo.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res_bad = self.validator.validate_raw_response(bad, provision_id="SYN_14", source_text=src)
        self.assertEqual(res_bad.status, STATUS_FAILED)

        bad["obligations"][0]["subjects"][0]["standard"] = None
        res_null = self.validator.validate_raw_response(bad, provision_id="SYN_14", source_text=src)
        self.assertEqual(res_null.status, STATUS_REVIEW_REQUIRED)

    # 15. Evidence not found in source text -> FAILED
    def test_15_ungrounded_evidence_fails(self):
        src = "Tổ chức gửi thông báo đến Sở Công Thương."
        resp = {
            "is_compliance_cost": True,
            "justification": "Test fabricated evidence.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "gửi thông báo", "standard": "FilingAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": [],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Câu này do LLM tự bịa không có trong điều khoản gốc.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }
        res = self.validator.validate_raw_response(resp, provision_id="SYN_15", source_text=src)
        self.assertEqual(res.status, STATUS_FAILED)
        self.assertTrue(any("EVIDENCE_NOT_GROUNDED" in e for e in res.errors))

    # 16. API timeout & retry exhaustion via mock (no real API key needed)
    def test_16_api_timeout_and_retry_exhaustion(self):
        transport = MockTransport([TimeoutError("simulated timeout")])
        cfg = ExtractionClientConfig(max_retries=2, retry_backoff_seconds=0.0, max_total_calls=5)
        client = OpenAICompatibleExtractionClient(cfg, transport=transport)
        service = ExtractionService(client=client, vocab=self.vocab)
        prov = make_synthetic_provision("SYN_16", "Tổ chức gửi thông báo.")
        out = service.extract_provision(prov)
        self.assertEqual(out["validation_status"], STATUS_FAILED)
        self.assertEqual(transport.calls, 3)  # 1 initial + 2 retries
        self.assertTrue(any("API_ERROR" in e for e in out["validation_errors"]))

    # 17. Cache hit & cache invalidation + no overwrite of previous run output
    def test_17_cache_hit_and_invalidation(self):
        src = "Tổ chức gửi báo cáo định kỳ hằng năm."
        valid_json = json.dumps({
            "is_compliance_cost": True,
            "justification": "Có nghĩa vụ gửi báo cáo hằng năm.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "gửi báo cáo định kỳ", "standard": "ReportingAction"}],
                    "frequency_raw": "hằng năm",
                    "frequency_standard": "AnnualFrequency",
                    "documents": ["báo cáo định kỳ"],
                    "submission_methods": [],
                    "deadline": None,
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": "Tổ chức gửi báo cáo định kỳ hằng năm.",
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }, ensure_ascii=False)

        with tempfile.TemporaryDirectory() as tmp:
            cache = ExtractionCache(Path(tmp) / "cache")
            transport = MockTransport([valid_json])
            client = OpenAICompatibleExtractionClient(
                ExtractionClientConfig(max_retries=0, retry_backoff_seconds=0.0),
                transport=transport,
            )
            service = ExtractionService(client=client, vocab=self.vocab, cache=cache)
            prov = make_synthetic_provision("SYN_17", src)

            r1 = service.extract_provision(prov, extraction_run_id="run_a")
            r2 = service.extract_provision(prov, extraction_run_id="run_b")
            self.assertEqual(r1["validation_status"], STATUS_VALID)
            self.assertFalse(r1["metadata"]["cache_hit"])
            self.assertTrue(r2["metadata"]["cache_hit"])
            self.assertEqual(transport.calls, 1)

            # Invalidate cache when prompt_version or context changes
            k1 = compute_cache_key(
                provision_id=prov.provision_id,
                version_id=prov.version_id,
                source_text_hash=prov.source_text_hash,
                model_name=client.model_name,
                prompt_version=PROMPT_VERSION,
                schema_version=EXTRACTION_SCHEMA_VERSION,
            )
            k2 = compute_cache_key(
                provision_id=prov.provision_id,
                version_id=prov.version_id,
                source_text_hash=prov.source_text_hash,
                model_name=client.model_name,
                prompt_version="cces_extract_v1.0.1",
                schema_version=EXTRACTION_SCHEMA_VERSION,
            )
            self.assertNotEqual(k1, k2)

            # Batch output refuses overwrite
            out_file = Path(tmp) / "run_out.json"
            service.extract_batch([prov], extraction_run_id="run_c", output_path=out_file)
            with self.assertRaises(FileExistsError):
                service.extract_batch([prov], extraction_run_id="run_d", output_path=out_file)

    # 18. Anti-label-leakage check (input boundary + output SWRL rejection)
    def test_18_no_label_leakage(self):
        real_prov = self.loader.get_provision("V1_ND135_2_7_6_0")
        ext_in = real_prov.to_extraction_input()
        self.assertEqual(set(ext_in.keys()) & FORBIDDEN_ANNOTATION_FIELDS, set())

        # Injecting any annotation column must raise ValueError
        poisoned = dict(ext_in)
        poisoned["administrative_cost"] = 1
        with self.assertRaises(ValueError):
            build_user_prompt(poisoned)

        # Output containing pre-assigned SWRL cost class must FAIL
        leaked_resp = {
            "is_compliance_cost": True,
            "justification": "Leaked SWRL class.",
            "needs_context": False,
            "cross_references": [],
            "cost_types": ["AdministrativeCost"],
            "obligations": [],
        }
        res = self.validator.validate_raw_response(leaked_resp, provision_id="SYN_18", source_text="abc")
        self.assertEqual(res.status, STATUS_FAILED)
        self.assertTrue(any("FORBIDDEN_SWRL_OR_LABEL_FIELD" in e for e in res.errors))

    # 19. Fast-fail on non-retryable HTTP 401/402/404 (0 wasted retries)
    def test_19_fast_fail_on_auth_or_model_error(self):
        class AuthErr(Exception):
            status_code = 401

        transport = MockTransport([AuthErr("Unauthorized")])
        cfg = ExtractionClientConfig(max_retries=2, retry_backoff_seconds=0.0, max_total_calls=10)
        client = OpenAICompatibleExtractionClient(cfg, transport=transport)
        service = ExtractionService(client=client, vocab=self.vocab)
        prov = make_synthetic_provision("SYN_19", "Tổ chức gửi thông báo.")
        out = service.extract_provision(prov)
        self.assertEqual(out["validation_status"], STATUS_FAILED)
        self.assertEqual(transport.calls, 1)  # Fast-failed immediately without wasting retries!
        self.assertEqual(client.total_retries, 0)

    # 20. Gemini request construction (systemInstruction, contents, responseJsonSchema, thinkingConfig)
    def test_20_gemini_request_construction(self):
        cfg = ExtractionClientConfig(
            provider="gemini",
            model_name="gemini-2.5-flash",
            temperature=0.0,
            max_tokens=2048,
            disable_thinking=True,
        )
        client = GeminiExtractionClient(cfg, transport=MockGeminiTransport([]))
        body = client.build_request_body(
            "SYS PROMPT",
            "USER PROMPT",
            response_schema=self.validator.schema,
        )
        self.assertEqual(body["systemInstruction"]["parts"][0]["text"], "SYS PROMPT")
        self.assertEqual(body["contents"][0]["role"], "user")
        self.assertEqual(body["contents"][0]["parts"][0]["text"], "USER PROMPT")
        gen_cfg = body["generationConfig"]
        self.assertEqual(gen_cfg["temperature"], 0.0)
        self.assertEqual(gen_cfg["maxOutputTokens"], 2048)
        self.assertEqual(gen_cfg["responseMimeType"], "application/json")
        self.assertEqual(gen_cfg["thinkingConfig"], {"thinkingBudget": 0})
        adapted = gen_cfg["responseJsonSchema"]
        self.assertNotIn("$schema", adapted)
        self.assertNotIn("title", adapted)
        self.assertIn("obligations", adapted["properties"])
        # Original local schema must remain intact (not weakened or mutated)
        self.assertIn("$schema", self.validator.schema)
        self.assertEqual(adapt_schema_for_gemini({"$schema": "x", "title": "y", "type": "object"}), {"type": "object"})

        # Gemini 3.x models use thinkingLevel="minimal" when disable_thinking=True
        cfg3 = ExtractionClientConfig(
            provider="gemini",
            model_name="gemini-3.5-flash",
            temperature=0.0,
            max_tokens=2048,
            disable_thinking=True,
        )
        body3 = GeminiExtractionClient(cfg3, transport=MockGeminiTransport([])).build_request_body("S", "U")
        self.assertEqual(body3["generationConfig"]["thinkingConfig"], {"thinkingLevel": "minimal"})

    # 21. Gemini response parsing & token usage metadata extraction
    def test_21_gemini_response_parsing_and_token_usage(self):
        payload = make_gemini_payload(
            '{"is_compliance_cost": false}',
            model_version="gemini-2.5-flash-001",
            response_id="gem_resp_123",
            prompt_tokens=310,
            candidates_tokens=45,
            total_tokens=355,
        )
        transport = MockGeminiTransport([payload])
        client = GeminiExtractionClient(
            ExtractionClientConfig(provider="gemini", model_name="gemini-2.5-flash"),
            transport=transport,
        )
        res = client.extract_with_metadata("sys", "usr", response_schema=self.validator.schema)
        self.assertEqual(res.provider, "gemini")
        self.assertEqual(res.requested_model, "gemini-2.5-flash")
        self.assertEqual(res.actual_model, "gemini-2.5-flash-001")
        self.assertEqual(res.response_id, "gem_resp_123")
        self.assertEqual(res.prompt_tokens, 310)
        self.assertEqual(res.completion_tokens, 45)
        self.assertEqual(res.total_tokens, 355)
        self.assertEqual(res.attempts, 1)
        self.assertEqual(res.retries, 0)
        self.assertEqual(transport.calls, 1)
        self.assertIn("responseJsonSchema", transport.recorded_requests[0]["body"]["generationConfig"])

    # 22. Gemini structured JSON output end-to-end via ExtractionService
    def test_22_gemini_structured_json_end_to_end_via_service(self):
        src = "Tổ chức gửi thông báo công suất lắp đặt đến Sở Công Thương trước khi lắp đặt."
        valid_json = json.dumps({
            "is_compliance_cost": True,
            "justification": "Quy định nghĩa vụ gửi thông báo đến Sở Công Thương.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [
                {
                    "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                    "actions": [{"raw": "gửi thông báo công suất lắp đặt", "standard": "FilingAction"}],
                    "frequency_raw": None,
                    "frequency_standard": None,
                    "documents": ["thông báo công suất lắp đặt"],
                    "submission_methods": [],
                    "deadline": "trước khi lắp đặt",
                    "legal_conditions": None,
                    "official_fee_vnd": None,
                    "evidence_text": src,
                    "is_compliance_cost": True,
                    "actor_role": "REGULATED_ENTITY",
                }
            ],
        }, ensure_ascii=False)
        transport = MockGeminiTransport([make_gemini_payload(valid_json, prompt_tokens=200, candidates_tokens=90, total_tokens=290)])
        client = GeminiExtractionClient(
            ExtractionClientConfig(provider="gemini", model_name="gemini-2.5-flash", max_retries=1, retry_backoff_seconds=0.0),
            transport=transport,
        )
        with tempfile.TemporaryDirectory() as tmp:
            service = ExtractionService(client=client, vocab=self.vocab, raw_output_dir=Path(tmp) / "raw")
            prov = make_synthetic_provision("SYN_22", src)
            out = service.extract_provision(prov, extraction_run_id="run_gem_22")
            self.assertEqual(out["validation_status"], STATUS_VALID)
            self.assertEqual(out["metadata"]["provider"], "gemini")
            self.assertEqual(out["metadata"]["actual_model"], "gemini-2.5-flash")
            self.assertEqual(out["metadata"]["usage"]["total_tokens"], 290)
            self.assertTrue(Path(out["metadata"]["raw_response_file"]).is_file())

    # 23. Gemini authentication errors (HTTP 401 & 403 -> AUTH_ERROR, 0 retries)
    def test_23_gemini_auth_error_fast_fail(self):
        for code in (401, 403):
            class AuthErr(Exception):
                status_code = code

            transport = MockGeminiTransport([AuthErr(f"HTTP {code}")])
            client = GeminiExtractionClient(
                ExtractionClientConfig(provider="gemini", model_name="gemini-2.5-flash", max_retries=2, retry_backoff_seconds=0.0),
                transport=transport,
            )
            with self.assertRaises(LLMClientError) as ctx:
                client.extract_with_metadata("sys", "usr")
            self.assertEqual(ctx.exception.error_code, "AUTH_ERROR")
            self.assertEqual(ctx.exception.status_code, code)
            self.assertFalse(ctx.exception.retryable)
            self.assertEqual(transport.calls, 1)
            self.assertEqual(client.total_retries, 0)

    # 24. Gemini quota error (HTTP 429 -> QUOTA_EXCEEDED, 0 retries)
    def test_24_gemini_quota_error_fast_fail(self):
        class QuotaErr(Exception):
            status_code = 429

        transport = MockGeminiTransport([QuotaErr("Resource exhausted")])
        client = GeminiExtractionClient(
            ExtractionClientConfig(provider="gemini", model_name="gemini-2.5-flash", max_retries=2, retry_backoff_seconds=0.0),
            transport=transport,
        )
        service = ExtractionService(client=client, vocab=self.vocab)
        prov = make_synthetic_provision("SYN_24", "Tổ chức gửi thông báo.")
        out = service.extract_provision(prov)
        self.assertEqual(out["validation_status"], STATUS_FAILED)
        self.assertEqual(out["metadata"]["request_status"], "API_ERROR")
        self.assertTrue(any("QUOTA_EXCEEDED" in e for e in out["validation_errors"]))
        self.assertEqual(transport.calls, 1)
        self.assertEqual(client.total_retries, 0)

    # 25. Gemini timeout & retry exhaustion -> FAILED
    def test_25_gemini_timeout_and_retry_exhaustion(self):
        transport = MockGeminiTransport([TimeoutError("simulated gemini timeout")])
        client = GeminiExtractionClient(
            ExtractionClientConfig(provider="gemini", model_name="gemini-2.5-flash", max_retries=2, retry_backoff_seconds=0.0, max_total_calls=5),
            transport=transport,
        )
        service = ExtractionService(client=client, vocab=self.vocab)
        prov = make_synthetic_provision("SYN_25", "Tổ chức gửi thông báo.")
        out = service.extract_provision(prov)
        self.assertEqual(out["validation_status"], STATUS_FAILED)
        self.assertEqual(out["metadata"]["request_status"], "API_ERROR")
        self.assertTrue(any("failed after 3 attempt(s)" in e for e in out["validation_errors"]))
        self.assertEqual(transport.calls, 3)  # 1 initial + 2 retries
        self.assertEqual(client.total_retries, 2)

    # 26. Gemini invalid JSON -> FAILED (never coerced to No Cost)
    def test_26_gemini_invalid_json_fails(self):
        transport = MockGeminiTransport([make_gemini_payload("{not valid json")])
        client = GeminiExtractionClient(
            ExtractionClientConfig(provider="gemini", model_name="gemini-2.5-flash", max_retries=0, retry_backoff_seconds=0.0),
            transport=transport,
        )
        service = ExtractionService(client=client, vocab=self.vocab)
        prov = make_synthetic_provision("SYN_26", "Tổ chức gửi thông báo.")
        out = service.extract_provision(prov)
        self.assertEqual(out["validation_status"], STATUS_FAILED)
        self.assertIsNone(out["extraction"])
        self.assertTrue(any("INVALID_JSON" in e for e in out["validation_errors"]))

    # 27. Provider-specific cache isolation (gemini vs deepseek never share cache entries)
    def test_27_provider_specific_cache_isolation(self):
        src = "Tổ chức gửi báo cáo định kỳ hằng năm."
        prov = make_synthetic_provision("SYN_27", src)
        k_gem = compute_cache_key(
            provider="gemini",
            provision_id=prov.provision_id,
            version_id=prov.version_id,
            source_text_hash=prov.source_text_hash,
            model_name="shared-model-name",
            prompt_version=PROMPT_VERSION,
            schema_version=EXTRACTION_SCHEMA_VERSION,
        )
        k_ds = compute_cache_key(
            provider="deepseek",
            provision_id=prov.provision_id,
            version_id=prov.version_id,
            source_text_hash=prov.source_text_hash,
            model_name="shared-model-name",
            prompt_version=PROMPT_VERSION,
            schema_version=EXTRACTION_SCHEMA_VERSION,
        )
        self.assertNotEqual(k_gem, k_ds)

        valid_json = json.dumps({
            "is_compliance_cost": False,
            "justification": "Không phát sinh nghĩa vụ.",
            "needs_context": False,
            "cross_references": [],
            "obligations": [],
        }, ensure_ascii=False)
        with tempfile.TemporaryDirectory() as tmp:
            cache = ExtractionCache(Path(tmp) / "cache")
            ds_transport = MockTransport([valid_json])
            ds_client = OpenAICompatibleExtractionClient(
                ExtractionClientConfig(provider="deepseek", model_name="shared-model-name", max_retries=0, retry_backoff_seconds=0.0),
                transport=ds_transport,
            )
            gem_transport = MockGeminiTransport([make_gemini_payload(valid_json, model_version="shared-model-name")])
            gem_client = GeminiExtractionClient(
                ExtractionClientConfig(provider="gemini", model_name="shared-model-name", max_retries=0, retry_backoff_seconds=0.0),
                transport=gem_transport,
            )
            r_ds = ExtractionService(client=ds_client, vocab=self.vocab, cache=cache).extract_provision(prov)
            r_gem = ExtractionService(client=gem_client, vocab=self.vocab, cache=cache).extract_provision(prov)
            self.assertFalse(r_ds["metadata"]["cache_hit"])
            self.assertFalse(r_gem["metadata"]["cache_hit"])  # Must NOT hit DeepSeek cache
            self.assertEqual(ds_transport.calls, 1)
            self.assertEqual(gem_transport.calls, 1)

    # 28. Gemini request budget enforcement & separate model_list_calls tracking
    def test_28_gemini_request_budget_enforcement(self):
        transport = MockGeminiTransport(
            [make_gemini_payload('{"is_compliance_cost": false}')],
            models=[{"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]}],
        )
        client = GeminiExtractionClient(
            ExtractionClientConfig(provider="gemini", model_name="gemini-2.5-flash", max_retries=0, max_total_calls=2),
            transport=transport,
        )
        models = client.list_available_models()
        self.assertEqual(models, ["gemini-2.5-flash"])
        self.assertEqual(client.model_list_calls, 1)
        self.assertEqual(client.total_api_calls, 0)  # Model listing does not consume generation budget

        client.extract_with_metadata("sys", "u1")
        client.extract_with_metadata("sys", "u2")
        self.assertEqual(client.total_api_calls, 2)
        with self.assertRaises(LLMClientError) as ctx:
            client.extract_with_metadata("sys", "u3")
        self.assertEqual(ctx.exception.error_code, "BUDGET_EXHAUSTED")
        self.assertEqual(transport.calls, 2)

    # 29. Factory defaults to Gemini without requiring DEEPSEEK_API_KEY
    def test_29_factory_provider_selection_and_no_deepseek_key_required(self):
        with patch.dict(os.environ, {}, clear=True):
            client = create_extraction_client(transport=MockGeminiTransport([]))
            self.assertIsInstance(client, GeminiExtractionClient)
            self.assertEqual(client.provider, "gemini")
            self.assertEqual(client.model_name, "gemini-2.5-flash")
            self.assertEqual(client.config.resolved_api_key_env(), "GEMINI_API_KEY")

        with patch.dict(os.environ, {"LLM_PROVIDER": "deepseek", "DEEPSEEK_MODEL": "deepseek-flash"}, clear=True):
            ds_client = create_extraction_client(transport=MockTransport([]))
            self.assertIsInstance(ds_client, OpenAICompatibleExtractionClient)
            self.assertEqual(ds_client.provider, "deepseek")
            self.assertEqual(ds_client.model_name, "deepseek-flash")


if __name__ == "__main__":
    unittest.main(verbosity=2)
