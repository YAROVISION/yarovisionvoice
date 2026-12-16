"""Read-only documentation endpoints for the in-app Docs viewer."""

from __future__ import annotations

from pathlib import Path
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/docs", tags=["docs"])

_DOCS_ROOT = (Path(__file__).resolve().parents[3] / "docs").resolve()
_EXCLUDED_DIRS = frozenset({"releases", "superpowers", "assets", "media", "sponsors", "readme"})


def _extract_title(path: Path) -> str:
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                return stripped[2:].strip()
    except OSError:
        pass
    return path.stem.replace("-", " ").replace("_", " ").title()


def _resolve_doc_path(rel_path: str) -> Path:
    cleaned = rel_path.strip().lstrip("/").split("#", 1)[0]
    if not cleaned or not cleaned.endswith(".md"):
        raise HTTPException(status_code=400, detail="Only .md documentation files are supported.")
    candidate = (_DOCS_ROOT / cleaned).resolve()
    try:
        candidate.relative_to(_DOCS_ROOT)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Access denied outside docs directory.") from exc
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"Documentation file not found: {cleaned}")
    return candidate


@router.get("")
def list_docs(lang: str | None = Query(default=None)) -> dict:
    """List curated markdown guides under docs/ (supports lang='uk' or 'en')."""
    if not _DOCS_ROOT.is_dir():
        return {"items": []}

    items: list[dict[str, str]] = []
    for md_path in sorted(_DOCS_ROOT.rglob("*.md")):
        rel = md_path.relative_to(_DOCS_ROOT)
        parts = rel.parts
        if any(part in _EXCLUDED_DIRS for part in parts):
            continue
        doc_lang = "uk" if parts[0] == "uk" else "en"
        if lang and doc_lang != lang:
            continue
        category = parts[1] if doc_lang == "uk" and len(parts) > 2 else (parts[0] if doc_lang == "en" and len(parts) > 1 else "general")
        items.append(
            {
                "path": rel.as_posix(),
                "title": _extract_title(md_path),
                "lang": doc_lang,
                "category": category,
            }
        )

    # Sort README.md first within each language.
    items.sort(key=lambda item: (0 if item["path"].endswith("README.md") else 1, item["path"]))
    return {"items": items}


@router.get("/content")
def get_doc_content(path: str = Query(default="README.md")) -> dict[str, str]:
    """Return markdown contents of a single file inside docs/."""
    resolved = _resolve_doc_path(path)
    rel = resolved.relative_to(_DOCS_ROOT).as_posix()
    return {
        "path": rel,
        "title": _extract_title(resolved),
        "content": resolved.read_text(encoding="utf-8"),
    }
