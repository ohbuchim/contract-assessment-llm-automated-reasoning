"""Prolog による高度な自動推論エンジン.

前提: 自社＝customer（サービス利用者）、相手方＝vendor（サービス提供者）

IDは英語スネークケースで統一し、Prolog と LLM 抽出結果で同一の名前空間を使う。
日本語への変換はレポート表示時に glossary.translate_id() で行う。

3つの推論パターン:
1. 義務連鎖チェック — Prolog の再帰推論（chain/4）
2. 免責と義務の空文検出 — breach_consequence マッピング
3. デフォルト推論 — risky_vendor_action / unfair_customer_obligation
"""

from pathlib import Path

from pyswip import Prolog

from contract_assessment.models.relations import ContractRelations
from contract_assessment.models.risk import RiskFinding, RiskLevel, risk_score

# ベンダーの義務違反 → 自社が被る結果のマッピング（英語ID）
BREACH_CONSEQUENCES: list[tuple[str, str]] = [
    ("data_protection", "data_loss"),
    ("protect_data", "data_loss"),
    ("ensure_security", "data_loss"),
    ("backup_data", "data_loss"),
    ("prevent_unauthorized_access", "data_loss"),
    ("ensure_availability", "service_interruption"),
    ("maintain_uptime", "service_interruption"),
    ("provide_service", "service_interruption"),
    ("notify_customer", "indirect_damages"),
    ("notify_breach", "indirect_damages"),
    ("report_incident", "indirect_damages"),
]

# ベンダーに制限されるべき行為（英語ID）
RISKY_VENDOR_ACTIONS: list[str] = [
    "sell_data",
    "share_data_with_affiliates",
    "share_data_with_third_parties",
    "use_data_for_training",
    "use_data_for_marketing",
    "modify_terms_unilaterally",
    "modify_pricing_unilaterally",
    "modify_sla_unilaterally",
    "suspend_service_without_notice",
    "discontinue_service",
    "transfer_contract",
    "assign_to_third_party",
]

# 自社に課されると不利な義務（英語ID）
UNFAIR_CUSTOMER_OBLIGATIONS: list[str] = [
    "unlimited_indemnification",
    "waive_right_to_sue",
    "mandatory_arbitration_abroad",
    "non_compete",
    "exclusive_dealing",
    "perpetual_confidentiality",
    "no_disclosure_of_contract_terms",
]

# 曖昧な条件（ベンダーの裁量に委ねられている等）
VAGUE_CONDITIONS: list[str] = [
    "at_vendor_discretion",
    "as_deemed_necessary",
    "for_any_reason",
    "at_any_time",
    "without_reason",
]

# 不公正な条件（自社に著しく不利）
UNFAIR_CONDITIONS: list[str] = [
    "at_vendor_sole_discretion",
    "without_cure_period",
    "without_prior_notice",
    "immediately",
]

# 推論カテゴリ → 日本語ラベル
CATEGORY_LABELS: dict[str, str] = {
    "obligation_chain": "義務連鎖の問題",
    "hollow_obligation": "空文義務の検出",
    "unrestricted_action": "ベンダーの未制限行為",
    "asymmetric_right": "権利の非対称性",
    "unfair_obligation": "自社への過剰義務",
    "conditional_check": "条件付き権利の問題",
}


