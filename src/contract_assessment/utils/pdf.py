"""PDF テキスト抽出ユーティリティ."""

from pathlib import Path

import pymupdf


def extract_text_from_pdf(path: Path) -> str:
    """PDF ファイルからテキストを抽出."""
    doc = pymupdf.open(str(path))
    pages: list[str] = []
    for page in doc:
        text = page.get_text()
        if isinstance(text, str):
            pages.append(text)
    doc.close()
    return "\n".join(pages)
