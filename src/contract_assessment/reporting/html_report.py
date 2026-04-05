"""HTML 形式のリスクアセスメントレポート生成.

単一の自己完結 HTML ファイルを出力する。外部依存なし。
担当者（法務の専門家でない場合もある）が契約書のどこにどのようなリスクがあるかを
直感的に理解できるよう設計されている。
"""

import html
from datetime import datetime

from contract_assessment.models.contract import Contract, ExtractedClause
from contract_assessment.models.policy import CompanyPolicy
from contract_assessment.models.risk import AssessmentResult, RiskFinding, RiskLevel
from contract_assessment.reporting.glossary import (
    CLAUSE_EXPLANATIONS,
    CLAUSE_LABELS,
    KEY_TERM_LABELS,
    PROLOG_RULE_DESCRIPTIONS,
    REASONING_RULE_DESCRIPTIONS,
    RISK_LEVEL_LABELS,
    Z3_CHECK_DESCRIPTIONS,
    get_recommendation,
)


def generate_html_report(
    contract: Contract,
    result: AssessmentResult,
    recommendations: dict[str, dict[str, str]] | None = None,
    policy: CompanyPolicy | None = None,
) -> str:
    """HTML レポートを生成して文字列で返す."""
    clause_map: dict[str, ExtractedClause] = {
        c.clause_type.value: c for c in contract.clauses
    }

    sections: list[str] = []
    sections.append(_render_header(contract, result))
    sections.append(_render_how_to_read())
    sections.append(_render_summary(result))
    sections.append(_render_contract_with_annotations(contract, result))
    sections.append(_render_findings_detail(result, clause_map, recommendations))
    if result.missing_clauses:
        sections.append(_render_missing_clauses(result, recommendations))
    sections.append(_render_rules_reference(policy))
    sections.append(_render_assessment_flow())
    sections.append(_render_glossary())
    sections.append(_render_footer())

    body = "\n".join(sections)
    return _wrap_html(contract.filename, body)


# ---------------------------------------------------------------------------
# 各セクションのレンダリング
# ---------------------------------------------------------------------------


def _render_header(contract: Contract, result: AssessmentResult) -> str:
    level = result.overall_risk_level.value
    label = RISK_LEVEL_LABELS.get(level, level)
    score = result.overall_score

    return f"""
<header>
  <h1>契約書リスクアセスメントレポート</h1>
  <div class="meta">
    <span>対象: <strong>{_esc(contract.filename)}</strong></span>
    <span>契約書ID: <code>{_esc(result.contract_id)}</code></span>
    <span>評価日時: {datetime.now().strftime("%Y-%m-%d %H:%M")}</span>
  </div>
  <div class="overall-badge level-{level}">
    <div class="badge-level">{level.upper()}</div>
    <div class="badge-label">{_esc(label)}</div>
    <div class="badge-score">スコア {score:.1f} / 10.0</div>
  </div>
</header>"""


def _render_how_to_read() -> str:
    return """
<section class="how-to-read">
  <h2>このレポートの読み方</h2>
  <div class="guide-grid">
    <div class="guide-item level-red">
      <div class="guide-badge">RED</div>
      <div class="guide-text">
        <strong>高リスク — 修正が必要</strong><br>
        自社ポリシーに違反しています。契約締結前に相手方と交渉し、修正を求めてください。
      </div>
    </div>
    <div class="guide-item level-yellow">
      <div class="guide-badge">YELLOW</div>
      <div class="guide-text">
        <strong>要確認 — 判断が必要</strong><br>
        ポリシー基準ぎりぎり、または注意が必要な項目です。
        リスクを理解した上で受け入れるか、修正を交渉するか判断してください。
      </div>
    </div>
    <div class="guide-item level-green">
      <div class="guide-badge">GREEN</div>
      <div class="guide-text">
        <strong>問題なし</strong><br>
        自社ポリシーの基準を満たしています。
      </div>
    </div>
  </div>
</section>"""


def _render_summary(result: AssessmentResult) -> str:
    red = [f for f in result.findings if f.risk_level == RiskLevel.RED]
    yellow = [f for f in result.findings if f.risk_level == RiskLevel.YELLOW]
    green = [f for f in result.findings if f.risk_level == RiskLevel.GREEN]

    rows = ""
    for level_val, findings, css in [
        ("red", red, "level-red"),
        ("yellow", yellow, "level-yellow"),
        ("green", green, "level-green"),
    ]:
        names = ", ".join(
            dict.fromkeys(
                CLAUSE_LABELS.get(f.clause_type.value, f.clause_type.value)
                for f in findings
            )
        )
        rows += f"""
      <tr class="{css}">
        <td><span class="level-pill">{level_val.upper()}</span></td>
        <td class="count">{len(findings)}</td>
        <td>{_esc(names) if names else "—"}</td>
      </tr>"""

    chart_svg = _render_donut_chart(len(red), len(yellow), len(green))

    return f"""
<section>
  <h2>リスク概要</h2>
  <div class="summary-grid">
    <div class="summary-chart">{chart_svg}</div>
    <div class="summary-table-wrap">
      <table class="summary-table">
        <thead>
          <tr><th>レベル</th><th>件数</th><th>該当条項</th></tr>
        </thead>
        <tbody>{rows}
        </tbody>
      </table>
    </div>
  </div>
</section>"""


