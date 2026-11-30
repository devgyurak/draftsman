"""bench/phases.py's rules (issue #6, hypothesis 1): which phase a turn takes, and that the
phases of a run add up to its duration."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "bench"))

import phases  # noqa: E402


def bash(cmd: str) -> dict:
    return {"type": "tool_use", "name": "Bash", "input": {"command": cmd}}


def test_shell_commands():
    assert phases.shell_phase("cd /home/bench/work 2>/dev/null && pwd; find / -name X.java") == "find_read"
    assert phases.shell_phase("cd src && F=a/B.java; wc -l $F") == "find_read"
    assert phases.shell_phase('f=$(find codec -name A.java); cat $f') == "find_read"
    assert phases.shell_phase('cd /w && R=$(pwd); grep -n X $R/a.java') == "find_read"
    assert phases.shell_phase("cat /tmp/report.txt | head -c 4000; grep -n X /tmp/report.txt") == "tmp"
    assert phases.shell_phase("mkdir -p /tmp/v") == "other"


def test_draftsman_calls():
    state = {"draws": 0, "warned": False, "last_draw": None}
    assert phases.tool_phase(bash("python3 scripts/draw.py work/handler --focus X"), state) == "draw"
    state["warned"] = True                      # the result carried the sub-path warning
    assert phases.tool_phase(bash("python3 scripts/draw.py work --focus X"), state) == "redraw_root"
    assert phases.tool_phase(bash("cat /tmp/draw_report.txt"), state) == "redraw_root"
    assert phases.tool_phase(bash("python3 scripts/draw.py /tmp/d/ir.json --members none"), state) == "redraw"
    assert phases.tool_phase({"type": "tool_use", "name": "Skill", "input": {}}, state) == "skill"
    assert phases.tool_phase({"type": "tool_use", "name": "Write", "input": {}}, state) == "other"


def test_phases_add_up_to_the_duration(tmp_path):
    def assistant(mid, ts, *blocks):
        return {"type": "assistant", "timestamp": ts,
                "message": {"id": mid, "content": list(blocks),
                            "usage": {"input_tokens": 1, "cache_read_input_tokens": 100,
                                      "cache_creation_input_tokens": 10}}}

    def result(tid, ts, text):
        return {"type": "user", "timestamp": ts,
                "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}

    events = [
        assistant("m1", "2026-01-01T00:00:01.000Z", {"type": "tool_use", "id": "t1", **bash("draw.py work/a")}),
        result("t1", "2026-01-01T00:00:02.000Z", "draftsman: warning: extracted work/a only"),
        assistant("m2", "2026-01-01T00:00:03.500Z", {"type": "tool_use", "id": "t2", **bash("draw.py work")}),
        result("t2", "2026-01-01T00:00:09.500Z", "classDiagram"),
        assistant("m3", "2026-01-01T00:00:12.000Z", {"type": "text", "text": "```mermaid\nclassDiagram\n```"}),
        {"type": "result", "duration_ms": 12500, "duration_api_ms": 6000, "num_turns": 3,
         "modelUsage": {"m": {"outputTokens": 300}}},
    ]
    path = tmp_path / "run.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events))
    r = phases.split(path)
    assert [t["phase"] for t in r["turns"]] == ["draw", "redraw_root", "answer"]
    assert r["subpath_first"] and r["draws"] == 2
    # the head before the first timestamp (0.5 s) goes to the first turn
    assert [round(t["model_s"], 3) for t in r["turns"]] == [1.5, 1.5, 2.5]
    assert [round(t["tool_s"], 3) for t in r["turns"]] == [1.0, 6.0, 0.0]
    assert round(sum(t["output"] for t in r["turns"])) == 300
