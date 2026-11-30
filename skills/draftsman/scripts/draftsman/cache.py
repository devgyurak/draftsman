"""Reuse an earlier call's extraction when draw.py is called again on the same sources.

A model that draws again (fewer members, another view) often passes the source path
again instead of the ir.json the report names, and extracting a large repository again
takes seconds. An extraction is kept with what it was made from, and reused only while
all of that is unchanged:

- the code: the extractor's sources, queries and config, and the versions of
  tree-sitter and its language pack;
- the options: the path as written (ir.json records it) and resolved, the languages,
  the excludes and the wrapper files with their contents;
- everything the extraction read, recorded while it ran (``recording``): each file it
  opened (size and modification time, or that it was missing), each directory it listed
  (the names in it), each path whose existence or kind it checked. That covers what a
  language reads beside its sources, above the root and outside it (a C# project's
  .csproj, its Directory.Build.props and the projects it references, a TypeScript
  workspace's package.json, Python's __init__.py above the root, Kotlin's build
  scripts), and any read added later, without a list to keep up to date. Files of the
  code and of the Python installation are left out: the code's hash and the versions
  stand for them.

The record is checked when it starts: each way the extractor checks whether a path
exists (pathlib's and os.path's) must reach the wrapped os.stat. Where one does not (an
implementation in C, as os.path's on Windows from Python 3.12), the extraction is not
kept, so nothing is reused rather than something stale.

A file or directory added in a directory the extraction walked (a view.json or a
diagram written inside the repository) makes the next call extract again: the diagram is
right, only not reused.

A hit loads the kept ir.json, the one the extraction wrote, so the output is the same.
DRAFTSMAN_CACHE sets the directory (default: draftsman-cache-<uid> in the system's
temporary directory); `off` turns reuse off. A directory that is not the user's, or
that others can write to, is not used. The newest KEEP entries are kept; only entries
this module made (a name of 32 hex digits holding its marker file) are ever removed, so
a directory with other contents can be given.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pathlib
import re
import shutil
import site
import stat as st
import sys
import tempfile
from importlib import metadata
from pathlib import Path
from typing import Iterator, Optional

SKILL = Path(__file__).resolve().parents[2]
# a Netty entry is some 32 MB: two cover drawing one sub-path and then the root
KEEP = 2
# what _code hashes (the other scripts, render.py and draw.py, draw no fact)
_CODE_DIRS = (SKILL / "scripts" / "draftsman", SKILL / "queries", SKILL / "config",
              SKILL / "scripts" / "extract.py")

_real_stat, _real_lstat = os.stat, os.lstat
_recording: Optional["Record"] = None
_hooked = False
MARKER = "draftsman-cache-entry"
_ENTRY_NAME = re.compile(r"[0-9a-f]{32}")
# how the extractor asks whether a path exists; recording() checks each reaches os.stat
# (each takes the path as a string)
_EXISTENCE_CHECKS = [lambda p: pathlib.Path(p).exists(), lambda p: pathlib.Path(p).is_file(),
                     lambda p: pathlib.Path(p).is_dir(), os.path.exists, os.path.isfile,
                     os.path.isdir, os.path.lexists]


class Record(dict):
    """path -> {"open", "list", "stat"}; ``complete`` is false when a way of checking that
    a path exists was found not to be recorded."""
    complete = True


def directory() -> Optional[Path]:
    value = os.environ.get("DRAFTSMAN_CACHE", "")
    if value.lower() in ("off", "0", "no", "false"):
        return None
    if value:
        return Path(value)
    uid = os.getuid() if hasattr(os, "getuid") else ""
    return Path(tempfile.gettempdir()) / f"draftsman-cache-{uid}".rstrip("-")


def _usable(d: Path) -> bool:
    """The user's own directory, which no one else can write to (not a shared /tmp)."""
    try:
        s = _real_stat(d)
    except OSError:
        return False
    if not st.S_ISDIR(s.st_mode):
        return False
    if hasattr(os, "getuid") and (s.st_uid != os.getuid() or s.st_mode & 0o022):
        return False
    return True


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