def _render_contract_with_annotations(
    contract: Contract,
    result: AssessmentResult,
) -> str:
    """契約書原文にリスク箇所をハイライト表示."""
    clause_map: dict[str, ExtractedClause] = {
        c.clause_type.value: c for c in contract.clauses
    }
    # リスクのある条項の original_text を収集（最も重いレベルを採用）
    risk_texts: dict[str, tuple[str, RiskLevel]] = {}
    for f in result.findings:
        if f.risk_level == RiskLevel.GREEN:
            continue
        ct = f.clause_type.value
        clause = clause_map.get(ct)
        if clause:
            if ct not in risk_texts or f.risk_level == RiskLevel.RED:
                risk_texts[ct] = (clause.original_text, f.risk_level)

    # 契約書原文をハイライト
    raw = contract.raw_text
    annotated = _esc(raw)

    for ct, (orig_text, level) in risk_texts.items():
        label = CLAUSE_LABELS.get(ct, ct)
        level_val = level.value
        escaped_orig = _esc(orig_text)
        annotated = _highlight_in_text(annotated, escaped_orig, ct, label, level_val)

    # 改行を <br> に変換
    annotated = annotated.replace("\n", "<br>\n")

    return f"""
<section>
  <h2>契約書原文（リスク箇所ハイライト）</h2>
  <p class="section-note">
    色付きの箇所がリスクとして検出された条文です。
    クリックすると該当するリスクの詳細にジャンプします。
  </p>
  <div class="contract-text">{annotated}</div>
</section>"""


def _highlight_in_text(
    text: str,
    search: str,
    clause_type: str,
    label: str,
    level: str,
) -> str:
    """テキスト内の特定の文字列をハイライトタグで囲む."""
    # 文単位に分割（番号プレフィックス除去）
    sentences = _split_sentences(search)
    if not sentences:
        return text

    # 最初の文で開始位置を特定
    idx = _find_sentence_in_text(text, sentences[0])
    if idx < 0:
        return text

    # 最後の文で終了位置を特定
    last = sentences[-1]
    end_idx = _find_sentence_in_text(text, last, start=idx)
    if end_idx < 0:
        end_pos = idx + len(sentences[0])
    else:
        end_pos = end_idx + len(last)

    matched = text[idx:end_pos]
    tag = (
        f'<span class="highlight level-{level}" '
        f'data-clause="{_esc(clause_type)}" '
        f"onclick=\"scrollToDetail('{_esc(clause_type)}')\" "
        f'title="{_esc(label)}: リスクあり（クリックで詳細へ）">'
        f"{matched}</span>"
    )
    return text[:idx] + tag + text[end_pos:]


def _split_sentences(text: str) -> list[str]:
    """テキストを文単位に分割。番号プレフィックスを除去."""
    import re

    parts: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        # 「。」で分割して個別の文を取得
        for seg in re.split(r"(?<=。)", line):
            seg = seg.strip()
            if not seg:
                continue
            # 先頭のナンバリング（"1. ", "2. " 等）を除去
            seg = re.sub(r"^\d+\.\s*", "", seg)
            if seg:
                parts.append(seg)
    return parts


def _find_sentence_in_text(text: str, sentence: str, start: int = 0) -> int:
    """テキスト内で文を検索。直接一致しない場合は部分一致を試みる."""
    import re

    idx = text.find(sentence, start)
    if idx >= 0:
        return idx
    # 番号プレフィックスを除去して再検索
    cleaned = re.sub(r"^\d+\.\s*", "", sentence)
    if cleaned != sentence:
        idx = text.find(cleaned, start)
        if idx >= 0:
            return idx
    # 先頭の十分な長さの部分文字列で検索（最低20文字）
    min_len = min(20, len(sentence))
    if len(sentence) > min_len:
        idx = text.find(sentence[:min_len], start)
        if idx >= 0:
            return idx
    return -1


