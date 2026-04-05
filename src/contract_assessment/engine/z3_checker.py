"""Z3 SMTソルバーによる条項間矛盾検出・制約検査."""

from z3 import Int, Real, Solver, sat

from contract_assessment.models.clause_registry import (
    get_threshold_direction,
)
from contract_assessment.models.contract import (
    ClauseType,
    ExtractedClause,
)
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.models.risk import (
    RiskFinding,
    RiskLevel,
    risk_score,
)


class Z3Checker:
    """Z3 を使った条項間の数値的矛盾・ポリシー違反検出."""

    def check_all(
        self,
        clauses: list[ExtractedClause],
        policy: CompanyPolicy,
    ) -> list[RiskFinding]:
        """全チェックを実行."""
        findings: list[RiskFinding] = []
        findings.extend(self._check_threshold_constraints(clauses, policy))
        findings.extend(self._check_cross_clause_contradictions(clauses))
        return findings

    def _check_threshold_constraints(
        self,
        clauses: list[ExtractedClause],
        policy: CompanyPolicy,
    ) -> list[RiskFinding]:
        """数値制約の充足検査（ポリシー閾値 vs 契約書の値）."""
        findings: list[RiskFinding] = []

        for clause in clauses:
            ct = clause.clause_type.value
            cp = policy.clause_policies.get(ct)
            if cp is None:
                continue

            for key, threshold_val in cp.thresholds.items():
                actual = clause.key_terms.get(key)
                if actual is None or not isinstance(actual, (int, float)):
                    continue
                if not isinstance(threshold_val, (int, float)):
                    continue

                direction = get_threshold_direction(key)
                if direction == "min":
                    finding = self._check_min_constraint(
                        clause.clause_type,
                        key,
                        actual,
                        threshold_val,
                    )
                    if finding:
                        findings.append(finding)
                else:
                    finding = self._check_max_constraint(
                        clause.clause_type,
                        key,
                        actual,
                        threshold_val,
                    )
                    if finding:
                        findings.append(finding)

        return findings

    def _check_min_constraint(
        self,
        clause_type: ClauseType,
        key: str,
        actual: int | float,
        min_val: int | float,
    ) -> RiskFinding | None:
        s = Solver()
        v = Real(key) if isinstance(actual, float) else Int(key)
        s.add(v == actual)
        s.add(v >= min_val)

        if s.check() != sat:
            return RiskFinding(
                clause_type=clause_type,
                risk_level=RiskLevel.RED,
                score=risk_score(RiskLevel.RED),
                reason=(
                    f"[Z3] {key}={actual} はポリシー最低値 {min_val} を満たしません"
                ),
                source="z3",
            )
        return None

    def _check_max_constraint(
        self,
        clause_type: ClauseType,
        key: str,
        actual: int | float,
        max_val: int | float,
    ) -> RiskFinding | None:
        s = Solver()
        v = Real(key) if isinstance(actual, float) else Int(key)
        s.add(v == actual)
        s.add(v <= max_val)

        if s.check() != sat:
            return RiskFinding(
                clause_type=clause_type,
                risk_level=RiskLevel.RED,
                score=risk_score(RiskLevel.RED),
                reason=(
                    f"[Z3] {key}={actual} はポリシー最大値 {max_val} を超過しています"
                ),
                source="z3",
            )
        return None

    def _check_cross_clause_contradictions(
        self,
        clauses: list[ExtractedClause],
    ) -> list[RiskFinding]:
        """条項間の数値的矛盾を検出."""
        findings: list[RiskFinding] = []

        clause_map: dict[str, ExtractedClause] = {
            c.clause_type.value: c for c in clauses
        }

        # 矛盾1: 解約通知期間 vs 自動更新オプトアウト期間
        termination = clause_map.get(ClauseType.TERMINATION)
        auto_renewal = clause_map.get(ClauseType.AUTO_RENEWAL)
        if termination and auto_renewal:
            term_notice = termination.key_terms.get("notice_period_days")
            opt_out = auto_renewal.key_terms.get("opt_out_notice_days")
            if isinstance(term_notice, (int, float)) and isinstance(
                opt_out, (int, float)
            ):
                finding = self._check_period_consistency(
                    "termination_notice",
                    int(term_notice),
                    "opt_out_notice",
                    int(opt_out),
                )
                if finding:
                    findings.append(finding)

        # 矛盾2: データ削除と契約終了後利用の矛盾
        data = clause_map.get(ClauseType.DATA_HANDLING)
        if data:
            deletion = data.key_terms.get("deletion_on_termination")
            post_usage = data.key_terms.get("data_usage_after_termination")
            if deletion is True and post_usage is True:
                findings.append(
                    RiskFinding(
                        clause_type=ClauseType.DATA_HANDLING,
                        risk_level=RiskLevel.RED,
                        score=risk_score(RiskLevel.RED),
                        reason=(
                            "[Z3] 契約終了時にデータを削除する"
                            "と定めながら、終了後もデータを利用"
                            "可能としており矛盾しています"
                        ),
                        source="z3",
                    )
                )

            # 矛盾3: データ所有権が顧客なのにベンダーが自由利用
            ownership = data.key_terms.get("data_ownership")
            restricted = data.key_terms.get("vendor_data_usage_restricted")
            if ownership == "vendor" and restricted is False:
                findings.append(
                    RiskFinding(
                        clause_type=ClauseType.DATA_HANDLING,
                        risk_level=RiskLevel.RED,
                        score=risk_score(RiskLevel.RED),
                        reason=(
                            "[Z3] データ所有権がベンダーに帰属し、"
                            "かつ利用制限もないため、自社データを"
                            "ベンダーが無制限に利用できる状態です"
                        ),
                        source="z3",
                    )
                )

        # --- AI ガバナンス関連の矛盾 ---
        ai_gov = clause_map.get(ClauseType.AI_GOVERNANCE)
        if ai_gov and data:
            findings.extend(self._check_ai_governance_contradictions(ai_gov, data))

        return findings

    def _check_ai_governance_contradictions(
        self,
        ai_gov: ExtractedClause,
        data: ExtractedClause,
    ) -> list[RiskFinding]:
        """AI ガバナンス条項とデータ取扱い条項間の矛盾を検出."""
        findings: list[RiskFinding] = []

        # 矛盾: 入力データ所有権が顧客なのにAI学習利用を許可
        data_ownership = data.key_terms.get("data_ownership")
        training_usage = ai_gov.key_terms.get("training_data_usage")
        if data_ownership == "customer" and training_usage is True:
            vendor_restricted = data.key_terms.get("vendor_data_usage_restricted")
            if vendor_restricted is True:
                findings.append(
                    RiskFinding(
                        clause_type=ClauseType.AI_GOVERNANCE,
                        risk_level=RiskLevel.RED,
                        score=risk_score(RiskLevel.RED),
                        reason=(
                            "[Z3] データ所有権は顧客に帰属し"
                            "ベンダーの利用は制限されているにも"
                            "かかわらず、AI学習への利用が許可"
                            "されており矛盾しています"
                        ),
                        source="z3",
                    )
                )

        # 矛盾: AI出力の責任免責なのに精度保証あり
        accuracy = ai_gov.key_terms.get("accuracy_guaranteed")
        liability = ai_gov.key_terms.get("ai_output_liability")
        if accuracy is True and liability == "none":
            findings.append(
                RiskFinding(
                    clause_type=ClauseType.AI_GOVERNANCE,
                    risk_level=RiskLevel.YELLOW,
                    score=risk_score(RiskLevel.YELLOW),
                    reason=(
                        "[Z3] AI出力の精度を保証しつつ"
                        "責任は免責としており、保証の実効性に"
                        "疑問があります"
                    ),
                    source="z3",
                )
            )

        # 矛盾: カスタムモデルがベンダー所有なのに出力データが顧客所有
        custom_owner = ai_gov.key_terms.get("custom_model_ownership")
        output_owner = ai_gov.key_terms.get("output_data_ownership")
        if custom_owner == "vendor" and output_owner == "customer":
            findings.append(
                RiskFinding(
                    clause_type=ClauseType.AI_GOVERNANCE,
                    risk_level=RiskLevel.YELLOW,
                    score=risk_score(RiskLevel.YELLOW),
                    reason=(
                        "[Z3] カスタムモデルはベンダー所有ですが"
                        "出力データは顧客所有とされており、"
                        "権利関係が複雑です。モデル改変時に"
                        "出力データの権利が影響を受ける"
                        "可能性があります"
                    ),
                    source="z3",
                )
            )

        return findings

    def _check_period_consistency(
        self,
        name_a: str,
        val_a: int,
        name_b: str,
        val_b: int,
    ) -> RiskFinding | None:
        """解約通知期間がオプトアウト期間以上であることを検証."""
        s = Solver()
        a = Int(name_a)
        b = Int(name_b)
        s.add(a == val_a)
        s.add(b == val_b)
        # 解約通知で自動更新のオプトアウトも兼ねられるべき
        s.add(a >= b)

        if s.check() != sat:
            return RiskFinding(
                clause_type=ClauseType.AUTO_RENEWAL,
                risk_level=RiskLevel.YELLOW,
                score=risk_score(RiskLevel.YELLOW),
                reason=(
                    f"[Z3] 解約通知期間({val_a}日) < "
                    f"自動更新オプトアウト期間({val_b}日): "
                    f"解約通知だけでは自動更新を停止できない可能性"
                ),
                source="z3",
            )
        return None
