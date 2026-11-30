"""draw.py reuses an earlier call's extraction of the same sources (issue #6: a model
drawing again passed the source path, and Netty was extracted a second time), only while
nothing the extraction read has changed: its sources, and what a language reads beside
them, inside the root, above it and outside it (draftsman/cache.py)."""

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import FIXTURES

SCRIPTS = Path(__file__).parents[1] / "skills" / "draftsman" / "scripts"
sys.path.insert(0, str(SCRIPTS))
REUSED = "draftsman: extraction: reused an earlier call's"


def shop(tmp_path):
    src = tmp_path / "shop"
    shutil.copytree(FIXTURES / "java" / "shop", src)
    return src


def write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def drawer(tmp_path, monkeypatch, capsys):
    """draw.py in this process, its Mermaid check left out; returns (stdout, reused)."""
    import draw
    from draftsman import cache
    monkeypatch.setattr(draw.Report, "validate", lambda self, path: 0)
    cache_dir = tmp_path / "cache"

    def run(src, focus, *args, reuse=True):
        monkeypatch.setenv("DRAFTSMAN_CACHE", str(cache_dir) if reuse else "off")
        if not reuse:
            cache._clear_caches()   # what an earlier extraction in this process left
        code = draw.main([str(src), "--focus", focus, "--hops", "1", "--work",
                          str(tmp_path / "w"), *args])
        out = capsys.readouterr()
        assert code == 0, out.err
        return out.out, REUSED in out.err

    def unchanged(src, focus, *args):
        out, reused = run(src, focus, *args)
        assert reused
        return out

    def changed(src, focus, *args):
        """Not reused, and the same as extracting with reuse off."""
        out, reused = run(src, focus, *args)
        assert not reused
        assert out == run(src, focus, *args, reuse=False)[0]
        return out

    run.unchanged, run.changed = unchanged, changed
    return run


def test_a_second_call_reuses_the_extraction_and_draws_the_same(tmp_path):
    src, work = shop(tmp_path), tmp_path / "w"

    def draw(*args, cache="on"):
        env = dict(os.environ)
        if cache == "off":
            env["DRAFTSMAN_CACHE"] = "off"
        res = subprocess.run([sys.executable, str(SCRIPTS / "draw.py"), str(src), "--focus",
                              "OrderService", "--hops", "1", "--work", str(work), *args],
                             capture_output=True, text=True, env=env)
        assert res.returncode == 0, res.stderr
        return res

    first = draw()
    ir = (work / "ir.json").read_bytes()
    assert REUSED not in first.stderr
    second = draw()
    assert REUSED in second.stderr
    assert second.stdout == first.stdout
    assert (work / "ir.json").read_bytes() == ir
    # the report is the same but for the one line
    assert [l for l in second.stderr.splitlines() if not l.startswith(REUSED)] == first.stderr.splitlines()
    # the options of the drawing are no part of the key
    again = draw("--members", "none")
    assert REUSED in again.stderr
    assert again.stdout == draw("--members", "none", cache="off").stdout


def test_the_sources_and_the_options(tmp_path, drawer):
    src = shop(tmp_path)
    drawer(src, "OrderService")
    drawer.unchanged(src, "OrderService")
    f = next(src.rglob("OrderService.java"))
    f.write_text(f.read_text() + "\n// changed\n")                      # contents
    drawer.changed(src, "OrderService")
    drawer.unchanged(src, "OrderService")
    s = f.stat()
    os.utime(f, ns=(s.st_atime_ns, s.st_mtime_ns + 1_000_000_000))      # the time alone
    drawer.changed(src, "OrderService")
    extra = f.parent / "Extra.java"                                     # a file added
    extra.write_text("package com.shop.order; class Extra { OrderService s; }")
    assert "Extra" in drawer.changed(src, "OrderService")
    extra.unlink()                                                      # and removed
    assert "Extra" not in drawer.changed(src, "OrderService")
    drawer.changed(src, "OrderService", "--exclude", "**/payment/**")
    drawer.changed(src, "OrderService", "--tests")
    drawer.changed(src, "OrderService", "--lang", "java")
    cwd = os.getcwd()
    try:                                                                # the path as written
        os.chdir(tmp_path)
        drawer.changed(Path("shop"), "OrderService")
    finally:
        os.chdir(cwd)
    assert not drawer(src, "OrderService", reuse=False)[1]


