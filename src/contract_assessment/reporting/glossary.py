"""条項カテゴリの日本語名・解説・推奨アクション.

clause_registry をマスタ定義として参照し、レポート用の辞書を生成する。
"""

from contract_assessment.models.clause_registry import CLAUSE_DEFS

# clause_registry から自動生成
CLAUSE_LABELS: dict[str, str] = {d.clause_type.value: d.label for d in CLAUSE_DEFS}

CLAUSE_EXPLANATIONS: dict[str, str] = {
    d.clause_type.value: d.explanation for d in CLAUSE_DEFS
}

RISK_LEVEL_LABELS: dict[str, str] = {
    "red": "高リスク",
    "yellow": "要確認",
    "green": "問題なし",
}

RISK_LEVEL_EXPLANATIONS: dict[str, str] = {
    "red": "自社ポリシーに違反しており、契約締結前に修正を求めるべき項目です。",
    "yellow": (
        "ポリシーの基準ぎりぎり、または注意が必要な項目です。"
        "リスクを理解した上で受け入れるか、修正を交渉してください。"
    ),
    "green": "自社ポリシーの基準を満たしており、現時点では問題ありません。",
}

# ---------------------------------------------------------------------------
# Prolog / Z3 ルール解説（これはルール自体の記述なので registry 外）
# ---------------------------------------------------------------------------

