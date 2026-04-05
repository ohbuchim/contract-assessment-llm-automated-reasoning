"""アプリケーション設定."""

from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """契約書アセスメントの設定."""

    prolog_rules_dir: Path = Path(__file__).resolve().parent.parent.parent / "prolog"
    default_policy_path: Path = (
        Path(__file__).resolve().parent.parent.parent
        / "data"
        / "policies"
        / "default_policy.json"
    )
    llm_output_language: str = "ja"

    model_config = {"env_prefix": "CONTRACT_ASSESS_"}


settings = Settings()
