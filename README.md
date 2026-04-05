# contract-assessment

LLM + Prolog + Z3 による契約書リスクアセスメント自動化システム

## 解きたい課題

企業が他社と交わす契約書（SaaS 利用規約、データ処理契約など）を締結する前に、その内容が自社にとって不利でないかを評価する必要がある。従来この作業は人間が契約書を目視で確認し、社内のリスクポリシーと照合して行っていたが、以下の問題がある。

- **属人的**: 担当者の知識・経験に依存し、見落としが発生しうる
- **時間がかかる**: 契約書1件あたり数時間〜数日のレビュー工数
- **一貫性がない**: レビュアーによって判定基準がばらつく
- **スケールしない**: 契約数の増加に対応できない

これらの問題を解決し、契約書のリスク評価を**自動化・標準化・高速化**することがこのプロジェクトの目的である。

## アプローチ: なぜ LLM + Prolog + Z3 の組み合わせか

契約書のリスク評価には「自然言語の理解」と「ルールに基づく厳密な判定」の両方が必要になる。単一の技術では両方を十分にカバーできないため、3つの技術を組み合わせ、それぞれの強みを活かす。

### LLM（大規模言語モデル）の役割: 条項の抽出

契約書は自然言語で書かれた非構造化テキストである。条項の種別（責任制限、解約条件など）を特定し、「解約通知期間は30日」のような構造化データに変換するのは、LLM が最も得意とするタスクである。

本システムでは Claude Code の CLI ヘッドレスモード（`claude -p`）を使い、`--json-schema` フラグで出力構造を強制することで、LLM の出力を確実にパース可能な JSON として取得する。

### Prolog（論理プログラミング）の役割: ポリシー照合

抽出された条項が自社のポリシーに合致するかの判定には、Prolog を使う。Prolog を選んだ理由は以下の通り。

- **宣言的**: 「解約通知期間の最低値は30日」「準拠法は日本法であること」といったルールをそのまま記述できる
- **決定論的**: 同じ入力に対して常に同じ結果を返す（LLM のような確率的な揺れがない）
- **説明可能**: リスク判定の根拠（どのルールが発火したか）を推論チェーンとして追跡できる
- **保守しやすい**: ルールの追加・変更がコード修正なしで可能

### Z3（SMT ソルバー）の役割: 条項間の矛盾検出

個々の条項のポリシー照合は Prolog が担当するが、**複数の条項を横断した矛盾の検出**は Z3 SMT ソルバーが担う。例えば:

- 解約通知期間（15日）が自動更新のオプトアウト通知期間（30日）より短い場合、解約通知だけでは自動更新を停止できない矛盾が生じる
- 責任上限の倍率がポリシーの許容範囲を超えることの数学的な証明

Z3 はこのような制約充足問題を形式的に検証し、矛盾が存在する場合はその根拠を数学的に示す。

### 3つの技術の連携

```
契約書 (PDF / テキスト)
  │
  ├──────────────────────────────┐
  ▼                              ▼
[LLM] 条項抽出                [LLM] 関係構造抽出
  Claude Code CLI で契約書の      義務連鎖・免責範囲・権利を
  自然言語を解析し、10種の        構造的に抽出し、Prolog 事実に
  条項カテゴリに分類・構造化      変換 (obligation/4, exclusion/2,
  JSON に変換                     right/2)
  │                              │
  ▼                              ▼
[Prolog] ポリシー照合          [Prolog] 高度な自動推論
  clause_exists/2,              reasoning_rules.pl で
  clause_term/4 として            義務連鎖・空文義務・
  動的事実をアサートし、          権利非対称性・過剰義務を
  risk/4 ルールで判定             推論 (reasoning_finding/3)
  │                              │
  ▼                              ▼
[Z3] 矛盾検出
  数値制約を Z3 Solver に
  追加し充足可能性を検査
  │
  ▼
[Python] スコア集計
  Prolog 結果 + Z3 結果 + 推論結果を統合
  条項別スコア × 重み → 全体スコア (0〜10)
  RED / YELLOW / GREEN 判定
  │
  ▼
レポート生成 (Rich ターミナル / HTML / Markdown / JSON)
  │
  ▼
[LLM] 修正提案生成
  Claude Code CLI で各リスク項目に対する
  具体的な条文修正案を生成
```

## 定義の一元管理

条項カテゴリの名前・ラベル・LLM プロンプト・解説は `models/clause_registry.py` に一元定義されている。LLM プロンプト、Prolog 事実、レポート表示はすべてここから自動生成されるため、条項カテゴリの追加や変更は1箇所の編集で完結する。

