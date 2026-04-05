"""レポート生成のテスト."""

from io import StringIO
from pathlib import Path

from rich.console import Console

from contract_assessment.engine.prolog_bridge import PrologBridge
from contract_assessment.engine.scorer import compute_assessment
from contract_assessment.engine.z3_checker import Z3Checker
from contract_assessment.models.contract import Contract
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.reporting.glossary import (
    CLAUSE_LABELS,
    get_recommendation,
)
from contract_assessment.reporting.html_report import generate_html_report
from contract_assessment.reporting.rich_report import print_rich_report

PROLOG_DIR = Path(__file__).parent.parent.parent / "prolog"


def _make_result(sample_contract: Contract, default_policy: CompanyPolicy):
    """テスト用のアセスメント結果を生成."""
    bridge = PrologBridge(PROLOG_DIR, default_policy)
    bridge.assert_contract(sample_contract)
    prolog_findings = bridge.evaluate(sample_contract.id)
    bridge.cleanup(sample_contract.id)

    z3_checker = Z3Checker()
    z3_findings = z3_checker.check_all(sample_contract.clauses, default_policy)

    return compute_assessment(
        sample_contract.id,
        prolog_findings,
        z3_findings,
        default_policy,
    )


class TestHTMLReport:
    def test_generates_valid_html(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """HTML レポートが基本構造を持つ."""
        result = _make_result(sample_contract, default_policy)
        html = generate_html_report(sample_contract, result)

        assert "<!DOCTYPE html>" in html
        assert "<html lang=" in html
        assert "</html>" in html
        assert "契約書リスクアセスメントレポート" in html

    def test_contains_risk_findings(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """HTML に RED/YELLOW のリスク項目が含まれる."""
        result = _make_result(sample_contract, default_policy)
        html = generate_html_report(sample_contract, result)

        assert "level-red" in html
        assert "高リスク" in html

    def test_contains_contract_text(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """HTML に契約書原文セクションがある."""
        result = _make_result(sample_contract, default_policy)
        html = generate_html_report(sample_contract, result)

        assert "契約書原文" in html

    def test_contains_glossary(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """HTML に用語解説セクションがある."""
        result = _make_result(sample_contract, default_policy)
        html = generate_html_report(sample_contract, result)

        assert "用語解説" in html

    def test_contains_how_to_read(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """HTML に読み方ガイドがある."""
        result = _make_result(sample_contract, default_policy)
        html = generate_html_report(sample_contract, result)

        assert "このレポートの読み方" in html

    def test_recommendations_included(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """修正提案が HTML に反映される."""
        result = _make_result(sample_contract, default_policy)
        recs = {
            "termination": {
                "risk_explanation": "テスト解説",
                "suggested_revision": "テスト修正案",
            }
        }
        html = generate_html_report(sample_contract, result, recommendations=recs)

        assert "テスト解説" in html
        assert "テスト修正案" in html
        assert "修正提案" in html

    def test_contains_rules_reference(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """HTML にルール情報セクションがある."""
        result = _make_result(sample_contract, default_policy)
        html = generate_html_report(sample_contract, result, policy=default_policy)

        assert "使用したルール" in html
        assert "Prolog 判定ルール" in html
        assert "Z3 判定ルール" in html

    def test_contains_policy_values(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """HTML にポリシー設定値テーブルがある."""
        result = _make_result(sample_contract, default_policy)
        html = generate_html_report(sample_contract, result, policy=default_policy)

        assert "ポリシー設定値" in html
        assert "デフォルトポリシー" in html
        assert "rule-raw" in html  # Prolog ルールの生データ表示


class TestRichReport:
    def test_prints_without_error(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """Rich レポートがエラーなく出力される."""
        result = _make_result(sample_contract, default_policy)
        buf = StringIO()
        console = Console(file=buf, force_terminal=True, width=120)
        print_rich_report(console, sample_contract, result)
        output = buf.getvalue()
        assert len(output) > 0

    def test_contains_risk_badge(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """Rich 出力にリスクレベルバッジが含まれる."""
        result = _make_result(sample_contract, default_policy)
        buf = StringIO()
        console = Console(file=buf, force_terminal=True, width=120)
        print_rich_report(console, sample_contract, result)
        output = buf.getvalue()
        assert "RED" in output

    def test_contains_summary_table(
        self,
        sample_contract: Contract,
        default_policy: CompanyPolicy,
    ) -> None:
        """Rich 出力にリスク内訳テーブルが含まれる."""
        result = _make_result(sample_contract, default_policy)
        buf = StringIO()
        console = Console(file=buf, force_terminal=True, width=120)
        print_rich_report(console, sample_contract, result)
        output = buf.getvalue()
        assert "リスク内訳" in output


class TestGlossary:
    def test_all_clause_types_have_labels(self) -> None:
        """全条項種別に日本語ラベルがある."""
        from contract_assessment.models.contract import ClauseType

        for ct in ClauseType:
            assert ct.value in CLAUSE_LABELS

    def test_get_recommendation_missing(self) -> None:
        """欠落条項の推奨アクション."""
        rec = get_recommendation("data_handling", "required clause is missing")
        assert "追加" in rec

    def test_get_recommendation_minimum(self) -> None:
        """最低閾値違反の推奨アクション."""
        rec = get_recommendation("termination", "notice_period_days: 15 < minimum 30")
        assert "引き上げ" in rec

    def test_get_recommendation_maximum(self) -> None:
        """最大閾値違反の推奨アクション."""
        rec = get_recommendation(
            "liability",
            "liability_cap_multiple: 24 > maximum 12",
        )
        assert "引き下げ" in rec
