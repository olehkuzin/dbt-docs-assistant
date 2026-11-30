"""Parse dbt docs markdown/MDX into cleaned text with frontmatter metadata.

The corpus is Docusaurus MDX: YAML frontmatter, JSX components (`<Constant ... />`,
`<Tabs>`, `<div>`) and imports. Those must be stripped before chunking, otherwise
the embedder sees markup noise instead of prose.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import frontmatter

from app.models import ParsedDocument

# --- cleaning rules -------------------------------------------------------

_FRONTMATTER_KEYS = (
    "title",
    "description",
    "id",
    "sidebar_label",
    "pagination_next",
    "pagination_prev",
)

# `import X from '...'` / `import {a, b} from '...'`
_IMPORT_RE = re.compile(r"^\s*import\s+.+?from\s+['\"].+?['\"];?\s*$", re.MULTILINE)
# JSX component tags: <Constant name="core" /> or <Tabs>...</Tabs>
_JSX_TAG_RE = re.compile(r"</?[A-Z][A-Za-z0-9]*(?:\s[^<>]*?)?/?>")
# HTML-ish tags that survive in the docs
_HTML_TAG_RE = re.compile(r"</?(?:div|br|span|img|a|p|table|tr|td|th|thead|tbody)\b[^<>]*/?>")
# Docusaurus admonition markers and JSX comment blocks
_JSX_COMMENT_RE = re.compile(r"\{/\*.*?\*/\}", re.DOTALL)
# Collapse 3+ newlines
_MULTI_NL_RE = re.compile(r"\n{3,}")
# `:::` admonition fences
_ADMONITION_RE = re.compile(r"^\s*:::{1,2}\s*\w*\s*$", re.MULTILINE)
# HTML entities that show up in the corpus
_ENTITIES = {
    "&mdash;": "—",
    "&ndash;": "-",
    "&nbsp;": " ",
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
}

# Fenced code blocks are preserved but flagged: they matter for dbt (SQL/Jinja).
_CODE_FENCE_RE = re.compile(r"^```.*?^```", re.DOTALL | re.MULTILINE)


def _decode_entities(text: str) -> str:
    for entity, char in _ENTITIES.items():
        text = text.replace(entity, char)
    return text


_SNIPPET_IMPORT = re.compile(
    r"""^[ \t]*import\s+(\w+)\s+from\s+['"]/snippets/([^'"]+)['"];?[ \t]*$""",
    re.MULTILINE,
)
_SNIPPET_TAG = re.compile(r"<(\w+)\s*/>")


def clean_markdown(
    raw: str,
    *,
    snippet_root: Path | None = None,
    included: set[str] | None = None,
    missing: list[str] | None = None,
    ancestry: tuple[str, ...] = (),
    remaining: list[int] | None = None,
) -> str:
    """Strip MDX/JSX scaffolding and normalise whitespace, preserving prose + code."""
    # Protect fenced and inline code before applying markup rules to prose.
    code: list[str] = []
    lines = raw.splitlines(keepends=True)
    from app.ingestion.chunker import _fence_state_flags

    flags = _fence_state_flags([line.rstrip("\r\n") for line in lines])

    def protect(match: re.Match[str]) -> str:
        code.append(match.group(0))
        return f"\x00CODE{len(code) - 1}\x00"

    parts = []
    for line, fenced in zip(lines, flags, strict=True):
        if fenced:
            code.append(line.rstrip("\r\n"))
            parts.append(f"\x00CODE{len(code) - 1}\x00" + ("\n" if line.endswith("\n") else ""))
        else:
            parts.append(re.sub(r"(`+)(.*?)\1", protect, line))
    text = "".join(parts)
    text = _JSX_COMMENT_RE.sub("", text)
    if snippet_root is not None:
        imports = dict(_SNIPPET_IMPORT.findall(text))
        budget = remaining if remaining is not None else [4 * 1024 * 1024]

        def expand(match: re.Match[str]) -> str:
            name = imports.get(match[1])
            if name is None:
                return match[0]
            relative = Path(name)
            target = snippet_root / relative
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or relative.suffix not in {".md", ".mdx"}
                or target.resolve() != snippet_root.parent.resolve() / snippet_root.name / relative
            ):
                raise ValueError(f"invalid snippet path: {name}")
            if name in ancestry or len(ancestry) >= 16:
                raise ValueError(f"recursive snippet import: {name}")
            if not target.is_file():
                if missing is not None:
                    missing.append(name)
                return ""
            budget[0] -= target.stat().st_size
            if budget[0] < 0:
                raise ValueError("expanded snippet input exceeds document limit")
            if included is not None:
                included.add(name)
            body = clean_markdown(
                frontmatter.loads(target.read_text()).content,
                snippet_root=snippet_root,
                included=included,
                missing=missing,
                ancestry=(*ancestry, name),
                remaining=budget,
            )
            # Protect the expanded Markdown from a second cleaning pass.
            code.append(body)
            return f"\x00CODE{len(code) - 1}\x00"

        text = _SNIPPET_TAG.sub(expand, text)
    text = _IMPORT_RE.sub("", text)
    text = _ADMONITION_RE.sub("", text)
    text = _JSX_TAG_RE.sub("", text)
    text = _HTML_TAG_RE.sub("", text)
    text = _decode_entities(text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = _MULTI_NL_RE.sub("\n\n", text).strip()
    return re.sub(r"\x00CODE(\d+)\x00", lambda m: code[int(m.group(1))], text)


def _slug_from_path(rel_path: str) -> str:
    # Keep a readable prefix; hash the full path to avoid lossy slug collisions.
    readable = re.sub(r"[^a-zA-Z0-9_.-]+", "-", rel_path)[:80]
    return f"{readable}-{hashlib.sha256(rel_path.encode()).hexdigest()}"


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_file(
    path: Path, root: Path, *, unresolved: list[str] | None = None
) -> ParsedDocument | None:
    """Parse a single doc file.

    Returns None when the document has no indexable body (e.g. whitespace-only).
    Raises OSError when the file cannot be read, so callers can report a real
    failure rather than silently treating it as empty.
    """
    raw = path.read_text(encoding="utf-8", errors="replace")

    try:
        post = frontmatter.loads(raw)
        fm: dict[str, object] = dict(post.metadata)
        body = post.content
    except Exception:  # malformed frontmatter -> treat whole file as body
        fm = {}
        body = raw

    included: set[str] = set()
    missing: list[str] = unresolved if unresolved is not None else []
    cleaned = clean_markdown(
        body, snippet_root=root / ".snippets", included=included, missing=missing
    )
    if not cleaned.strip():
        return None

    rel_path = path.relative_to(root).as_posix()
    title = str(fm.get("title") or _first_heading(cleaned) or path.stem).strip()
    description = str(fm.get("description") or "").strip()

    metadata: dict[str, object] = {
        "description": description,
        "frontmatter_id": str(fm.get("id") or ""),
        "sidebar_label": str(fm.get("sidebar_label") or ""),
        "source_format": path.suffix.lstrip("."),
        "word_count": len(cleaned.split()),
        "has_code": bool(_CODE_FENCE_RE.search(cleaned)),
    }
    if included:
        metadata["included_snippets"] = sorted(included)
    if missing:
        metadata["unresolved_snippets"] = missing
    for key in _FRONTMATTER_KEYS:
        if key in fm and key not in {"title", "description", "id", "sidebar_label"}:
            metadata[f"fm_{key}"] = str(fm[key])

    return ParsedDocument(
        doc_id=_slug_from_path(rel_path),
        path=str(path),
        rel_path=rel_path,
        title=title,
        text=cleaned,
        content_hash=_hash(
            json.dumps(
                {"text": cleaned, "title": title, "metadata": metadata},
                sort_keys=True,
                ensure_ascii=False,
            )
        ),
        metadata=metadata,
    )


def _first_heading(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("#").strip()
    return None


def discover_docs(corpus_dir: Path) -> list[Path]:
    """All markdown/MDX files under the corpus dir, deterministic order."""

    def fail(error: OSError) -> None:
        raise error

    files = []
    for directory, names, filenames in os.walk(corpus_dir, onerror=fail, followlinks=False):
        names[:] = [name for name in names if name not in {"node_modules", ".snippets"}]
        if any((Path(directory) / name).is_symlink() for name in names):
            raise OSError("symlink directories are not supported in the corpus")
        for name in filenames:
            path = Path(directory) / name
            if path.suffix.lower() in {".md", ".mdx"}:
                if path.is_symlink():
                    raise OSError("symlink documents are not supported in the corpus")
                files.append(path)
    return sorted(files)
