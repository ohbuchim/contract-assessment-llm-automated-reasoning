"""Rich を使ったターミナル用リスクアセスメントレポート."""

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from contract_assessment.models.contract import Contract, ExtractedClause
from contract_assessment.models.risk import AssessmentResult, RiskFinding, RiskLevel
from contract_assessment.reporting.glossary import (
    CLAUSE_EXPLANATIONS,
    CLAUSE_LABELS,
    RISK_LEVEL_LABELS,
    get_recommendation,
)

_LEVEL_STYLE = {
    RiskLevel.RED: "bold red",
    RiskLevel.YELLOW: "bold yellow",
    RiskLevel.GREEN: "bold green",
}

_LEVEL_BADGE = {
    RiskLevel.RED: "[red]RED[/red]",
    RiskLevel.YELLOW: "[yellow]YLW[/yellow]",
    RiskLevel.GREEN: "[green]GRN[/green]",
}


def print_rich_report(
    console: Console,
    contract: Contract,
    result: AssessmentResult,
    recommendations: dict[str, dict[str, str]] | None = None,
) -> None:
    """Rich を使ったカラフルなターミナルレポートを出力."""
    _print_header(console, contract, result)
    _print_summary_table(console, result)
    _print_findings_detail(console, contract, result, recommendations)
    if result.missing_clauses:
        _print_missing_clauses(console, result, recommendations)
    _print_footer(console, result)


def _print_header(
    console: Console,
    contract: Contract,
    result: AssessmentResult,
) -> None:
    level = result.overall_risk_level
    style = _LEVEL_STYLE[level]
    label = RISK_LEVEL_LABELS.get(level.value, level.value)

    console.print()
    console.print(
        Panel(
            f"[{style}]{level.value.upper()} — {label}[/{style}]\n\n"
            f"全体スコア: [bold]{result.overall_score:.1f}[/bold] / 10.0\n"
            f"検出項目数: [bold]{len(result.findings)}[/bold] 件\n"
            f"欠落条項数: [bold]{len(result.missing_clauses)}[/bold] 件",
            title=f"[bold]契約書リスクアセスメント — {contract.filename}[/bold]",
            border_style=level.value,
            padding=(1, 3),
        )
    )


def _print_summary_table(console: Console, result: AssessmentResult) -> None:
    red = [f for f in result.findings if f.risk_level == RiskLevel.RED]
    yellow = [f for f in result.findings if f.risk_level == RiskLevel.YELLOW]
    green = [f for f in result.findings if f.risk_level == RiskLevel.GREEN]

    table = Table(title="リスク内訳", show_header=True, header_style="bold")
    table.add_column("レベル", width=12)
    table.add_column("件数", justify="right", width=6)
    table.add_column("該当条項", min_width=40)

    def _clause_names(findings: list[RiskFinding]) -> str:
        seen: list[str] = []
        for f in findings:
            name = CLAUSE_LABELS.get(f.clause_type.value, f.clause_type.value)
            if name not in seen:
                seen.append(name)
        return ", ".join(seen) if seen else "—"

    table.add_row(
        "[red]RED (高リスク)[/red]",
        str(len(red)),
        _clause_names(red),
    )
    table.add_row(
        "[yellow]YELLOW (要確認)[/yellow]",
        str(len(yellow)),
        _clause_names(yellow),
    )
    table.add_row(
        "[green]GREEN (問題なし)[/green]",
        str(len(green)),
        _clause_names(green),
    )

    console.print()
    console.print(table)