def _render_findings_detail(
    result: AssessmentResult,
    clause_map: dict[str, ExtractedClause],
    recommendations: dict[str, dict[str, str]] | None,
) -> str:
    risky = [f for f in result.findings if f.risk_level != RiskLevel.GREEN]

    # clause_type ごとにグループ化
    grouped: dict[str, list[RiskFinding]] = {}
    for f in risky:
        grouped.setdefault(f.clause_type.value, []).append(f)

    # RED を先に
    sorted_keys = sorted(
        grouped.keys(),
        key=lambda ct: min(
            0 if f.risk_level == RiskLevel.RED else 1 for f in grouped[ct]
        ),
    )

    cards = ""
    for ct in sorted_keys:
        findings = grouped[ct]
        worst_level = min((f.risk_level for f in findings), key=_level_rank)
        label = CLAUSE_LABELS.get(ct, ct)
        explanation = CLAUSE_EXPLANATIONS.get(ct, "")
        clause = clause_map.get(ct)

        level_val = worst_level.value

        # 理由一覧（evidence 付き）
        evidences = clause.key_term_evidences if clause else {}
        reasons_html = ""
        for f in findings:
            evidence_html = _render_evidence(f.reason, evidences)
            reasons_html += (
                f'<li class="reason level-{f.risk_level.value}">'
                f"{_esc(f.reason)} "
                f'<span class="source">({_esc(f.source)})</span>'
                f"{evidence_html}"
                f"</li>\n"
            )

        # 推奨アクション
        rec = get_recommendation(ct, findings[0].reason)

        # 契約書原文引用
        quote_html = ""
        if clause:
            ref = (
                f"（{_esc(clause.section_reference)}）"
                if clause.section_reference
                else ""
            )
            quote_html = f"""
        <div class="quote-block">
          <div class="quote-label">契約書の該当箇所{ref}</div>
          <blockquote>{_esc(clause.original_text)}</blockquote>
          <div class="quote-summary">要約: {_esc(clause.summary)}</div>
        </div>"""

        # LLM 修正提案
        advice_html = ""
        if recommendations and ct in recommendations:
            advice = recommendations[ct]
            risk_exp = advice.get("risk_explanation", "")
            suggested = advice.get("suggested_revision", "")
            advice_html = '<div class="advice-block">'
            advice_html += "<h4>修正提案</h4>"
            if risk_exp:
                advice_html += (
                    f'<div class="advice-explanation">'
                    f"<strong>なぜ問題か:</strong> {_esc(risk_exp)}</div>"
                )
            if suggested:
                advice_html += (
                    f'<div class="advice-revision">'
                    f"<strong>具体的な修正案:</strong> {_esc(suggested)}</div>"
                )
            advice_html += "</div>"

        cards += f"""
    <div class="finding-card level-{level_val}" id="detail-{_esc(ct)}">
      <div class="card-header">
        <span class="level-pill">{level_val.upper()}</span>
        <h3>{_esc(label)}</h3>
      </div>
      <div class="card-explanation">{_esc(explanation)}</div>
      {quote_html}
      <div class="card-reasons">
        <h4>検出されたリスク</h4>
        <ul>{reasons_html}</ul>
      </div>
      <div class="card-recommendation">
        <h4>推奨アクション</h4>
        <p>{_esc(rec)}</p>
      </div>
      {advice_html}
    </div>"""

    # GREEN 条項のサマリー
    green_findings = [f for f in result.findings if f.risk_level == RiskLevel.GREEN]
    green_html = ""
    if green_findings:
        items = ""
        seen: set[str] = set()
        for f in green_findings:
            if f.clause_type.value in seen:
                continue
            seen.add(f.clause_type.value)
            label = CLAUSE_LABELS.get(f.clause_type.value, f.clause_type.value)
            items += f"<li>{_esc(label)}</li>\n"
        green_html = f"""
    <div class="finding-card level-green">
      <div class="card-header">
        <span class="level-pill">GREEN</span>
        <h3>問題なしの条項</h3>
      </div>
      <p>以下の条項は自社ポリシーの基準を満たしています。</p>
      <ul class="green-list">{items}</ul>
    </div>"""

    return f"""
<section>
  <h2>リスク詳細</h2>
  <p class="section-note">
    各条項について、何が問題で、契約書のどこに書かれていて、
    どう対応すべきかを示しています。
  </p>
  {cards}
  {green_html}
</section>"""


