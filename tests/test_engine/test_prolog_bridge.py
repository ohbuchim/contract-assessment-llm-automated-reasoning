"""Prolog ブリッジのテスト."""

from pathlib import Path

from contract_assessment.engine.prolog_bridge import PrologBridge
from contract_assessment.models.contract import (
    ClauseType,
    Contract,
)
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.models.risk import RiskLevel

PROLOG_DIR = Path(__file__).parent.parent.parent / "prolog"


class TestPrologBridge:
    def setup_method(self, default_policy: CompanyPolicy | None = None) -> None:
        # setup_method は pytest fixture を受け取れないため、
        # 各テストで self.bridge を初期化する
        pass

    def _make_bridge(self, default_policy: CompanyPolicy) -> PrologBridge:
        return PrologBridge(PROLOG_DIR, default_policy)

    def test_missing_required_clause_detected(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """必須条項の欠落が RED として検出される."""
        bridge = self._make_bridge(default_policy)
        bridge.assert_contract(sample_contract)
        findings = bridge.evaluate(sample_contract.id)
        bridge.cleanup(sample_contract.id)

        assert all(
            f.risk_level == RiskLevel.RED for f in findings if "missing" in f.reason
        )

    def test_threshold_violation_red(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """閾値違反が RED として検出される."""
        bridge = self._make_bridge(default_policy)
        bridge.assert_contract(sample_contract)
        findings = bridge.evaluate(sample_contract.id)
        bridge.cleanup(sample_contract.id)

        term_reds = [
            f
            for f in findings
            if f.clause_type == ClauseType.TERMINATION and f.risk_level == RiskLevel.RED
        ]
        assert len(term_reds) > 0
        assert any("notice_period_days" in f.reason for f in term_reds)

        liab_reds = [
            f
            for f in findings
            if f.clause_type == ClauseType.LIABILITY and f.risk_level == RiskLevel.RED
        ]
        assert len(liab_reds) > 0

    def test_acceptable_value_green(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """許容値内の条項が GREEN."""
        bridge = self._make_bridge(default_policy)
        bridge.assert_contract(sample_contract)
        findings = bridge.evaluate(sample_contract.id)
        bridge.cleanup(sample_contract.id)

        gov_greens = [
            f
            for f in findings
            if f.clause_type == ClauseType.GOVERNING_LAW
            and f.risk_level == RiskLevel.GREEN
        ]
        assert len(gov_greens) > 0

    def test_sla_violation(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """SLA閾値違反の検出."""
        bridge = self._make_bridge(default_policy)
        bridge.assert_contract(sample_contract)
        findings = bridge.evaluate(sample_contract.id)
        bridge.cleanup(sample_contract.id)

        sla_reds = [
            f
            for f in findings
            if f.clause_type == ClauseType.SUPPORT_SLA and f.risk_level == RiskLevel.RED
        ]
        assert len(sla_reds) >= 1

    def test_cleanup_removes_facts(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """cleanup で動的事実が除去される."""
        bridge = self._make_bridge(default_policy)
        bridge.assert_contract(sample_contract)
        bridge.cleanup(sample_contract.id)
        findings = bridge.evaluate(sample_contract.id)

        non_missing = [f for f in findings if "missing" not in f.reason]
        assert len(non_missing) == 0
