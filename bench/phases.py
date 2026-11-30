"""Split each run's time, turns and tokens into phases (issue #6, hypothesis 1).

    uv run python bench/phases.py [--round v3-haiku-0.4.1]

writes, in the round's scores directory (rounds.py), next to the files score.py writes,
  phases_runs.csv     one row per run and phase
  phases_summary.csv  per task, repository and arm (T2 also over all three repositories)
and prints the summary and the turns no rule classified.

Time. Every event of a transcript's main thread with a `timestamp` closes the interval
since the event before it (sorted by timestamp, stream order kept between equal ones):
  - an assistant block (thinking, text, tool_use) closes model time: the request, the
    wait for the first token and the generation, and Claude Code's own work between a
    tool's result and the next request;
  - a user event (a tool's result, or the text Claude Code adds with it, such as a
    skill's instructions) closes tool time, charged to the turn whose tool it answers.
The result's `duration_ms` is longer than the span of the timestamps by about the first
request's time to first token; that head goes to the first turn as model time, so the
phases add up to `duration_ms`. Subagent events (`parent_tool_use_id`) are inside the
tool time of the call that started them.

Turns. A turn is one request: the assistant events with one `message.id`. It takes the
phase of its tool calls, the first rule that matches any of them, in this order:
  redraw_root  a draftsman call (`draw.py`, `extract.py`) after a result that carried
               draftsman's warning that only part of the project was extracted
  redraw       any other draftsman call after the run's first
  draw         the run's first draftsman call
  skill        the Skill tool, or reading a SKILL.md
  find_read    Read, Glob, Grep, or a shell command whose first command, past `cd`
               and variable assignments (the command of `f=$(cmd ...)` counts), is one
               of READ_ONLY; a command that reads only files
               under /tmp (draftsman's report or output) takes the phase of the run's
               last draftsman call instead
  answer       a turn with no tool call whose text holds a ```mermaid block
  other        anything else: counted and printed, not hidden
Tool time is charged to the phase of the turn that called the tool, so a draftsman
call's own run time is the tool time of draw, redraw and redraw_root.

Tokens. A turn's input is exact: `input_tokens + cache_read_input_tokens +
cache_creation_input_tokens` of its request. Its output is not in the transcript (each
block repeats the count at the start of the stream), so it is estimated: thinking from
the last `thinking_tokens` event before each thinking block, the rest at 0.48 tokens per
character of text and tool input (measured on v3-haiku-0.4.1), then scaled so that a
run's turns add up to the result's `outputTokens`. Cost per phase prices the tokens at
the per-token prices fitted by least squares to the `modelUsage` and `total_cost_usd`
of every run that used one model (printed, with the largest residual); a run whose
subagent ran on another model (arm C's explorer) is left out of the fit, and its turns
are priced at the fitted prices, its subagent's cost left out.

Summary. Times, turns and cost are medians over the runs of a group, a run without the
phase counting 0 (`runs` says how many have it), and means, which add up to the mean
duration. Tokens per turn are medians over the group's turns in that phase.
"""

import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import rounds

PHASES = ['skill', 'find_read', 'draw', 'redraw_root', 'redraw', 'answer', 'other']
PRIORITY = ['redraw_root', 'redraw', 'draw', 'skill', 'find_read', 'other']
READ_ONLY = {'find', 'ls', 'grep', 'egrep', 'rg', 'cat', 'head', 'tail', 'sed', 'awk', 'wc', 'for',
             'echo', 'diff', 'tree', 'file', 'stat', 'sort', 'printf', 'xargs', 'test', 'pwd'}
