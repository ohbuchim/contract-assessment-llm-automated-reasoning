"""契約書から抽出される関係構造のデータモデル.

LLM が抽出する条項間の関係（義務連鎖、権利、免責）を表現する。
Prolog の高度な推論パターンの入力となる。
"""

from pydantic import BaseModel


class Obligation(BaseModel):
    """義務: ある事象が発生した場合に行うべき行為."""

    party: str  # "vendor" or "customer"
    trigger: str  # 発生事象 (例: "data_breach")
    action: str  # 義務行為 (例: "notify_customer")
    deadline_days: int | None = None
    section_reference: str | None = None


class Exclusion(BaseModel):
    """免責: ある当事者が責任を負わない範囲."""

    party: str
    scope: str  # 免責範囲 (例: "indirect_damages", "data_loss")
    section_reference: str | None = None


class Right(BaseModel):
    """権利: ある当事者が行使できる行為."""

    party: str
    action: str  # (例: "terminate", "modify_terms")
    condition: str | None = None  # 条件 (例: "with_30_days_notice")
    section_reference: str | None = None


class ContractRelations(BaseModel):
    """契約書から抽出された関係構造の全体."""

    obligations: list[Obligation] = []
    exclusions: list[Exclusion] = []
    rights: list[Right] = []
