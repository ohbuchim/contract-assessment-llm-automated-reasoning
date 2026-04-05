# Contract Assessment - プロジェクトルール

## 実行ルール

- E2E テスト実行時に `--no-advice` フラグを付けないこと。修正提案は常に生成する。
- `--no-reasoning` も同様に、特別な理由がない限り付けない。
- 特に契約書の指定がなく「HTMLレポートを作成して」「アセスメントを実行して」と言われた場合は、以下のコマンドを実行する:
  ```bash
  uv run python -m contract_assessment.main data/sample_contracts/ai_platform_agreement_02.txt --html tmp/report.html
  ```