def _render_missing_clauses(
    result: AssessmentResult,
    recommendations: dict[str, dict[str, str]] | None,
) -> str:
    items = ""
    for ct in result.missing_clauses:
        label = CLAUSE_LABELS.get(ct.value, ct.value)
        explanation = CLAUSE_EXPLANATIONS.get(ct.value, "")

        advice_html = ""
        if recommendations and ct.value in recommendations:
            advice = recommendations[ct.value]
            suggested = advice.get("suggested_revision", "")
            if suggested:
                advice_html = (
                    f'<div class="advice-revision">'
                    f"<strong>追加すべき条文案:</strong> {_esc(suggested)}</div>"
                )

        items += f"""
      <div class="missing-item">
        <h4>{_esc(label)}</h4>
        <p>{_esc(explanation)}</p>
        {advice_html}
      </div>"""

    return f"""
<section>
  <h2>欠落している必須条項</h2>
  <p class="section-note">
    以下の条項は自社ポリシーで必須とされていますが、
    この契約書には含まれていません。
    相手方に条項の追加を求めてください。
  </p>
  {items}
</section>"""


def _render_rules_reference(policy: CompanyPolicy | None) -> str:
    """使用したルールとポリシー設定値の一覧."""
    # --- ポリシー設定値テーブル ---
    policy_rows = ""
    if policy:
        for ct_str, cp in policy.clause_policies.items():
            label = CLAUSE_LABELS.get(ct_str, ct_str)
            required = "必須" if cp.required else "任意"
            weight = f"{cp.weight:.1f}"

            # 閾値
            for key, val in cp.thresholds.items():
                key_label = KEY_TERM_LABELS.get(key, key)
                policy_rows += f"""
          <tr>
            <td>{_esc(label)}</td>
            <td>{_esc(required)}</td>
            <td>{_esc(weight)}</td>
            <td>{_esc(key_label)}</td>
            <td><code>{_esc(str(val))}</code></td>
          </tr>"""

            # 許容値
            for key, vals in cp.acceptable_values.items():
                key_label = KEY_TERM_LABELS.get(key, key)
                vals_str = ", ".join(vals)
                policy_rows += f"""
          <tr>
            <td>{_esc(label)}</td>
            <td>{_esc(required)}</td>
            <td>{_esc(weight)}</td>
            <td>{_esc(key_label)}（許容値）</td>
            <td><code>{_esc(vals_str)}</code></td>
          </tr>"""

            # expected_booleans
            for key, expected in cp.expected_booleans.items():
                key_label = KEY_TERM_LABELS.get(key, key)
                exp_str = "true（はい）" if expected else "false（いいえ）"
                policy_rows += f"""
          <tr>
            <td>{_esc(label)}</td>
            <td>{_esc(required)}</td>
            <td>{_esc(weight)}</td>
            <td>{_esc(key_label)}（期待値）</td>
            <td><code>{_esc(exp_str)}</code></td>
          </tr>"""

            # 閾値も許容値もboolもない場合
            if (
                not cp.thresholds
                and not cp.acceptable_values
                and not cp.expected_booleans
            ):
                policy_rows += f"""
          <tr>
            <td>{_esc(label)}</td>
            <td>{_esc(required)}</td>
            <td>{_esc(weight)}</td>
            <td colspan="2" class="dim">（閾値の設定なし — 条項の存在のみチェック）</td>
          </tr>"""

    policy_section = ""
    if policy_rows and policy is not None:
        policy_section = f"""
    <h3>ポリシー設定値</h3>
    <p class="section-note">
      本アセスメントで使用したポリシー「{_esc(policy.name)} v{_esc(policy.version)}」の設定値です。
      この値を基準にリスク判定が行われます。
    </p>
    <table class="rules-table">
      <thead>
        <tr>
          <th>条項</th><th>必須/任意</th><th>重み</th>
          <th>パラメータ</th><th>基準値</th>
        </tr>
      </thead>
      <tbody>{policy_rows}
      </tbody>
    </table>"""

    # --- Prolog ルール一覧 ---
    prolog_cards = ""
    for rule in PROLOG_RULE_DESCRIPTIONS:
        level = rule["level"]
        level_css = level.lower()
        prolog_cards += f"""
    <div class="rule-card">
      <div class="rule-header">
        <span class="level-pill level-pill-{level_css}">{level}</span>
        <span class="rule-description">{_esc(rule["description"])}</span>
      </div>
      <pre class="rule-raw">{_esc(rule["raw"])}</pre>
    </div>"""

    # --- Z3 チェック一覧 ---
    z3_cards = ""
    for check in Z3_CHECK_DESCRIPTIONS:
        level = check["level"]
        level_css = level.lower()
        z3_cards += f"""
    <div class="rule-card">
      <div class="rule-header">
        <span class="level-pill level-pill-{level_css}">{level}</span>
        <span class="rule-description">{_esc(check["description"])}</span>
      </div>
      <pre class="rule-raw">{_esc(check["raw"])}</pre>
    </div>"""

    # --- Prolog 推論ルール一覧 ---
    reasoning_cards = ""
    for rule in REASONING_RULE_DESCRIPTIONS:
        level = rule["level"]
        level_css = level.lower()
        reasoning_cards += f"""
    <div class="rule-card">
      <div class="rule-header">
        <span class="level-pill level-pill-{level_css}">{level}</span>
        <span class="rule-description">{_esc(rule["description"])}</span>
      </div>
      <pre class="rule-raw">{_esc(rule["raw"])}</pre>
    </div>"""

    return f"""
<section class="rules-reference">
  <h2>使用したルール</h2>
  <p class="section-note">
    本アセスメントで使用したポリシー設定値と判定ルールの一覧です。
    各ルールの「生データ」はシステムが内部で使用する論理式で、
    その下の説明がルールの意味です。
  </p>

  {policy_section}

  <h3>Prolog 判定ルール（ポリシー照合）</h3>
  <p class="section-note">
    Prolog は契約書から抽出された各条項をポリシー設定値と個別に照合し、
    RED / YELLOW / GREEN を判定します。
  </p>
  {prolog_cards}

  <h3>Z3 判定ルール（矛盾検出）</h3>
  <p class="section-note">
    Z3 SMT ソルバーは、複数の条項の値を同時に検証し、
    条項間の数値的な矛盾やポリシー違反を数学的に検出します。
  </p>
  {z3_cards}

  <h3>Prolog 推論ルール（自動推論）</h3>
  <p class="section-note">
    Prolog の再帰推論・閉世界仮説を活用し、単純な値比較では検出できない
    構造的リスクを検出します。義務の連鎖分析、空文義務の検出、
    契約書に「書かれていないこと」のリスク検出が含まれます。
  </p>
  {reasoning_cards}
</section>"""


