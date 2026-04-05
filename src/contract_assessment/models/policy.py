"""自社ポリシーのデータモデル."""

from pydantic import BaseModel


class ClausePolicy(BaseModel):
    """条項種別ごとのポリシー."""

    weight: float
    required: bool = False
    thresholds: dict[str, int | float | str | bool] = {}
    acceptable_values: dict[str, list[str]] = {}
    expected_booleans: dict[str, bool] = {}


class CompanyPolicy(BaseModel):
    """自社の契約リスクポリシー."""

    name: str
    version: str
    clause_policies: dict[str, ClausePolicy]
