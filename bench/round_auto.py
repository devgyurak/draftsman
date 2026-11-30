"""What a round's runs give before any edge is labelled (issue #6): recall against the
denominators, time, cost, turns, and what arm B did with draw.py.

    uv run python bench/round_auto.py --round v3-haiku-0.12.1 --ir-dir DIR [--out DIR]

writes, in the round's scores directory (rounds.py),
  auto_runs.csv     one row per run
  auto_summary.csv  per task, repository and arm (T2 also over all three repositories),
                    and per focus class: runs, failures, recall (mean, and min, median and
                    max over the runs), seconds, cost and turns (median, min, max)

Recall is computed as score.py computes it (RUBRIC.md, "Recall"), on the edges each run
drew. score.py takes each edge's types from its label; here an edge takes them from the
label any earlier round gave the same edge (same repository, focus, names, kind and
direction: what a label depends on), else from DIR's `<repo>.json` (the ir.json of the
repository's root with draw.py's test excludes), when each name is one type's (its
name, its outer types' names and its own joined by `.`, `_` or nothing, the two names of
a nested type in reverse order joined by `_`, or its id). An edge
neither gives is left out of the run's pairs and counted (`edges_unresolved`), which can
only lower its recall: a lower bound where that count is not 0. On v3-haiku-0.4.1, with
its own labels left out, this gives score.py's recall in 13 of its 15 groups by task,
repository and arm; the other two (arm A at Netty, into the focus) drew names of their
own (`CleanerJava6Impl` for `CleanerJava6.CleanableDirectBufferImpl`), which only a
labeller resolves. Shares of edges without a basis need the labels: score.py.

Arm B's calls of draw.py are read from the transcript: each call's path (a source
directory, or an ir.json), whether its report says the extraction was reused, whether
it warned that only part of the project was extracted, and whether it drew again to set
members: a later call setting them (`--members`, or a view whose `members` is set) from
the path an earlier call drew from, or from an ir.json (a call that moves
from a sub-path to the root and sets members on the way counts as moving, not this).
"""

import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

import rounds
from parse_mermaid import diagram
from score import denominators, recall_pairs, top, transcript_facts

BENCH = Path(__file__).resolve().parent
DRAW = re.compile(r'\b(draw|extract)\.py\s+(\S+)')


def resolver(ir: dict):
    names = defaultdict(set)
    for t in ir['types']:
        names[t['name']].add(t['id'])
        names[t['id']].add(t['id'])
        rest = t['id'][len(t['namespace']) + 1:] if t.get('namespace') else t['id']
        names[rest].add(t['id'])
        parts = rest.split('.')
        if len(parts) > 1:   # nested: Outer_Inner, OuterInner, Inner_Outer (as drawn)
            for joined in ('_'.join(parts), ''.join(parts), '_'.join(reversed(parts))):
                names[joined].add(t['id'])
    return lambda n: next(iter(names[n])) if len(names.get(n, ())) == 1 else None


def earlier_labels(this: str) -> dict[tuple, tuple[str, str]]:
    out = {}
    for d in sorted(rounds.labels('v1').glob('v*')) + [rounds.labels('v1')]:
        f = d / 'final_edges.csv'
        if d.name == this or not f.exists():
            continue
        for r in csv.DictReader(open(f, newline='')):
            key = (r['repo'], r['focus'], r['source_name'], r['kind'], r['target_name'], r['directed'])
            out.setdefault(key, (r['source_fqn'], r['target_fqn']))
    return out


