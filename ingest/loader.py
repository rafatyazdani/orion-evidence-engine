"""
Evidence loader — converts PDFs, text files, and JSON files into a
single annotated text corpus for Claude to evaluate.
"""

import json
import os
from pathlib import Path

_MAX_CHARS = 180_000  # ~45K tokens; stays well within claude-sonnet context


def _load_pdf(path: Path) -> str:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        raise ImportError("PyMuPDF is required for PDF ingestion: pip install pymupdf")

    doc = fitz.open(str(path))
    pages = [page.get_text() for page in doc]
    doc.close()
    return "\n".join(pages)


def _load_json(path: Path) -> str:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return json.dumps(data, indent=2)


def _load_text(path: Path) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


_LOADERS = {
    ".pdf":  _load_pdf,
    ".json": _load_json,
    ".txt":  _load_text,
    ".md":   _load_text,
    ".csv":  _load_text,
    ".log":  _load_text,
}


def load_evidence(paths: list[str]) -> str:
    """
    Load one or more evidence files and return a single annotated text corpus.
    Truncates at _MAX_CHARS with a warning if the combined content is too large.
    """
    sections = []
    for raw_path in paths:
        path = Path(raw_path)
        if not path.exists():
            raise FileNotFoundError(f"Evidence file not found: {path}")

        ext = path.suffix.lower()
        loader = _LOADERS.get(ext)
        if loader is None:
            raise ValueError(
                f"Unsupported file type '{ext}' for {path}. "
                f"Supported: {', '.join(_LOADERS)}"
            )

        content = loader(path)
        sections.append(f"=== SOURCE: {path.name} ===\n{content.strip()}")

    corpus = "\n\n".join(sections)

    if len(corpus) > _MAX_CHARS:
        print(
            f"[orion] Warning: evidence corpus is {len(corpus):,} chars; "
            f"truncating to {_MAX_CHARS:,}. Consider splitting evidence across runs."
        )
        corpus = corpus[:_MAX_CHARS] + "\n\n[... truncated ...]"

    return corpus
