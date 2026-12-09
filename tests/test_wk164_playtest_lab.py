"""WK164 Playtest Lab — focused tests (Agent 12, sprint wk164_playtest_lab r1).

Covers the handoff's five required cases:
  (a) a 2-sim-min smoke session (subprocess, env-pinned) produces a parseable
      timeline with >= 1 minute row + events;
  (b) a synthetic timeline with seeded stalls is flagged by EVERY detector class;
  (c) the scalar-only event copier survives poisoned payloads (live object refs,
      circular lists, NaN, non-string keys) without losing the timeline — and the
      bus-swallows-subscriber-exceptions failure mode is demonstrated explicitly;
  (d) the script scheduler fires at the right sim_ms, exactly once, in order,
      and the executor writes command rows;
  (e) --fingerprint is identical across two subprocess runs of the same seed.

Run (PowerShell, repo root):
    .venv\\Scripts\\python.exe -m pytest tests/test_wk164_playtest_lab.py -q
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from tools import playtest_report as pr  # noqa: E402  (stdlib-only module)
from tools import playtest_session as ps  # noqa: E402  (game imports are lazy)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _run_child_session(tmp_path, seed: int, minutes: float, script: str,
                       fingerprint: bool = False, name: str = "timeline.jsonl"):
    out = str(tmp_path / name)
    argv = [sys.executable, "-m", "tools.playtest_session", "--child",
            "--seed", str(seed), "--minutes", str(minutes),
            "--out", out, "--script", script]
    if fingerprint:
        argv.append("--fingerprint")
    proc = subprocess.run(argv, capture_output=True, text=True,
                          env=ps.make_child_env(seed), cwd=_REPO_ROOT, timeout=900)
    summary = None
    for line in proc.stdout.splitlines():
        if line.startswith(ps.SUMMARY_MARKER):
            summary = json.loads(line[len(ps.SUMMARY_MARKER):])
    assert summary is not None, (
        f"no {ps.SUMMARY_MARKER} marker.\nrc={proc.returncode}\n"
        f"stdout(tail)={proc.stdout[-1500:]}\nstderr(tail)={proc.stderr[-1500:]}"
    )
    assert proc.returncode == 0, (
        f"child exited {proc.returncode}.\nstderr(tail)={proc.stderr[-1500:]}"
    )
    return out, summary


def _parse_jsonl(path: str) -> list[dict]:
    records = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))  # raises on an unparseable line
    return records


# ---------------------------------------------------------------------------
# (a) smoke session
# ---------------------------------------------------------------------------

def test_smoke_session_produces_parseable_timeline(tmp_path):
    out, summary = _run_child_session(tmp_path, seed=3, minutes=2.0,
                                      script="passive_baseline")
    assert summary["status"] == "ok"
    assert summary["tap_errors"] == 0
    assert summary["commands_ok"] == 0 and summary["commands_failed"] == 0

    records = _parse_jsonl(out)
    kinds = {r.get("kind") for r in records}
    assert "session" in kinds and "minute" in kinds and "session_end" in kinds
    minute_rows = [r for r in records if r.get("kind") == "minute"]
    events = [r for r in records if r.get("kind") == "event"]
    assert len(minute_rows) >= 1, "expected at least one per-minute telemetry row"
    assert len(events) >= 1, "expected at least one bus event in the timeline"
    assert summary["minute_rows"] == len(minute_rows)
    # Every record is stamped.
    for r in records:
        assert "sim_ms" in r and "tick" in r
    # Minute rows carry the wk127-standard per-hero movement fields.
    for m in minute_rows:
        for key in ("gold", "enemies_alive", "seen_tiles", "heroes", "tx_new",
                    "chains", "quests", "affordable_verbs"):
            assert key in m, f"minute row missing {key!r}"


# ---------------------------------------------------------------------------
# (b) seeded-stall fixture hits every detector class
# ---------------------------------------------------------------------------

def _hero_row(hid="h1", name="Aldric", state="IDLE", intent="",
              idle_share=0.1, idle_near=0.0, disp=5.0):
    return {
        "id": hid, "name": name, "class": "warrior", "x": 100.0, "y": 100.0,
        "hp": 50, "max_hp": 50, "level": 2, "gold": 10, "state": state,
        "intent": intent, "action": None, "disp_tiles": disp,
        "idle_share": idle_share, "idle_near_anchor_share": idle_near,
        "state_toggles": 1, "dist_castle_tiles": 4.0,
    }


def _build_stall_fixture(path: str) -> None:
    lines = []

    def rec(obj):
        lines.append(json.dumps(obj))

    rec({"kind": "session", "sim_ms": 0, "tick": 0, "seed": 1, "script": "fixture",
         "minutes_planned": 13, "playtest_start": False, "difficulty": "normal"})
    # Noise-only events early (keeps minutes 1-5 "dead air"), decline spam late.
    for i in range(5):
        rec({"kind": "event", "sim_ms": i * 60_000 + 1000, "tick": 1,
             "type": "hud_message", "text": "ambient chatter"})
    for i in range(2):
        rec({"kind": "event", "sim_ms": 660_000 + i * 1000, "tick": 2,
             "type": "quest_declined", "quest_id": 90 + i, "giver_id": "g1", "reward": 0})
    rec({"kind": "event", "sim_ms": 663_000, "tick": 2, "type": "quest_declined",
         "quest_id": 93, "giver_id": "g1", "reward": 60})

    for minute in range(1, 14):
        sim_ms = minute * 60_000
        heroes = [_hero_row()]
        if minute == 3:   # idle-near-anchor stall (wk127 > 0.5)
            heroes = [_hero_row(idle_near=0.8, idle_share=0.9)]
        if minute in (4, 5):   # zero displacement 2 consecutive minutes, not REST/SHOP
            heroes = [_hero_row(disp=0.0, state="IDLE")]
        if minute == 6:   # convergence: 3 heroes pursuing, 1 active chain
            heroes = [
                _hero_row("h1", "Aldric", intent="pursuing_quest_chain"),
                _hero_row("h2", "Brina", intent="pursuing_quest_chain"),
                _hero_row("h3", "Cora", intent="pursuing_quest_chain"),
            ]
        chains = []
        if minute <= 8:   # chain stuck in one phase since t=0 with assigned hero alive
            chains = [{"id": 1, "type": "blackbanners_toll", "status": "active",
                       "phase_id": "travel", "phase_index": 1,
                       "assigned_hero_id": "h1", "offered_at_ms": 0,
                       "phase_started_ms": 0}]
        quests = [
            {"id": 5, "type": "raid_lair", "is_open": True, "accepted_by": None,
             "progress": 0, "count": 1, "reward": 140, "created_ms": 0},
            {"id": 6, "type": "find_poi", "is_open": False, "accepted_by": "h1",
             "progress": 0, "count": 1, "reward": 60, "created_ms": 0},
        ]
        bounties = []
        if minute == 7:   # zero-responder bounty older than 5 min
            bounties = [{"id": 9, "type": "explore", "reward": 60,
                         "age_s": 400.0, "responders": 0}]
        rec({
            "kind": "minute", "minute": minute, "partial": False,
            "sim_ms": sim_ms, "tick": minute * 3600,
            "gold": 1000, "gold_delta": 0, "tx_count": 0, "tx_new": [],
            "total_spent_by_heroes": 0, "total_tax_collected": 0,
            "wave_number": 1, "enemies_alive": 2, "enemies_near_castle": 0,
            "enemy_types": {"goblin": 2}, "seen_tiles": 500, "visible_tiles": 100,
            "pois_discovered": 0, "pois_total": 3, "lairs": [],
            "bounties": bounties, "quests": quests, "chains": chains,
            "chains_completed": 0, "chains_failed": 0,
            "quest_givers": 1, "quest_givers_open": 1, "buildings": 10,
            "heroes_alive": len(heroes), "heroes": heroes,
            "affordable_verbs": ["hire", "bounty"],
        })
    rec({"kind": "session_end", "sim_ms": 13 * 60_000, "tick": 13 * 3600,
         "reason": "completed", "tap_errors": 0, "minutes_completed": 13})
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def test_detectors_flag_every_seeded_stall_class(tmp_path):
    tl_path = str(tmp_path / "timeline.jsonl")
    _build_stall_fixture(tl_path)
    report = pr.generate_report(tl_path, str(tmp_path))
    kinds = {a["kind"] for a in report["anomalies"]}
    expected = {
        "chain_phase_stall",       # audit P0-1 class: phase never completes
        "quest_offer_stall",
        "quest_dangling",          # audit P1-9: accepted quest dangling
        "hero_idle_stall",         # wk127 idle-near-anchor threshold
        "hero_no_displacement",
        "bounty_zero_responders",
        "economy_flatline",
        "dead_air",
        "zombie_decline_spam",     # audit P1-4: decline-cooldown spam
        "chain_convergence",       # audit P1-5: hero hijack onto one chain
    }
    missing = expected - kinds
    assert not missing, f"detectors missed: {sorted(missing)}; got {sorted(kinds)}"
    # Every anomaly must cite its raw JSONL evidence line.
    for a in report["anomalies"]:
        assert a["evidence"]["line"] >= 1
        assert a["evidence"]["raw"], f"anomaly {a['kind']} lacks raw evidence"
        assert a["sim_mm_ss"].count(":") == 1
    # Artifacts exist and the md cites lines.
    md = open(os.path.join(str(tmp_path), "report.md"), encoding="utf-8").read()
    assert "chain_phase_stall" in md and "JSONL line" in md


def test_clean_fixture_produces_no_false_stalls(tmp_path):
    """A healthy short timeline must not trip any detector (no false positives)."""
    lines = [json.dumps({"kind": "session", "sim_ms": 0, "tick": 0, "seed": 2,
                         "script": "passive_baseline", "minutes_planned": 3})]
    for minute in range(1, 4):
        sim_ms = minute * 60_000
        lines.append(json.dumps({"kind": "event", "sim_ms": sim_ms - 30_000,
                                 "tick": 1, "type": "enemy_killed", "enemy_type": "goblin"}))
        lines.append(json.dumps({
            "kind": "minute", "minute": minute, "partial": False, "sim_ms": sim_ms,
            "tick": minute * 3600, "gold": 2000 + minute, "gold_delta": 1,
            "tx_count": 0, "tx_new": [], "total_spent_by_heroes": 0,
            "total_tax_collected": 0, "wave_number": 1, "enemies_alive": 1,
            "enemies_near_castle": 0, "enemy_types": {}, "seen_tiles": 400,
            "visible_tiles": 80, "pois_discovered": 0, "pois_total": 3,
            "lairs": [], "bounties": [], "quests": [], "chains": [],
            "chains_completed": 0, "chains_failed": 0, "quest_givers": 0,
            "quest_givers_open": 0, "buildings": 8, "heroes_alive": 1,
            "heroes": [_hero_row(disp=3.0, idle_share=0.2, idle_near=0.1)],
            "affordable_verbs": ["hire"],
        }))
    tl_path = str(tmp_path / "timeline.jsonl")
    with open(tl_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    report = pr.generate_report(tl_path, str(tmp_path))
    assert report["anomalies"] == [], f"false positives: {report['anomalies']}"


# ---------------------------------------------------------------------------
# (c) poisoned payloads + the bus-swallow failure mode
# ---------------------------------------------------------------------------

class _LiveRef:
    """Stands in for a live sim object accidentally carried by an event."""

    def __repr__(self):  # pragma: no cover - must never be called by the tap
        raise RuntimeError("repr() on a live ref — the tap must not do this")


def test_tap_survives_poisoned_event_payloads(tmp_path):
    out = str(tmp_path / "poison.jsonl")
    writer = ps.JsonlWriter(out)
    tap = ps.TimelineTap(writer, lambda: 1234, lambda: 7)

    circular = []
    circular.append(circular)
    poisoned = [
        {"type": "hero_entered_building", "hero": _LiveRef(), "building": _LiveRef()},
        {"type": "weird", 42: "non-string-key", "nan": float("nan"), "inf": float("inf")},
        {"type": "deep", "nest": {"a": {"b": {"c": {"d": _LiveRef()}}}}},
        {"type": "circular", "payload": circular},
        {"type": "huge", "items": list(range(500)), "text": "x" * 5000},
        "not-even-a-dict",
    ]
    for event in poisoned:
        tap(event)  # must never raise (the bus would silently swallow it)
    writer.close()

    assert tap.tap_errors == 0, "sanitizer must handle poisoned payloads itself"
    assert tap.events == len(poisoned)
    records = _parse_jsonl(out)  # every line must be valid JSON
    assert len(records) == len(poisoned)
    blob = json.dumps(records)
    assert "_LiveRef" in blob and "<ref:_LiveRef>" in blob, "refs must be scrubbed to markers"
    assert all(r["sim_ms"] == 1234 and r["tick"] == 7 for r in records)


def test_bus_swallows_broken_subscribers_hence_fail_loud_contract(tmp_path):
    """Demonstrates pitfall 10: a buggy subscriber vanishes silently — which is
    exactly why the session exits non-zero when tap_errors > 0."""
    from game.events import EventBus

    bus = EventBus()
    calls = []

    def broken(_event):
        raise RuntimeError("buggy tap")

    out = str(tmp_path / "bus.jsonl")
    writer = ps.JsonlWriter(out)
    tap = ps.TimelineTap(writer, lambda: 1, lambda: 1)
    bus.subscribe("*", broken)
    bus.subscribe("*", tap)
    bus.subscribe("*", lambda e: calls.append(e))
    bus.emit({"type": "hero_died", "hero_id": "h9"})
    bus.flush()  # must NOT raise: the bus sandboxes subscriber exceptions
    writer.close()

    assert len(calls) == 1, "later subscribers still ran — the failure was silent"
    assert tap.events == 1, "our tap recorded the event despite the broken peer"
    # The session-level contract: any internal tap failure is loud (exit 3 path).
    assert tap.tap_errors == 0


# ---------------------------------------------------------------------------
# (d) scheduler timing + executor command rows
# ---------------------------------------------------------------------------

def test_scheduler_fires_at_exact_sim_ms_once_in_order():
    sched = ps.ScriptScheduler([
        {"at_sim_min": 0.5, "verb": "hire", "args": {}},
        {"at_sim_min": 0.0, "verb": "gold", "args": {"amount": 10}},
        {"at_sim_min": 1.0, "verb": "bounty", "args": {}},
    ])
    assert [c["verb"] for c in sched.due(0)] == ["gold"], "t=0 command fires immediately"
    assert sched.due(29_999) == []
    fired = sched.due(30_000)
    assert [c["verb"] for c in fired] == ["hire"] and fired[0]["at_ms"] == 30_000
    assert sched.due(30_000) == [], "a command fires exactly once"
    assert [c["verb"] for c in sched.due(10_000_000)] == ["bounty"]
    assert sched.remaining == 0


def test_executor_writes_command_rows(tmp_path):
    out = str(tmp_path / "cmd.jsonl")
    writer = ps.JsonlWriter(out)
    economy = SimpleNamespace(player_gold=100, transaction_log=[])
    engine = SimpleNamespace(economy=economy)
    executor = ps.CommandExecutor(engine, writer, lambda: 5000, lambda: 300)
    executor.execute({"verb": "gold", "at_sim_min": 0.0, "args": {"amount": 50}})
    writer.close()

    assert economy.player_gold == 150
    assert economy.transaction_log == [{"type": "playtest_gold_injection", "amount": 50}]
    records = _parse_jsonl(out)
    assert len(records) == 1
    row = records[0]
    assert row["kind"] == "command" and row["verb"] == "gold"
    assert row["result"] == "ok" and row["sim_ms"] == 5000 and row["tick"] == 300
    assert executor.ok == 1 and executor.failed == 0


# ---------------------------------------------------------------------------
# (e) fingerprint determinism across subprocesses
# ---------------------------------------------------------------------------

def test_fingerprint_identical_across_subprocess_runs(tmp_path):
    _out_a, sum_a = _run_child_session(tmp_path, seed=11, minutes=1.0,
                                       script="passive_baseline",
                                       fingerprint=True, name="a.jsonl")
    _out_b, sum_b = _run_child_session(tmp_path, seed=11, minutes=1.0,
                                       script="passive_baseline",
                                       fingerprint=True, name="b.jsonl")
    assert sum_a["fingerprint"], "fingerprint must be computed when --fingerprint is set"
    assert sum_a["fingerprint"] == sum_b["fingerprint"], (
        "same-seed subprocess runs must be byte-identical (WK67 tuple digest)"
    )
    for key in ("ticks", "events", "hero_deaths", "final_gold",
                "explored_seen_tiles", "minutes_completed", "end_reason"):
        assert sum_a[key] == sum_b[key], f"summary field {key!r} diverged"


# ---------------------------------------------------------------------------
# behavior_delta diff plumbing (roadmap QA item 7)
# ---------------------------------------------------------------------------

def test_behavior_delta_diff_zero_for_identical_reports(tmp_path):
    tl_path = str(tmp_path / "timeline.jsonl")
    _build_stall_fixture(tl_path)
    report_a = pr.generate_report(tl_path, str(tmp_path / "a"))
    report_b = pr.generate_report(tl_path, str(tmp_path / "b"),
                                  baseline_path=str(tmp_path / "a" / "report.json"))
    diff = report_b["behavior_delta_vs_baseline"]
    assert diff["all_zero"] is True
    assert all(v == 0 for v in diff["diffs"].values())
    assert report_a["behavior_delta"] == report_b["behavior_delta"]