```
clause_registry.py (唯一の定義源)
  │
  ├─→ extraction/prompts.py    LLM プロンプトを動的生成
  ├─→ engine/prolog_bridge.py  Prolog 事実を JSON ポリシーから動的アサート
  ├─→ reporting/glossary.py    日本語ラベル・解説を自動生成
  └─→ reporting/html_report.py 用語解説セクションを自動生成
```

ポリシーの閾値・許容値・bool期待値は `data/policies/default_policy.json` に定義され、実行時に `PrologBridge` が Prolog 事実として動的にアサートする。静的な Prolog ファイルへのベタ書きは不要。

## 対象リスクカテゴリ

10種類の条項カテゴリを評価対象とし、それぞれに重み（重要度）と必須フラグを設定する。

| カテゴリ | 内部名 | 重み | 必須 | 評価内容の例 |
|---|---|:---:|:---:|---|
| データ取扱い | `data_handling` | 1.0 | Yes | 保管場所、契約終了時削除、再委託、漏洩通知期限、ベンダーのデータ利用範囲、データ所有権、匿名化二次利用、契約終了後利用 |
| 責任制限 | `liability` | 1.0 | Yes | 上限額の種類と倍率、間接損害免責 |
| 準拠法・管轄 | `governing_law` | 0.9 | Yes | 管轄裁判所、準拠法、仲裁条項 |
| 解約条件 | `termination` | 0.8 | Yes | 通知期間、任意解約可否、早期解約違約金 |
| 秘密保持 | `confidentiality` | 0.8 | Yes | 秘密情報の範囲、義務存続期間 |
| サポート SLA | `support_sla` | 0.7 | No | 稼働率保証、応答時間、ペナルティ |
| 補償 | `indemnification` | 0.7 | No | 補償上限、範囲 |
| 知的財産権 | `ip_ownership` | 0.6 | No | 権利帰属先、ライセンス付与 |
| 自動更新 | `auto_renewal` | 0.5 | No | 自動更新有無、更新期間、オプトアウト通知期間 |
| サービス利用条件 | `service_conditions` | 0.5 | No | 利用制限 |

## リスク判定ロジック

### Prolog ルール（`prolog/risk_rules.pl`）

Prolog は `risk(ContractId, ClauseType, Level, Reason)` の形式でリスクを導出する。以下の9パターンのルールが定義されている。

**RED（高リスク）:**

| ルール | 発火条件 | 例 |
|---|---|---|
| 必須条項の欠落 | `required_clause(Type)` かつ `clause_exists` がない | 責任制限条項がない |
| 最低閾値違反 | `actual < min_threshold` | 解約通知15日 < 最低30日 |
| 最大閾値違反 | `actual > max_threshold` | 責任上限24ヶ月 > 最大12ヶ月 |
| 許容値外 | 値がacceptable_valueに含まれない | 管轄が「シンガポール」で日本の裁判所でない |
| bool 期待値違反 | `actual != expected_bool` | データ利用制限なし（false）だがポリシーは制限あり（true）を期待 |

**YELLOW（要確認）:**

| ルール | 発火条件 | 例 |
|---|---|---|
| 最低閾値に接近 | `min ≤ actual < min × 1.2` | 解約通知33日（最低30日の120%未満） |
| 最大閾値に接近 | `max × 0.8 < actual ≤ max` | 責任上限10ヶ月（最大12ヶ月の80%超） |
| 自動更新が有効 | auto_renewal=true かつ RED でない | 自動更新条項あり |

**GREEN（問題なし）:**

| ルール | 発火条件 |
|---|---|
| 全チェック通過 | 条項が存在し、RED も YELLOW も発火しない |

### 高度な自動推論（`src/contract_assessment/engine/reasoning.py` + `prolog/reasoning_rules.pl`）

LLM で契約書から義務（obligation）・免責（exclusion）・権利（right）の関係構造を抽出し、Prolog の再帰推論で構造的なリスクを検出する。`--no-reasoning` フラグでスキップ可能。

**推論パターン:**