DRAFTSMAN = re.compile(r'\b(draw|extract)\.py\b')
WARNING = 'draftsman: warning: extracted'
CHARS_TO_TOKENS = 0.48
TOKEN_KINDS = ['inputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'outputTokens']


def _ts(s: str) -> float:
    return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()


def shell_phase(cmd: str) -> str:
    """find_read, tmp (reads only draftsman's files under /tmp) or other."""
    segments = [s.strip() for s in re.split(r'&&|\|\||[;|\n]', cmd) if s.strip()]
    # `f=$(find ...)` runs the command in the parentheses
    segments = [re.sub(r'^\w+=\$\(\s*', '', s) for s in segments]
    words = [re.split(r'[\s)]', s)[0] for s in segments if s and not s.startswith('cd ')
             and not re.fullmatch(r'\w+=\S*', s)]
    first = words[0] if words else 'cd'
    if first not in READ_ONLY | {'cd'}:
        return 'other'
    paths = [p for p in re.findall(r'(?<![\w.-])(/[\w./*-]+|\.{1,2}/[\w./*-]*)', cmd) if p != '/dev/null']
    if paths and all(p.startswith('/tmp/') for p in paths):
        return 'tmp'
    return 'find_read'


def tool_phase(block: dict, state: dict) -> str:
    """The phase of one tool call; state carries the run's draftsman calls so far."""
    name, inp = block.get('name'), block.get('input') or {}
    if name == 'Bash':
        cmd = inp.get('command', '')
        if DRAFTSMAN.search(cmd):
            if not state['draws']:
                phase = 'draw'
            elif state['warned']:
                phase = 'redraw_root'
            else:
                phase = 'redraw'
            state['draws'] += 1
            state['warned'] = False
            state['last_draw'] = phase
            return phase
        kind = shell_phase(cmd)
        if kind == 'tmp':
            return state['last_draw'] or 'find_read'
        if re.search(r'SKILL\.md', cmd) and kind == 'find_read':
            return 'skill'
        return kind
    if name == 'Skill':
        return 'skill'
    if name == 'Read':
        return 'skill' if inp.get('file_path', '').endswith('SKILL.md') else 'find_read'
    if name in ('Glob', 'Grep'):
        return 'find_read'
    return 'other'


def split(path: Path) -> dict:
    events = []
    for i, line in enumerate(open(path)):
        try:
            events.append((i, json.loads(line)))
        except ValueError:
            continue
    result = next(e for _, e in reversed(events) if e.get('type') == 'result')
    # the main thread's model (a subagent may have run on another)
    main = next((e['message'].get('model') for _, e in events if e.get('type') == 'assistant'
                 and not e.get('parent_tool_use_id') and e['message'].get('model')), None)
    usage = result['modelUsage'].get(main) or next(iter(result['modelUsage'].values()))

    turns: dict[str, dict] = {}          # message id -> turn
    order: list[str] = []
    tool_turn: dict[str, str] = {}       # tool_use_id -> message id
    state = {'draws': 0, 'warned': False, 'last_draw': None}
    thinking = 0
    timeline = []                        # (ts, index, kind, message id)
    warned_first = None
    for i, e in events:
        if e.get('subtype') == 'thinking_tokens' and not e.get('parent_tool_use_id'):
            thinking = e.get('estimated_tokens', 0)
            continue
        if e.get('parent_tool_use_id') or e.get('type') not in ('assistant', 'user') or not e.get('timestamp'):
            continue
        msg = e['message']
        content = msg.get('content') if isinstance(msg.get('content'), list) else []
        if e['type'] == 'assistant':
            mid = msg['id']
            if mid not in turns:
                u = msg.get('usage') or {}
                turns[mid] = {'input': {k: u.get(k, 0) for k in
                                        ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')},
                              'phases': [], 'text': '', 'think_est': 0, 'chars': 0, 'model_s': 0.0, 'tool_s': 0.0}
                order.append(mid)
            t = turns[mid]
            for b in content:
                if b.get('type') == 'thinking':
                    t['think_est'] += thinking
                    thinking = 0
                elif b.get('type') == 'text':
                    t['text'] += b['text']
                    t['chars'] += len(b['text'])
                elif b.get('type') == 'tool_use':
                    t['chars'] += len(json.dumps(b.get('input')))
                    t['phases'].append(tool_phase(b, state))
                    tool_turn[b['id']] = mid
            timeline.append((_ts(e['timestamp']), i, 'model', mid))
        else:
            mid = None
            for b in content:
                if isinstance(b, dict) and b.get('type') == 'tool_result':
                    mid = tool_turn.get(b.get('tool_use_id'), mid)
                    c = b.get('content')
                    c = c if isinstance(c, str) else json.dumps(c)
                    if WARNING in c:
                        state['warned'] = True
                        if warned_first is None:
                            warned_first = state['draws'] == 1
            timeline.append((_ts(e['timestamp']), i, 'tool', mid))

    timeline.sort()
    duration = result['duration_ms'] / 1000
    prev = timeline[-1][0] - duration
    last_mid = order[0]
    for ts, _, kind, mid in timeline:
        dt = max(ts - prev, 0.0)
        prev = max(prev, ts)
        mid = mid or last_mid            # text Claude Code adds goes with the tool before it
        turns[mid]['model_s' if kind == 'model' else 'tool_s'] += dt
        last_mid = mid

    est = {m: t['think_est'] + CHARS_TO_TOKENS * t['chars'] for m, t in turns.items()}
    scale = usage['outputTokens'] / (sum(est.values()) or 1)
    for m, t in turns.items():
        t['output'] = est[m] * scale
        if t['phases']:
            t['phase'] = min(t['phases'], key=PRIORITY.index)
        else:
            t['phase'] = 'answer' if '```mermaid' in t['text'] else 'other'
    return {'turns': [turns[m] for m in order], 'result': result, 'usage': usage,
            'subpath_first': bool(warned_first), 'draws': state['draws']}


def fit_prices(runs: list[dict]) -> tuple[list[float], float]:
    """Per-token prices for TOKEN_KINDS by least squares (normal equations)."""
    xs = [[r['usage'][k] for k in TOKEN_KINDS] for r in runs]
    ys = [r['result']['total_cost_usd'] for r in runs]
    n = len(TOKEN_KINDS)
    a = [[sum(x[i] * x[j] for x in xs) for j in range(n)] + [sum(x[i] * y for x, y in zip(xs, ys))]
         for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(a[r][c]))
        a[c], a[p] = a[p], a[c]
        for r in range(n):
            if r != c:
                f = a[r][c] / a[c][c]
                a[r] = [v - f * w for v, w in zip(a[r], a[c])]
    prices = [a[i][n] / a[i][i] for i in range(n)]
    worst = max(abs(sum(p * v for p, v in zip(prices, x)) - y) for x, y in zip(xs, ys))
    return prices, worst


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--round', default='v3-haiku-0.4.1')
    args = ap.parse_args()

    runs = []
    for meta_file in sorted(rounds.raw(args.round).glob('*.meta.json')):
        meta = json.loads(meta_file.read_text())
        r = split(meta_file.with_name(meta_file.name.replace('.meta.json', '.jsonl')))
        r['meta'] = meta
        runs.append(r)
    prices, worst = fit_prices([r for r in runs if len(r['result']['modelUsage']) == 1])
    p_in, p_read, p_write, p_out = prices

    rows, others = [], []
    for r in runs:
        m = r['meta']
        per: dict[str, dict] = {p: {'turns': 0, 'model_s': 0.0, 'tool_s': 0.0, 'input_tokens': 0,
                                    'output_tokens': 0.0, 'cost_usd': 0.0} for p in PHASES}
        for t in r['turns']:
            x = per[t['phase']]
            i = t['input']
            x['turns'] += 1
            x['model_s'] += t['model_s']
            x['tool_s'] += t['tool_s']
            x['input_tokens'] += sum(i.values())
            x['output_tokens'] += t['output']
            x['cost_usd'] += (p_in * i['input_tokens'] + p_read * i['cache_read_input_tokens']
                              + p_write * i['cache_creation_input_tokens'] + p_out * t['output'])
            x.setdefault('turn_tokens', []).append((sum(i.values()), t['output']))
            if t['phase'] == 'other':
                others.append((m['id'], t['phases'], t['text'][:80]))
        for phase, x in per.items():
            rows.append({'run': m['id'], 'task': m['task'], 'repo': m['repo'], 'arm': m['arm'], 'phase': phase,
                         'subpath_first': r['subpath_first'], 'draws': r['draws'],
                         'duration_s': r['result']['duration_ms'] / 1000,
                         'api_s': r['result']['duration_api_ms'] / 1000,
                         'num_turns': r['result']['num_turns'], 'cost_run_usd': r['result']['total_cost_usd'],
                         **{k: round(v, 6) if isinstance(v, float) else v for k, v in x.items()
                            if k != 'turn_tokens'},
                         '_turn_tokens': x.get('turn_tokens', [])})

    out = rounds.scores(args.round)
    fields = [k for k in rows[0] if not k.startswith('_')]
    with open(out / 'phases_runs.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)

    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row['task'], row['repo'], row['arm'], row['phase'])].append(row)
        if row['task'] == 'T2':
            groups[('T2', 'all', row['arm'], row['phase'])].append(row)
        if row['task'] == 'T2' and row['repo'] == 'netty' and row['arm'] == 'B':
            sub = 'netty:subpath' if row['subpath_first'] else 'netty:root'
            groups[('T2', sub, row['arm'], row['phase'])].append(row)
    summary = []
    for (task, repo, arm, phase), rs in sorted(groups.items(), key=lambda kv: (*kv[0][:3], PHASES.index(kv[0][3]))):
        tt = [x for r in rs for x in r['_turn_tokens']]
        s = {'task': task, 'repo': repo, 'arm': arm, 'phase': phase, 'runs': len(rs),
             'runs_with_phase': sum(r['turns'] > 0 for r in rs)}
        for k in ('model_s', 'tool_s', 'turns', 'cost_usd'):
            vals = [r[k] for r in rs]
            s[f'{k}_median'] = round(statistics.median(vals), 4)
            s[f'{k}_mean'] = round(statistics.mean(vals), 4)
        s['input_tokens_per_turn_median'] = round(statistics.median([a for a, _ in tt])) if tt else ''
        s['output_tokens_per_turn_median'] = round(statistics.median([b for _, b in tt])) if tt else ''
        s['duration_s_median'] = round(statistics.median(r['duration_s'] for r in rs), 3)
        s['duration_s_mean'] = round(statistics.mean(r['duration_s'] for r in rs), 3)
        s['api_s_mean'] = round(statistics.mean(r['api_s'] for r in rs), 3)
        s['cost_run_usd_median'] = round(statistics.median(r['cost_run_usd'] for r in rs), 4)
        summary.append(s)
    with open(out / 'phases_summary.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)

    print(f'{len(runs)} runs; prices per million tokens: input {p_in * 1e6:.3f}, cache read {p_read * 1e6:.3f}, '
          f'cache write {p_write * 1e6:.3f}, output {p_out * 1e6:.3f}; largest residual ${worst:.6f}')
    print(f'{"task":4} {"repo":18} {"arm":3} {"phase":11} {"runs":>4} {"model_s":>8} {"tool_s":>7} {"turns":>5} '
          f'{"in/turn":>8} {"out/turn":>8} {"model_mean":>10} {"tool_mean":>9} {"cost_mean":>9}')
    for s in summary:
        if s['runs_with_phase'] == 0:
            continue
        print(f'{s["task"]:4} {s["repo"]:18} {s["arm"]:3} {s["phase"]:11} {s["runs_with_phase"]:>2}/{s["runs"]:<2}'
              f'{s["model_s_median"]:>8.2f} {s["tool_s_median"]:>7.2f} {s["turns_median"]:>5} '
              f'{s["input_tokens_per_turn_median"]:>8} {s["output_tokens_per_turn_median"]:>8} '
              f'{s["model_s_mean"]:>10.2f} {s["tool_s_mean"]:>9.2f} {s["cost_usd_mean"]:>9.5f}')
    print(f'{len(others)} turns classified as other')
    for rid, phases, text in others:
        print(f'  {rid}: tool phases {phases or "-"}; text {text!r}')


if __name__ == '__main__':
    main()
