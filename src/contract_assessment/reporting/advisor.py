"""Claude Code CLI を使ったリスク修正提案の生成."""

import json
import subprocess
import sys

from contract_assessment.models.contract import Contract, ExtractedClause
from contract_assessment.models.risk import AssessmentResult, RiskFinding, RiskLevel

ADVISOR_SYSTEM_PROMPT = """\
あなたは企業の契約レビューアドバイザーです。
契約書のリスクアセスメント結果に基づき、各リスク項目について
具体的な修正提案を日本語で作成してください。

## ルール
- 法務の専門家でない担当者が読むことを前提に、平易な日本語で書いてください
- 各提案は、なぜそれが問題なのか（リスクの説明）と、
  具体的にどう修正すべきか（修正案）の2つを含めてください
- 修正案は、相手方に提示できる条文案レベルの具体性を持たせてください
- 提案は簡潔に、1項目あたり3〜5文程度にまとめてください
- **重要**: clause_type の値は入力で指定されたものをそのまま使ってください。
  日本語の補足や括弧を付けないでください。
  例: "support_sla" ✓  "support_sla（稼働率）" ✗
- 1つの clause_type に複数のリスクがある場合は、1つの提案にまとめてください
"""

ADVISOR_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "recommendations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "clause_type": {"type": "string"},
                    "risk_explanation": {"type": "string"},
                    "suggested_revision": {"type": "string"},
                },
                "required": [
                    "clause_type",
                    "risk_explanation",
                    "suggested_revision",
                ],
            },
        },
    },
    "required": ["recommendations"],
}


def generate_recommendations(
    contract: Contract,
    result: AssessmentResult,
) -> dict[str, dict[str, str]]:
    """RED/YELLOW のリスク項目に対する修正提案を LLM で生成.

    Returns:
        clause_type をキーとし、
        {"risk_explanation": ..., "suggested_revision": ...} を値とする辞書
    """
    risky_findings = [f for f in result.findings if f.risk_level != RiskLevel.GREEN]
    if not risky_findings:
        return {}

    clause_map: dict[str, ExtractedClause] = {
        c.clause_type.value: c for c in contract.clauses
    }

    prompt = _build_prompt(risky_findings, clause_map, result)

    try:
        raw = _call_claude(prompt)
        recommendations = _parse_response(raw)
    except Exception as e:
        print(f"Warning: 修正提案の生成に失敗: {e}", file=sys.stderr)
        recommendations = {}

    # LLM が提案を返さなかった clause_type にフォールバックを追加
    for f in risky_findings:
        ct = f.clause_type.value
        if ct not in recommendations:
            recommendations[ct] = _fallback_recommendation(ct, f)

    return recommendations


def _build_prompt(
    findings: list[RiskFinding],
    clause_map: dict[str, ExtractedClause],
    result: AssessmentResult,
) -> str:
    lines = ["以下の契約書リスクアセスメント結果に対する修正提案を作成してください。\n"]

    for f in findings:
        ct = f.clause_type.value
        clause = clause_map.get(ct)
        lines.append(f"## {ct} [{f.risk_level.value.upper()}]")
        lines.append(f"リスク理由: {f.reason}")
        lines.append(f"検出エンジン: {f.source}")
        if clause:
            lines.append(f"該当条文: {clause.original_text}")
            lines.append(f"要約: {clause.summary}")
        elif "missing" in f.reason:
            lines.append("※ この条項は契約書に存在しません")
        lines.append("")

    for ct in result.missing_clauses:
        if ct.value not in {f.clause_type.value for f in findings}:
            lines.append(f"## {ct.value} [RED]")
            lines.append("リスク理由: 必須条項が契約書に含まれていません")
            lines.append("")

    return "\n".join(lines)


def _call_claude(prompt: str) -> dict:
    cmd = [
        "claude",
        "-p",
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(ADVISOR_JSON_SCHEMA),
        "--append-system-prompt",
        ADVISOR_SYSTEM_PROMPT,
    ]

    proc = subprocess.run(
        cmd,
        input=prompt,
        capture_output=True,
        text=True,
        timeout=300,
    )

    if proc.returncode != 0:
        raise RuntimeError(f"Claude CLI failed: {proc.stderr[:500]}")

    response = json.loads(proc.stdout)
    structured = response.get("structured_output") or response.get("result", {})
    if isinstance(structured, str):
        structured = json.loads(structured)
    return structured


def _parse_response(data: dict) -> dict[str, dict[str, str]]:
    from contract_assessment.models.contract import ClauseType

    valid_types = {ct.value for ct in ClauseType}
    result: dict[str, dict[str, str]] = {}

    for item in data.get("recommendations", []):
        ct = _normalize_clause_type(item.get("clause_type", ""), valid_types)
        if not ct:
            continue
        # 同じ clause_type の提案はマージ
        if ct in result:
            existing = result[ct]
            existing["risk_explanation"] += "\n" + item.get("risk_explanation", "")
            existing["suggested_revision"] += "\n" + item.get("suggested_revision", "")
        else:
            result[ct] = {
                "risk_explanation": item.get("risk_explanation", ""),
                "suggested_revision": item.get("suggested_revision", ""),
            }
    return result


def _fallback_recommendation(
    clause_type: str,
    finding: RiskFinding,
) -> dict[str, str]:
    """LLM が提案を返さなかった場合のフォールバック."""
    from contract_assessment.reporting.glossary import (
        CLAUSE_LABELS,
        get_recommendation,
    )

    label = CLAUSE_LABELS.get(clause_type, clause_type)
    rec = get_recommendation(clause_type, finding.reason)
    return {
        "risk_explanation": (
            f"「{label}」の条項にリスクが検出されました: {finding.reason}"
        ),
        "suggested_revision": rec,
    }


def _normalize_clause_type(raw: str, valid_types: set[str]) -> str:
    """LLM が返した clause_type を有効な値に正規化."""
    # そのまま一致
    if raw in valid_types:
        return raw
    # 括弧やスラッシュ付きの場合、先頭部分で一致を試みる
    for vt in valid_types:
        if raw.startswith(vt):
            return vt
    # 部分一致（"auto_renewal / termination" → "auto_renewal"）
    for vt in valid_types:
        if vt in raw:
            return vt
    return ""
