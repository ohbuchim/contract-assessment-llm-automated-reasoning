"""Claude Code ヘッドレスモードによる契約書条項抽出."""

import json
import subprocess
import sys

from contract_assessment.extraction.parser import parse_extraction_response
from contract_assessment.extraction.prompts import (
    EXTRACTION_JSON_SCHEMA,
    SYSTEM_PROMPT,
)
from contract_assessment.models.contract import ExtractedClause


def extract_clauses_from_text(
    contract_text: str,
) -> list[ExtractedClause]:
    """Claude Code ヘッドレスモードで契約書から条項を抽出."""
    cmd = [
        "claude",
        "-p",
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(EXTRACTION_JSON_SCHEMA),
        "--append-system-prompt",
        SYSTEM_PROMPT,
    ]

    result = subprocess.run(
        cmd,
        input=f"以下の契約書を分析してください。\n\n---\n{contract_text}\n---",
        capture_output=True,
        text=True,
        timeout=300,
    )

    if result.returncode != 0:
        print(
            f"Claude CLI error (code {result.returncode}):",
            result.stderr,
            file=sys.stderr,
        )
        raise RuntimeError(f"Claude CLI failed: {result.stderr[:500]}")

    response = json.loads(result.stdout)
    structured = response.get("structured_output") or response.get("result", {})

    if isinstance(structured, str):
        structured = json.loads(structured)

    return parse_extraction_response(structured)
