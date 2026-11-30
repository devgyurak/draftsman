"""draw.py reuses an earlier call's extraction of the same sources (issue #6: a model
drawing again passed the source path, and Netty was extracted a second time)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import FIXTURES

SCRIPTS = Path(__file__).parents[1] / "skills" / "draftsman" / "scripts"
REUSED = "draftsman: extraction: reused an earlier call's"


def draw(src, work, *args, cache="on"):
    env = dict(os.environ)
    if cache == "off":
        env["DRAFTSMAN_CACHE"] = "off"
    res = subprocess.run([sys.executable, str(SCRIPTS / "draw.py"), str(src), "--focus", "OrderService",
                          "--hops", "1", "--work", str(work), *args],
                         capture_output=True, text=True, env=env)
    assert res.returncode == 0, res.stderr
    return res


def shop(tmp_path):
    src = tmp_path / "shop"
    shutil.copytree(FIXTURES / "java" / "shop", src)
    return src


def test_a_second_call_reuses_the_extraction_and_draws_the_same(tmp_path):
    src, work = shop(tmp_path), tmp_path / "w"
    first = draw(src, work)
    ir = (work / "ir.json").read_bytes()
    assert REUSED not in first.stderr
    second = draw(src, work)
    assert REUSED in second.stderr
    assert second.stdout == first.stdout
    assert (work / "ir.json").read_bytes() == ir
    # the report is the same but for the one line
    assert [l for l in second.stderr.splitlines() if not l.startswith(REUSED)] == first.stderr.splitlines()
    # and the same as extracting again; options of the drawing are no part of the key
    again = draw(src, work, "--members", "none")
    assert REUSED in again.stderr
    assert again.stdout == draw(src, tmp_path / "w2", "--members", "none", cache="off").stdout


def test_what_the_extraction_depends_on_is_extracted_again(tmp_path):
    src, work = shop(tmp_path), tmp_path / "w"
    draw(src, work)
    assert REUSED in draw(src, work).stderr
    # a file's contents (and size)
    f = next(src.rglob("OrderService.java"))
    f.write_text(f.read_text() + "\n// changed\n")
    assert REUSED not in draw(src, work).stderr
    assert REUSED in draw(src, work).stderr
    # its modification time alone
    st = f.stat()
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert REUSED not in draw(src, work).stderr
    # a file added
    (f.parent / "Extra.java").write_text("package com.shop.order; class Extra { OrderService s; }")
    res = draw(src, work)
    assert REUSED not in res.stderr and "Extra" in res.stdout
    # the options of the extraction, and the path as written (ir.json records it)
    assert REUSED not in draw(src, work, "--exclude", "**/payment/**").stderr
    assert REUSED not in draw(src, work, "--tests").stderr
    assert REUSED not in draw(src, work, "--lang", "java").stderr
    rel = os.path.relpath(src, tmp_path)
    res = subprocess.run([sys.executable, str(SCRIPTS / "draw.py"), rel, "--focus", "OrderService",
                          "--work", str(work)], capture_output=True, text=True, cwd=tmp_path)
    assert res.returncode == 0 and REUSED not in res.stderr
    # turned off
    assert REUSED not in draw(src, work, cache="off").stderr


def test_another_version_of_the_extractor_extracts_again(tmp_path, monkeypatch):
    sys.path.insert(0, str(SCRIPTS))
    from draftsman import cache
    src = shop(tmp_path)
    files = [(p, p.relative_to(src).as_posix()) for p in sorted(src.rglob("*.java"))]
    k = cache.key(src, {"java"}, [], [], files)
    assert cache.key(src, {"java"}, [], [], files) == k
    monkeypatch.setattr(cache, "_code", lambda: "another version")
    assert cache.key(src, {"java"}, [], [], files) != k


def test_only_the_newest_entries_are_kept(tmp_path, monkeypatch):
    sys.path.insert(0, str(SCRIPTS))
    from draftsman import cache
    monkeypatch.setenv("DRAFTSMAN_CACHE", str(tmp_path / "c"))
    ir = tmp_path / "ir.json"
    ir.write_text("{}")
    for i in range(cache.KEEP + 2):
        cache.store(f"k{i}", ir)
        os.utime(tmp_path / "c" / f"k{i}", (i, i))
    cache.store("last", ir)
    kept = sorted(p.name for p in (tmp_path / "c").iterdir())
    assert len(kept) == cache.KEEP and "last" in kept and "k0" not in kept
