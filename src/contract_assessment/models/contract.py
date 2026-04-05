"""契約書と条項のデータモデル."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class ClauseType(StrEnum):
    """契約書の条項種別."""

    DATA_HANDLING = "data_handling"
    SUPPORT_SLA = "support_sla"
    SERVICE_CONDITIONS = "service_conditions"
    LIABILITY = "liability"
    INDEMNIFICATION = "indemnification"
    TERMINATION = "termination"
    IP_OWNERSHIP = "ip_ownership"
    AUTO_RENEWAL = "auto_renewal"
    GOVERNING_LAW = "governing_law"
    CONFIDENTIALITY = "confidentiality"
    AI_GOVERNANCE = "ai_governance"


class ExtractedClause(BaseModel):
    """LLMによって抽出された条項."""

    clause_type: ClauseType
    original_text: str
    summary: str
    key_terms: dict[str, str | int | bool | float | None]
    key_term_evidences: dict[str, str] = {}
    section_reference: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class Contract(BaseModel):
    """契約書全体."""

    id: str
    filename: str
    title: str
    parties: list[str] = []
    effective_date: date | None = None
    raw_text: str
    clauses: list[ExtractedClause] = []
    language: str = "ja"