PROLOG_RULE_DESCRIPTIONS: list[dict[str, str]] = [
    {
        "id": "missing_required",
        "level": "RED",
        "raw": (
            "risk(CID, Type, red, 'required clause is missing') :-\n"
            "    required_clause(Type),\n"
            "    \\+ clause_exists(CID, Type)."
        ),
        "description": (
            "必須条項の欠落チェック。"
            "ポリシーで必須とされている条項（required_clause）が"
            "契約書に存在しない場合、RED（高リスク）を発火します。"
            "例: 責任制限条項やデータ取扱い条項がない場合。"
        ),
    },
    {
        "id": "min_threshold_violation",
        "level": "RED",
        "raw": (
            "risk(CID, Type, red, Reason) :-\n"
            "    threshold(Type, Key, min, MinVal),\n"
            "    clause_term(CID, Type, Key, Actual),\n"
            "    number(Actual),\n"
            "    Actual < MinVal."
        ),
        "description": (
            "最低閾値違反チェック。"
            "契約書の値がポリシーで定めた最低値を下回る場合、"
            "RED を発火します。"
            "例: 解約通知期間が15日で、ポリシー最低値の30日を下回る場合。"
        ),
    },
    {
        "id": "max_threshold_violation",
        "level": "RED",
        "raw": (
            "risk(CID, Type, red, Reason) :-\n"
            "    threshold(Type, Key, max, MaxVal),\n"
            "    clause_term(CID, Type, Key, Actual),\n"
            "    number(Actual),\n"
            "    Actual > MaxVal."
        ),
        "description": (
            "最大閾値違反チェック。"
            "契約書の値がポリシーで定めた最大値を超える場合、"
            "RED を発火します。"
            "例: 責任上限が24ヶ月分で、ポリシー最大値の12ヶ月分を超える場合。"
        ),
    },
    {
        "id": "unacceptable_value",
        "level": "RED",
        "raw": (
            "risk(CID, Type, red, Reason) :-\n"
            "    acceptable_value(Type, Key, _),\n"
            "    clause_term(CID, Type, Key, Actual),\n"
            "    \\+ acceptable_value(Type, Key, Actual)."
        ),
        "description": (
            "許容値チェック。"
            "契約書の値がポリシーで定めた許容値リストに含まれない場合、"
            "RED を発火します。"
            "例: 管轄裁判所が「シンガポール」で、許容値の"
            "「東京地方裁判所」「大阪地方裁判所」に含まれない場合。"
        ),
    },
    {
        "id": "bool_violation",
        "level": "RED",
        "raw": (
            "risk(CID, Type, red, Reason) :-\n"
            "    expected_bool(Type, Key, Expected),\n"
            "    clause_term(CID, Type, Key, Actual),\n"
            "    Actual \\= Expected."
        ),
        "description": (
            "bool 期待値違反チェック。"
            "契約書の値がポリシーで定めた期待値（true/false）と"
            "異なる場合、RED を発火します。"
            "例: ベンダーのデータ利用制限が false（制限なし）で、"
            "ポリシーの期待値が true（制限あり）の場合。"
            "データの所有権、匿名化利用、契約終了後の利用なども"
            "このルールで検査されます。"
        ),
    },
    {
        "id": "near_min_threshold",
        "level": "YELLOW",
        "raw": (
            "risk(CID, Type, yellow, Reason) :-\n"
            "    threshold(Type, Key, min, MinVal),\n"
            "    clause_term(CID, Type, Key, Actual),\n"
            "    Actual >= MinVal,\n"
            "    WarningVal is MinVal * 1.2,\n"
            "    Actual < WarningVal."
        ),
        "description": (
            "最低閾値接近チェック。"
            "契約書の値がポリシー最低値以上だが、"
            "最低値の120%未満（余裕が20%未満）の場合、"
            "YELLOW（要確認）を発火します。"
            "基準はクリアしているが余裕がない状態です。"
        ),
    },
    {
        "id": "near_max_threshold",
        "level": "YELLOW",
        "raw": (
            "risk(CID, Type, yellow, Reason) :-\n"
            "    threshold(Type, Key, max, MaxVal),\n"
            "    clause_term(CID, Type, Key, Actual),\n"
            "    Actual =< MaxVal,\n"
            "    WarningVal is MaxVal * 0.8,\n"
            "    Actual > WarningVal."
        ),
        "description": (
            "最大閾値接近チェック。"
            "契約書の値がポリシー最大値以下だが、"
            "最大値の80%超（上限まで余裕が20%未満）の場合、"
            "YELLOW を発火します。"
        ),
    },
    {
        "id": "auto_renewal_enabled",
        "level": "YELLOW",
        "raw": (
            "risk(CID, auto_renewal, yellow,\n"
            "     'auto-renewal is enabled') :-\n"
            "    clause_term(CID, auto_renewal, auto_renewal, true),\n"
            "    \\+ risk(CID, auto_renewal, red, _)."
        ),
        "description": (
            "自動更新有効チェック。"
            "自動更新が有効で、かつ他のREDルールが発火していない場合、"
            "YELLOW を発火します。"
            "自動更新自体がリスクではありませんが、"
            "更新時期の管理漏れに注意が必要です。"
        ),
    },
    {
        "id": "all_clear",
        "level": "GREEN",
        "raw": (
            "risk(CID, Type, green,\n"
            "     'meets all policy requirements') :-\n"
            "    clause_exists(CID, Type),\n"
            "    \\+ risk(CID, Type, red, _),\n"
            "    \\+ risk(CID, Type, yellow, _)."
        ),
        "description": (
            "全チェック通過。"
            "条項が契約書に存在し、RED も YELLOW も発火しなかった場合、"
            "GREEN（問題なし）を返します。"
        ),
    },
]

Z3_CHECK_DESCRIPTIONS: list[dict[str, str]] = [
    {
        "id": "z3_threshold",
        "level": "RED",
        "raw": (
            "Solver.add(v == actual_value)\n"
            "Solver.add(v >= min_threshold)  # or v <= max_threshold\n"
            "if Solver.check() != sat: → violation"
        ),
        "description": (
            "数値制約の充足検査。"
            "契約書の値とポリシー閾値を Z3 の制約として追加し、"
            "充足不可能（unsat）であればポリシー違反を"
            "数学的に証明します。"
        ),
    },
    {
        "id": "z3_cross_clause",
        "level": "YELLOW",
        "raw": (
            "Solver.add(termination_notice == 15)  # 第5条\n"
            "Solver.add(opt_out_notice == 30)       # 第4条\n"
            "Solver.add(termination_notice >= opt_out_notice)\n"
            "if Solver.check() != sat: → contradiction"
        ),
        "description": (
            "条項間矛盾検出。"
            "複数の条項から抽出した数値を同時に Z3 に投入し、"
            "整合性制約が充足可能かを検証します。"
            "例: 解約通知期間（15日）がオプトアウト通知期間（30日）"
            "より短い場合、解約通知だけでは自動更新を停止できない"
            "矛盾を検出します。"
        ),
    },
]

