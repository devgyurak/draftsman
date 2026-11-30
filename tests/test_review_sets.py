"""Every review set of the oracles (bench/*_oracle/review, sources reviews wrote by hand):
its ir.json lists no type of the sources among the types outside them (issue #11: an alias
of a namespace of the sources taken for a namespace outside, case 67 with `global::`, case
69 with a namespace that holds no type itself, gave the project's own ids to `externals`)."""

from pathlib import Path

import pytest

from draftsman.extractor import Extractor
from draftsman.langs import LANGUAGES, spec_for_path
from draftsman.resolve import build_ir
from draftsman.wrappers import Wrappers
from extract import discover

BENCH = Path(__file__).parent.parent / "bench"
SETS = sorted(d for d in BENCH.glob("*_oracle/review/*") if d.is_dir())


@pytest.mark.parametrize("root", SETS, ids=lambda d: f"{d.parent.parent.name}/{d.name}")
def test_no_type_of_the_sources_is_outside_them(root):
    files = discover(root, set(LANGUAGES), [])
    raw = [Extractor(spec_for_path(rel)).extract(f, rel, root) for f, rel in files]
    ir = build_ir(root.name, raw, Wrappers.load())
    ids = {t.id for t in ir.types}
    assert ids
    assert not [e.id for e in ir.externals if e.id in ids]