| パターン | カテゴリ | レベル | 検出内容 |
|---|---|---|---|
| 義務連鎖チェック | `obligation_chain` | RED | 義務の連鎖合計が90日超過（例: breach→notify→investigate→remediate） |
| 義務連鎖チェック | `obligation_chain` | YELLOW | ベンダー/自社の義務に期限が未設定 |
| 空文義務の検出 | `hollow_obligation` | RED | ベンダーが義務を負うが、違反結果が免責されている |
| ベンダーの未制限行為 | `unrestricted_action` | RED | リスクの高い行為（データ売却、一方的条件変更等）が未制限 |
| 自社への過剰義務 | `unfair_obligation` | RED | 自社に不利な義務（無制限補償、訴権放棄等）が課されている |
| 権利の非対称性 | `asymmetric_right` | YELLOW | ベンダーのみが持つ権利（自社に同等の権利がない） |
| 条件付き権利 | `conditional_check` | YELLOW | 権利の行使条件が曖昧（ベンダーの裁量等） |
| 条件付き権利 | `conditional_check` | RED | 権利の行使条件が不公正（是正期間なし、即時等） |

**関係構造の抽出:**

LLM が契約書から以下の3種類の関係を構造化データとして抽出する:

- **義務（obligation）**: 事象発生時に当事者が行うべき行為と期限
- **免責（exclusion）**: 当事者が責任を負わない範囲
- **権利（right）**: 当事者が行使できる行為と条件

### Z3 矛盾検出（`src/contract_assessment/engine/z3_checker.py`）

Z3 は以下の2種類の検査を行う。

**1. 数値制約の充足検査**

各条項のキータームをポリシーの閾値と照合し、制約が充足不可能（unsat）であればポリシー違反を数学的に証明する。

**2. 条項間矛盾検出**

複数条項の値を同時に Z3 Solver に投入し、整合性制約が充足可能かを検証する。

現在実装されている矛盾検出パターン:
- **解約通知期間 vs 自動更新オプトアウト期間**: 解約通知期間がオプトアウト通知期間より短い場合、解約通知だけでは自動更新を停止できない矛盾を検出
- **データ削除 vs 契約終了後利用**: 契約終了時にデータを削除するとしながら、終了後もデータを利用可能としている矛盾を検出
- **データ所有権 vs 利用制限**: データ所有権がベンダーに帰属し、かつ利用制限もない場合、自社データがベンダーに無制限利用される状態を検出

### スコア集計

Prolog ポリシー照合 + Z3 矛盾検出 + 高度な自動推論の結果を統合してスコアを算出する。

```
条項スコア = raw_score × weight
  RED = 10.0, YELLOW = 5.0, GREEN = 0.0
  欠落 + 必須 = 10.0

全体スコア = Σ(条項スコア) / Σ(対象条項の重み)  (0〜10に正規化)

全体リスクレベル:
  RED 条項が1つでもあれば → 全体 RED
  YELLOW 条項あり or スコア > 5.0 → 全体 YELLOW
  それ以外 → 全体 GREEN
```

## デフォルトポリシーの閾値

`data/policies/default_policy.json` に定義されている。

**数値閾値:**

| 条項 | パラメータ | 制約 | 値 |
|---|---|---|---|
| 解約条件 | notice_period_days | 最低 | 30日 |
| 責任制限 | liability_cap_multiple | 最大 | 12ヶ月分 |
| サポート SLA | uptime_percentage | 最低 | 99.5% |
| サポート SLA | response_time_hours | 最大 | 4時間 |
| 自動更新 | opt_out_notice_days | 最低 | 60日 |
| データ取扱い | breach_notification_hours | 最大 | 72時間 |

**許容値:**

| 条項 | パラメータ | 許容される値 |
|---|---|---|
| 準拠法 | jurisdiction | 東京地方裁判所, 大阪地方裁判所 |
| 準拠法 | governing_law | 日本法 |
| データ取扱い | vendor_data_usage | service_only |
| データ取扱い | data_ownership | customer |

**bool 期待値:**

| 条項 | パラメータ | 期待値 | 意味 |
|---|---|---|---|
| データ取扱い | vendor_data_usage_restricted | true | ベンダーのデータ利用はサービス提供目的に限定されるべき |
| データ取扱い | deletion_on_termination | true | 契約終了時にデータが削除されるべき |
| データ取扱い | anonymization_allowed | false | 匿名化データの二次利用は許可されるべきでない |
| データ取扱い | data_usage_after_termination | false | 契約終了後のデータ利用は許可されるべきでない |

ポリシーは `data/policies/default_policy.json` を編集するだけで変更可能。Prolog の事実は JSON ポリシーから実行時に動的生成されるため、JSON の1箇所を変更すれば全体に反映される。

## 前提条件

