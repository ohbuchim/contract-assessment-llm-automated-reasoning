"""PySwip を介した Prolog ルールエンジンとのブリッジ.

ポリシー事実（required_clause, threshold, acceptable_value, weight）は
CompanyPolicy JSON から動的にアサートされる。
静的な policy_facts.pl は不要。
"""

from pathlib import Path

from pyswip import Prolog

from contract_assessment.models.clause_registry import (
    get_threshold_direction,
)
from contract_assessment.models.contract import (
    ClauseType,
    Contract,
)
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.models.risk import (
    RiskFinding,
    RiskLevel,
    risk_score,
)


class PrologBridge:
    """Prolog ルールエンジンとのインターフェース."""

    def __init__(self, rules_dir: Path, policy: CompanyPolicy) -> None:
        self._prolog = Prolog()
        rules_file = rules_dir / "risk_rules.pl"
        self._prolog.consult(str(rules_file))
        self._assert_policy(policy)

    def _assert_policy(self, policy: CompanyPolicy) -> None:
        """CompanyPolicy から Prolog 事実を動的生成."""
        for ct_str, cp in policy.clause_policies.items():
            # weight
            self._prolog.assertz(f"weight('{ct_str}', {cp.weight})")

            # required_clause
            if cp.required:
                self._prolog.assertz(f"required_clause('{ct_str}')")

            # threshold
            for key, val in cp.thresholds.items():
                # 閾値名から min/max を判定
                op = get_threshold_direction(key)
                self._prolog.assertz(f"threshold('{ct_str}', '{key}', {op}, {val})")

            # acceptable_value
            for key, values in cp.acceptable_values.items():
                for v in values:
                    escaped = str(v).replace("'", "\\'")
                    self._prolog.assertz(
                        f"acceptable_value('{ct_str}', '{key}', '{escaped}')"
                    )

            # expected_bool
            for key, expected in cp.expected_booleans.items():
                pval = "true" if expected else "false"
                self._prolog.assertz(f"expected_bool('{ct_str}', '{key}', {pval})")

    def assert_contract(self, contract: Contract) -> None:
        """抽出済み条項を Prolog の動的事実としてアサート."""
        cid = contract.id
        for clause in contract.clauses:
            ct = clause.clause_type.value
            self._prolog.assertz(f"clause_exists('{cid}', '{ct}')")
            for key, value in clause.key_terms.items():
                pval = self._to_prolog_value(value)
                self._prolog.assertz(f"clause_term('{cid}', '{ct}', '{key}', {pval})")

    def evaluate(self, contract_id: str) -> list[RiskFinding]:
        """risk/4 をクエリし、全リスク結果を収集."""
        query = f"risk('{contract_id}', ClauseType, Level, Reason)"
        results: list[RiskFinding] = []
        seen: set[tuple[str, str, str]] = set()

        for soln in self._prolog.query(query):
            ct = str(soln["ClauseType"])
            level = str(soln["Level"])
            reason = str(soln["Reason"])

            key = (ct, level, reason)
            if key in seen:
                continue
            seen.add(key)

            try:
                clause_type = ClauseType(ct)
            except ValueError:
                continue

            risk_level = self._map_level(level)
            score = self._level_to_score(risk_level)

            results.append(
                RiskFinding(
                    clause_type=clause_type,
                    risk_level=risk_level,
                    score=score,
                    reason=reason,
                    source="prolog",
                )
            )

        return results

    def cleanup(self, contract_id: str) -> None:
        """契約に関連する動的事実をリトラクト."""
        cid = contract_id
        self._prolog.retractall(f"clause_exists('{cid}', _)")
        self._prolog.retractall(f"clause_term('{cid}', _, _, _)")

    @staticmethod
    def _to_prolog_value(
        value: str | int | bool | float | None,
    ) -> str:
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (int, float)):
            return str(value)
        escaped = str(value).replace("'", "\\'")
        return f"'{escaped}'"

    @staticmethod
    def _map_level(level: str) -> RiskLevel:
        mapping = {
            "red": RiskLevel.RED,
            "yellow": RiskLevel.YELLOW,
            "green": RiskLevel.GREEN,
        }
        return mapping.get(level, RiskLevel.RED)

    @staticmethod
    def _level_to_score(level: RiskLevel) -> float:
        return risk_score(level)