def _render_glossary() -> str:
    items = ""
    for ct_val, explanation in CLAUSE_EXPLANATIONS.items():
        label = CLAUSE_LABELS.get(ct_val, ct_val)
        items += f"""
      <dt>{_esc(label)}</dt>
      <dd>{_esc(explanation)}</dd>"""

    return f"""
<section class="glossary">
  <h2>用語解説</h2>
  <p class="section-note">
    各条項カテゴリの意味と、なぜ重要かの解説です。
  </p>
  <dl>{items}
  </dl>
</section>"""


def _render_footer() -> str:
    return """
<footer>
  <p>本レポートは自動生成されたものであり、法的助言を構成するものではありません。
  重要な契約判断については法務専門家にご相談ください。</p>
</footer>"""


def _render_assessment_flow() -> str:
    """Mermaid.js によるアセスメントフロー図."""
    return """
<section>
  <h2>アセスメントの仕組み</h2>
  <p class="section-note">
    このレポートは以下のプロセスで自動生成されています。
  </p>
  <div class="mermaid">
    graph LR
      A["📄 契約書"] --> B["🤖 AI\\n条項抽出"]
      A --> B2["🤖 AI\\n関係構造抽出"]
      B --> C["⚖️ Prolog\\nポリシー照合"]
      B --> D["🔢 Z3\\n矛盾検出"]
      B2 --> E2["⚖️ Prolog\\n自動推論"]
      C --> F["📊 スコア集計"]
      D --> F
      E2 --> F
      F --> G["🤖 AI\\n修正提案"]
      G --> H["📋 レポート生成"]

      style A fill:#f3f4f6,stroke:#6b7280
      style B fill:#dbeafe,stroke:#3b82f6
      style B2 fill:#dbeafe,stroke:#3b82f6
      style C fill:#fef3c7,stroke:#d97706
      style D fill:#fef3c7,stroke:#d97706
      style E2 fill:#fef3c7,stroke:#d97706
      style F fill:#d1fae5,stroke:#10b981
      style G fill:#dbeafe,stroke:#3b82f6
      style H fill:#ede9fe,stroke:#7c3aed
  </div>
</section>"""