REASONING_RULE_DESCRIPTIONS: list[dict[str, str]] = [
    {
        "id": "obligation_chain_too_long",
        "level": "RED",
        "raw": (
            "chain(Party, Start, End, TotalDays) :-\n"
            "    obligation(Party, Start, Mid, D1),\n"
            "    chain(Party, Mid, End, Days2),\n"
            "    TotalDays is D1 + Days2.\n"
            "\n"
            "reasoning_finding(obligation_chain, red, Reason) :-\n"
            "    chain(Party, Start, End, TotalDays),\n"
            "    TotalDays > 90."
        ),
        "description": (
            "義務連鎖の合計日数チェック。"
            "Prolog の再帰推論で義務の連鎖（A→B→C→...）を辿り、"
            "合計所要日数が90日を超える場合に RED を発火します。"
            "例: 漏洩通知(3日)→調査(30日)→是正(60日) = 合計93日。"
        ),
    },
    {
        "id": "obligation_no_deadline",
        "level": "YELLOW",
        "raw": (
            "reasoning_finding(obligation_chain, yellow, Reason) :-\n"
            "    obligation(Party, Trigger, Action, null)."
        ),
        "description": (
            "義務の期限未設定チェック。"
            "ベンダーまたは自社の義務に期限（日数）が明示されて"
            "いない場合に YELLOW を発火します。"
            "ベンダーの義務に期限がないと対応完了時期を予測できず、"
            "自社の義務に期限がないと曖昧な責任を負うリスクがあります。"
        ),
    },
    {
        "id": "hollow_obligation",
        "level": "RED",
        "raw": (
            "reasoning_finding(hollow_obligation, red, Reason) :-\n"
            "    obligation(vendor, _, Action, _),\n"
            "    breach_consequence(Action, Consequence),\n"
            "    exclusion(vendor, Consequence)."
        ),
        "description": (
            "空文義務の検出。"
            "ベンダーに義務があるが、その義務に違反した場合の結果"
            "（データ消失、間接損害等）が免責条項で除外されている場合、"
            "RED を発火します。"
            "義務が存在しても違反の責任を問えないため実質的に無意味です。"
            "例: データ保護義務があるのにデータ消失は免責。"
        ),
    },
    {
        "id": "unrestricted_vendor_action",
        "level": "RED",
        "raw": (
            "reasoning_finding(unrestricted_action, red, Reason) :-\n"
            "    risky_vendor_action(Action),\n"
            "    \\+ right_explicitly_denied(vendor, Action),\n"
            "    \\+ obligation_prevents(vendor, Action)."
        ),
        "description": (
            "ベンダーの未制限行為（デフォルト推論）。"
            "閉世界仮説に基づき、契約書に明示的な禁止が「ない」ことを検出します。"
            "データ売却、第三者共有、AI学習利用、一方的条件変更、"
            "事前通知なしのサービス停止、契約譲渡など、"
            "ベンダーに制限がないと自社にリスクがある行為をチェックします。"
        ),
    },
    {
        "id": "unfair_customer_obligation",
        "level": "RED",
        "raw": (
            "reasoning_finding(unfair_obligation, red, Reason) :-\n"
            "    unfair_customer_obligation(ObligationType),\n"
            "    obligation(customer, _, ObligationType, _)."
        ),
        "description": (
            "自社への過剰義務チェック。"
            "自社に対して不当に重い義務（無制限補償、訴権放棄、"
            "海外仲裁、競業避止等）が課されている場合に RED を発火します。"
        ),
    },
    {
        "id": "asymmetric_right",
        "level": "YELLOW",
        "raw": (
            "reasoning_finding(asymmetric_right, yellow, Reason) :-\n"
            "    right(vendor, Action),\n"
            "    \\+ right(customer, Action)."
        ),
        "description": (
            "権利の非対称性チェック。"
            "ベンダーに付与されている権利が自社には付与されていない場合、"
            "YELLOW を発火します。"
            "例: ベンダーは一方的に料金を変更できるが、"
            "自社には対応する権利がない。"
        ),
    },
    {
        "id": "conditional_right_vague",
        "level": "YELLOW",
        "raw": (
            "reasoning_finding(conditional_check, yellow, Reason) :-\n"
            "    conditional_right(Party, Action, Condition),\n"
            "    vague_condition(Condition)."
        ),
        "description": (
            "条件付き権利の曖昧性チェック。"
            "ベンダーの権利に条件が付いているが、その条件が"
            "「ベンダーの裁量」「必要と認めた場合」等の曖昧な表現で、"
            "実質的に無制限と同等である場合に YELLOW を発火します。"
        ),
    },
    {
        "id": "conditional_right_unfair",
        "level": "RED",
        "raw": (
            "reasoning_finding(conditional_check, red, Reason) :-\n"
            "    conditional_right(vendor, Action, Condition),\n"
            "    unfair_condition(Condition)."
        ),
        "description": (
            "条件付き権利の不公正チェック。"
            "ベンダーの権利の条件が「是正期間なし」「事前通知なし」"
            "「即時」等の自社に著しく不利な内容である場合に"
            "RED を発火します。"
        ),
    },
]

