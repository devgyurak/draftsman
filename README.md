<!-- README-KO.md is its Korean translation; change both together. -->

<div align="center">

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/draftsman-horizontal-reversed.svg">
    <img src="assets/logo/draftsman-horizontal.svg" alt="draftsman" width="380">
  </picture>
</h1>

**UML class diagrams for Claude Code and Codex, drawn from parser facts — never from guesses**

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Languages](https://img.shields.io/badge/languages-Java%20%C2%B7%20C%23%20%C2%B7%20Kotlin%20%C2%B7%20TS%20%C2%B7%20Python%20%C2%B7%20C%2B%2B-D96A00)](#languages-and-outputs)
[![Agents: Claude Code · Codex](https://img.shields.io/badge/agents-Claude%20Code%20%C2%B7%20Codex-15181D)](#install)

[How it works](#how-it-works) · [Install](#install) · [Use](#use) ·
[Tested on real projects](#tested-on-real-projects) · [What it doesn't do](#what-it-doesnt-do) ·
[What's inside](#whats-inside) · [Korean](README-KO.md)

</div>

A **draftsman** takes measured figures and turns them into a drawing without changing a
number. Draftsman is a skill that splits the work the same way: a parser measures the code,
the agent only decides what to show, and a renderer draws it.

- **Facts from a parser** — classes, members, inheritance, field associations with
  multiplicity, and dependencies from signatures, annotations and the type names
  method bodies write, each with a source location.
- **Edited, not invented** — the agent can hide, group and annotate. A relation the parser
  did not find can only be added as an *inferred* edge with a rationale, drawn dotted.
- **Readable at any size** — focus on one class and its neighbours *N* hops away; hide
  getters, DTOs and framework noise by pattern.
- **Three outputs** — Mermaid for docs and PRs, a static SVG, or a single-file interactive
  HTML viewer with search, focus/hop controls, cycle highlighting and the agent's notes.

<p align="center">
  <img src="docs/images/example-shop.svg" alt="Example: the Java shop fixture rendered as SVG" width="760">
</p>

## How it works

```mermaid
flowchart LR
    S[Source code] --> E["extract.py<br/>tree-sitter"]
    E --> IR[("ir.json<br/>facts")]
    IR --> A["Agent<br/>chooses the scope"]
    A --> V[("view.json<br/>scope · hidden · groups · notes")]
    IR --> R[render.py]
    V --> R
    R --> O["Mermaid · SVG · HTML"]
```

The extractor writes what the code says to `ir.json`: types, members, relations, and the
names it could not resolve. The agent never edits that file and never writes diagram text.
It surveys the facts, then writes `view.json` — which class to centre on, how many hops,
what to hide, how to group, what to point out. `render.py` merges the two and refuses any
relation that is not in `ir.json`, unless the view marks it as inferred with a reason.

In the common case one command, `draw.py`, runs every step: extract, scope (everything up
to ~30 types, otherwise a focus class and its neighbours), render, validate Mermaid. It
prints the diagram with a report of what the scope covers, what one more hop would add and
what could not be resolved; the agent checks its choice of scope against it, draws again
if it is wrong, and answers with the diagram, the scope and the unresolved references.
Groups, notes and highlights go in a view passed to the same command.

## Install

The repository is a plugin and a marketplace for both agents.

**Claude Code**

```text
/plugin marketplace add devgyurak/draftsman
/plugin install draftsman@draftsman
```

**Codex** (the CLI, IDE extension and app share one plugin store)

```bash
codex plugin marketplace add devgyurak/draftsman
codex plugin add draftsman@draftsman
```

Or run `/plugins` inside Codex and pick *Draftsman*.

**The skill alone**, without the plugin:

| Agent | Install |
|---|---|
| Codex | `$skill-installer install https://github.com/devgyurak/draftsman/tree/main/skills/draftsman` |
| Claude Code and other agents that read the Agent Skills format | copy `skills/draftsman/` into the agent's skills directory as is |

**Requirements** — Python 3.10+ with three packages, which the skill installs on first use
if they are missing:

```bash
pip install "tree-sitter>=0.25" tree-sitter-language-pack pyyaml
```

SVG output and the Mermaid syntax check also need Node.js:
`npm ci --prefix skills/draftsman/scripts` (elkjs, mermaid and jsdom at the versions in
`package-lock.json`). HTML output works without it; the viewer then loads the same elkjs
version from a CDN.

## Use

Ask in plain words — the skill picks up requests for class diagrams, structure, inheritance
or dependencies between classes:

> *"Draw a class diagram of this repo."*
> *"Show the classes around OrderService as an interactive diagram."*
> *"클래스 다이어그램 그려줘"*

Or call it directly:

```text
/draftsman [ClassName | path] [mermaid|svg|html] [members|public|no-members]   # Claude Code
/draftsman:draftsman OrderService html   # the same, in full (needed if another /draftsman exists)
$draftsman:draftsman                # Codex (plugin); $draftsman for a skill-only install
```

The output follows the purpose unless you name it: Mermaid for documentation, PRs and chat
answers; the HTML viewer to explore, or for more than about 50 classes; SVG for an image to
embed or put on a slide. The diagram above is
[`tests/fixtures/java/shop`](tests/fixtures/java/shop) rendered with
[`docs/images/example-shop.view.json`](docs/images/example-shop.view.json).

### The view

A view selects and annotates; every key is optional
([all keys](skills/draftsman/references/view-schema.md)):

```json
{
  "focus": "OrderService",
  "hops": 2,
  "hidden": ["*#get*", "*#set*", "*#toString"],
  "notes": [{"target": "Order", "text": "Bidirectional with Customer"}]
}
```

A focus diagram draws the focus's members and only the names around it; member detail
can also differ per class (`"members": {"*": "public", "Order": "all"}`), and
`--members all|public|none` sets one level for every class in one render.

### The scripts on their own

```bash
cd skills/draftsman
python3 scripts/draw.py path/to/src --focus Order --hops 1   # all of the below in one step
python3 scripts/draw.py /tmp/draftsman-…/ir.json --view view.json --format svg -o d.svg
python3 scripts/extract.py path/to/src -o ir.json --exclude '**/test/**'   # *.gradle.kts are skipped
python3 scripts/summary.py ir.json                  # sizes, hubs, unresolved references
python3 scripts/summary.py ir.json --type Order     # one type in detail
python3 scripts/render.py ir.json view.json -o diagram.mmd     # or --format svg | html
python3 scripts/render.py ir.json view.json --format svg --members none -o bare.svg
scripts/validate.sh diagram.mmd
```

## Languages and outputs

| Works today | Not yet |
|---|---|
| Extraction for Java, C#, Kotlin, TypeScript/TSX, Python and C++ | Diff mode (changed classes between two commits) |
| Mermaid (syntax-checked), static SVG (ELK layout), interactive HTML | PlantUML output, Graphviz layout |
| Focus + hops, hidden patterns, groups, notes, highlights, inferred edges, cycles | An MCP server, an LSP-backed precise mode |
| Claude Code plugin with `/draftsman`; Codex plugin with `$draftsman:draftsman` | Go and Rust (implicit interfaces and scattered `impl` blocks: out of scope by design) |

Known gaps per language are listed in
[`lang-notes.md`](skills/draftsman/references/lang-notes.md).

## Tested on real projects

Each language was run end to end — extract, then render a focused Mermaid diagram (syntax
checked), an SVG and an HTML viewer — on real projects, tests and generated code excluded:

| Language | Project | Files | Types | Relations | Unresolved | Parse diagnostics |
|---|---|---:|---:|---:|---:|---:|
| Java | [spring-petclinic](docs/e2e/java/spring-petclinic.md) | 30 | 25 | 78 + 27 body | 0 | 0 |
| Java | [jsoup](docs/e2e/java/jsoup.md) | 105 | 230 | 1326 + 1724 body | 0 | 0 |
| Java | [Netty](docs/e2e/java/netty.md) | 2076 | 2752 | 18003 + 13818 body | 3 (2 outside, 1 unexplained) | 0 |
| C# | [eShopOnWeb](docs/e2e/csharp/eshoponweb.md) `src/` | 209 | 208 | 407 + 206 body | 195 (1 ambiguous, 194 outside) | 0 |
| C# | [eShop](docs/e2e/csharp/eshop.md) `src/` | 497 | 506 | 1038 + 468 body | 455 (2 ambiguous, 449 outside, 4 unexplained) | 0 |
| C# | [Serilog](docs/e2e/csharp/serilog.md) `src/Serilog` | 113 | 119 | 569 + 363 body | 23 (23 outside) | 0 |
| Kotlin | [nowinandroid](docs/e2e/kotlin/nowinandroid.md) | 226 | 237 | 420 + 110 body | 4 (3 outside, 1 unexplained) | 0 |
| Kotlin | [Ktor](docs/e2e/kotlin/ktor.md) | 1578 | 2137 | 7344 + 2970 body | 584 (49 ambiguous, 535 outside) | 0 |
| TypeScript | [nest](docs/e2e/typescript/nest.md) `packages/` | 730 | 738 | 3211 + 1117 body | 0 | 0 |
| TypeScript | [TypeORM](docs/e2e/typescript/typeorm.md) `packages/typeorm/src` | 496 | 694 | 4996 + 2076 body | 1 (1 unexplained) | 0 |
| Python | [httpx](docs/e2e/python/httpx.md) | 23 | 87 | 283 + 152 body | 0 | 0 |
| Python | [Django](docs/e2e/python/django.md) `django/` | 879 | 1964 | 1946 + 3203 body | 4 (4 unexplained) | 0 |
| C++ | [leveldb](docs/e2e/cpp/leveldb.md) | 102 | 161 | 892 + 596 body | 1 (1 unexplained) | 9 spans in 8 files (5 in function bodies; `extern "C"`, `__has_include`, a gMock macro, a pointer-to-member field) |
| C++ | [POCO](docs/e2e/cpp/poco.md) | 2317 | 2066 | 10177 + 10890 body | 312 (1 ambiguous, 7 outside, 304 unexplained; system and library headers, POCO's `#define` types) | 333 spans in 121 files (`#if` branches, pointers to members, explicit instantiations, `typeid`) |

The relations are the declared ones, then those read from names in method bodies (`new
Foo()`, `Foo.bar()`), which match what the compiler resolves at every place on the twelve
Java, C#, Kotlin, TypeScript and C++ projects: javac for Java
(`bench/javac_oracle`; jsoup without its 22 in `org.jsoup.examples`, which the benchmark
leaves out), Roslyn for C# (`bench/roslyn_oracle`, in a container with the SDK each
repository pins; every compilation of a file, one per target framework and project, must
agree; eShop's MAUI apps for plain `net11.0`, their platform code not), the Kotlin
compiler for Kotlin (`bench/kotlin_oracle`, a compiler plugin in each repository's own
Gradle build, in a container; every compilation of a file, one per target, must agree;
Apple targets, which no Linux host builds, not), the TypeScript compiler for TypeScript
(`bench/tsc_oracle`), Clang for C++ (`bench/clang_oracle`, each translation unit as
CMake configures it, in a container; every unit that compiles a line must agree; Windows
and other platforms' files not). Python has no
compiler, so the answer is where mypy, pyright and ty name the same declaration
(`bench/py_oracle`; a checker that names nothing where it marks the code unreachable
abstains, and the others decide): every name drawn in httpx and in Django (4065) matches
it.

Unresolved references are split by reason: *ambiguous* (a project type shares the name; it is
listed, not picked), *outside* (only something outside the sources could provide it: a
wildcard or default import, a nested type of an external supertype), *unexplained* (neither).
Each project has a page under [`docs/e2e/`](docs/e2e/README.md) with the pinned commit,
the exact commands, and what every unresolved name and diagnostic is.

## What it doesn't do

- **It doesn't guess relations.** Anything not in `ir.json` is rejected unless it is an
  inferred edge between known or unresolved names — and those are drawn dotted.
- **It reads only the type names in method bodies.**
  `new Foo()`, `Foo.bar()`, casts and local variable types become dependencies marked as
  read from a body; what a call on a value reaches (`order.total()`) does not, nor does
  code outside every type (free functions, top-level functions;
  [#8](https://github.com/devgyurak/draftsman/issues/8)). It is not a call graph or a
  sequence diagram tool.
- **It doesn't tell composition from aggregation** — syntax cannot — except C++ ownership
  (values and `unique_ptr` versus pointers, references and `shared_ptr`).
- **It doesn't run or upload your code.** Everything runs locally; the only network use is
  installing the dependencies above (and the CDN fallback of the HTML viewer).

## What's inside

```text
skills/draftsman/
├── SKILL.md            workflow, hard rules, how scope and output are chosen
├── agents/openai.yaml  Codex display name and default prompt
├── queries/            one tree-sitter query per language: what to capture
├── scripts/            draw.py · extract.py · summary.py · render.py · validate.sh · layout.mjs
│   └── draftsman/      the library: extractor, resolver, scene, renderers, langs/
├── assets/             draw.js (shared by SVG and the viewer) · viewer.html
├── config/             wrappers.yaml: containers to see through (List<T> → T, *)
└── references/         schemas and language notes, loaded on demand
.claude-plugin/         Claude Code plugin and marketplace manifests
.codex-plugin/ · .agents/   Codex plugin manifest and marketplace
```

| Document | What is in it |
|---|---|
| [`SKILL.md`](skills/draftsman/SKILL.md) | The agent's workflow, hard rules, and how it picks scope and output |
| [`ir-schema.md`](skills/draftsman/references/ir-schema.md) | Every field of `ir.json` and how each relation is derived |
| [`view-schema.md`](skills/draftsman/references/view-schema.md) | Every key of `view.json`, the three outputs, an example |
| [`setup.md`](skills/draftsman/references/setup.md) | Dependencies: pip, the uv fallback, sandboxes, Node for SVG and the Mermaid check |
| [`lang-notes.md`](skills/draftsman/references/lang-notes.md) | Per-language behaviour and known gaps |
| [`query-protocol.md`](skills/draftsman/references/query-protocol.md) | The capture names a language query uses; adding a language |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Design notes (Korean): background, principles, architecture, roadmap |
| [`docs/e2e/`](docs/e2e/README.md) | One page per measured project: pinned commit, commands, results, every unresolved name and diagnostic explained |
| [`CHANGELOG.md`](CHANGELOG.md) | Changes that affect existing `ir.json`/`view.json` files |
| [`assets/logo/GUIDELINES.md`](assets/logo/GUIDELINES.md) | Logo files, colours, clear space, minimum sizes |

## Development and contributing

**Prerequisites** — [uv](https://docs.astral.sh/uv/); Node.js for the SVG and Mermaid tests.

```bash
uv sync                                         # Python dependencies
npm ci --prefix skills/draftsman/scripts   # optional: ELK layout + Mermaid check
uv run pytest                                   # includes node tests of draw.js and the viewer;
                                                # they skip without node
```

The tests live in `tests/`, with the same `shop` fixture in all six languages. A language is
a tree-sitter query plus a small spec: write `queries/<lang>.scm` following the
[capture protocol](skills/draftsman/references/query-protocol.md), add a `LanguageSpec` in
`scripts/draftsman/langs/`, and mirror the `shop` fixture under `tests/fixtures/<lang>/`.

Issues and pull requests are welcome — bug reports from real projects most of all. Read
[`CONTRIBUTING.md`](CONTRIBUTING.md) first: the never-invent rule, where a change goes, how
fixes are tested, and when to re-run the [end-to-end projects](docs/e2e/README.md).

## License

[Apache License 2.0](LICENSE). Third-party components are installed by the user, not
bundled; see [`NOTICE`](NOTICE).
