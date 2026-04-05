"""契約書リスクアセスメント CLI."""

import hashlib
import json
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console

from contract_assessment.config import settings
from contract_assessment.engine.prolog_bridge import PrologBridge
from contract_assessment.engine.reasoning import ReasoningEngine
from contract_assessment.engine.scorer import compute_assessment
from contract_assessment.engine.z3_checker import Z3Checker
from contract_assessment.extraction.llm_extractor import (
    extract_clauses_from_text,
)
from contract_assessment.extraction.relation_extractor import (
    extract_relations,
)
from contract_assessment.models.contract import Contract
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.reporting.advisor import (
    generate_recommendations,
)
from contract_assessment.reporting.html_report import (
    generate_html_report,
)
from contract_assessment.reporting.report import (
    generate_markdown_report,
)
from contract_assessment.reporting.rich_report import print_rich_report
from contract_assessment.utils.pdf import extract_text_from_pdf

app = typer.Typer(help="契約書リスクアセスメントツール")
console = Console()


@app.command()
def assess(
    contract_path: Path = typer.Argument(
        ..., help="契約書ファイルのパス (.txt or .pdf)"
    ),
    policy_path: Path | None = typer.Option(
        None, "--policy", "-p", help="ポリシーJSONファイルのパス"
    ),
    output_json: bool = typer.Option(False, "--json", help="JSON形式で出力"),
    output_html: Path | None = typer.Option(
        None, "--html", help="HTMLレポートの出力先ファイル"
    ),
    output_file: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Markdownレポートの出力先ファイル",
    ),
    no_advice: bool = typer.Option(
        False,
        "--no-advice",
        help="LLMによる修正提案の生成をスキップ",
    ),
    no_reasoning: bool = typer.Option(
        False,
        "--no-reasoning",
        help="高度な自動推論（義務連鎖・空文検出・デフォルト推論）をスキップ",
    ),
    extraction_dir: Path | None = typer.Option(
        None,
        "--extraction-dir",
        help="LLM抽出結果のJSON保存先ディレクトリ（省略時は契約書と同じディレクトリ）",
    ),
) -> None:
    """契約書のリスクアセスメントを実行."""
    # 1. 契約書テキスト読み込み
    if not contract_path.exists():
        console.print(f"[red]Error:[/red] ファイルが見つかりません: {contract_path}")
        raise typer.Exit(1)

    console.print(f"[bold]契約書を読み込み中:[/bold] {contract_path}")

    if contract_path.suffix.lower() == ".pdf":
        raw_text = extract_text_from_pdf(contract_path)
    else:
        raw_text = contract_path.read_text(encoding="utf-8")

    if not raw_text.strip():
        console.print("[red]Error:[/red] 契約書が空です")
        raise typer.Exit(1)

    # 2. ポリシー読み込み
    p_path = policy_path or settings.default_policy_path
    if not p_path.exists():
        console.print(f"[red]Error:[/red] ポリシーファイルが見つかりません: {p_path}")
        raise typer.Exit(1)

    policy = CompanyPolicy.model_validate_json(p_path.read_text(encoding="utf-8"))
    console.print(f"[bold]ポリシー:[/bold] {policy.name} v{policy.version}")

    # 3. 契約書IDの生成
    contract_id = hashlib.sha256(
        f"{contract_path.name}:{datetime.now().isoformat()}".encode()
    ).hexdigest()[:12]

    # 4. LLM 条項抽出
    console.print("[bold]LLM で条項を抽出中...[/bold]")
    clauses = extract_clauses_from_text(raw_text)
    console.print(f"  抽出された条項数: {len(clauses)}")

    # 抽出結果を JSON 保存
    dump_dir = extraction_dir or contract_path.parent
    dump_dir.mkdir(parents=True, exist_ok=True)
    stem = contract_path.stem

    clauses_path = dump_dir / f"{stem}_clauses.json"
    clauses_json = [json.loads(c.model_dump_json()) for c in clauses]
    clauses_path.write_text(
        json.dumps(clauses_json, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    console.print(f"  条項抽出結果を保存: {clauses_path}")

    contract = Contract(
        id=contract_id,
        filename=contract_path.name,
        title=contract_path.stem,
        raw_text=raw_text,
        clauses=clauses,
    )

    # 5. Prolog 評価
    console.print("[bold]Prolog ルールエンジンで評価中...[/bold]")
    bridge = PrologBridge(settings.prolog_rules_dir, policy)
    bridge.assert_contract(contract)
    prolog_findings = bridge.evaluate(contract_id)
    bridge.cleanup(contract_id)
    console.print(f"  Prolog findings: {len(prolog_findings)}")

    # 6. Z3 矛盾検出
    console.print("[bold]Z3 で矛盾検出中...[/bold]")
    z3_checker = Z3Checker()
    z3_findings = z3_checker.check_all(clauses, policy)
    console.print(f"  Z3 findings: {len(z3_findings)}")

    # 7. 高度な自動推論
    reasoning_findings = []
    if not no_reasoning:
        console.print("[bold]LLM で関係構造を抽出中...[/bold]")
        relations = extract_relations(raw_text)
        console.print(
            f"  義務: {len(relations.obligations)}, "
            f"免責: {len(relations.exclusions)}, "
            f"権利: {len(relations.rights)}"
        )

        # 関係構造抽出結果を JSON 保存
        relations_path = dump_dir / f"{stem}_relations.json"
        relations_data = json.loads(relations.model_dump_json())
        relations_path.write_text(
            json.dumps(relations_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        console.print(f"  関係構造抽出結果を保存: {relations_path}")

        console.print("[bold]Prolog 自動推論を実行中...[/bold]")
        engine = ReasoningEngine(settings.prolog_rules_dir)
        engine.assert_relations(relations)
        reasoning_findings = engine.evaluate()
        console.print(f"  推論 findings: {len(reasoning_findings)}")

    # 8. スコア集計（推論結果も z3_findings に合流）
    all_z3 = z3_findings + reasoning_findings
    result = compute_assessment(contract_id, prolog_findings, all_z3, policy)

    # 9. 修正提案生成 (LLM)
    recommendations: dict[str, dict[str, str]] | None = None
    if not no_advice:
        console.print("[bold]LLM で修正提案を生成中...[/bold]")
        recommendations = generate_recommendations(contract, result)
        console.print(f"  修正提案: {len(recommendations)} 件")

    # 10. レポート出力
    if output_json:
        console.print(result.model_dump_json(indent=2))
    elif output_file:
        md = generate_markdown_report(result)
        output_file.write_text(md, encoding="utf-8")
        console.print(f"[bold]Markdownレポートを保存:[/bold] {output_file}")
    else:
        print_rich_report(console, contract, result, recommendations)

    # 11. HTML レポート出力
    if output_html:
        html_content = generate_html_report(
            contract, result, recommendations, policy=policy
        )
        output_html.write_text(html_content, encoding="utf-8")
        console.print(f"[bold]HTMLレポートを保存:[/bold] {output_html}")


if __name__ == "__main__":
    app()
