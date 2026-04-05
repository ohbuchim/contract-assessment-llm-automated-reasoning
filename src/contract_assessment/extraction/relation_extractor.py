"""Claude Code CLI による契約書の関係構造抽出.

条項間の義務連鎖・免責範囲・権利を構造的に抽出する。
"""

import json
import subprocess
import sys

from contract_assessment.models.relations import (
    ContractRelations,
    Exclusion,
    Obligation,
    Right,
)

RELATION_SYSTEM_PROMPT = """\
あなたは契約書分析の専門家です。

## 前提
この契約書は、自社（サービス利用者＝customer）が
サービス提供者（vendor）と締結するものです。
- 甲＝サービス提供者＝vendor
- 乙＝サービス利用者＝customer（自社）

与えられた契約書テキストから、以下の3種類の関係構造を抽出してください。

## 1. obligations（義務）
ある事象が発生した場合に当事者が行うべき行為です。
- party: "vendor" または "customer"
- trigger: 義務が発生する事象（英語スネークケース）
  例: "data_breach", "contract_termination", "contract_active"
- action: 実行すべき行為（英語スネークケース）
  例: "notify_customer", "delete_data", "store_data_in_japan"
- deadline_days: 期限（日数）。明示されていなければ null

義務の連鎖に注意してください。例:
- data_breach → notify_customer(3日) → investigate(30日) → remediate(60日)
これは3つの obligation として抽出します。

特に以下の自社に不利な義務に注意してください:
- unlimited_indemnification（無制限の補償義務）
- waive_right_to_sue（訴権放棄）
- mandatory_arbitration_abroad（海外での仲裁）
- non_compete（競業避止）
- exclusive_dealing（独占取引）
- perpetual_confidentiality（永続的な秘密保持）
- no_disclosure_of_contract_terms（契約条件の非開示）

## 2. exclusions（免責）
当事者が責任を負わないとされる範囲です。
- party: "vendor" または "customer"
- scope: 免責の対象（英語スネークケース）。以下の標準名を使ってください:
  - "indirect_damages"（間接損害）
  - "consequential_damages"（結果損害）
  - "lost_profits"（逸失利益）
  - "data_loss"（データ消失）
  - "service_interruption"（サービス中断）
  - "force_majeure"（不可抗力）

## 3. rights（権利）
当事者が行使できる行為です。自社とベンダーの権利の非対称性に注意してください。
- party: "vendor" または "customer"
- action: 行使できる行為（英語スネークケース）。以下の標準名を使ってください:
  - "terminate"（解約）
  - "modify_terms"（条件変更）
  - "modify_terms_unilaterally"（条件の一方的変更）
  - "modify_pricing"（料金変更）
  - "modify_pricing_unilaterally"（料金の一方的変更）
  - "suspend_service"（サービス停止）
  - "suspend_service_without_notice"（事前通知なしのサービス停止）
  - "use_data"（データ利用）
  - "use_data_for_training"（AI学習目的のデータ利用）
  - "share_data_with_third_parties"（第三者へのデータ提供）
  - "sublicense"（サブライセンス付与）
  - "transfer_contract"（契約譲渡）
  - "assign_to_third_party"（第三者への譲渡）
  - "audit"（監査）
  - "discontinue_service"（サービス終了）
- condition: 行使の条件（英語スネークケース）。条件がない場合は null。
  以下の標準名を使ってください:
  - "with_15_days_notice"（15日前の通知）
  - "with_30_days_notice"（30日前の通知）
  - "upon_breach_by_customer"（顧客の規約違反時）
  - "upon_breach"（契約違反時）
  - "for_business_reasons"（事業上の都合）
  - "at_vendor_discretion"（ベンダーの裁量）
  - "at_vendor_sole_discretion"（ベンダーの単独裁量）
  - "as_deemed_necessary"（必要と認めた場合）
  - "without_prior_notice"（事前通知なし）
  - "without_cure_period"（是正期間なし）
  - "immediately"（即時）
  - "for_any_reason"（理由を問わず）
  - "at_any_time"（いつでも）
  権利に条件がない（＝無条件に行使可能）場合は null としてください。

## ルール
- 契約書に明示されている内容のみ抽出してください
- party は必ず "vendor" または "customer" としてください
- trigger, action, scope, condition は英語スネークケースで記述してください
- section_reference は該当する条文番号を記載してください
"""

RELATION_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "obligations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "party": {"type": "string"},
                    "trigger": {"type": "string"},
                    "action": {"type": "string"},
                    "deadline_days": {
                        "type": ["integer", "null"],
                    },
                    "section_reference": {
                        "type": ["string", "null"],
                    },
                },
                "required": ["party", "trigger", "action"],
            },
        },
        "exclusions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "party": {"type": "string"},
                    "scope": {"type": "string"},
                    "section_reference": {
                        "type": ["string", "null"],
                    },
                },
                "required": ["party", "scope"],
            },
        },
        "rights": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "party": {"type": "string"},
                    "action": {"type": "string"},
                    "condition": {
                        "type": ["string", "null"],
                    },
                    "section_reference": {
                        "type": ["string", "null"],
                    },
                },
                "required": ["party", "action"],
            },
        },
    },
    "required": ["obligations", "exclusions", "rights"],
}


def extract_relations(
    contract_text: str,
) -> ContractRelations:
    """契約書から関係構造を抽出."""
    cmd = [
        "claude",
        "-p",
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(RELATION_JSON_SCHEMA),
        "--append-system-prompt",
        RELATION_SYSTEM_PROMPT,
    ]

    result = subprocess.run(
        cmd,
        input=(
            "以下の契約書から義務・免責・権利の関係構造を"
            f"抽出してください。\n\n---\n{contract_text}\n---"
        ),
        capture_output=True,
        text=True,
        timeout=300,
    )

    if result.returncode != 0:
        print(
            f"Warning: 関係構造抽出に失敗: {result.stderr[:300]}",
            file=sys.stderr,
        )
        return ContractRelations()

    response = json.loads(result.stdout)
    data = response.get("structured_output") or response.get("result", {})
    if isinstance(data, str):
        data = json.loads(data)

    return _parse_relations(data)


def _parse_relations(data: dict) -> ContractRelations:
    obligations = [
        Obligation(**item)
        for item in data.get("obligations", [])
        if "party" in item and "action" in item
    ]
    exclusions = [
        Exclusion(**item)
        for item in data.get("exclusions", [])
        if "party" in item and "scope" in item
    ]
    rights = [
        Right(**item)
        for item in data.get("rights", [])
        if "party" in item and "action" in item
    ]
    return ContractRelations(
        obligations=obligations,
        exclusions=exclusions,
        rights=rights,
    )