def draw_calls(transcript: Path) -> list[dict]:
    uses, calls = {}, []
    for line in open(transcript):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        content = (e.get('message') or {}).get('content')
        for b in content if isinstance(content, list) else []:
            if b.get('type') == 'tool_use' and b.get('name') == 'Bash':
                cmd = b['input'].get('command', '')
                m = DRAW.search(cmd)
                if m:
                    members = '--members' in cmd or bool(re.search(r'"members"\s*:', cmd))
                    call = {'path': m.group(2), 'ir': m.group(2).endswith('.json'),
                            'members': members, 'reused': False, 'warned': False}
                    uses[b['id']] = call
                    calls.append(call)
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in uses:
                c = b.get('content')
                c = c if isinstance(c, str) else json.dumps(c)
                call = uses[b['tool_use_id']]
                call['reused'] = 'extraction: reused' in c
                call['warned'] = 'draftsman: warning: extracted' in c
    return calls


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--round', required=True)
    ap.add_argument('--ir-dir', type=Path, required=True)
    ap.add_argument('--out', type=Path, help="instead of the round's scores directory")
    args = ap.parse_args()
    labelled = earlier_labels(args.round)
    fqn_of = {p.stem: resolver(json.loads(p.read_text())) for p in args.ir_dir.glob('*.json')}

    runs = []
    for meta_file in sorted(rounds.raw(args.round).glob('*.meta.json')):
        meta = json.loads(meta_file.read_text())
        transcript = meta_file.with_name(meta_file.name.replace('.meta.json', '.jsonl'))
        facts = transcript_facts(transcript)
        d = diagram(transcript)
        repo, focus = meta['repo'], meta['focus'] or '-'
        failed = d is None or bool(d.unparsed) or facts['is_error'] or meta['timed_out']
        row = {'run': meta['id'], 'task': meta['task'], 'repo': repo, 'focus': focus,
               'arm': meta['arm'], 'failed': failed, 'seconds': facts['seconds'],
               'cost_usd': facts['cost_usd'], 'turns': facts['turns'],
               'host_load_start': (meta.get('host_load') or [None])[0]}
        edges = d.edges if d else []
        resolved, unresolved, by_label = [], 0, 0
        for e in edges:
            src, tgt = e['source'], e['target']
            a, b = (sorted((src, tgt)) if not e['directed'] else (src, tgt))
            key = (repo, focus, a, e['kind'], b, str(e['directed']).lower())
            if key in labelled and '|' not in ''.join(labelled[key]):
                fa, fb = labelled[key]
                s, t = (fa, fb) if (a, b) == (src, tgt) else (fb, fa)
                by_label += 1
            else:
                s, t = fqn_of[repo](src), fqn_of[repo](tgt)
            if s and t:
                resolved.append((s, t, e['directed']))
            else:
                unresolved += 1
        row.update(edges=len(edges), edges_from_labels=by_label, edges_unresolved=unresolved)
        den = denominators(repo, focus)
        for level in ('top', 'drawn'):
            have = set()
            for s, t, directed in resolved:
                if level == 'top':
                    s, t = top(s), top(t)
                have.add((s, t))
                if not directed:
                    have.add((t, s))
            pairs = recall_pairs(den, level)
            for direction in (['-'] if focus == '-' else ['out', 'in']):
                for scope, allowed in (('declared', {'declared'}), ('all', {'declared', 'body_only'})):
                    want = [(s, t) for (dr, s, t), ev in pairs.items() if dr == direction and ev in allowed]
                    col = f'recall_{level}_{"all" if direction == "-" else direction}_{scope}'
                    row[col] = 'n/a' if not want else (0.0 if failed else sum(p in have for p in want) / len(want))
        if meta['arm'] == 'B':
            calls = draw_calls(transcript)
            row.update(draw_calls=len(calls), draw_from_source=sum(not c['ir'] for c in calls),
                       draw_reused=sum(c['reused'] for c in calls), draw_from_ir=sum(c['ir'] for c in calls),
                       started_on_subpath=bool(calls) and calls[0]['warned'],
                       drew_again_for_members=any(c['members'] and (c['ir'] or any(
                           e['path'] == c['path'] for e in calls[:i])) for i, c in enumerate(calls) if i))
        runs.append(row)

    out = args.out or rounds.scores(args.round)
    out.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in runs for k in r))
    with open(out / 'auto_runs.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(runs)

    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in runs:
        groups[(r['task'], r['repo'], '', r['arm'])].append(r)
        if r['task'] == 'T2':
            groups[('T2', 'all', '', r['arm'])].append(r)
            groups[('T2', r['repo'], r['focus'].rsplit('.', 1)[-1], r['arm'])].append(r)
    summary = []
    for (task, repo, cls, arm), rs in sorted(groups.items()):
        s = {'task': task, 'repo': repo, 'focus': cls, 'arm': arm, 'runs': len(rs),
             'failed': sum(r['failed'] for r in rs),
             'edges_unresolved': sum(r['edges_unresolved'] for r in rs),
             'edges': sum(r['edges'] for r in rs)}
        for col in [c for c in fields if c.startswith('recall_')]:
            vals = [r[col] for r in rs if r.get(col) not in (None, 'n/a')]
            if vals:
                s[col] = round(statistics.mean(vals), 4)
                s[col + '_min'] = round(min(vals), 4)
                s[col + '_median'] = round(statistics.median(vals), 4)
                s[col + '_max'] = round(max(vals), 4)
        for k in ('seconds', 'cost_usd', 'turns'):
            vals = [r[k] for r in rs if r[k] is not None]
            s[f'{k}_median'] = round(statistics.median(vals), 4)
            s[f'{k}_min'] = round(min(vals), 4)
            s[f'{k}_max'] = round(max(vals), 4)
        if arm == 'B':
            for k in ('draw_calls', 'draw_from_source', 'draw_reused', 'draw_from_ir'):
                s[k] = sum(r[k] for r in rs)
            s['started_on_subpath'] = sum(r['started_on_subpath'] for r in rs)
            s['drew_again_for_members'] = sum(r['drew_again_for_members'] for r in rs)
        summary.append(s)
    with open(out / 'auto_summary.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(dict.fromkeys(k for s in summary for k in s)))
        w.writeheader()
        w.writerows(summary)
    print(f'{len(runs)} runs, {sum(r["failed"] for r in runs)} failed; edges {sum(r["edges"] for r in runs)}, '
          f'from earlier labels {sum(r["edges_from_labels"] for r in runs)}, '
          f'unresolved {sum(r["edges_unresolved"] for r in runs)}')


if __name__ == '__main__':
    main()