CS = {
    "P/P.csproj": '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>'
                  '<ProjectReference Include="../Q/Q.csproj" /></ItemGroup></Project>',
    "P/Use.cs": "using Lib;\nnamespace App { public class A { public Order F; } "
                "public class B : Order { } }\n",
    "Q/Q.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>',
    "Q/Order.cs": "namespace Lib { public class Order { } }\n",
}


def test_csharp_project_files_inside_the_root(tmp_path, drawer):
    src = write(tmp_path / "cs", CS)
    assert "A --> Order" in drawer(src, "A")[0]
    drawer.unchanged(src, "A")
    (src / "P/P.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk"></Project>')
    assert "A --> Order" not in drawer.changed(src, "A")     # the reference removed
    (src / "P/P.csproj").write_text(CS["P/P.csproj"])
    assert "A --> Order" in drawer.changed(src, "A")


def test_csharp_files_above_and_outside_the_root(tmp_path, drawer):
    top = write(tmp_path / "cs", CS)
    src = top / "P"                       # Q's project lies outside the root
    drawer(src, "A")
    drawer.unchanged(src, "A")
    (top / "Q/Q.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
                                    '<AssemblyName>Other</AssemblyName></PropertyGroup></Project>')
    drawer.changed(src, "A")
    props = top / "Directory.Build.props"  # above the root: appears, then goes
    props.write_text('<Project><ItemGroup><PackageReference Include="Newtonsoft.Json" />'
                     '</ItemGroup></Project>')
    drawer.changed(src, "A")
    drawer.unchanged(src, "A")
    props.unlink()
    drawer.changed(src, "A")


def test_csharp_razor_xaml_and_proto(tmp_path, drawer):
    src = write(tmp_path / "web", {
        "W/W.csproj": '<Project Sdk="Microsoft.NET.Sdk.Razor"><ItemGroup>'
                      '<Protobuf Include="Protos/shop.proto" /></ItemGroup></Project>',
        "W/Pages/Cart.razor.cs": "namespace W.Pages { public partial class Cart { "
                                 "public Order O; } public class Order { } }\n",
        "W/Pages/Cart.razor": "@code { }\n",
        "W/Views/Main.xaml.cs": "namespace W.Views { public partial class Main { "
                                "public Order O; } }\n",
        "W/Views/Main.xaml": '<Page x:Class="W.Views.Main"></Page>\n',
        "W/Protos/shop.proto": 'syntax = "proto3"; option csharp_namespace = "W.Grpc"; '
                               "message Basket { }\n",
    })
    drawer(src, "Cart")
    drawer.unchanged(src, "Cart")
    (src / "W/Pages/Cart.razor").write_text("@code { private int Order; }\n")
    drawer.changed(src, "Cart")
    (src / "W/_Imports.razor").write_text("@inject Svc Order\n")          # appears
    drawer.changed(src, "Cart")
    (src / "W/Views/Main.xaml").write_text('<Page x:Class="W.Views.Main"><X x:Name="Order"/></Page>\n')
    drawer.changed(src, "Main")
    (src / "W/Protos/shop.proto").write_text('syntax = "proto3"; option csharp_namespace = '
                                             '"W.Grpc"; message Order { }\n')
    drawer.changed(src, "Main")


def test_typescript_workspace_package_json(tmp_path, drawer):
    src = write(tmp_path / "ts", {
        "packages/core/package.json": '{ "name": "@acme/core", "types": "lib/index.ts" }',
        "packages/core/src/index.ts": "export class Order { id = 1; }\n",
        "packages/core/lib/index.ts": 'export * from "../src/index";\n',
        "packages/app/package.json": '{ "name": "@acme/app" }',
        "packages/app/src/a.ts": 'import { Order } from "@acme/core";\n'
                                 "export class A { o: Order = new Order(); }\n",
    })
    args = ("--exclude", "packages/core/lib/**")   # the entry is no source: only its existence
    drawer(src, "A", *args)
    drawer.unchanged(src, "A", *args)
    pj = src / "packages/core/package.json"
    pj.write_text('{ "name": "@acme/kernel", "types": "lib/index.ts" }')
    assert "A --> Order" not in drawer.changed(src, "A", *args)
    pj.write_text('{ "name": "@acme/core", "types": "lib/index.ts" }')
    drawer.changed(src, "A", *args)
    (src / "packages/core/lib/index.ts").unlink()                        # the entry goes
    drawer.changed(src, "A", *args)
    pj.unlink()                                                          # package.json goes
    drawer.changed(src, "A", *args)


def test_kotlin_build_scripts(tmp_path, drawer):
    src = write(tmp_path / "kt", {
        "app/src/main/kotlin/shop/A.kt": "package shop\nclass A { val o: Order = Order() }\n",
        "lib/src/main/kotlin/shop/Order.kt": "package shop\nclass Order\n",
    })
    drawer(src, "A")
    drawer.unchanged(src, "A")
    gradle = src / "app/build.gradle.kts"
    gradle.write_text("plugins { }\n")                                   # appears
    drawer.changed(src, "A")
    drawer.unchanged(src, "A")
    gradle.unlink()                                                      # goes
    drawer.changed(src, "A")


def test_python_packages_above_the_root(tmp_path, drawer):
    write(tmp_path / "py", {
        "pkg/sub/__init__.py": "",
        "pkg/sub/a.py": "from pkg.sub.b import Order\nclass A:\n    o: Order\n",
        "pkg/sub/b.py": "class Order:\n    pass\n",
    })
    src = tmp_path / "py" / "pkg" / "sub"
    drawer(src, "A")
    drawer.unchanged(src, "A")
    init = tmp_path / "py" / "pkg" / "__init__.py"
    init.write_text("")                                                  # appears above the root
    drawer.changed(src, "A")
    drawer.unchanged(src, "A")
    init.unlink()
    drawer.changed(src, "A")


def test_another_version_of_the_extractor_extracts_again(tmp_path, monkeypatch):
    from draftsman import cache
    src = shop(tmp_path)
    k = cache.key(src, {"java"}, [], [])
    assert cache.key(src, {"java"}, [], []) == k
    monkeypatch.setattr(cache, "_code", lambda: "another version")
    assert cache.key(src, {"java"}, [], []) != k


def test_a_directory_others_can_write_to_is_not_used(tmp_path, drawer, monkeypatch):
    from draftsman import cache
    src = shop(tmp_path)
    drawer(src, "OrderService")
    drawer.unchanged(src, "OrderService")
    d = tmp_path / "cache"
    os.chmod(d, 0o777)
    assert not drawer(src, "OrderService")[1]
    os.chmod(d, 0o700)
    drawer.unchanged(src, "OrderService")
    uid = os.getuid()
    monkeypatch.setattr(cache.os, "getuid", lambda: uid + 1)   # another user's
    assert not cache._usable(d)
    # a directory the default names is made the user's alone
    monkeypatch.undo()
    monkeypatch.setenv("DRAFTSMAN_CACHE", str(tmp_path / "fresh"))
    ir = tmp_path / "ir.json"
    ir.write_text("{}")
    cache.store("k", ir, {})
    assert stat.S_IMODE((tmp_path / "fresh").stat().st_mode) == 0o700


def test_only_the_newest_entries_are_kept(tmp_path, monkeypatch):
    from draftsman import cache
    monkeypatch.setenv("DRAFTSMAN_CACHE", str(tmp_path / "c"))
    ir = tmp_path / "ir.json"
    ir.write_text("{}")
    for i in range(cache.KEEP + 2):
        cache.store(f"k{i}", ir, {})
        os.utime(tmp_path / "c" / f"k{i}", (i, i))
    cache.store("last", ir, {})
    kept = sorted(p.name for p in (tmp_path / "c").iterdir())
    assert len(kept) == cache.KEEP and "last" in kept and "k0" not in kept
