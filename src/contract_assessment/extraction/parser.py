"""LLM 応答の解析とバリデーション."""

from contract_assessment.models.contract import (
    ClauseType,
    ExtractedClause,
)


def parse_extraction_response(
    data: dict,
) -> list[ExtractedClause]:
    """LLM の structured_output をパースして ExtractedClause リストに変換."""
    clauses_raw = data.get("clauses", [])
    results: list[ExtractedClause] = []

    for item in clauses_raw:
        ct_str = item.get("clause_type", "")
        try:
            ClauseType(ct_str)
        except ValueError:
            continue

        clause = ExtractedClause(
            clause_type=ct_str,
            original_text=item.get("original_text", ""),
            summary=item.get("summary", ""),
            key_terms=item.get("key_terms", {}),
            key_term_evidences=item.get("key_term_evidences", {}),
            section_reference=item.get("section_reference"),
            confidence=_clamp(float(item.get("confidence", 0.5)), 0.0, 1.0),
        )
        results.append(clause)

    return results


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))
