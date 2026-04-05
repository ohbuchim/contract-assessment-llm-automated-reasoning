"""スコア集計のテスト."""

from contract_assessment.engine.scorer import compute_assessment
from contract_assessment.models.contract import ClauseType
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.models.risk import (
    RiskFinding,
    RiskLevel,
)


class TestScorer:
    def test_all_green_gives_green(self, default_policy: CompanyPolicy) -> None:
        """全条項 GREEN なら全体も GREEN."""
        findings = [
            RiskFinding(
                clause_type=ClauseType(ct),
                risk_level=RiskLevel.GREEN,
                score=0.0,
                reason="ok",
            )
            for ct in default_policy.clause_policies
            if default_policy.clause_policies[ct].required
        ]
        result = compute_assessment("test", findings, [], default_policy)
        assert result.overall_risk_level == RiskLevel.GREEN
        assert result.overall_score == 0.0

    def test_one_red_makes_overall_red(self, default_policy: CompanyPolicy) -> None:
        """RED が1つでもあれば全体 RED."""
        findings = [
            RiskFinding(
                clause_type=ClauseType.TERMINATION,
                risk_level=RiskLevel.RED,
                score=10.0,
                reason="violation",
            ),
            RiskFinding(
                clause_type=ClauseType.GOVERNING_LAW,
                risk_level=RiskLevel.GREEN,
                score=0.0,
                reason="ok",
            ),
        ]
        result = compute_assessment("test", findings, [], default_policy)
        assert result.overall_risk_level == RiskLevel.RED

    def test_yellow_only_makes_overall_yellow(
        self, default_policy: CompanyPolicy
    ) -> None:
        """YELLOW のみ(RED なし)なら全体 YELLOW."""
        # 全必須条項を GREEN で埋め、1つだけ YELLOW にする
        findings: list[RiskFinding] = []
        for ct_str, cp in default_policy.clause_policies.items():
            if cp.required:
                findings.append(
                    RiskFinding(
                        clause_type=ClauseType(ct_str),
                        risk_level=RiskLevel.GREEN,
                        score=0.0,
                        reason="ok",
                    )
                )
        findings.append(
            RiskFinding(
                clause_type=ClauseType.AUTO_RENEWAL,
                risk_level=RiskLevel.YELLOW,
                score=5.0,
                reason="auto-renewal enabled",
            ),
        )
        result = compute_assessment("test", findings, [], default_policy)
        assert result.overall_risk_level == RiskLevel.YELLOW

    def test_missing_required_detected(self, default_policy: CompanyPolicy) -> None:
        """必須条項の欠落が検出される."""
        result = compute_assessment("test", [], [], default_policy)
        assert len(result.missing_clauses) > 0
        assert ClauseType.DATA_HANDLING in result.missing_clauses

    def test_z3_findings_integrated(self, default_policy: CompanyPolicy) -> None:
        """Z3 の結果が統合される."""
        prolog = [
            RiskFinding(
                clause_type=ClauseType.TERMINATION,
                risk_level=RiskLevel.GREEN,
                score=0.0,
                reason="ok",
                source="prolog",
            ),
        ]
        z3 = [
            RiskFinding(
                clause_type=ClauseType.AUTO_RENEWAL,
                risk_level=RiskLevel.YELLOW,
                score=5.0,
                reason="z3 contradiction",
                source="z3",
            ),
        ]
        result = compute_assessment("test", prolog, z3, default_policy)
        sources = {f.source for f in result.findings}
        assert "z3" in sources