# ---------------------------------------------------------------------------
# 推論ルールの英語ID → 日本語ラベル
# ---------------------------------------------------------------------------

RELATION_ID_LABELS: dict[str, str] = {
    # trigger (事象)
    "data_breach": "データ漏洩の発生",
    "data_breach_discovered": "データ漏洩の発覚",
    "contract_termination": "契約終了",
    "contract_active": "契約期間中",
    "contract_execution": "契約締結",
    "contract_start": "契約開始",
    "service_change": "サービス変更",
    "monthly_billing": "月次請求",
    "data_processing_outsourcing": "データ処理の外部委託",
    "data_processing_subcontracting": "データ処理の再委託",
    "breach_by_customer": "顧客の規約違反",
    "upon_breach_by_customer": "顧客の規約違反時",
    # action (行為)
    "notify_customer": "顧客に通知する",
    "notify_breach": "漏洩を通知する",
    "report_incident": "インシデントを報告する",
    "delete_data": "データを削除する",
    "store_data_in_japan": "データを日本国内に保管する",
    "store_data_in_japan_datacenter": "データを日本国内DCに保管する",
    "investigate": "調査を実施する",
    "remediate": "是正措置を実施する",
    "report_prevention": "再発防止策を報告する",
    "protect_data": "データを保護する",
    "data_protection": "データ保護",
    "ensure_security": "セキュリティを確保する",
    "backup_data": "データをバックアップする",
    "prevent_unauthorized_access": "不正アクセスを防止する",
    "ensure_availability": "可用性を確保する",
    "maintain_uptime": "稼働率を維持する",
    "provide_service": "サービスを提供する",
    "provide_service_with_99_percent_uptime": "稼働率99%でサービスを提供する",
    "provide_email_support_during_business_hours": "営業時間内にメールサポートを提供する",
    "maintain_confidentiality": "秘密保持義務を履行する",
    "maintain_confidentiality_post_termination": "契約終了後の秘密保持義務を履行する",
    "pay_service_fee": "サービス料金を支払う",
    "pay_service_fee_by_end_of_next_month": "翌月末までにサービス料金を支払う",
    "obtain_written_consent_before_subcontracting": "再委託前に書面承諾を得る",
    "obtain_written_consent_from_customer": "顧客から書面承諾を得る",
    # rights (権利)
    "terminate": "解約する",
    "modify_terms": "条件を変更する",
    "modify_terms_unilaterally": "条件を一方的に変更する",
    "modify_pricing": "料金を変更する",
    "modify_pricing_unilaterally": "料金を一方的に変更する",
    "suspend_service": "サービスを停止する",
    "suspend_service_without_notice": "事前通知なしにサービスを停止する",
    "use_data": "データを利用する",
    "use_data_for_training": "AI学習にデータを利用する",
    "use_data_for_marketing": "マーケティングにデータを利用する",
    "share_data_with_third_parties": "第三者にデータを提供する",
    "share_data_with_affiliates": "関連会社とデータを共有する",
    "sell_data": "データを売却する",
    "sublicense": "サブライセンスを付与する",
    "transfer_contract": "契約を譲渡する",
    "assign_to_third_party": "第三者に譲渡する",
    "audit": "監査を実施する",
    "discontinue_service": "サービスを終了する",
    "modify_sla_unilaterally": "SLAを一方的に変更する",
    # exclusion scope (免責範囲)
    "indirect_damages": "間接損害",
    "consequential_damages": "結果損害",
    "lost_profits": "逸失利益",
    "data_loss": "データ消失",
    "service_interruption": "サービス中断",
    "force_majeure": "不可抗力",
    # party
    "vendor": "ベンダー",
    "customer": "自社",
    # condition
    "with_15_days_notice": "15日前の通知",
    "with_30_days_notice": "30日前の通知",
    "upon_breach": "契約違反時",
    "for_business_reasons": "事業上の都合",
    # vague conditions (曖昧な条件)
    "at_vendor_discretion": "ベンダーの裁量",
    "as_deemed_necessary": "必要と認めた場合",
    "for_any_reason": "理由を問わず",
    "at_any_time": "いつでも",
    "without_reason": "理由なし",
    # unfair conditions (不公正な条件)
    "at_vendor_sole_discretion": "ベンダーの単独裁量",
    "without_cure_period": "是正期間なし",
    "without_prior_notice": "事前通知なし",
    "immediately": "即時",
}


