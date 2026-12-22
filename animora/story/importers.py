"""Reads uploaded scripts. The file's real content is checked, not only its name."""
from __future__ import annotations
import io, json, re, zipfile
from pydantic import ValidationError
from ..schemas import Character, Project

MAX_CHARS = 200_000


class ImportProblem(ValueError):
    """Shown to the user as it is."""


def read_text(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            t = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        if "\x00" in t:
            break
        return t
    raise ImportProblem("This file is not readable text. Save it as UTF-8 text, PDF or Word (.docx).")


def read_pdf(raw: bytes) -> str:
    from pypdf import PdfReader
    try:
        r = PdfReader(io.BytesIO(raw))
        if r.is_encrypted and not r.decrypt(""):
            raise ImportProblem("This PDF is password protected. Remove the password and try again.")
        if len(r.pages) > 400:
            raise ImportProblem("This PDF has more than 400 pages. Upload one episode at a time.")
        t = "\n".join(p.extract_text() or "" for p in r.pages)
    except ImportProblem:
        raise
    except Exception as e:
        raise ImportProblem("This PDF is damaged and cannot be read.") from e
    if len(t.strip()) < 20:
        raise ImportProblem("This PDF contains pictures of text, not text. Export it from your writing app instead of scanning it.")
    return t


def read_docx(raw: bytes) -> str:
    from docx import Document
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(i.file_size for i in z.infolist()) > 200_000_000 or "word/document.xml" not in z.namelist():
                raise ImportProblem("This is not a normal Word document.")
        return "\n".join(p.text for p in Document(io.BytesIO(raw)).paragraphs)
    except ImportProblem:
        raise
    except Exception as e:
        raise ImportProblem("This Word document is damaged and cannot be read.") from e


def load(name: str, raw: bytes) -> dict:
    """{"text": ...} for scripts, or {"project": Project, "characters": [...]} for structured JSON."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if not raw:
        raise ImportProblem("The file is empty.")
    if raw[:5] == b"%PDF-":
        t = read_pdf(raw)
    elif raw[:4] == b"PK\x03\x04":
        t = read_docx(raw)
    elif ext in ("pdf", "docx", "doc"):
        raise ImportProblem("The file does not match its name. Old .doc files must be saved as .docx first." if ext == "doc" else f"This is not a real .{ext} file.")
    elif ext == "json":
        return read_json(raw)
    elif ext in ("txt", "md", "markdown", "fountain", ""):
        t = read_text(raw)
    else:
        raise ImportProblem("Supported files: TXT, Markdown, PDF, DOCX and JSON.")
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
    if len(t) > MAX_CHARS:
        raise ImportProblem(f"The story has {len(t):,} characters. The limit is {MAX_CHARS:,}; upload one episode at a time.")
    return {"text": t}


def read_json(raw: bytes) -> dict:
    try:
        d = json.loads(read_text(raw))
    except (json.JSONDecodeError, RecursionError) as e:
        raise ImportProblem("This JSON file has a syntax error.") from e
    if isinstance(d, dict) and set(d) == {"text"} and isinstance(d["text"], str):
        return {"text": d["text"][:MAX_CHARS]}
    if not isinstance(d, dict) or "project" not in d:
        raise ImportProblem('Structured JSON needs a "project" and a "characters" list. See docs/schemas.')
    try:
        return {"project": Project.model_validate(d["project"]), "characters": [Character.model_validate(c) for c in d.get("characters", [])]}
    except ValidationError as e:
        x = e.errors()[0]
        raise ImportProblem(f"The JSON does not match the project format at {' > '.join(map(str, x['loc']))}: {x['msg']}") from e