def _render_donut_chart(red: int, yellow: int, green: int) -> str:
    """SVG ドーナツチャートを生成."""
    total = red + yellow + green
    if total == 0:
        return ""

    # SVG パラメータ
    cx, cy, r = 80, 80, 60
    stroke_width = 28
    circumference = 2 * 3.14159 * r

    segments = []
    offset = 0.0

    for count, color in [
        (red, "#dc2626"),
        (yellow, "#d97706"),
        (green, "#16a34a"),
    ]:
        if count == 0:
            continue
        pct = count / total
        dash = circumference * pct
        gap = circumference - dash
        segments.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
            f'stroke="{color}" stroke-width="{stroke_width}" '
            f'stroke-dasharray="{dash:.1f} {gap:.1f}" '
            f'stroke-dashoffset="{-offset:.1f}" '
            f'transform="rotate(-90 {cx} {cy})" />'
        )
        offset += dash

    circles = "\n    ".join(segments)

    return f"""
  <svg viewBox="0 0 160 160" width="160" height="160" class="donut-chart">
    {circles}
    <text x="{cx}" y="{cy - 6}" text-anchor="middle" class="donut-total">{total}</text>
    <text x="{cx}" y="{cy + 12}" text-anchor="middle" class="donut-label">件</text>
  </svg>
  <div class="donut-legend">
    <span class="legend-item"><span class="legend-dot" style="background:#dc2626"></span>RED {red}</span>
    <span class="legend-item"><span class="legend-dot" style="background:#d97706"></span>YLW {yellow}</span>
    <span class="legend-item"><span class="legend-dot" style="background:#16a34a"></span>GRN {green}</span>
  </div>"""


# ---------------------------------------------------------------------------
# ユーティリティ
# ---------------------------------------------------------------------------