- Python 3.12 以上
- [uv](https://docs.astral.sh/uv/) パッケージマネージャ
- [SWI-Prolog](https://www.swi-prolog.org/)
- [Claude Code](https://claude.ai/claude-code) CLI

## セットアップ

### 1. SWI-Prolog のインストール

```bash
# macOS
brew install swi-prolog

# Ubuntu/Debian
sudo apt-get install swi-prolog
```

### 2. Python 依存パッケージのインストール

```bash
uv sync --all-extras
```

### 3. Claude Code の確認

LLM 条項抽出に Claude Code の CLI を使用する。インストール済みであることを確認:

```bash
claude --version
```

## 使い方

### 基本実行

```bash
uv run python -m contract_assessment.main <契約書ファイル>
```

入力形式は `.txt`（テキスト）と `.pdf` に対応。

### 実行例: サンプル契約書の評価

```bash
uv run python -m contract_assessment.main data/sample_contracts/saas_agreement_01.txt
```

デフォルトでは Rich ターミナルレポートが表示される（詳細は「レポート機能」を参照）。

### オプション

```bash
# HTML レポートを生成（ターミナルレポートも同時に表示）
uv run python -m contract_assessment.main <契約書> --html report.html

# LLM による修正提案をスキップ（高速実行）
uv run python -m contract_assessment.main <契約書> --no-advice

# JSON 形式で出力
uv run python -m contract_assessment.main <契約書> --json

# Markdown レポートをファイルに保存
uv run python -m contract_assessment.main <契約書> -o report.md

# 高度な自動推論をスキップ（高速実行）
uv run python -m contract_assessment.main <契約書> --no-reasoning

# カスタムポリシーを使用
uv run python -m contract_assessment.main <契約書> -p my_policy.json

# 全オプション組み合わせ
uv run python -m contract_assessment.main <契約書> --html report.html -p my_policy.json

# ヘルプ表示
uv run python -m contract_assessment.main --help
```

## レポート機能

アセスメント結果は3種類の形式で出力できる。いずれのレポートにも、リスク判定の根拠、契約書原文の引用、非専門家向けの解説、LLM が生成した具体的な修正提案が含まれる。

### Rich ターミナルレポート（デフォルト）

`--html` や `--json` を指定しない場合に表示される。Rich ライブラリによる色分け・テーブル・パネルを使い、ターミナル上で視覚的にリスクを把握できる。

**含まれる情報:**

- **サマリーパネル**: 全体リスクレベル（RED/YELLOW/GREEN）、スコア（0〜10）、検出件数
- **リスク内訳テーブル**: レベル別の件数と該当条項名
- **リスク詳細**（RED → YELLOW の順に表示）:
  - 契約書原文の引用（条文番号付き）
  - リスク理由と検出エンジン（Prolog / Z3）
  - 推奨アクション
  - LLM による修正提案（なぜ問題か + 条文修正案）
- **欠落条項**: 必須だが契約書に含まれない条項の一覧と解説

```
╭──── 契約書リスクアセスメント — saas_agreement_01.txt ────╮
│                                                          │
│   RED — 高リスク                                         │
│                                                          │
│   全体スコア: 4.0 / 10.0                                 │
│   検出項目数: 11 件                                      │
│                                                          │
╰──────────────────────────────────────────────────────────╯

                      リスク内訳
┏━━━━━━━━━━━━━━━┳━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ レベル        ┃ 件数 ┃ 該当条項                    ┃
┡━━━━━━━━━━━━━━━╇━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ RED (高リスク) │   5 │ 解約条件, サポート SLA, ... │
│ YELLOW (要確認)│   1 │ 自動更新                    │
│ GREEN (問題なし)│  5 │ データ取扱い, 秘密保持, ... │
└───────────────┴─────┴────────────────────────────┘

詳細

  RED 解約条件
  条文 (第5条):
    > 甲は、15日前の書面通知により本契約を解約できる...
  要約: 甲乙いずれも15日前通知で解約可能
  ! notice_period_days: 15 < minimum 30  (prolog)
  → 自社ポリシーの最低基準を満たすよう、値の引き上げを交渉してください。
  解説: 解約通知期間が15日間と短すぎます。業務引継ぎには通常30日以上が必要...
  修正案: 甲は、30日前の書面通知により本契約を解約できるものとする。...
```

### HTML レポート

`--html <ファイル名>` で生成される。ブラウザで開ける自己完結型の HTML ファイルで、外部依存なし（CSS・JS はすべてインライン）。法務の専門家でない担当者がリスクの全体像を理解し、相手方との交渉に必要な情報を得ることを目的として設計されている。

```bash
uv run python -m contract_assessment.main <契約書> --html report.html
```

**HTML レポートの構成:**

| セクション | 内容 | 想定読者 |
|---|---|---|
| レポートの読み方 | RED/YELLOW/GREEN の意味を平易に解説 | 初めてレポートを見る人 |
| リスク概要 | SVG ドーナツチャートによるリスク分布 + 内訳テーブル | マネージャー、意思決定者 |
| 契約書原文（ハイライト） | リスク箇所を色分け表示、クリックで詳細にジャンプ | 契約書の全体像を確認したい人 |
| リスク詳細 | 条項ごとのカード形式。原文引用・理由・修正提案を含む | 交渉担当者 |
| 欠落条項 | 必須だが存在しない条項。追加すべき条文案を含む | 交渉担当者 |
| 使用したルール | ポリシー設定値テーブル + Prolog/Z3 ルールの生データと日本語解説 | 判定根拠を確認したい人 |
| アセスメントの仕組み | Mermaid.js によるパイプラインフロー図 | システムの動作を理解したい人 |
| 用語解説 | 全10カテゴリの平易な日本語解説 | 法務の専門家でない人 |

**非専門家向けの工夫:**

- 各条項カテゴリに「なぜこの条項が重要か」の解説を付与（例: 「この条項が不十分だと、契約終了後もデータが相手方に残り続けるリスクがあります」）
- リスクレベルの色分け（RED=赤, YELLOW=黄, GREEN=緑）による直感的な視覚表現
- 契約書原文のハイライト表示で「どの条文が問題か」を一目で把握可能
- 用語解説セクションで法務用語を平易に説明

**修正提案（LLM 生成）:**

各リスク項目に対して、Claude Code CLI を使い以下を自動生成する:

- **なぜ問題か**: 非専門家が理解できるリスクの解説
- **具体的な修正案**: 相手方に提示可能な条文案レベルの修正提案

修正提案は HTML レポートの各リスクカード内に青色のブロックとして表示される。

### Markdown / JSON レポート

`-o report.md` で Markdown、`--json` で JSON 形式の出力も可能。CI/CD パイプラインや他システムとの連携に適している。

### 修正提案・推論の生成をスキップする

LLM による修正提案の生成には追加の API 呼び出しが必要で時間がかかる。`--no-advice` フラグで修正提案の生成をスキップし、高速に結果を得ることができる。

同様に、高度な自動推論（義務連鎖・空文検出・権利非対称性等）も LLM による関係構造抽出を必要とする。`--no-reasoning` フラグでスキップ可能。

```bash
# 修正提案をスキップ
uv run python -m contract_assessment.main <契約書> --html report.html --no-advice

# 高度な自動推論をスキップ
uv run python -m contract_assessment.main <契約書> --html report.html --no-reasoning

# 両方スキップ（最速実行）
uv run python -m contract_assessment.main <契約書> --html report.html --no-advice --no-reasoning
```

## プロジェクト構成

```
contract-assessment/
├── pyproject.toml                       # プロジェクト設定・依存関係
├── prolog/
│   ├── risk_rules.pl                    # リスク評価ルール (9パターン)
│   └── reasoning_rules.pl               # 高度な自動推論ルール (義務連鎖・空文検出等)
├── data/
│   ├── sample_contracts/
│   │   ├── saas_agreement_01.txt        # サンプル契約書（リスク埋め込み済み）
│   │   └── ai_platform_agreement_02.txt # AI プラットフォーム契約書（推論テスト用）
│   └── policies/
│       └── default_policy.json          # デフォルトポリシー
├── src/contract_assessment/
│   ├── main.py                          # CLI エントリポイント
│   ├── config.py                        # 設定 (pydantic-settings)
│   ├── models/
│   │   ├── contract.py                  # Contract, ExtractedClause, ClauseType
│   │   ├── risk.py                      # RiskLevel, RiskFinding, AssessmentResult
│   │   ├── policy.py                    # CompanyPolicy, ClausePolicy
│   │   ├── relations.py                 # 関係構造モデル (Obligation, Exclusion, Right)
│   │   └── clause_registry.py           # 条項定義のマスタ (Single Source of Truth)
│   ├── extraction/
│   │   ├── llm_extractor.py             # Claude Code ヘッドレスモード呼び出し
│   │   ├── relation_extractor.py        # LLM 関係構造抽出 (義務・免責・権利)
│   │   ├── prompts.py                   # LLM プロンプト + JSON Schema
│   │   └── parser.py                    # LLM 応答のバリデーション
│   ├── engine/
│   │   ├── prolog_bridge.py             # PySwip ラッパー
│   │   ├── reasoning.py                 # 高度な自動推論エンジン (Prolog 再帰推論)
│   │   ├── z3_checker.py                # Z3 矛盾検出
│   │   └── scorer.py                    # スコア集計 (Prolog + Z3 + 推論 統合)
│   ├── reporting/
│   │   ├── report.py                    # Markdown レポート生成
│   │   ├── rich_report.py               # Rich ターミナルレポート
│   │   ├── html_report.py              # HTML レポート (SVG チャート・Mermaid 図付き)
│   │   ├── advisor.py                   # LLM 修正提案生成 (Claude Code CLI)
│   │   └── glossary.py                  # 条項の日本語名・解説・推奨アクション辞書
│   └── utils/
│       └── pdf.py                       # PDF テキスト抽出
└── tests/
    ├── conftest.py                      # テストフィクスチャ
    ├── test_engine/
    │   ├── test_prolog_bridge.py        # Prolog ルールのテスト
    │   └── test_scorer.py               # スコア集計のテスト
    ├── test_extraction/
    │   └── test_parser.py               # パーサーのテスト
    ├── test_reporting/
    │   └── test_reports.py              # レポート生成のテスト
    └── fixtures/
        └── extracted_clauses.json       # テスト用抽出済み条項
```

## ポリシーのカスタマイズ

自社の基準に合わせてポリシーを変更するには、`data/policies/default_policy.json` を編集する。Prolog 事実は JSON から自動生成されるため、**変更箇所は JSON の1ファイルのみ**。

例: 解約通知期間の最低値を60日に変更する場合:

```json
{
  "termination": {
    "weight": 0.8,
    "required": true,
    "thresholds": {
      "notice_period_days": 60
    }
  }
}
```

例: ベンダーのデータ利用を分析目的まで許可する場合:

```json
{
  "data_handling": {
    "weight": 1.0,
    "required": true,
    "thresholds": {
      "breach_notification_hours": 72
    },
    "acceptable_values": {
      "vendor_data_usage": ["service_only", "analytics"],
      "data_ownership": ["customer"]
    },
    "expected_booleans": {
      "vendor_data_usage_restricted": true,
      "deletion_on_termination": true,
      "anonymization_allowed": true,
      "data_usage_after_termination": false
    }
  }
}
```

各フィールドの意味:

| フィールド | 説明 |
|---|---|
| `weight` | スコア計算時の重み（0.0〜1.0） |
| `required` | `true` の場合、この条項が契約書にないと RED |
| `thresholds` | 数値の最低/最大閾値 |
| `acceptable_values` | 文字列の許容値リスト（リスト外は RED） |
| `expected_booleans` | bool の期待値（不一致は RED） |

## テスト

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD="" uv run pytest -v
```

30件のユニットテストで以下を検証:

- **Prolog ブリッジ** (5件): 必須条項欠落検出、閾値違反検出、許容値チェック、SLA 違反、cleanup 動作
- **スコア集計** (5件): 全 GREEN 判定、RED 伝播、YELLOW 判定、欠落検出、Z3 結果統合
- **パーサー** (5件): 正常パース、不明タイプのスキップ、confidence クランプ、空入力処理
- **HTML レポート** (8件): HTML 構造、リスク表示、契約書原文、用語解説、読み方ガイド、修正提案反映、ルール情報、ポリシー設定値
- **Rich レポート** (3件): エラーなし出力、リスクバッジ、内訳テーブル
- **用語辞書** (4件): ラベル網羅性、推奨アクション生成（欠落・最低閾値・最大閾値）

## 技術スタック

| 技術 | 用途 | 選定理由 |
|---|---|---|
| Claude Code CLI | 条項抽出・修正提案生成 | `--json-schema` で出力構造を強制可能、API キー管理不要 |
| SWI-Prolog (PySwip) | ルールベース評価 | 宣言的ルール記述、決定論的判定、推論チェーン追跡 |
| Z3 SMT Solver | 矛盾検出 | 制約充足問題の形式的検証、数学的証明 |
| Pydantic v2 | データモデル | 型安全な入出力バリデーション |
| Typer + Rich | CLI・ターミナルレポート | テーブル・パネル・色分けによる視覚的な出力 |
| Mermaid.js (CDN) | HTML レポートのフロー図 | アセスメントパイプラインの可視化 |
| PyMuPDF | PDF 処理 | PDF からのテキスト抽出 |
