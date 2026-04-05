"""リスクアセスメントレポート生成."""

from contract_assessment.models.risk import (
    AssessmentResult,
    RiskLevel,
)

_LEVEL_LABEL = {
    RiskLevel.RED: "RED (高リスク)",
    RiskLevel.YELLOW: "YELLOW (要確認)",
    RiskLevel.GREEN: "GREEN (問題なし)",
}

_LEVEL_ICON = {
    RiskLevel.RED: "[red]RED[/red]",
    RiskLevel.YELLOW: "[yellow]YELLOW[/yellow]",
    RiskLevel.GREEN: "[green]GREEN[/green]",
}


def generate_markdown_report(result: AssessmentResult) -> str:
    """Markdown 形式のレポートを生成."""
    lines: list[str] = []
    lines.append("# 契約書リスクアセスメントレポート")
    lines.append("")
    lines.append(f"**契約書ID**: {result.contract_id}")
    level_label = _LEVEL_LABEL[result.overall_risk_level]
    lines.append(f"**全体リスクレベル**: {level_label}")
    lines.append(f"**全体スコア**: {result.overall_score:.1f} / 10.0")
    lines.append("")

    if result.missing_clauses:
        lines.append("## 欠落条項")
        lines.append("")
        for ct in result.missing_clauses:
            lines.append(f"- {ct.value}")
        lines.append("")

    # リスクレベル別にグループ化
    red_findings = [f for f in result.findings if f.risk_level == RiskLevel.RED]
    yellow_findings = [f for f in result.findings if f.risk_level == RiskLevel.YELLOW]
    green_findings = [f for f in result.findings if f.risk_level == RiskLevel.GREEN]

    if red_findings:
        lines.append("## RED (高リスク)")
        lines.append("")
        for f in red_findings:
            lines.append(f"### {f.clause_type.value}")
            lines.append(f"- **理由**: {f.reason}")
            lines.append(f"- **ソース**: {f.source}")
            if f.recommendation:
                lines.append(f"- **推奨**: {f.recommendation}")
            lines.append("")

    if yellow_findings:
        lines.append("## YELLOW (要確認)")
        lines.append("")
        for f in yellow_findings:
            lines.append(f"### {f.clause_type.value}")
            lines.append(f"- **理由**: {f.reason}")
            lines.append(f"- **ソース**: {f.source}")
            if f.recommendation:
                lines.append(f"- **推奨**: {f.recommendation}")
            lines.append("")

    if green_findings:
        lines.append("## GREEN (問題なし)")
        lines.append("")
        for f in green_findings:
            lines.append(f"- {f.clause_type.value}: {f.reason}")
        lines.append("")

    return "\n".join(lines)
