"""Reuse an earlier call's extraction when draw.py is called again on the same sources.

A model that draws again (fewer members, another view) often passes the source path
again instead of the ir.json the report names, and extracting a large repository again
takes seconds. The extraction is kept under a key of everything it depends on:

- the code: the extractor's sources, queries and config, and the versions of
  tree-sitter and its language pack;
- the options: the path as written (ir.json records it) and resolved, the languages,
  the excludes and the wrapper files with their contents;
- the sources: every file the extraction reads, with its size and modification time.

Any change gives another key, so a changed file is extracted again. A hit loads the kept
ir.json, which is the ir.json the extraction wrote (the output is the same as drawing
from it). DRAFTSMAN_CACHE sets the directory (default: draftsman-cache in the system's
temporary directory); `off` turns reuse off. The newest KEEP entries are kept.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from importlib import metadata
from pathlib import Path
from typing import Optional

SKILL = Path(__file__).resolve().parents[2]
KEEP = 4


def directory() -> Optional[Path]:
    value = os.environ.get("DRAFTSMAN_CACHE", "")
    if value.lower() in ("off", "0", "no", "false"):
        return None
    return Path(value) if value else Path(tempfile.gettempdir()) / "draftsman-cache"


def _code() -> str:
    h = hashlib.sha256()
    scripts = SKILL / "scripts"
    paths = [scripts / "extract.py", *sorted((scripts / "draftsman").rglob("*.py")),
             *sorted((SKILL / "queries").rglob("*")), *sorted((SKILL / "config").rglob("*"))]
    for p in paths:
        if p.is_file():
            h.update(p.relative_to(SKILL).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    for dist in ("tree-sitter", "tree-sitter-language-pack"):
        try:
            h.update(f"{dist}={metadata.version(dist)}\0".encode())
        except metadata.PackageNotFoundError:
            h.update(f"{dist}=?\0".encode())
    return h.hexdigest()


def key(path: Path, langs: set[str], excludes: list[str], wrappers: list[Path],
        files: list[tuple[Path, str]]) -> str:
    h = hashlib.sha256(_code().encode())
    h.update(json.dumps([str(path), str(path.resolve()), sorted(langs), list(excludes)]).encode())
    for w in wrappers:
        h.update(str(Path(w).resolve()).encode() + b"\0" + Path(w).read_bytes() + b"\0")
    for f, rel in files:
        st = f.stat()
        h.update(f"{rel}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
    return h.hexdigest()[:32]


def lookup(k: str) -> Optional[Path]:
    """The kept ir.json of key ``k``, or None."""
    d = directory()
    if d is None:
        return None
    ir = d / k / "ir.json"
    if not ir.is_file():
        return None
    try:
        os.utime(d / k)          # newest first when evicting
    except OSError:
        pass
    return ir


def store(k: str, ir_json: Path) -> None:
    """Keep ``ir_json`` under key ``k``; failing to is no error, only no reuse."""
    d = directory()
    if d is None:
        return
    try:
        d.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=d))
        shutil.copyfile(ir_json, tmp / "ir.json")
        try:
            os.replace(tmp, d / k)
        except OSError:          # another call stored it first
            shutil.rmtree(tmp, ignore_errors=True)
        entries = sorted((e for e in d.iterdir() if e.is_dir() and not e.name.startswith(".")),
                         key=lambda e: e.stat().st_mtime, reverse=True)
        for old in entries[KEEP:]:
            shutil.rmtree(old, ignore_errors=True)
    except OSError:
        pass