def _print_findings_detail(
    console: Console,
    contract: Contract,
    result: AssessmentResult,
    recommendations: dict[str, dict[str, str]] | None,
) -> None:
    clause_map: dict[str, ExtractedClause] = {
        c.clause_type.value: c for c in contract.clauses
    }

    # RED → YELLOW の順で詳細表示（GREEN は省略）
    risky = [f for f in result.findings if f.risk_level != RiskLevel.GREEN]
    # 重複排除: 同じ clause_type + risk_level は1回だけ
    seen: set[tuple[str, str]] = set()
    unique_risky: list[RiskFinding] = []
    for f in risky:
        key = (f.clause_type.value, f.risk_level.value)
        if key not in seen:
            seen.add(key)
            unique_risky.append(f)

    # RED を先に、次に YELLOW
    unique_risky.sort(key=lambda f: 0 if f.risk_level == RiskLevel.RED else 1)

    if not unique_risky:
        return

    console.print()
    console.print("[bold]詳細[/bold]")

    for f in unique_risky:
        ct = f.clause_type.value
        label = CLAUSE_LABELS.get(ct, ct)
        badge = _LEVEL_BADGE[f.risk_level]
        style = "red" if f.risk_level == RiskLevel.RED else "yellow"

        console.print()
        console.print(f"  {badge} [bold]{label}[/bold]", highlight=False)

        # 契約書原文の引用
        clause = clause_map.get(ct)
        if clause:
            ref = f" ({clause.section_reference})" if clause.section_reference else ""
            console.print(f"  [dim]条文{ref}:[/dim]", highlight=False)
            # 原文を引用ブロック風に表示
            for line in clause.original_text.split("\n"):
                stripped = line.strip()
                if stripped:
                    console.print(f"    [dim]> {stripped}[/dim]", highlight=False)
            console.print(f"  [dim]要約: {clause.summary}[/dim]", highlight=False)

        # リスク理由
        same_ct_findings = [
            x
            for x in result.findings
            if x.clause_type.value == ct and x.risk_level == f.risk_level
        ]
        for sf in same_ct_findings:
            console.print(
                f"  [{style}]! {sf.reason}[/{style}]  [dim]({sf.source})[/dim]"
            )

        # 推奨アクション
        rec = get_recommendation(ct, f.reason)
        console.print(f"  [blue]→ {rec}[/blue]")

        # LLM による修正提案
        if recommendations and ct in recommendations:
            advice = recommendations[ct]
            if advice.get("risk_explanation"):
                console.print(f"  [cyan]解説: {advice['risk_explanation']}[/cyan]")
            if advice.get("suggested_revision"):
                console.print(f"  [cyan]修正案: {advice['suggested_revision']}[/cyan]")


def _print_missing_clauses(
    console: Console,
    result: AssessmentResult,
    recommendations: dict[str, dict[str, str]] | None,
) -> None:
    console.print()
    console.print("[bold red]欠落している必須条項[/bold red]")

    for ct in result.missing_clauses:
        label = CLAUSE_LABELS.get(ct.value, ct.value)
        explanation = CLAUSE_EXPLANATIONS.get(ct.value, "")
        console.print(f"  [red]✗ {label}[/red]")
        if explanation:
            console.print(f"    [dim]{explanation}[/dim]")
        if recommendations and ct.value in recommendations:
            advice = recommendations[ct.value]
            if advice.get("suggested_revision"):
                console.print(
                    f"    [cyan]修正案: {advice['suggested_revision']}[/cyan]"
                )


def _print_footer(console: Console, result: AssessmentResult) -> None:
    level = result.overall_risk_level
    style = _LEVEL_STYLE[level]

    red_count = sum(1 for f in result.findings if f.risk_level == RiskLevel.RED)
    yellow_count = sum(1 for f in result.findings if f.risk_level == RiskLevel.YELLOW)
    green_count = sum(1 for f in result.findings if f.risk_level == RiskLevel.GREEN)

    console.print()
    console.print(
        Panel(
            f"[{style}]{level.value.upper()}[/{style}]  "
            f"Score: {result.overall_score:.1f}/10.0  "
            f"[red]RED:{red_count}[/red] "
            f"[yellow]YLW:{yellow_count}[/yellow] "
            f"[green]GRN:{green_count}[/green]",
            title="Assessment Result",
        )
    )
