"""リスク評価結果のデータモデル."""

from enum import StrEnum

from pydantic import BaseModel, Field

from contract_assessment.models.contract import ClauseType


class RiskLevel(StrEnum):
    """リスクレベル."""

    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"


# リスクレベル → スコアのマッピング（唯一の定義源）
RISK_SCORES: dict["RiskLevel", float] = {
    RiskLevel.RED: 10.0,
    RiskLevel.YELLOW: 5.0,
    RiskLevel.GREEN: 0.0,
}

# 全体リスクレベルが YELLOW になるスコア閾値
YELLOW_SCORE_THRESHOLD: float = 5.0


def risk_score(level: "RiskLevel") -> float:
    """リスクレベルをスコアに変換."""
    return RISK_SCORES[level]


class RiskFinding(BaseModel):
    """個別条項のリスク評価結果."""

    clause_type: ClauseType
    risk_level: RiskLevel
    score: float = Field(ge=0.0, le=10.0)
    reason: str
    source: str = "prolog"  # "prolog" or "z3"
    recommendation: str = ""


class AssessmentResult(BaseModel):
    """契約書全体のアセスメント結果."""

    contract_id: str
    overall_risk_level: RiskLevel
    overall_score: float = Field(ge=0.0, le=10.0)
    findings: list[RiskFinding]
    missing_clauses: list[ClauseType] = []
    summary: str = ""
