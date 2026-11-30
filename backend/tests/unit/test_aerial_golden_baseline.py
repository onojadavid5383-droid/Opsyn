# ============================================================
# OPSYN — tests/unit/test_aerial_golden_baseline.py
# Underground plan, Phase 0 (P0-E01) and the L4 layer of every later phase:
# aerial designs must come out exactly as they did before any underground
# work. docs/plans/underground_e2e_test_plan.md §2, §6 Phase 0.
#
# Input: the 3x3 block grid of test_engine_dense_grid_regression.py (8 roads,
# 96 homepasses / 120 customers, one live pole). Each variant runs the same
# three calls the Celery task makes (config_from_dict -> build_input_layers ->
# run_fttx_design) and is reduced to what the task stores for a run
# (fttx_design_run_outputs: output layers, BOQ rows, FDT BOQ rows, optical
# summary, project identity). That is serialised canonically and hashed.
#
# The reference lives in tests/fixtures/fttx_baseline/aerial_<variant>.json:
# the hash plus a readable summary, so a mismatch shows WHAT moved.
#
# Changing a reference is a decision, not a fix. Regenerate only when a phase
# deliberately changes aerial output (the plan expects that once, in Phase 7,
# for the optical section), and record why in the phase's handover note:
#
#   FTTX_UPDATE_AERIAL_BASELINE=1 pytest tests/unit/test_aerial_golden_baseline.py
# ============================================================
import hashlib
import json
import math
import os
from pathlib import Path

import pytest

from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.errors import ValidationError
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, json_safe, layer_to_geojson, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, LIVE_POLE, ROADS

BASELINE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "fttx_baseline"
UPDATE = os.environ.get("FTTX_UPDATE_AERIAL_BASELINE") == "1"
BASE_CONFIG = {"coverage_pct": 100, "homepass_field_name": "customers"}

VARIANTS = {
    "road_pcc_single": {},
    "road_pcc_dual": {"pon_architecture": "dual_pon"},
    "pole_to_pole": {"b2b_routing_mode": "pole_to_pole"},
}


def _run(extra):
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES},
                                       "pole": LIVE_POLE})
    return run_fttx_design(config=config_from_dict({**BASE_CONFIG, **extra}), layers=layers)


def stored_output(result):
    """What app/tasks/fttx_design_run.py stores for a completed run."""
    layers = result.output_layers
    return json_safe({
        "output_layers": {key: layer_to_geojson(layer) for key, layer in layers.items()},
        "boq_rows": layer_to_rows(layers["boq"]) if "boq" in layers else None,
        "boq_fdt_rows": layer_to_rows(layers["boq_fdt"]) if "boq_fdt" in layers else None,
        "optical_loss_summary": result.optical_loss_summary,
        "project_identity": result.project_identity,
    })


def _rounded(value, key=None):
    # Coordinates to 7 decimals (about 1 cm), other floats to 6: last-bit float noise is not a change.
    if isinstance(value, float):
        return round(value, 7 if key == "coordinates" else 6) if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _rounded(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v, key) for v in value]
    return value


def canonical(stored):
    return json.dumps(_rounded(stored), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def summary(stored):
    return {
        "layer_feature_counts": {k: len(v.get("features") or []) for k, v in sorted(stored["output_layers"].items())},
        "boq_rows": _rounded(stored["boq_rows"]),
        "boq_fdt_rows": _rounded(stored["boq_fdt_rows"]),
        "optical_loss_summary": _rounded(stored["optical_loss_summary"]),
    }


@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_aerial_output_matches_the_phase_0_reference(variant):
    stored = stored_output(_run(VARIANTS[variant]))
    digest = hashlib.sha256(canonical(stored).encode()).hexdigest()
    reference_file = BASELINE_DIR / f"aerial_{variant}.json"
    current = {"variant": variant, "config": {**BASE_CONFIG, **VARIANTS[variant]}, "sha256": digest,
               "summary": summary(stored)}
    if UPDATE:
        BASELINE_DIR.mkdir(parents=True, exist_ok=True)
        reference_file.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        pytest.skip(f"reference rewritten: {reference_file.name}")
    reference = json.loads(reference_file.read_text(encoding="utf-8"))
    assert current["summary"] == reference["summary"], f"{variant}: aerial output summary changed"
    assert digest == reference["sha256"], f"{variant}: aerial output changed (summary equal; a feature or attribute moved)"


def test_aerial_output_is_deterministic():
    first = canonical(stored_output(_run({})))
    second = canonical(stored_output(_run({})))
    assert first == second


def test_legacy_cascade_refuses_this_grid_today():
    # P0-F04 (pre-existing): legacy cascading fails on the dense grid with FIX-PON-3. Pinned so a change is
    # noticed, not because it is right; outside the underground plan's scope.
    with pytest.raises(ValidationError, match="FIX-PON-3"):
        _run({"cascade_architecture": "legacy"})