def translate_id(text: str) -> str:
    """英語IDを日本語に変換。未登録の場合はそのまま返す。"""
    return RELATION_ID_LABELS.get(text, text)


# clause_registry の key_terms から自動生成
KEY_TERM_LABELS: dict[str, str] = {}
for _d in CLAUSE_DEFS:
    for _kt in _d.key_terms:
        if _kt.name not in KEY_TERM_LABELS:
            KEY_TERM_LABELS[_kt.name] = _kt.description


def get_recommendation(clause_type: str, reason: str) -> str:
    """リスク理由から推奨アクションを生成."""
    if "missing" in reason:
        label = CLAUSE_LABELS.get(clause_type, clause_type)
        return f"「{label}」に関する条項の追加を相手方に要求してください。"

    if "minimum" in reason or "を満たしません" in reason:
        return "自社ポリシーの最低基準を満たすよう、値の引き上げを交渉してください。"

    if "maximum" in reason or "超過" in reason:
        return "自社ポリシーの上限を超えています。値の引き下げを交渉してください。"

    if "not in acceptable" in reason:
        return "自社が許容する値への変更を交渉してください。"

    if "close to minimum" in reason or "close to maximum" in reason:
        return (
            "現在はポリシー基準内ですが余裕がありません。"
            "可能であれば、より有利な条件への変更を検討してください。"
        )

    if "auto-renewal" in reason:
        return (
            "自動更新が有効です。更新時期を管理し、"
            "不要になった場合に確実にオプトアウトできる体制を"
            "整えてください。"
        )

    if "Z3" in reason or "矛盾" in reason:
        return (
            "条項間に数値的な矛盾があります。"
            "関連する条項を一貫した内容に修正するよう交渉してください。"
        )

    return "内容を確認し、必要に応じて修正を交渉してください。"
