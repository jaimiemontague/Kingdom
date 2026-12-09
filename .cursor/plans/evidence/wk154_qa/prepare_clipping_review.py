"""Build immutable-image review aids; telemetry is never a pixel verdict.

Prepare only after native capture. ``--historical`` permits the saved W1 proof
without pretending its nominal clock was independently verified. Summarize
validates a human/agent-authored review ledger and explicit finding records.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def overlap_bins(candidates, *, maximum_shot=None):
    bins = defaultdict(lambda: {"candidate_rows": 0, "overlap_rows": 0,
                                "actors": set(), "shots": set(), "render_modes": Counter()})
    for row in candidates:
        index = int(row["shot_index"])
        if maximum_shot is not None and index > maximum_shot:
            continue
        # Both fields are telemetry, not independent visual/volume measurements.
        overlap = row["ground_anchor_overlap_candidate"].lower() == "true"
        assert overlap == (float(row["ground_anchor_signed_clearance_tiles"]) < 0)
        if row["intentional_inside_presentation"].lower() == "true":
            continue
        key = (row["unit_class"], row["building_type"],
               int(row["building_grid_x"]), int(row["building_grid_y"]))
        bucket = bins[key]
        bucket["candidate_rows"] += 1
        bucket["render_modes"][row["building_render_mode"]] += 1
        if overlap:
            bucket["overlap_rows"] += 1
            bucket["actors"].add(row["unit_id"])
            bucket["shots"].add(index)
    return [{"actor_kind": "hero", "hero_class": key[0], "building_type": key[1],
             "building_grid": list(key[2:]), "candidate_rows": value["candidate_rows"],
             "overlap_rows": value["overlap_rows"], "actor_ids": sorted(value["actors"]),
             "shot_indices": sorted(value["shots"]), "render_modes": dict(value["render_modes"])}
            for key, value in sorted(bins.items())]


def compare_prefix(current, baseline):
    """Compare only the common capture schedule, never extrapolate 20 to 400."""
    now, old = read_json(current / "manifest.json"), read_json(baseline / "manifest.json")
    count = min(len(now["outputs"]), len(old["outputs"]))
    assert now["actual_config_seed"] == old["actual_config_seed"]
    assert now["fixture_initial"] == old["fixture_initial"]
    assert [(s["pose_key"], s["sim_ms"]) for s in now["outputs"][:count]] == [
        (s["pose_key"], s["sim_ms"]) for s in old["outputs"][:count]]
    def keyed(directory):
        return {(b["hero_class"], b["building_type"], *b["building_grid"]): b["overlap_rows"]
                for b in overlap_bins(rows(directory / "candidates.csv"), maximum_shot=count)}
    after, before = keyed(current), keyed(baseline)
    differences = [{"hero_class": k[0], "building_type": k[1], "building_grid": list(k[2:]),
                    "before_overlap_rows": before.get(k, 0), "after_overlap_rows": after.get(k, 0),
                    "delta": after.get(k, 0) - before.get(k, 0)}
                   for k in sorted(before.keys() | after.keys())]
    return {"compared_shots": count, "baseline": str(baseline.resolve()), "bins": differences,
            "increased_bins": [b for b in differences if b["delta"] > 0],
            "limits": "Common schedule/fixture/seed only; actor routes may change. Increases require review. Counts are anchor telemetry, not confirmed clips; historical clock is not retroactively verified."}


LEDGER_FIELDS = ["shot_index", "filename", "sha256", "pose", "sim_ms", "status",
                 "reviewer", "review_method", "notes"]


def prepare(capture, out, *, historical=False, baseline=None):
    from PIL import Image, ImageDraw
    manifest = read_json(capture / "manifest.json")
    shots = sorted(manifest["outputs"], key=lambda s: int(s["index"]))
    assert len(shots) == manifest["completed_shots"]
    assert len(shots) in (20, 400)
    assert [int(s["index"]) for s in shots] == list(range(1, len(shots) + 1))
    if not historical:
        proof = read_json(capture / "qa_verification.json")
        assert proof["pass"] and proof["shots"] == len(shots)
        assert proof["actual_sim_ms"] == len(shots) * 3000
    # Fail before creating a review directory if any original image is missing,
    # altered or the wrong size. No source PNG is edited by this tool.
    for shot in shots:
        path = capture / "raw" / shot["filename"]
        assert sha(path) == shot["sha256"], path
        with Image.open(path) as picture:
            assert picture.size == (1536, 864), path
            picture.verify()
    out.mkdir(parents=True, exist_ok=False)
    with (out / "shot_review.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=LEDGER_FIELDS)
        writer.writeheader()
        for shot in shots:
            writer.writerow(dict(shot_index=shot["index"], filename=shot["filename"],
                sha256=shot["sha256"], pose=shot["pose_key"], sim_ms=shot["sim_ms"],
                status="unreviewed", reviewer="", review_method="", notes=""))
    for start in range(0, len(shots), 20):
        page = Image.new("RGB", (1536, 1200), (20, 24, 28))
        draw = ImageDraw.Draw(page)
        for offset, shot in enumerate(shots[start:start + 20]):
            x, y = offset % 4 * 384, offset // 4 * 240
            with Image.open(capture / "raw" / shot["filename"]) as picture:
                page.paste(picture.convert("RGB").resize((384, 216), Image.Resampling.LANCZOS), (x, y))
            draw.text((x + 4, y + 219), f"{shot['index']:03d}  {shot['pose_key']}  {shot['sim_ms']/1000:g}s",
                      fill=(240, 240, 240))
        page.save(out / f"contact_minute_{start // 20 + 1:02d}.png")
    candidates = rows(capture / "candidates.csv")
    assert len(candidates) == sum(s["candidate_count"] for s in shots)
    geometry = {"candidate_rows": len(candidates), "bins": overlap_bins(candidates),
                "limits": "Hero ground-anchor candidate telemetry only. Missing actor kinds and offscreen candidates are not visual passes."}
    (out / "geometry_ratchet.json").write_text(json.dumps(geometry, indent=2), encoding="utf-8")
    if baseline:
        (out / "baseline_prefix_comparison.json").write_text(
            json.dumps(compare_prefix(capture, baseline), indent=2), encoding="utf-8")
    (out / "findings.json").write_text("[]\n", encoding="utf-8")
    receipt = {"capture_directory": str(capture.resolve()), "shot_count": len(shots),
               "manifest_sha256": sha(capture / "manifest.json"),
               "candidates_sha256": sha(capture / "candidates.csv"),
               "historical_nominal_clock_only": historical,
               "initial_reviewed_shots": 0, "visual_acceptance": False}
    (out / "preparation_receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    (out / "REVIEW.md").write_text(
        "# Independent native image review\n\n"
        "Every ledger row starts unreviewed. Inspect each contact cell and open suspicious full-resolution images/crops. "
        "Mark status reviewed only with reviewer, review_method (contact or fullsize), and concrete notes. "
        "Use needs_fullsize or uncertain for unresolved images; these prevent completion. "
        "An empty findings array does not establish a clean capture.\n\n"
        "Findings are explicit JSON objects: shot_index, filename, unit_id, hero_class, building_type, "
        "building_grid [x,y], class (P/D/V/R/uncertain), severity (S1/S2/S3 or uncertain), "
        "pixel_box [x,y,width,height], evidence, rubric_basis. "
        "Record visible defects outside the candidate list too. P requires physical telemetry plus visible solid-body penetration; "
        "D requires incorrect depth, V legal-navigation visual intersection, R sustained readability loss. "
        "The 4x4/2% eroded-core rubric excludes weapons, shadows, two-pixel fringes and deliberate interiors. "
        "A single screenshot alone cannot establish R duration or reconstruct hidden pixel masks. "
        "Uncertain cases need another angle/time or owner review; do not silently call them clean.\n\n"
        f"Capture: {capture.resolve()}\n", encoding="utf-8")
    return receipt


def summarize(review):
    receipt = read_json(review / "preparation_receipt.json")
    capture = Path(receipt["capture_directory"])
    assert sha(capture / "manifest.json") == receipt["manifest_sha256"]
    assert sha(capture / "candidates.csv") == receipt["candidates_sha256"]
    shots = {int(s["index"]): s for s in read_json(capture / "manifest.json")["outputs"]}
    ledger = rows(review / "shot_review.csv")
    assert len(ledger) == len(shots) and {int(r["shot_index"]) for r in ledger} == set(shots)
    for row in ledger:
        shot = shots[int(row["shot_index"])]
        assert row["filename"] == shot["filename"] and row["sha256"] == shot["sha256"]
        assert sha(capture / "raw" / shot["filename"]) == shot["sha256"]
        assert row["status"] in {"unreviewed", "reviewed", "needs_fullsize", "uncertain"}
        if row["status"] == "reviewed":
            assert row["reviewer"].strip() and row["notes"].strip()
            assert row["review_method"] in {"contact", "fullsize"}
    findings = read_json(review / "findings.json")
    for finding in findings:
        shot = shots[int(finding["shot_index"])]
        assert finding["filename"] == shot["filename"]
        assert finding["class"] in {"P", "D", "V", "R", "uncertain"}
        assert finding["severity"] in {"S1", "S2", "S3", "uncertain"}
        assert all(finding.get(k) for k in ("unit_id", "hero_class", "building_type", "evidence", "rubric_basis"))
        assert len(finding["building_grid"]) == 2
        x, y, width, height = finding["pixel_box"]
        assert 0 <= x < 1536 and 0 <= y < 864 and width > 0 and height > 0
        assert x + width <= 1536 and y + height <= 864
    reviewed = sum(r["status"] == "reviewed" for r in ledger)
    complete = reviewed == len(shots) and all(f["class"] != "uncertain" for f in findings)
    result = {"reviewed_shots": reviewed, "total_shots": len(shots), "review_complete": complete,
              "status_counts": dict(Counter(r["status"] for r in ledger)),
              "findings_by_class": dict(Counter(f["class"] for f in findings)),
              "findings_by_class_kind_building": dict(Counter(
                  f"{f['class']}|{f['hero_class']}|{f['building_type']}" for f in findings)),
              "confirmed_temple_findings": sum(f["class"] != "uncertain" and f["building_type"].startswith("temple") for f in findings),
              "acceptance": "PM/independent adjudication required; a complete review is not automatic W2 acceptance."}
    (review / "review_summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("capture", type=Path)
    prep.add_argument("out", type=Path)
    prep.add_argument("--historical", action="store_true")
    prep.add_argument("--baseline", type=Path)
    summary = commands.add_parser("summarize")
    summary.add_argument("review", type=Path)
    args = parser.parse_args()
    result = (prepare(args.capture, args.out, historical=args.historical, baseline=args.baseline)
              if args.command == "prepare" else summarize(args.review))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