_CSS = """\
:root {
  --red: #dc2626;
  --red-bg: #fef2f2;
  --red-border: #fca5a5;
  --red-text: #991b1b;
  --yellow: #d97706;
  --yellow-bg: #fffbeb;
  --yellow-border: #fcd34d;
  --yellow-text: #92400e;
  --green: #16a34a;
  --green-bg: #f0fdf4;
  --green-border: #86efac;
  --green-text: #166534;
  --gray: #4b5563;
  --gray-light: #6b7280;
  --gray-bg: #f3f4f6;
  --bg: #ffffff;
  --text: #1f2937;
  --font: "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif;
}
*, *::before, *::after { box-sizing: border-box; }
body {
  font-family: var(--font);
  color: var(--text);
  background: var(--bg);
  max-width: 960px;
  margin: 0 auto;
  padding: 2rem 1.5rem;
  line-height: 1.7;
}
h1 { font-size: 1.6rem; margin-bottom: 0.3rem; }
h2 {
  font-size: 1.25rem;
  border-bottom: 2px solid #e5e7eb;
  padding-bottom: 0.4rem;
  margin-top: 2.5rem;
}
h3 { font-size: 1.1rem; margin: 0; }
h4 { font-size: 0.95rem; margin: 0.8rem 0 0.3rem; color: #374151; }

header { margin-bottom: 2rem; }
.meta { color: var(--gray); font-size: 0.85rem; display: flex; gap: 1.5rem; flex-wrap: wrap; margin-bottom: 1rem; }
.meta code { background: var(--gray-bg); padding: 0.1em 0.4em; border-radius: 3px; }

.overall-badge {
  display: inline-flex; flex-direction: column; align-items: center;
  padding: 1rem 2rem; border-radius: 12px; border: 3px solid;
  margin-top: 0.5rem;
}
.overall-badge.level-red   { background: var(--red-bg);    border-color: var(--red);    color: var(--red); }
.overall-badge.level-yellow { background: var(--yellow-bg); border-color: var(--yellow); color: var(--yellow); }
.overall-badge.level-green  { background: var(--green-bg);  border-color: var(--green);  color: var(--green); }
.badge-level { font-size: 2rem; font-weight: 800; }
.badge-label { font-size: 1rem; font-weight: 600; }
.badge-score { font-size: 0.9rem; margin-top: 0.3rem; }

.section-note { color: var(--gray); font-size: 0.9rem; margin-bottom: 1rem; line-height: 1.6; }

/* How to read */
.guide-grid { display: flex; flex-direction: column; gap: 0.8rem; }
.guide-item {
  display: flex; align-items: flex-start; gap: 1rem;
  padding: 0.8rem 1rem; border-radius: 8px; border-left: 4px solid;
}
.guide-item.level-red    { background: var(--red-bg);    border-color: var(--red); }
.guide-item.level-yellow { background: var(--yellow-bg); border-color: var(--yellow); }
.guide-item.level-green  { background: var(--green-bg);  border-color: var(--green); }
.guide-badge {
  font-weight: 800; font-size: 0.85rem; padding: 0.2em 0.6em;
  border-radius: 4px; white-space: nowrap; color: #fff;
}
.level-red .guide-badge   { background: var(--red); }
.level-yellow .guide-badge { background: var(--yellow); }
.level-green .guide-badge  { background: var(--green); }
.guide-text { font-size: 0.9rem; }

/* Summary table */
.summary-table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
.summary-table th { text-align: left; padding: 0.5rem 0.8rem; border-bottom: 2px solid #e5e7eb; }
.summary-table td { padding: 0.5rem 0.8rem; border-bottom: 1px solid #f3f4f6; }
.summary-table .count { text-align: center; font-weight: 700; }
.level-pill {
  display: inline-block; font-weight: 700; font-size: 0.75rem;
  padding: 0.15em 0.5em; border-radius: 4px; color: #fff;
}
tr.level-red .level-pill,
.finding-card.level-red .level-pill  { background: var(--red); }
tr.level-yellow .level-pill,
.finding-card.level-yellow .level-pill { background: var(--yellow); }
tr.level-green .level-pill,
.finding-card.level-green .level-pill  { background: var(--green); }

/* Contract text */
.contract-text {
  background: var(--gray-bg); padding: 1.5rem; border-radius: 8px;
  font-size: 0.88rem; line-height: 1.9; white-space: pre-wrap;
  word-wrap: break-word;
}
.highlight {
  padding: 0.1em 0.2em; border-radius: 3px; cursor: pointer;
  transition: opacity 0.2s;
}
.highlight:hover { opacity: 0.8; }
.highlight.level-red    { background: var(--red-bg);    border-bottom: 2px solid var(--red); }
.highlight.level-yellow { background: var(--yellow-bg); border-bottom: 2px solid var(--yellow); }

/* Finding cards */
.finding-card {
  border: 1px solid #e5e7eb; border-left: 5px solid;
  border-radius: 8px; padding: 1.2rem 1.5rem; margin-bottom: 1.2rem;
}
.finding-card.level-red    { border-left-color: var(--red);    background: #fff; }
.finding-card.level-yellow { border-left-color: var(--yellow); background: #fff; }
.finding-card.level-green  { border-left-color: var(--green);  background: var(--green-bg); }
.card-header { display: flex; align-items: center; gap: 0.8rem; margin-bottom: 0.5rem; }
.card-explanation { color: var(--text); font-size: 0.88rem; margin-bottom: 0.8rem; }

.quote-block {
  background: var(--gray-bg); border-radius: 6px;
  padding: 0.8rem 1rem; margin: 0.8rem 0;
}
.quote-label { font-size: 0.85rem; color: var(--gray); margin-bottom: 0.3rem; font-weight: 600; }
.quote-block blockquote {
  margin: 0; padding: 0; font-size: 0.88rem;
  white-space: pre-wrap; line-height: 1.7;
}
.quote-summary { font-size: 0.85rem; color: var(--gray); margin-top: 0.5rem; font-style: italic; }

.card-reasons ul { margin: 0; padding-left: 1.2rem; }
.card-reasons li { margin-bottom: 0.3rem; font-size: 0.9rem; }
.card-reasons li.level-red    { color: var(--red-text); }
.card-reasons li.level-yellow { color: var(--yellow-text); }
.source { font-size: 0.8rem; color: var(--gray); }

.evidence-block {
  margin-top: 0.3rem; padding: 0.4rem 0.6rem;
  background: #fefce8; border-left: 3px solid #ca8a04;
  border-radius: 0 4px 4px 0; font-size: 0.85rem;
}
.evidence-label { font-weight: 600; color: #92400e; }
.evidence-text { color: #1c1917; }

.card-recommendation p { font-size: 0.9rem; color: #1e40af; margin: 0; }

.advice-block {
  background: #eff6ff; border: 1px solid #bfdbfe;
  border-radius: 6px; padding: 0.8rem 1rem; margin-top: 0.8rem;
}
.advice-block h4 { color: #1e40af; margin-top: 0; }
.advice-explanation { font-size: 0.88rem; margin-bottom: 0.5rem; }
.advice-revision {
  font-size: 0.88rem; background: #fff; padding: 0.6rem 0.8rem;
  border-radius: 4px; border: 1px solid #dbeafe; margin-top: 0.4rem;
  white-space: pre-wrap;
}

.green-list { columns: 2; font-size: 0.9rem; }

/* Missing clauses */
.missing-item {
  background: var(--red-bg); border: 1px solid var(--red-border);
  border-radius: 8px; padding: 1rem 1.2rem; margin-bottom: 0.8rem;
}
.missing-item h4 { color: var(--red); margin: 0 0 0.3rem; }
.missing-item p { font-size: 0.88rem; margin: 0 0 0.5rem; }

/* Rules reference */
.rules-reference h3 { font-size: 1.05rem; margin-top: 1.8rem; border-bottom: none; }
.rules-table {
  width: 100%; border-collapse: collapse; font-size: 0.85rem; margin-bottom: 1.5rem;
}
.rules-table th {
  text-align: left; padding: 0.5rem 0.6rem;
  border-bottom: 2px solid #e5e7eb; background: var(--gray-bg);
}
.rules-table td {
  padding: 0.4rem 0.6rem; border-bottom: 1px solid #f3f4f6;
}
.rules-table td.dim { color: var(--gray-light); font-style: italic; }
.rules-table code {
  background: #f3f4f6; padding: 0.1em 0.4em; border-radius: 3px; font-size: 0.85em;
}
.rule-card {
  border: 1px solid #e5e7eb; border-radius: 8px;
  padding: 0.8rem 1rem; margin-bottom: 0.8rem;
}
.rule-header {
  display: flex; align-items: flex-start; gap: 0.8rem; margin-bottom: 0.5rem;
}
.rule-description { font-size: 0.88rem; line-height: 1.6; }
.rule-raw {
  background: #1f2937; color: #e5e7eb; padding: 0.8rem 1rem;
  border-radius: 6px; font-size: 0.8rem; line-height: 1.5;
  overflow-x: auto; white-space: pre; margin: 0;
}
.level-pill-red   { background: var(--red); color: #fff; }
.level-pill-yellow { background: var(--yellow); color: #fff; }
.level-pill-green  { background: var(--green); color: #fff; }

/* Glossary */
.glossary dl { display: grid; grid-template-columns: 180px 1fr; gap: 0.3rem 1rem; font-size: 0.88rem; }
.glossary dt { font-weight: 600; padding: 0.4rem 0; }
.glossary dd { margin: 0; padding: 0.4rem 0; color: var(--text); border-bottom: 1px solid #e5e7eb; }

footer {
  margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #e5e7eb;
  font-size: 0.8rem; color: var(--gray); text-align: center;
}

/* Summary grid with chart */
.summary-grid {
  display: flex; align-items: flex-start; gap: 2rem; flex-wrap: wrap;
}
.summary-chart {
  display: flex; flex-direction: column; align-items: center; gap: 0.5rem;
  min-width: 180px;
}
.summary-table-wrap { flex: 1; min-width: 300px; }
.donut-chart { display: block; }
.donut-total { font-size: 1.8rem; font-weight: 800; fill: var(--text); }
.donut-label { font-size: 0.85rem; fill: var(--gray); }
.donut-legend {
  display: flex; gap: 1rem; font-size: 0.8rem; color: var(--gray);
}
.legend-item { display: flex; align-items: center; gap: 0.3rem; }
.legend-dot {
  display: inline-block; width: 10px; height: 10px; border-radius: 50%;
}

/* Mermaid diagram */
.mermaid {
  background: var(--gray-bg); border-radius: 8px;
  padding: 1.5rem; text-align: center;
  font-size: 0.9rem;
}

@media print {
  body { max-width: none; padding: 1rem; }
  .highlight { border-bottom-width: 1px !important; }
  .finding-card { break-inside: avoid; }
}
"""