def key(path: Path, langs: set[str], excludes: list[str], wrappers: list[Path]) -> str:
    """The entry an extraction with these options is kept under; whether it is still
    valid is checked against what it read (``lookup``)."""
    h = hashlib.sha256(_code().encode())
    h.update(json.dumps([str(path), str(path.resolve()), sorted(langs), list(excludes)]).encode())
    for w in wrappers:
        h.update(str(Path(w).resolve()).encode() + b"\0" + Path(w).read_bytes() + b"\0")
    return h.hexdigest()[:32]


# ------------------------------------------------------------------ recording

def _note(path, kind: str) -> None:
    rec = _recording
    if rec is None or isinstance(path, int) or path is None:
        return
    try:
        p = os.fsdecode(os.fspath(path))
    except TypeError:
        return
    rec.setdefault(os.path.abspath(p), set()).add(kind)


def _audit(event: str, args) -> None:
    if _recording is None:
        return
    if event == "open":
        path, mode, flags = args
        if isinstance(mode, str) and any(c in mode for c in "wax+"):
            return
        if mode is None and isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR):
            return
        _note(path, "open")
    elif event in ("os.scandir", "os.listdir"):
        _note(args[0] if args else ".", "list")


def _stat(path, *a, **k):
    _note(path, "stat")
    return _real_stat(path, *a, **k)


def _lstat(path, *a, **k):
    _note(path, "stat")
    return _real_lstat(path, *a, **k)


def _clear_caches() -> None:
    """Empty the extractor's lru caches, so that what they would answer is read again
    and recorded (an earlier extraction in this process filled them)."""
    from draftsman.extractor import _load   # the grammars: the versions stand for them
    for name, mod in list(sys.modules.items()):
        if name == "draftsman" or name.startswith("draftsman."):
            for obj in list(vars(mod).values()):
                if obj is not _load and callable(getattr(obj, "cache_clear", None)):
                    obj.cache_clear()


def _checks_reach_stat(rec: "Record") -> bool:
    """Whether every existence check of _EXISTENCE_CHECKS is recorded, tried on a path
    that does not exist."""
    probe = os.path.join(tempfile.gettempdir(), f".draftsman-probe-{os.getpid()}-{id(rec)}")
    ok = True
    for check in _EXISTENCE_CHECKS:
        rec.pop(probe, None)
        try:
            check(probe)
        except OSError:
            pass
        ok = ok and probe in rec
    rec.pop(probe, None)
    return ok


@contextlib.contextmanager
def recording() -> Iterator["Record"]:
    """Record every file opened for reading, directory listed and path stat'ed while the
    block runs (an audit hook, and os.stat and os.lstat wrapped; on Python 3.10 also
    pathlib's accessor, which took os.stat when it was imported)."""
    global _recording, _hooked
    if not _hooked:
        sys.addaudithook(_audit)
        _hooked = True
    _clear_caches()
    rec = Record()
    accessor = getattr(pathlib, "_NormalAccessor", None)
    saved = {n: accessor.__dict__[n] for n in ("stat", "lstat")
             if accessor is not None and n in accessor.__dict__}
    os.stat, os.lstat = _stat, _lstat
    for n, f in (("stat", _stat), ("lstat", _lstat)):
        if n in saved:
            setattr(accessor, n, staticmethod(f))
    _recording = rec
    try:
        rec.complete = _checks_reach_stat(rec)
        yield rec
    finally:
        _recording = None
        os.stat, os.lstat = _real_stat, _real_lstat
        for n, f in saved.items():
            setattr(accessor, n, f)


