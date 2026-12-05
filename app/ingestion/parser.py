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
import stat
from dataclasses import dataclass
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
_CODE_TOKEN = re.compile(r"\x00CODE(\d+)\x00")


@dataclass(slots=True)
class IncludeOutcome:
    requested: str
    target: str
    ancestry: tuple[str, ...]
    reason: str
    start: int | None = None
    end: int | None = None


def _include_path(requested: str) -> str:
    # dbt MDX includes use a single Markdown escape before a leading underscore.
    return requested[1:] if requested.startswith(r"\_") else requested


def clean_markdown(
    raw: str,
    *,
    snippet_root: Path | None = None,
    included: set[str] | None = None,
    missing: list[str] | None = None,
    ancestry: tuple[str, ...] = (),
    remaining: list[int] | None = None,
    outcomes: list[IncludeOutcome] | None = None,
) -> str:
    """Strip MDX/JSX scaffolding and normalise whitespace, preserving prose + code."""
    if "\x00" in raw:
        raise ValueError("Markdown contains a NUL character")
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
    expansions: dict[int, list[IncludeOutcome]] = {}
    if snippet_root is not None:
        declarations = _SNIPPET_IMPORT.findall(text)
        imports = dict(declarations)
        budget = remaining if remaining is not None else [4 * 1024 * 1024]
        used: set[str] = set()

        def expand(match: re.Match[str]) -> str:
            alias = match[1]
            requested = imports.get(alias)
            if requested is None:
                return match[0]
            used.add(alias)
            name = _include_path(requested)
            outcome = IncludeOutcome(requested, name, ancestry, "invalid_path")
            if outcomes is not None:
                outcomes.append(outcome)
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"invalid snippet path: {name}")
            if relative.suffix not in {".md", ".mdx"}:
                outcome.reason = "unsupported_format"
                raise ValueError(f"invalid snippet path: {name}")
            target = snippet_root / relative
            try:
                resolved = target.resolve()
            except RuntimeError as exc:
                raise ValueError(f"invalid snippet path: {name}") from exc
            if resolved != snippet_root.parent.resolve() / snippet_root.name / relative:
                raise ValueError(f"invalid snippet path: {name}")
            canonical = relative.as_posix()
            outcome.target = canonical
            if canonical in ancestry or len(ancestry) >= 16:
                outcome.reason = "recursive_or_depth_limit"
                raise ValueError(f"recursive snippet import: {name}")
            try:
                info = target.stat()
            except (FileNotFoundError, NotADirectoryError):
                outcome.reason = "missing_upstream"
                if missing is not None:
                    missing.append(requested)
                return ""
            except OSError:
                outcome.reason = "unreadable"
                raise
            if not stat.S_ISREG(info.st_mode):
                outcome.reason = "unsupported_target"
                if missing is not None:
                    missing.append(requested)
                return ""
            budget[0] -= info.st_size
            if budget[0] < 0:
                outcome.reason = "size_limit"
                raise ValueError("expanded snippet input exceeds document limit")
            if included is not None:
                included.add(name)
            nested: list[IncludeOutcome] | None = [] if outcomes is not None else None
            outcome.reason = "failed"
            try:
                body = clean_markdown(
                    frontmatter.loads(target.read_text()).content,
                    snippet_root=snippet_root,
                    included=included,
                    missing=missing,
                    ancestry=(*ancestry, canonical),
                    remaining=budget,
                    outcomes=nested,
                )
            finally:
                if outcomes is not None and nested is not None:
                    outcomes.extend(nested)
            outcome.reason = "expanded" if body else "empty_target"
            # Protect the expanded Markdown from a second cleaning pass.
            if nested is not None:
                outcome.start, outcome.end = 0, len(body)
                expansions[len(code)] = [outcome, *nested]
            code.append(body)
            return f"\x00CODE{len(code) - 1}\x00"

        text = _SNIPPET_TAG.sub(expand, text)
        if outcomes is not None:
            final_import = {alias: i for i, (alias, _) in enumerate(declarations)}
            outcomes.extend(
                IncludeOutcome(
                    name,
                    _include_path(name),
                    ancestry,
                    "shadowed_import" if i != final_import[alias] else "unused_import",
                )
                for i, (alias, name) in enumerate(declarations)
                if i != final_import[alias] or alias not in used
            )
    text = _IMPORT_RE.sub("", text)
    text = _ADMONITION_RE.sub("", text)
    text = _JSX_TAG_RE.sub("", text)
    text = _HTML_TAG_RE.sub("", text)
    text = _decode_entities(text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = _MULTI_NL_RE.sub("\n\n", text).strip()
    drift = 0

    def restore(match: re.Match[str]) -> str:
        nonlocal drift
        index = int(match[1])
        for outcome in expansions.get(index, ()):
            if outcome.start is not None and outcome.end is not None:
                offset = match.start() + drift
                outcome.start += offset
                outcome.end += offset
        drift += len(code[index]) - len(match[0])
        return code[index]

    return _CODE_TOKEN.sub(restore, text)


def _slug_from_path(rel_path: str) -> str:
    # Keep a readable prefix; hash the full path to avoid lossy slug collisions.
    readable = re.sub(r"[^a-zA-Z0-9_.-]+", "-", rel_path)[:80]
    return f"{readable}-{hashlib.sha256(rel_path.encode()).hexdigest()}"


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_file(
    path: Path,
    root: Path,
    *,
    unresolved: list[str] | None = None,
    outcomes: list[IncludeOutcome] | None = None,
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
        body, snippet_root=root / ".snippets", included=included, missing=missing, outcomes=outcomes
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