_JS = """\
function scrollToDetail(clauseType) {
  var el = document.getElementById('detail-' + clauseType);
  if (el) { el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
}
"""


def _wrap_html(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>リスクアセスメント — {_esc(title)}</title>
<style>{_CSS}</style>
</head>
<body>
{body}
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
mermaid.initialize({{ startOnLoad: true, theme: 'neutral' }});
</script>
<script>{_JS}</script>
</body>
</html>"""


def _extract_key_term_from_reason(reason: str) -> str | None:
    """finding の reason 文字列から key_term 名を抽出."""
    # "vendor_data_usage: training is not in acceptable values" → "vendor_data_usage"
    # "[Z3] ..." → None (Z3 findings have no key_term)
    if reason.startswith("["):
        return None
    colon_idx = reason.find(":")
    if colon_idx > 0:
        candidate = reason[:colon_idx].strip()
        if " " not in candidate:
            return candidate
    return None


def _render_evidence(
    reason: str,
    evidences: dict[str, str],
) -> str:
    """finding に対応する evidence があれば HTML を返す."""
    key_term = _extract_key_term_from_reason(reason)
    if not key_term or key_term not in evidences:
        return ""
    evidence_text = evidences[key_term]
    raw_label = KEY_TERM_LABELS.get(key_term, key_term)
    # 型ヒントのカッコ部分を除去（例: 'ベンダーのデータ利用範囲（"service_only"=...' → 'ベンダーのデータ利用範囲'）
    paren_idx = raw_label.find("（")
    term_label = raw_label[:paren_idx] if paren_idx > 0 else raw_label
    return (
        f'<div class="evidence-block">'
        f'<span class="evidence-label">'
        f"根拠条文（{_esc(term_label)}）:</span> "
        f'<span class="evidence-text">{_esc(evidence_text)}</span>'
        f"</div>"
    )


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _level_rank(level: RiskLevel) -> int:
    return {RiskLevel.RED: 0, RiskLevel.YELLOW: 1, RiskLevel.GREEN: 2}[level]