def _outside_the_record(path: str) -> bool:
    """Files the code's hash and the installed versions already stand for."""
    roots = {sys.prefix, sys.base_prefix, sys.exec_prefix, *map(str, _CODE_DIRS)}
    try:
        roots.update(site.getsitepackages())
    except AttributeError:
        pass
    return any(path == r or path.startswith(r.rstrip(os.sep) + os.sep) for r in roots if r)


def _state(path: str, kinds) -> list:
    """What a recorded path is now: missing, a file's size and modification time, a
    directory (with its names, when it was listed)."""
    try:
        s = _real_stat(path)
    except OSError:
        return ["missing"]
    if st.S_ISDIR(s.st_mode):
        if "list" not in kinds:
            return ["dir"]
        try:
            names = sorted(os.listdir(path))
        except OSError:
            return ["dir", None]
        return ["dir", hashlib.sha256("\0".join(names).encode()).hexdigest()[:16]]
    return ["file", s.st_size, s.st_mtime_ns]


def manifest(rec: "Record") -> Optional[dict[str, list]]:
    """The states of what was read, or None when the record is not complete."""
    if not getattr(rec, "complete", True):
        return None
    return {p: _state(p, kinds) for p, kinds in sorted(rec.items()) if not _outside_the_record(p)}


def _is_entry(p: Path) -> bool:
    """An entry this module made: a name of 32 hex digits holding its marker, or (0.12.0,
    before the marker) only an ir.json and a read.json."""
    if not _ENTRY_NAME.fullmatch(p.name) or not p.is_dir() or p.is_symlink():
        return False
    try:
        names = set(os.listdir(p))
    except OSError:
        return False
    return MARKER in names and names <= {MARKER, "ir.json", "read.json"} \
        or names == {"ir.json", "read.json"}


# ------------------------------------------------------------------ the entries

def lookup(k: str) -> Optional[Path]:
    """The kept ir.json of key ``k``, if nothing the extraction read has changed."""
    d = directory()
    if d is None or not _usable(d):
        return None
    entry = d / k
    ir = entry / "ir.json"
    if not _is_entry(entry):
        return None
    try:
        read = json.loads((entry / "read.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not ir.is_file() or not isinstance(read, dict):
        return None
    lists = {p for p, s in read.items() if s[:1] == ["dir"] and len(s) > 1}
    for p, state in read.items():
        if _state(p, {"list"} if p in lists else ()) != state:
            return None
    try:
        os.utime(entry)          # newest first when evicting
    except OSError:
        pass
    return ir


def store(k: str, ir_json: Path, read: Optional[dict[str, list]]) -> None:
    """Keep ``ir_json`` under key ``k`` with what its extraction read (``manifest``, taken
    as the extraction ended; None: not kept); failing to is no error, only no reuse.
    Only this module's entries are replaced or evicted (``_is_entry``)."""
    d = directory()
    if d is None or read is None or not _ENTRY_NAME.fullmatch(k):
        return
    tmp = None
    try:
        if not d.exists():
            d.mkdir(mode=0o700, parents=True)
        if not _usable(d):
            return
        target = d / k
        if target.exists() or target.is_symlink():
            if not _is_entry(target):
                return           # something else by that name: left alone, not kept
            shutil.rmtree(target, ignore_errors=True)   # the same options, other files read
        tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=d))
        shutil.copyfile(ir_json, tmp / "ir.json")
        (tmp / "read.json").write_text(json.dumps(read), encoding="utf-8")
        (tmp / MARKER).write_text("an extraction kept by draftsman (draftsman/cache.py)\n",
                                  encoding="utf-8")
        try:
            os.replace(tmp, target)
            tmp = None
        except OSError:          # another call stored it first
            pass
        entries = sorted((e for e in d.iterdir() if _is_entry(e)),
                         key=lambda e: e.stat().st_mtime, reverse=True)
        for old in entries[KEEP:]:
            shutil.rmtree(old, ignore_errors=True)
    except OSError:
        pass
    finally:
        if tmp is not None:      # the temporary directory this call made
            shutil.rmtree(tmp, ignore_errors=True)
