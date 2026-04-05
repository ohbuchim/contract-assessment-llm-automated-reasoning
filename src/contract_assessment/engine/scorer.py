"""Prolog + Z3 結果の統合リスクスコアリング."""

from contract_assessment.models.contract import ClauseType
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.models.risk import (
    YELLOW_SCORE_THRESHOLD,
    AssessmentResult,
    RiskFinding,
    RiskLevel,
    risk_score,
)


def compute_assessment(
    contract_id: str,
    prolog_findings: list[RiskFinding],
    z3_findings: list[RiskFinding],
    policy: CompanyPolicy,
) -> AssessmentResult:
    """Prolog と Z3 の結果を統合してスコアを計算."""
    all_findings = _deduplicate_findings(prolog_findings, z3_findings)
    missing = _find_missing_clauses(all_findings, policy)

    # 条項別に最悪のリスクレベルを集約
    worst_by_clause: dict[ClauseType, RiskFinding] = {}
    for f in all_findings:
        existing = worst_by_clause.get(f.clause_type)
        if existing is None or _level_rank(f.risk_level) > _level_rank(
            existing.risk_level
        ):
            worst_by_clause[f.clause_type] = f

    # 加重スコア計算
    total_weighted_score = 0.0
    total_weight = 0.0

    for ct_str, cp in policy.clause_policies.items():
        try:
            ct = ClauseType(ct_str)
        except ValueError:
            continue

        weight = cp.weight
        total_weight += weight

        worst = worst_by_clause.get(ct)
        if worst:
            total_weighted_score += worst.score * weight
        elif cp.required:
            total_weighted_score += risk_score(RiskLevel.RED) * weight

    overall_score = (total_weighted_score / total_weight) if total_weight > 0 else 0.0

    # 全体リスクレベル判定
    has_red = any(f.risk_level == RiskLevel.RED for f in all_findings)
    has_yellow = any(f.risk_level == RiskLevel.YELLOW for f in all_findings)

    if has_red:
        overall_level = RiskLevel.RED
    elif has_yellow or overall_score > YELLOW_SCORE_THRESHOLD:
        overall_level = RiskLevel.YELLOW
    else:
        overall_level = RiskLevel.GREEN

    return AssessmentResult(
        contract_id=contract_id,
        overall_risk_level=overall_level,
        overall_score=round(overall_score, 2),
        findings=all_findings,
        missing_clauses=missing,
    )


def _deduplicate_findings(
    prolog: list[RiskFinding],
    z3: list[RiskFinding],
) -> list[RiskFinding]:
    """Prolog と Z3 の結果を統合し、重複を除去."""
    results: list[RiskFinding] = list(prolog)
    seen = {(f.clause_type, f.reason) for f in prolog}
    for f in z3:
        if (f.clause_type, f.reason) not in seen:
            results.append(f)
            seen.add((f.clause_type, f.reason))
    return results


def _find_missing_clauses(
    findings: list[RiskFinding],
    policy: CompanyPolicy,
) -> list[ClauseType]:
    """必須だが結果に含まれない条項を検出."""
    found = {
        f.clause_type for f in findings if f.reason != "required clause is missing"
    }
    missing: list[ClauseType] = []
    for ct_str, cp in policy.clause_policies.items():
        if cp.required:
            try:
                ct = ClauseType(ct_str)
            except ValueError:
                continue
            if ct not in found:
                missing.append(ct)
    return missing


def _level_rank(level: RiskLevel) -> int:
    return {RiskLevel.GREEN: 0, RiskLevel.YELLOW: 1, RiskLevel.RED: 2}[level]
