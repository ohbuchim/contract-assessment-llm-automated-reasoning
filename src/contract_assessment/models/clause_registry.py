"""条項カテゴリのマスタ定義.

ClauseType enum の各値に紐づくメタデータ（日本語名、プロンプト用説明、
key_terms スキーマ、非専門家向け解説）を一元管理する。

LLM プロンプト、Prolog 事実、レポート表示はすべてここから生成される。
"""

from dataclasses import dataclass, field

from contract_assessment.models.contract import ClauseType


@dataclass(frozen=True)
class KeyTermDef:
    """key_term の定義."""

    name: str
    type_hint: str
    description: str
    threshold_direction: str | None = None  # "min" or "max" (数値閾値の方向)


@dataclass(frozen=True)
class ClauseDef:
    """条項カテゴリの定義."""

    clause_type: ClauseType
    label: str
    prompt_hint: str
    explanation: str
    key_terms: list[KeyTermDef] = field(default_factory=list)


# =========================================================================
# マスタ定義 — ここが唯一の定義源
# =========================================================================

CLAUSE_DEFS: list[ClauseDef] = [
    ClauseDef(
        clause_type=ClauseType.DATA_HANDLING,
        label="データ取扱い",
        prompt_hint=(
            "保管場所、削除、再委託、漏洩通知、"
            "ベンダーのデータ利用範囲、データ所有権、"
            "匿名化データの二次利用、契約終了後の利用等"
        ),
        explanation=(
            "自社のデータがどこに保管され、契約終了時にどう扱われるかを"
            "定めた条項です。データ漏洩時の通知期限や、第三者への再委託の"
            "可否も含まれます。特に重要なのは、ベンダーが自社データを"
            "サービス提供以外の目的（分析、AI学習、第三者提供など）に"
            "利用できるかどうかです。ベンダーによるデータの自由な利用を"
            "許す契約は、情報漏洩や競合優位の喪失につながる大きなリスクです。"
        ),
        key_terms=[
            KeyTermDef("data_location", "str", "データ保管場所"),
            KeyTermDef(
                "deletion_on_termination",
                "bool",
                "契約終了時の削除有無",
            ),
            KeyTermDef("subprocessor_allowed", "bool", "再委託の許可有無"),
            KeyTermDef(
                "breach_notification_hours",
                "int|null",
                "漏洩通知期限（時間）",
                threshold_direction="max",
            ),
            KeyTermDef(
                "vendor_data_usage",
                "str",
                "ベンダーのデータ利用範囲"
                '（"service_only"=サービス提供目的のみ /'
                ' "analytics"=分析利用あり /'
                ' "training"=AI学習利用あり /'
                ' "unrestricted"=制限なし）',
            ),
            KeyTermDef(
                "vendor_data_usage_restricted",
                "bool",
                "ベンダーのデータ利用がサービス提供目的に限定されているか",
            ),
            KeyTermDef(
                "data_ownership",
                "str",
                'データの所有権（"customer"=顧客 / "vendor"=ベンダー / "shared"=共有）',
            ),
            KeyTermDef(
                "anonymization_allowed",
                "bool",
                "匿名化データの二次利用が許可されているか",
            ),
            KeyTermDef(
                "data_usage_after_termination",
                "bool",
                "契約終了後もベンダーがデータを利用可能か",
            ),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.SUPPORT_SLA,
        label="サポート SLA",
        prompt_hint="稼働率、応答時間、ペナルティ等",
        explanation=(
            "サービスの稼働率（アップタイム）保証や、障害発生時の対応時間を"
            "定めた条項です。SLA が低いと、サービス停止時に業務が止まっても"
            "補償を求められない可能性があります。"
        ),
        key_terms=[
            KeyTermDef(
                "uptime_percentage",
                "float|null",
                "稼働率保証（%）",
                threshold_direction="min",
            ),
            KeyTermDef(
                "response_time_hours",
                "int|null",
                "応答時間保証（時間）",
                threshold_direction="max",
            ),
            KeyTermDef(
                "penalty_for_breach",
                "bool",
                "SLA違反時のペナルティ有無",
            ),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.SERVICE_CONDITIONS,
        label="サービス利用条件",
        prompt_hint="利用制限、禁止事項等",
        explanation=(
            "サービスの利用範囲や制限事項を定めた条項です。"
            "想定している使い方が制限に抵触しないか確認が必要です。"
        ),
        key_terms=[
            KeyTermDef("usage_restrictions", "str", "利用制限の概要"),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.LIABILITY,
        label="責任制限",
        prompt_hint="上限額、間接損害免責等",
        explanation=(
            "ベンダーが自社に損害を与えた場合の賠償上限を定めた条項です。"
            "上限が低すぎるとベンダーの責任が実質的に免除され、自社が被った"
            "損害を回収できないリスクがあります。一方、上限がポリシー基準を"
            "大幅に超える場合も、相互の賠償範囲が過大になる懸念があります。"
            "「間接損害の免責」がある場合、"
            "サービス停止による逸失利益や機会損失は補償対象外になります。"
        ),
        key_terms=[
            KeyTermDef(
                "liability_cap_type",
                "str",
                '"unlimited" / "fixed" / "multiple_of_fees"',
            ),
            KeyTermDef("liability_cap_value", "float|null", "上限額"),
            KeyTermDef(
                "liability_cap_multiple",
                "int|null",
                "月額料金の何倍か",
                threshold_direction="max",
            ),
            KeyTermDef(
                "consequential_damages_excluded",
                "bool",
                "間接損害の免責有無",
            ),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.INDEMNIFICATION,
        label="補償・賠償",
        prompt_hint="補償上限、補償範囲等",
        explanation=(
            "第三者からの請求や損害に対して、どちらの当事者が責任を負うかを"
            "定めた条項です。この条項がないと、相手方の過失で発生した"
            "第三者からの請求を自社が負担しなければならない場合があります。"
        ),
        key_terms=[
            KeyTermDef(
                "indemnification_cap",
                "str",
                '"unlimited" / "capped" / "none"',
            ),
            KeyTermDef("scope", "str", "補償範囲の概要"),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.TERMINATION,
        label="解約条件",
        prompt_hint="通知期間、解約違約金等",
        explanation=(
            "契約を終了する際の条件（通知期間、違約金の有無など）を定めた"
            "条項です。通知期間が短すぎると、相手方から突然の契約終了を"
            "受ける可能性があります。逆に長すぎると、不要になったサービスの"
            "利用をすぐに止められません。"
        ),
        key_terms=[
            KeyTermDef(
                "notice_period_days",
                "int|null",
                "解約通知期間（日数）",
                threshold_direction="min",
            ),
            KeyTermDef(
                "termination_for_convenience",
                "bool",
                "任意解約の可否",
            ),
            KeyTermDef(
                "early_termination_penalty",
                "bool",
                "早期解約違約金の有無",
            ),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.IP_OWNERSHIP,
        label="知的財産権",
        prompt_hint="権利帰属先、ライセンス付与等",
        explanation=(
            "サービスや成果物に関する知的財産権（著作権、特許など）の"
            "帰属先を定めた条項です。自社がサービス上で作成したデータや"
            "カスタマイズの権利がどちらにあるか確認が必要です。"
        ),
        key_terms=[
            KeyTermDef("ownership", "str", "知的財産権の帰属先"),
            KeyTermDef("license_granted", "bool", "ライセンス付与の有無"),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.AUTO_RENEWAL,
        label="自動更新",
        prompt_hint="更新期間、オプトアウト通知期間等",
        explanation=(
            "契約期間が満了した際に自動で更新されるかどうかを定めた条項です。"
            "オプトアウト（更新拒否）の通知期間が短いと、解約したいのに"
            "気づかずに自動更新されてしまうリスクがあります。"
        ),
        key_terms=[
            KeyTermDef("auto_renewal", "bool", "自動更新の有無"),
            KeyTermDef(
                "renewal_period_months",
                "int|null",
                "更新期間（月数）",
            ),
            KeyTermDef(
                "opt_out_notice_days",
                "int|null",
                "オプトアウト通知期間（日数）",
                threshold_direction="min",
            ),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.GOVERNING_LAW,
        label="準拠法・管轄",
        prompt_hint="管轄裁判所、準拠法、仲裁条項等",
        explanation=(
            "紛争が発生した場合にどの国の法律を適用し、どの裁判所で裁判を"
            "行うかを定めた条項です。海外の裁判所が指定されていると、"
            "訴訟コストが大幅に増加します。"
        ),
        key_terms=[
            KeyTermDef("jurisdiction", "str", "管轄裁判所"),
            KeyTermDef("governing_law", "str", "準拠法"),
            KeyTermDef("arbitration", "bool", "仲裁条項の有無"),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.CONFIDENTIALITY,
        label="秘密保持",
        prompt_hint="秘密情報の範囲、義務存続期間等",
        explanation=(
            "契約を通じて知り得た相手方の秘密情報をどう扱うかを定めた"
            "条項です。秘密保持の範囲が広すぎると自社の業務に支障が出る"
            "場合があり、狭すぎると自社の重要情報が保護されないリスクが"
            "あります。"
        ),
        key_terms=[
            KeyTermDef("scope", "str", "秘密情報の範囲の概要"),
            KeyTermDef(
                "duration_years",
                "int|null",
                "義務存続期間（年数）",
            ),
        ],
    ),
    ClauseDef(
        clause_type=ClauseType.AI_GOVERNANCE,
        label="AIガバナンス",
        prompt_hint=(
            "AIモデルの精度保証、出力データの権利帰属、"
            "学習データ利用、カスタムモデルの権利、"
            "バイアス・公平性対策、AI生成物の責任所在、"
            "モデル更新の通知義務等"
        ),
        explanation=(
            "AIサービスに固有のリスクを管理する条項です。"
            "AIモデルの出力精度が保証されているか、出力データの"
            "知的財産権がどちらに帰属するか、ベンダーが顧客の"
            "データをAIの学習に利用できるか、カスタムモデルの"
            "権利がどうなるか等を定めます。AI生成物に起因する"
            "損害の責任所在やバイアス対策の有無も重要なポイントです。"
        ),
        key_terms=[
            KeyTermDef(
                "output_data_ownership",
                "str",
                "AI出力データの権利帰属"
                '（"customer"=顧客 / "vendor"=ベンダー / "shared"=共有）',
            ),
            KeyTermDef(
                "training_data_usage",
                "bool",
                "顧客データをAIモデルの学習に利用可能か",
            ),
            KeyTermDef(
                "custom_model_ownership",
                "str",
                "カスタムモデルの権利帰属"
                '（"customer"=顧客 / "vendor"=ベンダー / "shared"=共有）',
            ),
            KeyTermDef(
                "accuracy_guaranteed",
                "bool",
                "AIモデルの精度が保証されているか",
            ),
            KeyTermDef(
                "model_update_notification",
                "bool",
                "AIモデル更新時の事前通知義務があるか",
            ),
            KeyTermDef(
                "bias_mitigation",
                "bool",
                "バイアス・公平性対策が明記されているか",
            ),
            KeyTermDef(
                "ai_output_liability",
                "str",
                "AI出力に起因する損害の責任所在"
                '（"vendor"=ベンダー / "customer"=顧客 / '
                '"shared"=共有 / "none"=免責）',
            ),
            KeyTermDef(
                "human_oversight_required",
                "bool",
                "AI出力に対する人間の確認・監督が求められているか",
            ),
        ],
    ),
]

# =========================================================================
# ルックアップ用辞書（CLAUSE_DEFS から自動生成）
# =========================================================================

CLAUSE_DEF_MAP: dict[str, ClauseDef] = {d.clause_type.value: d for d in CLAUSE_DEFS}

# key_term 名 → 閾値方向のマッピング（唯一の定義源）
THRESHOLD_DIRECTIONS: dict[str, str] = {}
for _d in CLAUSE_DEFS:
    for _kt in _d.key_terms:
        if _kt.threshold_direction:
            THRESHOLD_DIRECTIONS[_kt.name] = _kt.threshold_direction


def get_clause_def(clause_type: str | ClauseType) -> ClauseDef:
    """ClauseType 値から定義を取得."""
    key = clause_type.value if isinstance(clause_type, ClauseType) else clause_type
    return CLAUSE_DEF_MAP[key]


def get_threshold_direction(key: str) -> str:
    """key_term 名から閾値方向(min/max)を取得.

    未登録の場合は min（安全側）を返す。
    """
    return THRESHOLD_DIRECTIONS.get(key, "min")
