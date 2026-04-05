"""LLM 抽出用プロンプトとスキーマを clause_registry から動的生成."""

from contract_assessment.models.clause_registry import CLAUSE_DEFS

_RULES = """\

## ルール
- 契約書に該当条項がない場合は、その条項を出力に含めないでください。
- original_text は契約書の原文をそのまま引用してください。
- summary は日本語で1〜2文で要約してください。
- confidence は抽出の確信度を 0.0〜1.0 で示してください。
- 数値が曖昧な場合（「速やかに」等）は null としてください。
- key_terms の値は指定された型に従ってください。
- **重要**: key_terms の文字列値には、括弧書きの補足説明や修飾語を付けないでください。
  固有名詞や値そのものだけを記載してください。
  例:
    - jurisdiction: "東京地方裁判所" ✓
    - jurisdiction: "東京地方裁判所（第一審専属的合意管轄）" ✗
    - governing_law: "日本法" ✓
    - governing_law: "日本法（準拠法）" ✗
    - data_location: "日本国内" ✓
    - data_location: "日本国内（データセンター）" ✗

## key_term_evidences（根拠原文）
- 各 key_term の値を判断した根拠となる契約書の原文を抽出してください。
- key_term_evidences は key_term 名をキー、
  根拠となる原文の一文〜数文を値とする辞書です。
- 原文をそのまま引用してください。要約や解釈は不要です。
- 条文番号がある場合は含めてください。
- 例:
    key_terms: {"vendor_data_usage": "training", "deletion_on_termination": true}
    key_term_evidences: {
      "vendor_data_usage": "2.(c) AIモデルの訓練、微調整、および性能改善",
      "deletion_on_termination": "1.(b) エクスポート完了後、甲は入力データを削除する。"
    }
"""


def build_system_prompt() -> str:
    """clause_registry から LLM 用システムプロンプトを動的生成."""
    lines = [
        "あなたは契約書分析の専門家です。",
        "",
        "## 前提",
        "この契約書は、自社（サービス利用者）がサービス提供者（ベンダー）と",
        "締結するものです。甲＝ベンダー、乙＝自社として読み取ってください。",
        "",
        "与えられた契約書テキストから、以下の条項カテゴリに該当する部分を抽出し、",
        "構造化データとして出力してください。",
        "",
        "## 条項カテゴリ",
    ]

    for d in CLAUSE_DEFS:
        lines.append(f"- {d.clause_type.value}: {d.label}（{d.prompt_hint}）")

    lines.append("")
    lines.append("## 各条項で抽出すべき key_terms")

    for d in CLAUSE_DEFS:
        lines.append("")
        lines.append(f"{d.clause_type.value}:")
        for kt in d.key_terms:
            lines.append(f"  {kt.name} ({kt.type_hint}): {kt.description}")

    lines.append(_RULES)
    return "\n".join(lines)


SYSTEM_PROMPT = build_system_prompt()

EXTRACTION_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "clauses": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "clause_type": {"type": "string"},
                    "original_text": {"type": "string"},
                    "summary": {"type": "string"},
                    "key_terms": {"type": "object"},
                    "key_term_evidences": {"type": "object"},
                    "section_reference": {
                        "type": ["string", "null"],
                    },
                    "confidence": {"type": "number"},
                },
                "required": [
                    "clause_type",
                    "original_text",
                    "summary",
                    "key_terms",
                    "key_term_evidences",
                    "confidence",
                ],
            },
        },
    },
    "required": ["clauses"],
}
