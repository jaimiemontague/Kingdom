"""WK164 Playtest Lab — timeline JSONL -> judge artifact compiler (Agent 12).

Pure files-in/files-out (stdlib only; NO game imports — safe to run anywhere,
including the matrix parent process). Consumes timelines produced by
``tools/playtest_session.py`` and emits, per seed, ``report.json`` +
``report.md`` (the ONE artifact an AI judge reads, with [mm:ss] sim-timestamps
and every anomaly citing its raw JSONL line), plus a seed-matrix roll-up
``matrix_report.{json,md}``.

Usage (PowerShell, repo root):

    # One timeline -> report.json + report.md next to it:
    .venv\\Scripts\\python.exe tools\\playtest_report.py --in .cursor\\plans\\evidence\\wk164_playtest\\s3\\timeline.jsonl

    # A whole matrix directory (seed_*/timeline.jsonl) + roll-up:
    .venv\\Scripts\\python.exe tools\\playtest_report.py --dir .cursor\\plans\\evidence\\wk164_playtest\\matrix_quest

    # behavior_delta diff vs a baseline report (roadmap QA item 7):
    .venv\\Scripts\\python.exe tools\\playtest_report.py --in run_b\\timeline.jsonl --baseline run_a\\report.json

Stall/anomaly detectors (each cites its raw JSONL evidence line):
    chain_phase_stall      chain in one phase > 6 sim-min, assigned hero alive
    quest_offer_stall      open quest > 8 sim-min with living heroes, no accept
    quest_dangling         accepted quest unresolved > 8 sim-min (audit P1-9)
    hero_idle_stall        idle-near-anchor > 50% of a minute (wk127 threshold)
    hero_no_displacement   ~zero net movement 2 consecutive min outside REST/SHOP
    bounty_zero_responders unclaimed bounty > 5 min with zero responders
    economy_flatline       5+ min with no treasury faucet signal
    dead_air               5+ min with zero events above hud_message noise
    zombie_decline_spam    reward-0 / repeated declines on one giver (audit P1-4)
    chain_convergence      3+ heroes pursuing chains with 1 active chain (P1-5)
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections import Counter, defaultdict

CHAIN_PHASE_STALL_MIN = 6.0
QUEST_OFFER_STALL_MIN = 8.0
QUEST_DANGLING_MIN = 8.0
IDLE_NEAR_ANCHOR_SHARE = 0.5
NO_DISPLACEMENT_TILES = 0.25
BOUNTY_STALL_MIN = 5.0
FLATLINE_MIN = 5
DEAD_AIR_MIN = 5
CONVERGENCE_HEROES = 3

NOISE_EVENT_TYPES = {"hud_message", "__tap_error__"}
FAUCET_EVENT_TYPES = {"bounty_claimed", "quest_completed", "enemy_killed", "lair_cleared"}
HIGHLIGHT_EVENT_TYPES = {
    "wave_incoming", "wave_cleared",
    "boss_encounter_started", "boss_phase_changed", "boss_defeated", "elite_spawned",
    "hero_died", "hero_hired", "hero_level_up",
    "building_destroyed", "castle_destroyed", "lair_cleared", "poi_discovered",
    "bounty_placed", "bounty_claimed",
    "quest_offered", "quest_started", "quest_declined", "quest_completed", "quest_failed",
    "quest_chain_offered", "quest_chain_accepted", "quest_chain_phase_started",
    "quest_chain_phase_completed", "quest_chain_completed", "quest_chain_failed",
}
MAX_HIGHLIGHTS = 400
MAX_HUD_PER_MINUTE = 3

# transaction-log type -> treasury effect ("sink" debits, "faucet" credits,
# None = no direct treasury effect). Tax deposits are NOT in the log; they are
# derived as the residual faucet (harness inventory, Observability section).
TX_TREASURY = {
    "building_purchase": ("sink", "cost"),
    "hero_hire": ("sink", "cost"),
    "bounty_placed": ("sink", "amount"),
    "quest_funded": ("sink", "amount"),
    "playtest_gold_injection": ("faucet", "amount"),
    "playtest_build_refund": ("faucet", "amount"),
    "hero_purchase": (None, "price"),
    "bounty_claimed": (None, "amount"),
}


def mmss(sim_ms) -> str:
    try:
        s = max(0, int(sim_ms)) // 1000
    except (TypeError, ValueError):
        s = 0
    return "%02d:%02d" % (s // 60, s % 60)


def _median(values):
    vals = [v for v in values if v is not None]
    return round(statistics.median(vals), 1) if vals else None


def _ms_or(value, default):
    """int(value) treating None/garbage as default — 0 is a VALID timestamp."""
    if value is None:
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse_timeline(path: str) -> dict:
    """Parse one timeline JSONL. Keeps raw lines for anomaly evidence."""
    session = None
    end = None
    events = []    # (line_no, record)
    minutes = []   # (line_no, record)
    commands = []  # (line_no, record)
    raw_lines = {}
    bad_lines = 0
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                bad_lines += 1
                continue
            raw_lines[line_no] = line
            kind = rec.get("kind")
            if kind == "event":
                events.append((line_no, rec))
            elif kind == "minute":
                minutes.append((line_no, rec))
            elif kind == "command":
                commands.append((line_no, rec))
            elif kind == "session":
                session = (line_no, rec)
            elif kind == "session_end":
                end = (line_no, rec)
    return {
        "path": path,
        "session": session[1] if session else {},
        "end": end[1] if end else {},
        "events": events,
        "minutes": minutes,
        "commands": commands,
        "raw_lines": raw_lines,
        "bad_lines": bad_lines,
    }


def _evidence(tl: dict, line_no: int) -> dict:
    raw = tl["raw_lines"].get(line_no, "")
    return {"line": line_no, "raw": raw[:300] + ("..." if len(raw) > 300 else "")}


# ---------------------------------------------------------------------------
# Aggregations
# ---------------------------------------------------------------------------

def build_quest_funnel(tl: dict) -> dict:
    quests: dict[int, dict] = {}
    declines = []
    for line_no, ev in tl["events"]:
        et = ev.get("type")
        qid = ev.get("quest_id")
        if et == "quest_offered" and qid is not None:
            quests.setdefault(qid, {}).update(
                offered_ms=ev.get("sim_ms"), type=ev.get("quest_type"),
                reward=ev.get("reward"), giver_id=ev.get("giver_id"), line=line_no)
        elif et == "quest_started" and qid is not None:
            quests.setdefault(qid, {}).setdefault("type", ev.get("quest_type"))
            quests[qid]["accepted_ms"] = ev.get("sim_ms")
            quests[qid]["accepted_by"] = ev.get("hero") or ev.get("hero_id")
        elif et == "quest_completed" and qid is not None:
            quests.setdefault(qid, {}).setdefault("type", ev.get("quest_type"))
            quests[qid]["completed_ms"] = ev.get("sim_ms")
            quests[qid]["payout"] = ev.get("reward")
        elif et == "quest_failed" and qid is not None:
            quests.setdefault(qid, {}).setdefault("type", ev.get("quest_type"))
            quests[qid]["failed_ms"] = ev.get("sim_ms")
            quests[qid]["fail_reason"] = ev.get("reason")
        elif et == "quest_declined":
            declines.append((line_no, ev))

    by_type: dict[str, dict] = {}
    for qid, q in quests.items():
        qt = str(q.get("type") or "?")
        row = by_type.setdefault(qt, {
            "offered": 0, "accepted": 0, "completed": 0, "failed": 0,
            "escrow_in": 0, "payouts": 0,
            "_tta": [], "_ttc": [], "failure_reasons": Counter(),
        })
        if "offered_ms" in q:
            row["offered"] += 1
            row["escrow_in"] += int(q.get("reward") or 0)
        if "accepted_ms" in q:
            row["accepted"] += 1
            if q.get("offered_ms") is not None:
                row["_tta"].append((q["accepted_ms"] - q["offered_ms"]) / 1000.0)
        if "completed_ms" in q:
            row["completed"] += 1
            row["payouts"] += int(q.get("payout") or 0)
            start = q.get("accepted_ms", q.get("offered_ms"))
            if start is not None:
                row["_ttc"].append((q["completed_ms"] - start) / 1000.0)
        if "failed_ms" in q:
            row["failed"] += 1
            row["failure_reasons"][str(q.get("fail_reason") or "?")] += 1
    for row in by_type.values():
        row["median_s_to_accept"] = _median(row.pop("_tta"))
        row["median_s_to_complete"] = _median(row.pop("_ttc"))
        row["failure_reasons"] = dict(row["failure_reasons"])
    return {
        "quests": {str(k): {kk: vv for kk, vv in v.items() if kk != "line"} for k, v in quests.items()},
        "by_type": by_type,
        "declined_events": len(declines),
        "_declines": declines,
    }


def build_chain_funnel(tl: dict) -> dict:
    chains: dict[int, dict] = {}
    for line_no, ev in tl["events"]:
        et = str(ev.get("type") or "")
        if not et.startswith("quest_chain_"):
            continue
        cid = ev.get("chain_id")
        if cid is None:
            continue
        c = chains.setdefault(cid, {"type": ev.get("chain_type"), "name": ev.get("name"),
                                    "phases": [], "line": line_no})
        if et == "quest_chain_offered":
            c["offered_ms"] = ev.get("sim_ms")
        elif et == "quest_chain_accepted":
            c["accepted_ms"] = ev.get("sim_ms")
            c["assigned_hero_id"] = ev.get("assigned_hero_id") or ev.get("hero_id")
        elif et == "quest_chain_phase_started":
            c["phases"].append({"phase_id": ev.get("phase_id") or ev.get("current_phase_id"),
                                "started_ms": ev.get("sim_ms")})
        elif et == "quest_chain_phase_completed":
            if c["phases"]:
                c["phases"][-1]["completed_ms"] = ev.get("sim_ms")
        elif et == "quest_chain_completed":
            c["completed_ms"] = ev.get("sim_ms")
        elif et == "quest_chain_failed":
            c["failed_ms"] = ev.get("sim_ms")
            c["fail_reason"] = ev.get("reason")

    by_type: dict[str, dict] = {}
    for cid, c in chains.items():
        ct = str(c.get("type") or "?")
        row = by_type.setdefault(ct, {
            "offered": 0, "accepted": 0, "completed": 0, "failed": 0,
            "unresolved": 0, "phase_starts": 0, "failure_reasons": Counter(),
        })
        row["offered"] += 1 if "offered_ms" in c else 0
        row["accepted"] += 1 if "accepted_ms" in c else 0
        row["phase_starts"] += len(c["phases"])
        if "completed_ms" in c:
            row["completed"] += 1
        elif "failed_ms" in c:
            row["failed"] += 1
            row["failure_reasons"][str(c.get("fail_reason") or "?")] += 1
        else:
            row["unresolved"] += 1
    for row in by_type.values():
        row["failure_reasons"] = dict(row["failure_reasons"])
    return {"chains": {str(k): {kk: vv for kk, vv in v.items() if kk != "line"} for k, v in chains.items()},
            "by_type": by_type}


def build_economy_series(tl: dict) -> list[dict]:
    series = []
    for line_no, m in tl["minutes"]:
        sinks = 0
        faucets_known = 0
        sink_detail = Counter()
        for tx in m.get("tx_new", []) or []:
            if not isinstance(tx, dict):
                continue
            kind_field = TX_TREASURY.get(str(tx.get("type")))
            if not kind_field:
                continue
            direction, field = kind_field
            try:
                amount = int(tx.get(field) or 0)
            except (TypeError, ValueError):
                amount = 0
            if direction == "sink":
                sinks += amount
                sink_detail[str(tx.get("type"))] += amount
            elif direction == "faucet":
                faucets_known += amount
        delta = int(m.get("gold_delta") or 0)
        residual = delta + sinks - faucets_known  # tax/other faucet
        series.append({
            "minute": m.get("minute"),
            "gold": m.get("gold"),
            "delta": delta,
            "sinks": sinks,
            "sink_detail": dict(sink_detail),
            "faucets_known": faucets_known,
            "residual_tax_other": residual,
        })
    return series


def build_threat_series(tl: dict) -> dict:
    series = [{
        "minute": m.get("minute"),
        "enemies_alive": m.get("enemies_alive"),
        "near_castle": m.get("enemies_near_castle"),
        "wave_number": m.get("wave_number"),
        "lairs_alive": sum(1 for l in (m.get("lairs") or []) if isinstance(l, dict) and (l.get("hp") or 0) > 0),
    } for _ln, m in tl["minutes"]]
    waves = [{"sim_ms": ev.get("sim_ms"), "type": et, "name": ev.get("name")}
             for _ln, ev in tl["events"]
             for et in [ev.get("type")] if et in ("wave_incoming", "wave_cleared")]
    bosses = [{"sim_ms": ev.get("sim_ms"), "type": ev.get("type"), "name": ev.get("name")}
              for _ln, ev in tl["events"]
              if str(ev.get("type") or "").startswith("boss_") or ev.get("type") == "elite_spawned"]
    return {"series": series, "waves": waves, "bosses": bosses}


def build_hero_arcs(tl: dict) -> dict:
    deaths = [{"sim_ms": ev.get("sim_ms"), "mmss": mmss(ev.get("sim_ms")),
               "hero_id": ev.get("hero_id"), "name": ev.get("name"),
               "killer_type": ev.get("killer_type"), "line": ln}
              for ln, ev in tl["events"] if ev.get("type") == "hero_died"]
    per_hero: dict[str, dict] = {}
    hero_minutes = 0
    idle_sum = 0.0
    toggles = 0
    level_curve = []
    for _ln, m in tl["minutes"]:
        heroes = m.get("heroes") or []
        levels = [h.get("level") or 1 for h in heroes if isinstance(h, dict)]
        level_curve.append({"minute": m.get("minute"),
                            "heroes": len(heroes),
                            "mean_level": round(statistics.mean(levels), 2) if levels else None,
                            "max_level": max(levels) if levels else None})
        for h in heroes:
            if not isinstance(h, dict):
                continue
            hero_minutes += 1
            idle_sum += float(h.get("idle_share") or 0.0)
            toggles += int(h.get("state_toggles") or 0)
            ph = per_hero.setdefault(str(h.get("id")), {
                "name": h.get("name"), "class": h.get("class"),
                "minutes": 0, "idle_sum": 0.0, "disp_sum": 0.0,
                "final_level": 1, "final_gold": 0})
            ph["minutes"] += 1
            ph["idle_sum"] += float(h.get("idle_share") or 0.0)
            ph["disp_sum"] += float(h.get("disp_tiles") or 0.0)
            ph["final_level"] = h.get("level") or ph["final_level"]
            ph["final_gold"] = h.get("gold") or 0
    for ph in per_hero.values():
        ph["mean_idle_share"] = round(ph.pop("idle_sum") / max(1, ph["minutes"]), 3)
        ph["disp_sum"] = round(ph["disp_sum"], 1)
    return {
        "deaths": deaths,
        "per_hero": per_hero,
        "level_curve": level_curve,
        "hero_minutes": hero_minutes,
        "mean_idle_share": round(idle_sum / max(1, hero_minutes), 6) if hero_minutes else 0.0,
        "state_toggle_rate": round(toggles / max(1, hero_minutes), 6) if hero_minutes else 0.0,
        "state_toggles_total": toggles,
    }


def build_decision_cadence(tl: dict) -> list[dict]:
    buckets: dict[int, dict] = {}
    for _ln, c in tl["commands"]:
        b = int((c.get("sim_ms") or 0) // 300_000)
        row = buckets.setdefault(b, {"commands": [], "affordable": set()})
        row["commands"].append({"verb": c.get("verb"), "result": c.get("result"),
                                "mmss": mmss(c.get("sim_ms"))})
    for _ln, m in tl["minutes"]:
        b = int((m.get("sim_ms") or 0) // 300_000)
        row = buckets.setdefault(b, {"commands": [], "affordable": set()})
        row["affordable"].update(m.get("affordable_verbs") or [])
    out = []
    for b in sorted(buckets):
        row = buckets[b]
        used = {c["verb"] for c in row["commands"]}
        out.append({
            "bucket_min": [b * 5, b * 5 + 5],
            "commands": row["commands"],
            "affordable_verbs": sorted(row["affordable"]),
            "affordable_but_unused": sorted(v for v in row["affordable"]
                                            if v.split("_")[0] not in used and v not in used),
        })
    return out


# ---------------------------------------------------------------------------
# Stall / anomaly detectors
# ---------------------------------------------------------------------------

def detect_anomalies(tl: dict, quest_funnel: dict, chain_funnel: dict) -> list[dict]:
    anomalies: list[dict] = []

    def add(kind, sim_ms, detail, line_no):
        anomalies.append({
            "sim_mm_ss": mmss(sim_ms),
            "sim_ms": int(sim_ms or 0),
            "kind": kind,
            "detail": detail,
            "evidence": _evidence(tl, line_no),
        })

    minutes = tl["minutes"]

    # --- chain_phase_stall + quest stalls from minute snapshots --------------
    seen_chain_phase = set()
    seen_quest_offer = set()
    seen_quest_dangling = set()
    seen_bounty = set()
    accepted_ms_by_quest = {}
    for qid, q in quest_funnel["quests"].items():
        if q.get("accepted_ms") is not None:
            accepted_ms_by_quest[str(qid)] = q["accepted_ms"]

    for line_no, m in minutes:
        sim_ms = int(m.get("sim_ms") or 0)
        live_hero_ids = {str(h.get("id")) for h in (m.get("heroes") or []) if isinstance(h, dict)}
        heroes_alive = int(m.get("heroes_alive") or 0)

        for c in m.get("chains") or []:
            if not isinstance(c, dict) or c.get("status") != "active":
                continue
            phase_age_min = (sim_ms - _ms_or(c.get("phase_started_ms"), sim_ms)) / 60_000.0
            key = (c.get("id"), c.get("phase_id"))
            hero_ok = c.get("assigned_hero_id") is None or str(c.get("assigned_hero_id")) in live_hero_ids
            if phase_age_min > CHAIN_PHASE_STALL_MIN and hero_ok and key not in seen_chain_phase:
                seen_chain_phase.add(key)
                add("chain_phase_stall", sim_ms,
                    f"chain {c.get('id')} ({c.get('type')}) stuck in phase "
                    f"'{c.get('phase_id')}' for {phase_age_min:.1f} sim-min "
                    f"(assigned hero {c.get('assigned_hero_id')} alive)", line_no)

        for q in m.get("quests") or []:
            if not isinstance(q, dict):
                continue
            qid = q.get("id")
            if q.get("is_open"):
                age_min = (sim_ms - _ms_or(q.get("created_ms"), sim_ms)) / 60_000.0
                if age_min > QUEST_OFFER_STALL_MIN and heroes_alive >= 1 and qid not in seen_quest_offer:
                    seen_quest_offer.add(qid)
                    add("quest_offer_stall", sim_ms,
                        f"quest {qid} ({q.get('type')}, {q.get('reward')}g) open "
                        f"{age_min:.1f} sim-min with {heroes_alive} living heroes and no accept", line_no)
            elif q.get("accepted_by"):
                start = accepted_ms_by_quest.get(str(qid))
                if start is None:
                    start = _ms_or(q.get("created_ms"), sim_ms)
                age_min = (sim_ms - int(start)) / 60_000.0
                if age_min > QUEST_DANGLING_MIN and qid not in seen_quest_dangling:
                    seen_quest_dangling.add(qid)
                    add("quest_dangling", sim_ms,
                        f"quest {qid} ({q.get('type')}) accepted by {q.get('accepted_by')} "
                        f"still unresolved after {age_min:.1f} sim-min (escrow locked)", line_no)

        for b in m.get("bounties") or []:
            if not isinstance(b, dict) or "id" not in b:
                continue
            if (b.get("age_s") or 0) > BOUNTY_STALL_MIN * 60 and int(b.get("responders") or 0) == 0 \
                    and b["id"] not in seen_bounty:
                seen_bounty.add(b["id"])
                add("bounty_zero_responders", sim_ms,
                    f"bounty {b['id']} ({b.get('type')}, {b.get('reward')}g) "
                    f"unclaimed {float(b.get('age_s') or 0)/60.0:.1f} min with zero responders", line_no)

    # --- hero idle / displacement stalls (wk127) ------------------------------
    # Consecutive flagged minutes collapse into ONE anomaly at the run start, so
    # a genuinely stuck hero reads as one cited stall, not 30 duplicate rows.
    prev_idle_flag: dict[str, bool] = {}
    prev_disp: dict[str, tuple] = {}
    disp_run_flagged: dict[str, bool] = {}
    for line_no, m in minutes:
        sim_ms = int(m.get("sim_ms") or 0)
        for h in m.get("heroes") or []:
            if not isinstance(h, dict):
                continue
            hid = str(h.get("id"))
            idle_flag = float(h.get("idle_near_anchor_share") or 0.0) > IDLE_NEAR_ANCHOR_SHARE
            if idle_flag and not prev_idle_flag.get(hid, False):
                add("hero_idle_stall", sim_ms,
                    f"{h.get('name')} ({h.get('class')}) idle-near-anchor "
                    f"{float(h.get('idle_near_anchor_share') or 0)*100:.0f}% of minute "
                    f"{m.get('minute')} (state {h.get('state')})", line_no)
            prev_idle_flag[hid] = idle_flag
            state = str(h.get("state") or "")
            low_disp = float(h.get("disp_tiles") or 0.0) < NO_DISPLACEMENT_TILES \
                and state not in ("RESTING", "SHOPPING", "CAPTURED", "DEAD")
            prev = prev_disp.get(hid)
            if low_disp and prev and prev[0] == int(m.get("minute") or 0) - 1 and prev[1]:
                if not disp_run_flagged.get(hid, False):
                    add("hero_no_displacement", sim_ms,
                        f"{h.get('name')} ({h.get('class')}) net displacement < "
                        f"{NO_DISPLACEMENT_TILES} tiles for 2 consecutive minutes "
                        f"(state {state}, minute {m.get('minute')})", line_no)
                disp_run_flagged[hid] = True
            elif not low_disp:
                disp_run_flagged[hid] = False
            prev_disp[hid] = (int(m.get("minute") or 0), low_disp)

    # --- economy flatline -----------------------------------------------------
    faucet_minutes = set()
    for _ln, ev in tl["events"]:
        if ev.get("type") in FAUCET_EVENT_TYPES:
            faucet_minutes.add(int((ev.get("sim_ms") or 0) // 60_000))
    dry_run = []
    for line_no, m in minutes:
        minute_idx = int(m.get("minute") or 0)
        dry = int(m.get("gold_delta") or 0) <= 0 and (minute_idx - 1) not in faucet_minutes
        if dry:
            dry_run.append((minute_idx, line_no, m))
            if len(dry_run) == FLATLINE_MIN:
                add("economy_flatline", dry_run[0][2].get("sim_ms"),
                    f"no treasury faucet signal for {FLATLINE_MIN}+ consecutive sim-min "
                    f"starting minute {dry_run[0][0]}", dry_run[0][1])
        else:
            dry_run = []

    # --- dead air ---------------------------------------------------------------
    events_per_minute = Counter()
    for _ln, ev in tl["events"]:
        if ev.get("type") not in NOISE_EVENT_TYPES:
            events_per_minute[int((ev.get("sim_ms") or 0) // 60_000)] += 1
    quiet_run = []
    for line_no, m in minutes:
        minute_idx = int(m.get("minute") or 0)
        if events_per_minute.get(minute_idx - 1, 0) == 0:
            quiet_run.append((minute_idx, line_no, m))
            if len(quiet_run) == DEAD_AIR_MIN:
                add("dead_air", quiet_run[0][2].get("sim_ms"),
                    f"{DEAD_AIR_MIN}+ consecutive sim-min with zero events above "
                    f"hud_message noise, starting minute {quiet_run[0][0]}", quiet_run[0][1])
        else:
            quiet_run = []

    # --- zombie giver decline spam (audit P1-4) ----------------------------------
    declines_by_giver = defaultdict(list)
    zero_reward_declines = []
    for line_no, ev in quest_funnel["_declines"]:
        giver = str(ev.get("giver_id") or "?")
        declines_by_giver[giver].append((line_no, ev))
        if int(ev.get("reward") or 0) == 0:
            zero_reward_declines.append((line_no, ev))
    if len(zero_reward_declines) >= 2:
        ln, ev = zero_reward_declines[0]
        add("zombie_decline_spam", ev.get("sim_ms"),
            f"{len(zero_reward_declines)} reward-0 quest declines (zombie giver-offer "
            f"signature, audit P1-4; each decline arms a 15-min cooldown)", ln)
    for giver, items in declines_by_giver.items():
        if len(items) >= 3:
            ln, ev = items[0]
            add("zombie_decline_spam", ev.get("sim_ms"),
                f"giver {giver} declined {len(items)} times (decline-cooldown spam)", ln)

    # --- chain convergence (audit P1-5) --------------------------------------------
    seen_convergence = set()
    for line_no, m in minutes:
        active_chains = [c for c in (m.get("chains") or [])
                         if isinstance(c, dict) and c.get("status") == "active"]
        pursuing = [h for h in (m.get("heroes") or [])
                    if isinstance(h, dict) and "quest_chain" in str(h.get("intent") or "")]
        if len(active_chains) == 1 and len(pursuing) >= CONVERGENCE_HEROES:
            cid = active_chains[0].get("id")
            if cid not in seen_convergence:
                seen_convergence.add(cid)
                add("chain_convergence", m.get("sim_ms"),
                    f"{len(pursuing)} heroes pursuing chains while only chain {cid} "
                    f"({active_chains[0].get('type')}) is active with assigned hero "
                    f"{active_chains[0].get('assigned_hero_id')} (audit P1-5 hijack)", line_no)

    anomalies.sort(key=lambda a: (a["sim_ms"], a["kind"]))
    return anomalies


# ---------------------------------------------------------------------------
# Highlights digest (chronological, judge-readable)
# ---------------------------------------------------------------------------

def build_highlights(tl: dict) -> list[str]:
    beats = []  # (sim_ms, order, text)
    for _ln, c in tl["commands"]:
        ok = c.get("result") == "ok"
        detail = "" if ok else f" FAILED: {c.get('reason')}"
        beats.append((int(c.get("sim_ms") or 0), 0,
                      f"[{mmss(c.get('sim_ms'))}] SOVEREIGN {c.get('verb')} "
                      f"{json.dumps(c.get('args') or {}, ensure_ascii=False)}"
                      f" -> {c.get('result')}{detail}"))
    hud_count_per_minute = Counter()
    last_hud_text = None
    for _ln, ev in tl["events"]:
        et = str(ev.get("type") or "")
        sim_ms = int(ev.get("sim_ms") or 0)
        if et == "hud_message":
            text = str(ev.get("text") or ev.get("message") or "")
            minute = sim_ms // 60_000
            if not text or text == last_hud_text or hud_count_per_minute[minute] >= MAX_HUD_PER_MINUTE:
                continue
            last_hud_text = text
            hud_count_per_minute[minute] += 1
            beats.append((sim_ms, 2, f"[{mmss(sim_ms)}] hud: {text[:120]}"))
            continue
        if et not in HIGHLIGHT_EVENT_TYPES:
            continue
        bits = []
        for key in ("name", "hero", "hero_id", "quest_id", "quest_type", "chain_id",
                    "chain_type", "phase_id", "reason", "reward", "killer_type", "enemy_type"):
            if ev.get(key) not in (None, ""):
                bits.append(f"{key}={ev.get(key)}")
        beats.append((sim_ms, 1, f"[{mmss(sim_ms)}] {et} " + " ".join(bits)))
    beats.sort(key=lambda b: (b[0], b[1]))
    lines = [b[2] for b in beats]
    if len(lines) > MAX_HIGHLIGHTS:
        skipped = len(lines) - MAX_HIGHLIGHTS
        lines = lines[:MAX_HIGHLIGHTS] + [f"... ({skipped} further beats truncated; see timeline JSONL)"]
    return lines


# ---------------------------------------------------------------------------
# behavior_delta (roadmap QA item 7)
# ---------------------------------------------------------------------------

def build_behavior_delta(tl: dict, quest_funnel: dict, hero_arcs: dict) -> dict:
    minutes = tl["minutes"]
    last = minutes[-1][1] if minutes else {}
    quests_completed = sum(r["completed"] for r in quest_funnel["by_type"].values())
    return {
        "minutes": len(minutes),
        "deaths": len(hero_arcs["deaths"]),
        "final_gold": int(last.get("gold") or 0),
        "explored_seen_tiles": int(last.get("seen_tiles") or 0),
        "pois_discovered": int(last.get("pois_discovered") or 0),
        "mean_idle_share": hero_arcs["mean_idle_share"],
        "state_toggle_rate": hero_arcs["state_toggle_rate"],
        "state_toggles_total": hero_arcs["state_toggles_total"],
        "quests_completed": quests_completed,
        "chains_completed": int(last.get("chains_completed") or 0),
        "commands_ok": sum(1 for _ln, c in tl["commands"] if c.get("result") == "ok"),
        "events_total": len(tl["events"]),
        "hero_minutes": hero_arcs["hero_minutes"],
    }


def diff_behavior_delta(current: dict, baseline: dict) -> dict:
    keys = sorted(set(current) | set(baseline))
    diffs = {}
    for k in keys:
        a, b = baseline.get(k), current.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            diffs[k] = round(b - a, 9)
        else:
            diffs[k] = None if a == b else f"{a!r} -> {b!r}"
    all_zero = all(v == 0 for v in diffs.values() if v is not None) and \
        not any(isinstance(v, str) for v in diffs.values())
    return {"diffs": diffs, "all_zero": all_zero}


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _md_table(headers: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join("" if v is None else str(v) for v in row) + " |")
    return out


def render_markdown(report: dict) -> str:
    s = report["session"]
    e = report["end"]
    L = []
    L.append(f"# Playtest report — seed {s.get('seed')} — script `{s.get('script')}`")
    L.append("")
    L.append(f"- **Duration:** {e.get('minutes_completed', report['behavior_delta']['minutes'])} sim-min "
             f"(planned {s.get('minutes_planned')}), end reason `{e.get('reason', '?')}`")
    L.append(f"- **Seed/determinism:** SIM_SEED={s.get('seed')}, deterministic sim, "
             f"difficulty {s.get('difficulty')}, playtest_start={s.get('playtest_start')}")
    L.append(f"- **Events:** {report['behavior_delta']['events_total']} | "
             f"**minute rows:** {report['behavior_delta']['minutes']} | "
             f"**commands ok/failed:** {report['commands_ok']}/{report['commands_failed']} | "
             f"**tap_errors:** {e.get('tap_errors', 0)}")
    L.append(f"- **Outcome:** deaths {report['behavior_delta']['deaths']}, "
             f"final gold {report['behavior_delta']['final_gold']}, "
             f"explored SEEN tiles {report['behavior_delta']['explored_seen_tiles']}, "
             f"POIs {report['behavior_delta']['pois_discovered']}, "
             f"quests completed {report['behavior_delta']['quests_completed']}, "
             f"chains completed {report['behavior_delta']['chains_completed']}")
    L.append(f"- **Anomalies:** {len(report['anomalies'])} "
             f"({dict(Counter(a['kind'] for a in report['anomalies'])) or 'none'})")
    L.append("")

    L.append("## Chronological highlights")
    L.append("")
    L.extend(report["highlights"] and [f"- {h}" for h in report["highlights"]] or ["- (no beats)"])
    L.append("")

    L.append("## Quest funnel (one-shot quests)")
    L.append("")
    qrows = [[t, r["offered"], r["accepted"], r["completed"], r["failed"],
              r["median_s_to_accept"], r["median_s_to_complete"],
              r["escrow_in"], r["payouts"], json.dumps(r["failure_reasons"]) if r["failure_reasons"] else ""]
             for t, r in sorted(report["quest_funnel"]["by_type"].items())]
    if qrows:
        L.extend(_md_table(["type", "offered", "accepted", "completed", "failed",
                            "med s→accept", "med s→complete", "escrow g", "payout g", "failure reasons"], qrows))
    else:
        L.append("_No one-shot quests this session._")
    if report["quest_funnel"]["declined_events"]:
        L.append("")
        L.append(f"Declined events: {report['quest_funnel']['declined_events']}")
    L.append("")

    L.append("## Chain funnel (story chains)")
    L.append("")
    crows = [[t, r["offered"], r["accepted"], r["phase_starts"], r["completed"], r["failed"], r["unresolved"],
              json.dumps(r["failure_reasons"]) if r["failure_reasons"] else ""]
             for t, r in sorted(report["chain_funnel"]["by_type"].items())]
    if crows:
        L.extend(_md_table(["type", "offered", "accepted", "phase starts", "completed",
                            "failed", "unresolved@end", "failure reasons"], crows))
    else:
        L.append("_No chains this session._")
    L.append("")

    L.append("## Economy (5-min buckets; residual = tax/other faucet)")
    L.append("")
    buckets: dict[int, dict] = {}
    for row in report["economy_series"]:
        b = (int(row["minute"]) - 1) // 5
        agg = buckets.setdefault(b, {"delta": 0, "sinks": 0, "faucets": 0, "residual": 0, "gold_end": 0})
        agg["delta"] += row["delta"]; agg["sinks"] += row["sinks"]
        agg["faucets"] += row["faucets_known"]; agg["residual"] += row["residual_tax_other"]
        agg["gold_end"] = row["gold"]
    erows = [[f"{b*5}-{b*5+5}", a["gold_end"], a["delta"], a["sinks"], a["faucets"], a["residual"]]
             for b, a in sorted(buckets.items())]
    L.extend(_md_table(["sim-min", "gold @end", "Δgold", "sinks g", "known faucets g", "tax/other g"], erows)
             if erows else ["_No economy rows._"])
    L.append("")

    L.append("## Threat curve (5-min buckets)")
    L.append("")
    tbuckets: dict[int, dict] = {}
    for row in report["threat"]["series"]:
        b = (int(row["minute"]) - 1) // 5
        agg = tbuckets.setdefault(b, {"alive_max": 0, "near_max": 0, "wave_end": 0, "lairs_end": 0})
        agg["alive_max"] = max(agg["alive_max"], int(row["enemies_alive"] or 0))
        agg["near_max"] = max(agg["near_max"], int(row["near_castle"] or 0))
        agg["wave_end"] = row["wave_number"]; agg["lairs_end"] = row["lairs_alive"]
    trows = [[f"{b*5}-{b*5+5}", a["alive_max"], a["near_max"], a["wave_end"], a["lairs_end"]]
             for b, a in sorted(tbuckets.items())]
    L.extend(_md_table(["sim-min", "max enemies alive", "max near-castle", "wave #", "lairs alive"], trows)
             if trows else ["_No threat rows._"])
    wave_marks = [f"[{mmss(w['sim_ms'])}] {w['type']} {w.get('name') or ''}".strip()
                  for w in report["threat"]["waves"]]
    if wave_marks:
        L.append("")
        L.append("Waves: " + "; ".join(wave_marks))
    boss_marks = [f"[{mmss(bm['sim_ms'])}] {bm['type']} {bm.get('name') or ''}".strip()
                  for bm in report["threat"]["bosses"]]
    if boss_marks:
        L.append("")
        L.append("Bosses/elites: " + "; ".join(boss_marks[:20]))
    L.append("")

    L.append("## Heroes")
    L.append("")
    hrows = [[hid[:18], h.get("name"), h.get("class"), h["minutes"], h["final_level"],
              h["final_gold"], h["mean_idle_share"], h["disp_sum"]]
             for hid, h in sorted(report["hero_arcs"]["per_hero"].items())]
    L.extend(_md_table(["id", "name", "class", "minutes seen", "final lvl", "gold",
                        "mean idle share", "total disp (tiles)"], hrows)
             if hrows else ["_No heroes this session._"])
    if report["hero_arcs"]["deaths"]:
        L.append("")
        L.append("Deaths: " + "; ".join(
            f"[{d['mmss']}] {d.get('name')} (killer: {d.get('killer_type') or '?'}, line {d['line']})"
            for d in report["hero_arcs"]["deaths"]))
    L.append("")

    L.append("## Decision cadence (5-min buckets)")
    L.append("")
    drows = [[f"{r['bucket_min'][0]}-{r['bucket_min'][1]}",
              "; ".join(f"{c['verb']}({c['result']})" for c in r["commands"]) or "-",
              ", ".join(r["affordable_verbs"]) or "-",
              ", ".join(r["affordable_but_unused"]) or "-"]
             for r in report["decision_cadence"]]
    L.extend(_md_table(["sim-min", "commands", "affordable verbs", "affordable but unused"], drows)
             if drows else ["_No cadence rows._"])
    L.append("")

    L.append(f"## Anomalies ({len(report['anomalies'])})")
    L.append("")
    if report["anomalies"]:
        for a in report["anomalies"]:
            L.append(f"- `[{a['sim_mm_ss']}]` **{a['kind']}** — {a['detail']} "
                     f"(evidence: JSONL line {a['evidence']['line']})")
    else:
        L.append("_No anomalies detected._")
    L.append("")

    L.append("## behavior_delta (stable comparison block — roadmap QA item 7)")
    L.append("")
    L.append("```json")
    L.append(json.dumps(report["behavior_delta"], indent=2, sort_keys=True))
    L.append("```")
    if report.get("behavior_delta_vs_baseline"):
        L.append("")
        L.append(f"### vs baseline: all_zero = {report['behavior_delta_vs_baseline']['all_zero']}")
        L.append("```json")
        L.append(json.dumps(report["behavior_delta_vs_baseline"]["diffs"], indent=2, sort_keys=True))
        L.append("```")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------

def generate_report(timeline_path: str, out_dir: str | None = None,
                    baseline_path: str | None = None) -> dict:
    tl = parse_timeline(timeline_path)
    quest_funnel = build_quest_funnel(tl)
    chain_funnel = build_chain_funnel(tl)
    hero_arcs = build_hero_arcs(tl)
    anomalies = detect_anomalies(tl, quest_funnel, chain_funnel)
    behavior_delta = build_behavior_delta(tl, quest_funnel, hero_arcs)
    report = {
        "timeline": os.path.abspath(timeline_path).replace("\\", "/"),
        "session": tl["session"],
        "end": tl["end"],
        "bad_lines": tl["bad_lines"],
        "commands_ok": sum(1 for _ln, c in tl["commands"] if c.get("result") == "ok"),
        "commands_failed": sum(1 for _ln, c in tl["commands"] if c.get("result") != "ok"),
        "quest_funnel": {k: v for k, v in quest_funnel.items() if not k.startswith("_")},
        "chain_funnel": chain_funnel,
        "economy_series": build_economy_series(tl),
        "threat": build_threat_series(tl),
        "hero_arcs": hero_arcs,
        "decision_cadence": build_decision_cadence(tl),
        "highlights": build_highlights(tl),
        "anomalies": anomalies,
        "behavior_delta": behavior_delta,
    }
    if baseline_path:
        with open(baseline_path, "r", encoding="utf-8") as fh:
            baseline = json.load(fh)
        report["behavior_delta_vs_baseline"] = diff_behavior_delta(
            behavior_delta, baseline.get("behavior_delta", {}))
        print("BEHAVIOR_DELTA_DIFF_JSON=" + json.dumps(report["behavior_delta_vs_baseline"]))
    out_dir = out_dir or os.path.dirname(os.path.abspath(timeline_path))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(render_markdown(report))
    return report


def generate_for_directory(root: str) -> dict:
    """Per-seed reports for every */timeline.jsonl under root + matrix roll-up."""
    timelines = []
    for entry in sorted(os.listdir(root)):
        candidate = os.path.join(root, entry, "timeline.jsonl")
        if os.path.isfile(candidate):
            timelines.append(candidate)
    if not timelines:
        raise SystemExit(f"[playtest_report] no */timeline.jsonl under {root!r}")
    seed_reports = []
    for tl_path in timelines:
        report = generate_report(tl_path, os.path.dirname(tl_path))
        seed_reports.append(report)

    rows = []
    anomaly_kinds = Counter()
    funnel_total = Counter()
    for r in seed_reports:
        kinds = Counter(a["kind"] for a in r["anomalies"])
        anomaly_kinds.update(kinds)
        for t, f in r["quest_funnel"]["by_type"].items():
            for k in ("offered", "accepted", "completed", "failed"):
                funnel_total[f"quest_{k}"] += f[k]
        for t, f in r["chain_funnel"]["by_type"].items():
            for k in ("offered", "accepted", "completed", "failed", "unresolved"):
                funnel_total[f"chain_{k}"] += f[k]
        rows.append({
            "seed": r["session"].get("seed"),
            "script": r["session"].get("script"),
            "minutes": r["behavior_delta"]["minutes"],
            "end_reason": r["end"].get("reason"),
            "deaths": r["behavior_delta"]["deaths"],
            "final_gold": r["behavior_delta"]["final_gold"],
            "explored_seen_tiles": r["behavior_delta"]["explored_seen_tiles"],
            "mean_idle_share": r["behavior_delta"]["mean_idle_share"],
            "quests_completed": r["behavior_delta"]["quests_completed"],
            "chains_completed": r["behavior_delta"]["chains_completed"],
            "commands_ok": r["commands_ok"],
            "commands_failed": r["commands_failed"],
            "anomalies": sum(kinds.values()),
            "anomaly_kinds": dict(kinds),
            "report": os.path.join(os.path.dirname(r["timeline"]), "report.md").replace("\\", "/"),
        })

    matrix = {
        "root": os.path.abspath(root).replace("\\", "/"),
        "seeds": [row["seed"] for row in rows],
        "per_seed": rows,
        "anomaly_kinds_total": dict(anomaly_kinds),
        "funnel_total": dict(funnel_total),
    }
    with open(os.path.join(root, "matrix_report.json"), "w", encoding="utf-8") as fh:
        json.dump(matrix, fh, indent=1, ensure_ascii=False)

    L = [f"# Playtest matrix report — {os.path.basename(os.path.abspath(root))}", ""]
    L.append(f"- Seeds: {matrix['seeds']}")
    L.append(f"- Funnel totals: {json.dumps(matrix['funnel_total']) or '{}'}")
    L.append(f"- Anomaly totals: {json.dumps(matrix['anomaly_kinds_total']) or '{}'}")
    L.append("")
    L.extend(_md_table(
        ["seed", "min", "end", "deaths", "gold", "seen tiles", "idle share",
         "q done", "c done", "cmd ok/fail", "anomalies"],
        [[row["seed"], row["minutes"], row["end_reason"], row["deaths"], row["final_gold"],
          row["explored_seen_tiles"], row["mean_idle_share"], row["quests_completed"],
          row["chains_completed"], f"{row['commands_ok']}/{row['commands_failed']}",
          f"{row['anomalies']} {row['anomaly_kinds'] or ''}".strip()]
         for row in rows]))
    L.append("")
    L.append("Per-seed judge artifacts: " + "; ".join(row["report"] for row in rows))
    L.append("")
    with open(os.path.join(root, "matrix_report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    return matrix


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--in", dest="inputs", nargs="*", default=None,
                    help="one or more timeline JSONL files")
    ap.add_argument("--dir", dest="directory", default=None,
                    help="matrix directory containing */timeline.jsonl")
    ap.add_argument("--out", default=None, help="output directory (single-input mode)")
    ap.add_argument("--baseline", default=None,
                    help="baseline report.json for a behavior_delta diff")
    args = ap.parse_args(argv)
    if args.directory:
        matrix = generate_for_directory(args.directory)
        print(f"[playtest_report] matrix roll-up: {len(matrix['per_seed'])} seeds -> "
              f"{os.path.join(args.directory, 'matrix_report.md')}")
        return 0
    if not args.inputs:
        ap.error("provide --in timeline.jsonl [...] or --dir matrix_dir")
    for tl_path in args.inputs:
        report = generate_report(tl_path, args.out, baseline_path=args.baseline)
        print(f"[playtest_report] {tl_path} -> "
              f"{os.path.join(args.out or os.path.dirname(os.path.abspath(tl_path)), 'report.md')} "
              f"({len(report['anomalies'])} anomalies)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