class ReasoningEngine:
    """高度な自動推論エンジン."""

    def __init__(self, rules_dir: Path) -> None:
        self._prolog = Prolog()
        rules_file = rules_dir / "reasoning_rules.pl"
        self._prolog.consult(str(rules_file))
        self._assert_knowledge_base()

    def _assert_knowledge_base(self) -> None:
        """ドメイン知識を Prolog に投入."""
        for action, consequence in BREACH_CONSEQUENCES:
            self._prolog.assertz(f"breach_consequence('{action}', '{consequence}')")
        for action in RISKY_VENDOR_ACTIONS:
            self._prolog.assertz(f"risky_vendor_action('{action}')")
        for obligation in UNFAIR_CUSTOMER_OBLIGATIONS:
            self._prolog.assertz(f"unfair_customer_obligation('{obligation}')")
        for cond in VAGUE_CONDITIONS:
            self._prolog.assertz(f"vague_condition('{cond}')")
        for cond in UNFAIR_CONDITIONS:
            self._prolog.assertz(f"unfair_condition('{cond}')")

    def assert_relations(self, relations: ContractRelations) -> None:
        """LLM 抽出結果を Prolog 事実としてアサート."""
        for ob in relations.obligations:
            deadline = ob.deadline_days if ob.deadline_days is not None else "null"
            self._prolog.assertz(
                f"obligation('{ob.party}', "
                f"'{_esc(ob.trigger)}', "
                f"'{_esc(ob.action)}', {deadline})"
            )

        for ex in relations.exclusions:
            self._prolog.assertz(f"exclusion('{ex.party}', '{_esc(ex.scope)}')")

        for r in relations.rights:
            action = _esc(r.action)
            if r.condition:
                # 条件付き権利
                self._prolog.assertz(
                    f"conditional_right('{r.party}', '{action}', '{_esc(r.condition)}')"
                )
            else:
                # 無条件の権利
                self._prolog.assertz(f"right('{r.party}', '{action}')")
            # 両方とも right としてもアサート（非対称チェック用）
            self._prolog.assertz(f"right('{r.party}', '{action}')")

    def evaluate(self) -> list[RiskFinding]:
        """reasoning_finding/3 をクエリし、日本語に変換して返す."""
        query = "reasoning_finding(Category, Level, Reason)"
        results: list[RiskFinding] = []
        seen: set[str] = set()

        for soln in self._prolog.query(query):
            category = str(soln["Category"])
            level = str(soln["Level"])
            reason = str(soln["Reason"])

            if reason in seen:
                continue
            seen.add(reason)

            risk_level = _map_level(level)
            label = CATEGORY_LABELS.get(category, category)
            clause_type = _infer_clause_type(reason)

            # reason 内の英語IDを日本語に変換
            localized = _localize_reason(reason)

            results.append(
                RiskFinding(
                    clause_type=clause_type,
                    risk_level=risk_level,
                    score=_level_to_score(risk_level),
                    reason=f"[{label}] {localized}",
                    source="prolog-reasoning",
                )
            )

        return results


def _localize_reason(reason: str) -> str:
    """reason 文字列内の英語IDを日本語に置換."""
    from contract_assessment.reporting.glossary import (
        RELATION_ID_LABELS,
    )

    result = reason
    # 長いキーから先に置換（部分一致の誤置換を防ぐ）
    for eng, jpn in sorted(
        RELATION_ID_LABELS.items(),
        key=lambda x: len(x[0]),
        reverse=True,
    ):
        if eng in result:
            result = result.replace(eng, jpn)
    return result


# reason の内容からどの clause_type に属するかを推定
_CLAUSE_TYPE_KEYWORDS: list[tuple[str, list[str]]] = [
    (
        "data_handling",
        [
            "data",
            "sell_data",
            "share_data",
            "use_data",
            "data_loss",
            "protect_data",
            "data_protection",
            "backup",
            "training",
            "anonymiz",
        ],
    ),
    (
        "support_sla",
        [
            "uptime",
            "availability",
            "service_interruption",
            "sla",
            "provide_service",
            "maintain_uptime",
        ],
    ),
    (
        "termination",
        [
            "terminat",
            "cancel",
            "notice_period",
        ],
    ),
    (
        "auto_renewal",
        [
            "renewal",
            "opt_out",
            "auto_renew",
        ],
    ),
    (
        "liability",
        [
            "liability",
            "damages",
            "indemnif",
            "lost_profits",
        ],
    ),
    (
        "confidentiality",
        [
            "confidential",
            "secret",
            "nda",
        ],
    ),
    (
        "governing_law",
        [
            "jurisdiction",
            "governing_law",
            "arbitrat",
        ],
    ),
    (
        "ip_ownership",
        [
            "intellectual",
            "patent",
            "copyright",
            "license",
        ],
    ),
    (
        "service_conditions",
        [
            "modify_terms",
            "modify_pricing",
            "modify_sla",
            "suspend_service",
            "discontinue",
            "transfer_contract",
            "assign_to_third",
        ],
    ),
]


def _infer_clause_type(reason: str) -> str:
    """推論結果の reason から clause_type を推定."""
    reason_lower = reason.lower()
    best_type = "service_conditions"
    best_score = 0
    for ct, keywords in _CLAUSE_TYPE_KEYWORDS:
        score = sum(1 for kw in keywords if kw in reason_lower)
        if score > best_score:
            best_score = score
            best_type = ct
    return best_type


def _map_level(level: str) -> RiskLevel:
    return {
        "red": RiskLevel.RED,
        "yellow": RiskLevel.YELLOW,
        "green": RiskLevel.GREEN,
    }.get(level, RiskLevel.RED)


def _level_to_score(level: RiskLevel) -> float:
    return risk_score(level)


def _esc(text: str) -> str:
    """Prolog アサート用のエスケープ."""
    return text.replace("'", "\\'")
