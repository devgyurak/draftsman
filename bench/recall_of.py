"""Score one diagram file's recall against the recall denominators (issue #6, hypothesis 2).

    uv run python bench/recall_of.py DIAGRAM.mmd --ir IR.json --repo REPO [--focus FQN]
        [--round v3-haiku-0.4.1] [--key KEY.jsonl]

Draftsman's output is deterministic, so a version or an option can be scored on the
diagram `draw.py` prints, without a run of the model. Recall is computed as score.py
computes it (RUBRIC.md, "Recall"): on top-level types and as drawn, of the declared
relations and of all, a pair found from an edge of any kind, in its direction or
undirected. Node names resolve through the ir.json the diagram was drawn from (a type's
name, or its outer types' names and its own joined by `.` or `_`); a name that resolves to
no type or to several is listed and its edges are not counted.

Edges are not labelled here. Those whose context, names, kind and direction no label of
the round has (labels/<round>/final_edges.csv) are listed; with `--key` (an answer key
of bench/javac_oracle, in bench/answer_key.py's format) each is listed with the names in
bodies javac resolved from the source's top-level type to the target's, which is what a
body relation is drawn from.
"""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import rounds
from parse_mermaid import parse
from score import denominators, recall_pairs, top


def resolver(ir: dict):
    names = defaultdict(set)
    for t in ir['types']:
        names[t['name']].add(t['id'])
        rest = t['id'][len(t['namespace']) + 1:] if t.get('namespace') else t['id']
        names[rest].add(t['id'])
        names[rest.replace('.', '_')].add(t['id'])
    return lambda n: next(iter(names[n])) if len(names.get(n, ())) == 1 else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('diagram', type=Path)
    ap.add_argument('--ir', type=Path, required=True)
    ap.add_argument('--repo', required=True)
    ap.add_argument('--focus', default='-')
    ap.add_argument('--round', default='v3-haiku-0.4.1')
    ap.add_argument('--key', type=Path)
    args = ap.parse_args()

    d = parse(args.diagram.read_text())
    if d.unparsed:
        print(f'unparsed lines: {d.unparsed}')
    fqn = resolver(json.loads(args.ir.read_text()))
    unresolved = sorted(n for n in d.nodes if fqn(n) is None)
    print(f'{args.diagram.name}: {len(d.nodes)} nodes, {len(d.edges)} edges'
          + (f'; unresolved names: {unresolved}' if unresolved else ''))

    den = denominators(args.repo, args.focus)
    directions = ['-'] if args.focus == '-' else ['out', 'in']
    for level in ('top', 'drawn'):
        have = set()
        for e in d.edges:
            src, tgt = fqn(e['source']), fqn(e['target'])
            if src is None or tgt is None:
                continue
            if level == 'top':
                src, tgt = top(src), top(tgt)
            have.add((src, tgt))
            if not e['directed']:
                have.add((tgt, src))
        pairs = recall_pairs(den, level)
        for direction in directions:
            for scope, allowed in (('declared', {'declared'}), ('all', {'declared', 'body_only'})):
                want = [(s, t) for (dr, s, t), ev in pairs.items() if dr == direction and ev in allowed]
                found = sum(p in have for p in want)
                where = 'all' if direction == '-' else direction
                print(f'  recall {level:5} {where:3} {scope:8}: '
                      + (f'{found}/{len(want)} = {found / len(want):.4f}' if want else 'n/a'))
                missed = [p for p in want if p not in have]
                if missed and level == 'top':
                    print('    missed: ' + ', '.join(f'{s.rsplit(".", 1)[-1]} -> {t.rsplit(".", 1)[-1]}'
                                                     for s, t in missed))

    labelled = {(r['repo'], r['focus'], r['source_name'], r['kind'], r['target_name'], r['directed']): r
                for r in csv.DictReader(open(rounds.labels(args.round) / 'final_edges.csv', newline=''))}
    uses = defaultdict(list)
    if args.key:
        for line in open(args.key):
            r = json.loads(line)
            if r.get('kind') == 'type' and r.get('pos') not in (None, 'declared') and r.get('from'):
                uses[(top(r['from']), top(r['target']))].append(f'{r["file"]}:{r["line"]} {r["use"]}')
    new = []
    for e in d.edges:
        src, tgt = e['source'], e['target']
        if not e['directed']:
            src, tgt = sorted((src, tgt))
        if (args.repo, args.focus, src, e['kind'], tgt, str(e['directed']).lower()) not in labelled:
            new.append(e)
    print(f'{len(new)} edges no label of {args.round} has')
    for e in new:
        line = f'  {e["source"]} {e["kind"]} {e["target"]}'
        if args.key:
            s, t = fqn(e['source']), fqn(e['target'])
            found = uses.get((top(s), top(t)), []) if s and t else []
            line += f': javac {len(found)} name(s) in bodies' + (f' ({"; ".join(found[:3])})' if found else '')
        print(line)


if __name__ == '__main__':
    main()
