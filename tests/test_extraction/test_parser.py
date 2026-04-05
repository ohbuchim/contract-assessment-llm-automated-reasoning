"""LLM 応答パーサーのテスト."""

import json
from pathlib import Path

from contract_assessment.extraction.parser import (
    parse_extraction_response,
)
from contract_assessment.models.contract import ClauseType

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


class TestParser:
    def test_parse_valid_response(self) -> None:
        """正常なJSONをパースできる."""
        data = json.loads((FIXTURES_DIR / "extracted_clauses.json").read_text())
        clauses = parse_extraction_response(data)
        assert len(clauses) == 8
        types = {c.clause_type for c in clauses}
        assert ClauseType.DATA_HANDLING in types
        assert ClauseType.TERMINATION in types

    def test_skip_invalid_clause_type(self) -> None:
        """不明な clause_type はスキップ."""
        data = {
            "clauses": [
                {
                    "clause_type": "unknown_type",
                    "original_text": "test",
                    "summary": "test",
                    "key_terms": {},
                    "confidence": 0.9,
                }
            ]
        }
        clauses = parse_extraction_response(data)
        assert len(clauses) == 0

    def test_clamp_confidence(self) -> None:
        """confidence が範囲外の場合クランプ."""
        data = {
            "clauses": [
                {
                    "clause_type": "liability",
                    "original_text": "test",
                    "summary": "test",
                    "key_terms": {},
                    "confidence": 1.5,
                }
            ]
        }
        clauses = parse_extraction_response(data)
        assert clauses[0].confidence == 1.0

    def test_empty_clauses(self) -> None:
        """空の clauses リスト."""
        data = {"clauses": []}
        clauses = parse_extraction_response(data)
        assert len(clauses) == 0

    def test_missing_clauses_key(self) -> None:
        """clauses キーがない場合."""
        data = {}
        clauses = parse_extraction_response(data)
        assert len(clauses) == 0
