"""テスト共通フィクスチャ."""

import json
from pathlib import Path

import pytest

from contract_assessment.extraction.parser import (
    parse_extraction_response,
)
from contract_assessment.models.contract import (
    Contract,
    ExtractedClause,
)
from contract_assessment.models.policy import CompanyPolicy

FIXTURES_DIR = Path(__file__).parent / "fixtures"
PROJECT_ROOT = Path(__file__).parent.parent


@pytest.fixture
def sample_clauses() -> list[ExtractedClause]:
    """テスト用抽出済み条項."""
    data = json.loads((FIXTURES_DIR / "extracted_clauses.json").read_text())
    return parse_extraction_response(data)


@pytest.fixture
def sample_contract(
    sample_clauses: list[ExtractedClause],
) -> Contract:
    """テスト用契約書."""
    return Contract(
        id="test001",
        filename="saas_agreement_01.txt",
        title="SaaS利用規約",
        raw_text="dummy",
        clauses=sample_clauses,
    )


@pytest.fixture
def default_policy() -> CompanyPolicy:
    """デフォルトポリシー."""
    path = PROJECT_ROOT / "data" / "policies" / "default_policy.json"
    return CompanyPolicy.model_validate_json(path.read_text())
