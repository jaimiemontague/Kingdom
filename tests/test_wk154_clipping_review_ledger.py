"""An empty findings list and altered pixels cannot masquerade as reviewed QA."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "wk154_review_ledger", ROOT / ".cursor/plans/evidence/wk154_qa/prepare_clipping_review.py")
REVIEW = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REVIEW)


def test_review_starts_incomplete_and_refuses_unattributed_or_mutated_evidence(tmp_path):
    capture, review = tmp_path / "capture", tmp_path / "review"
    (capture / "raw").mkdir(parents=True)
    review.mkdir()
    # This tests the review/hash boundary only. PNG decoding is separately
    # enforced by prepare() and the native complete-artifact contract tests.
    raw = capture / "raw" / "fixture.png"
    raw.write_bytes(b"explicitly synthetic hash-boundary fixture")
    shot = dict(index=1, filename=raw.name, sha256=REVIEW.sha(raw))
    (capture / "manifest.json").write_text(json.dumps({"outputs": [shot]}), encoding="utf-8")
    (capture / "candidates.csv").write_text("unit_id\n", encoding="utf-8")
    (review / "preparation_receipt.json").write_text(json.dumps({
        "capture_directory": str(capture), "manifest_sha256": REVIEW.sha(capture / "manifest.json"),
        "candidates_sha256": REVIEW.sha(capture / "candidates.csv")}), encoding="utf-8")
    (review / "findings.json").write_text("[]", encoding="utf-8")
    row = dict(shot_index=1, filename=raw.name, sha256=shot["sha256"], pose="fixture",
               sim_ms=50, status="unreviewed", reviewer="", review_method="", notes="")
    def save_row():
        with (review / "shot_review.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=REVIEW.LEDGER_FIELDS)
            writer.writeheader()
            writer.writerow(row)
    save_row()
    result = REVIEW.summarize(review)
    assert result["reviewed_shots"] == 0
    assert result["review_complete"] is False
    row.update(status="reviewed", review_method="fullsize", notes="Synthetic contract review")
    save_row()
    with pytest.raises(AssertionError):
        REVIEW.summarize(review)
    row["reviewer"] = "unit-test only"
    save_row()
    assert REVIEW.summarize(review)["review_complete"] is True
    raw.write_bytes(b"changed after review")
    with pytest.raises(AssertionError):
        REVIEW.summarize(review)


def test_geometry_candidate_cannot_count_an_intentional_interior():
    row = dict(shot_index="1", unit_class="cleric", building_type="temple_fervus",
               building_grid_x="10", building_grid_y="11", unit_id="fixture",
               ground_anchor_overlap_candidate="True", ground_anchor_signed_clearance_tiles="-1",
               intentional_inside_presentation="True", building_render_mode="prefab")
    assert REVIEW.overlap_bins([row]) == []
    row["intentional_inside_presentation"] = "False"
    assert REVIEW.overlap_bins([row])[0]["overlap_rows"] == 1
    row["ground_anchor_signed_clearance_tiles"] = "0.1"
    with pytest.raises(AssertionError):
        REVIEW.overlap_bins([row])
