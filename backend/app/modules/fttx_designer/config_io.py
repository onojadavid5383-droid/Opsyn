# ============================================================
# OPSYN FTTX DESIGNER CONFIG I/O — app/modules/fttx_designer/config_io.py
#
# Builds an engine FTTXConfig from the plain JSON dict a wizard/API caller
# posts (fttx_design_runs.config — see the 0085 migration's docstring:
# "only fields the user actually chose need to be present"). Used both by
# the router (to validate a run's config payload before creating the run)
# and by the Celery task (to actually build the FTTXConfig the pipeline
# runs with).
# ============================================================

from __future__ import annotations

import dataclasses
import json
from typing import Any, Dict, Type

from app.modules.fttx_designer.engine.config import (
    B2BRoutingMode,
    CascadeArchitecture,
    DeploymentType,
    FTTXConfig,
    PONArchitecture,
)

_ENUM_FIELDS: Dict[str, Type] = {
    "deployment_type": DeploymentType,
    "cascade_architecture": CascadeArchitecture,
    "pon_architecture": PONArchitecture,
    "b2b_routing_mode": B2BRoutingMode,
}

_VALID_FIELDS = {f.name for f in dataclasses.fields(FTTXConfig)}

# Fields only the server deployment may set. A run config comes from an API
# caller, and these name server-side resources: occupancy_gpkg_path is a file
# the worker opens with sqlite3 and writes duct rows into (underground,
# drainage and hybrid runs). Every path that builds a config comes through
# config_from_dict -- run create/update/rerun, design engine settings, auto
# design and the worker -- so refusing it here refuses it everywhere, and a
# config stored before this check fails its run instead of opening the file.
# An empty value is how clients say "unset" and stays allowed.
SERVER_ONLY_FIELDS = frozenset({"occupancy_gpkg_path"})

# Underground road-intelligence settings (Phase 2), bounded so a run config can't push NaN, negative
# or absurd distances into corridor geometry (test plan SEC-INPUT-03).
_BOUNDED_NUMBERS = {
    "ug_lane_width_m": (2.0, 6.0),
    "ug_road_edge_setback_m": (0.0, 10.0),
    # Phase 5 (P5-S02)
    "ug_spacing_m": (10.0, 500.0),
    "ug_max_section_m": (20.0, 1000.0),
    "ug_significant_bend_deg": (10.0, 90.0),
    "ug_max_cumulative_bend_deg": (90.0, 720.0),
    "ug_cost_alert_per_homepass": (0.0, 10_000_000.0),
}
# Whole-number settings, bounded the same way and kept as integers
_BOUNDED_INTEGERS = {
    "ug_spare_capacity_pct": (0, 90),
    "ug_duct_ways": (1, 48),
}

# Optical budget settings (U55): types only, no planning bounds. A string made the run crash mid-trace
# (TypeError), and NaN / inf / a negative loss gave a meaningless verdict. Losses and the margin can't be
# negative; the launch power and the pass / marginal thresholds are dB levels and may be.
_OPTICAL_LOSSES = frozenset({"optical_splice_loss_db", "optical_connector_loss_db", "optical_engineering_margin_db"})
_OPTICAL_LEVELS = frozenset({"olt_launch_power_dbm", "optical_margin_pass_db", "optical_margin_marginal_db"})


def _finite_number(value: Any) -> bool:
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and value == value and value not in (float("inf"), float("-inf")))


def _check_optical(key: str, value: Any) -> None:
    from app.modules.fttx_designer.engine.config import OPTICAL_BUDGET_DB, OPTICAL_WAVELENGTHS
    if key in _OPTICAL_LOSSES and not (_finite_number(value) and value >= 0):
        raise InvalidFttxConfigError(f"{key} must be a number of 0 dB or more")
    if key in _OPTICAL_LEVELS and not _finite_number(value):
        raise InvalidFttxConfigError(f"{key} must be a number (dB)")
    if key == "optical_budget_class" and value not in OPTICAL_BUDGET_DB:
        raise InvalidFttxConfigError(f"optical_budget_class must be one of {', '.join(OPTICAL_BUDGET_DB)}")
    if key in ("optical_enabled", "optical_trace_table_enabled") and not isinstance(value, bool):
        raise InvalidFttxConfigError(f"{key} must be a boolean")
    if key == "optical_fiber_atten_db_per_km" and not (
            isinstance(value, dict) and set(OPTICAL_WAVELENGTHS) <= set(value)
            and all(isinstance(k, str) and _finite_number(v) and v >= 0 for k, v in value.items())):
        # every traced wavelength needs a figure: a missing one made fiber_loss_db raise mid-trace
        raise InvalidFttxConfigError(f"optical_fiber_atten_db_per_km must give each of {', '.join(OPTICAL_WAVELENGTHS)} "
                                     f"a number of 0 or more")
    if key == "optical_splitter_library" and not isinstance(value, dict):
        raise InvalidFttxConfigError("optical_splitter_library must be an object")
    # Planning ranges, the same as the tenant spec table's CHECKs (migration 0147), so a run config can't pick a
    # figure no datasheet would give (Phase 7 decision on U55)
    low_high = _OPTICAL_RANGES.get(key)
    if low_high and not (low_high[0] <= value <= low_high[1]):
        raise InvalidFttxConfigError(f"{key} must be from {low_high[0]:g} to {low_high[1]:g}")


_OPTICAL_RANGES = {
    "olt_launch_power_dbm": (-10.0, 15.0),
    "optical_splice_loss_db": (0.0, 1.0),
    "optical_connector_loss_db": (0.0, 2.0),
    "optical_engineering_margin_db": (0.0, 10.0),
}


class InvalidFttxConfigError(ValueError):
    """Raised for an unknown FTTXConfig field name or an invalid enum value."""


def config_from_dict(data: Dict[str, Any] | None) -> FTTXConfig:
    """Build an ``FTTXConfig`` by applying ``data`` as overrides on top of
    ``FTTXConfig()``'s own defaults. Raises ``InvalidFttxConfigError`` for
    an unknown field name or a string that doesn't match one of
    DeploymentType/CascadeArchitecture/PONArchitecture's values.
    """
    config = FTTXConfig()
    for key, value in (data or {}).items():
        if key not in _VALID_FIELDS:
            raise InvalidFttxConfigError(f"Unknown FTTXConfig field: {key!r}")
        if key in SERVER_ONLY_FIELDS:
            if value is None or value == "":
                continue
            raise InvalidFttxConfigError(
                f"{key!r} is managed by the server deployment and cannot be set in a run config"
            )
        if key == "splitter_pattern":
            if isinstance(value, str):
                raw = value.strip()
                try:
                    value = json.loads(raw) if raw.startswith("[") else raw.split(",")
                except json.JSONDecodeError as exc:
                    raise InvalidFttxConfigError(
                        "splitter_pattern must be a list or comma-separated string"
                    ) from exc
            allowed_splitters = {"1x2", "1x8", "1x9"}
            if (not isinstance(value, (list, tuple)) or not value
                    or any(not isinstance(item, str) or item.strip() not in allowed_splitters
                           for item in value)):
                raise InvalidFttxConfigError(
                    "splitter_pattern entries must be one of ['1x2', '1x8', '1x9']"
                )
            value = [item.strip() for item in value]
        if key in _BOUNDED_NUMBERS:
            low, high = _BOUNDED_NUMBERS[key]
            # compared as given (int and float compare exactly): float() of a huge JSON integer raises
            # OverflowError, a 500, before the range check could refuse it
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not (low <= value <= high):
                raise InvalidFttxConfigError(f"{key} must be a number from {low:g} to {high:g}")
            value = float(value)
        if key in _BOUNDED_INTEGERS:
            low, high = _BOUNDED_INTEGERS[key]
            if isinstance(value, bool) or not isinstance(value, int) or not (low <= value <= high):
                raise InvalidFttxConfigError(f"{key} must be a whole number from {low} to {high}")
        if key.startswith("optical_") or key == "olt_launch_power_dbm":
            _check_optical(key, value)
        if key == "ug_installation_method" and value not in ("duct", "blown", "direct_buried"):
            # §12.3: direct burial is a choice, never a default or a cost optimisation
            raise InvalidFttxConfigError("ug_installation_method must be one of duct, blown, direct_buried")
        if key == "ug_optimisation_profile" and value not in ("minimum_cost", "maximum_reuse", "balanced"):
            raise InvalidFttxConfigError("ug_optimisation_profile must be one of minimum_cost, maximum_reuse, balanced")
        if key == "ug_crossing_method" and value not in ("hdd", "open_cut"):
            raise InvalidFttxConfigError("ug_crossing_method must be one of hdd, open_cut")
        if key == "ug_allow_motorway_crossing" and not isinstance(value, bool):
            raise InvalidFttxConfigError("ug_allow_motorway_crossing must be a boolean")
        if key == "ug_design_mode" and value not in ("", None, "existing", "expansion", "greenfield"):
            raise InvalidFttxConfigError("ug_design_mode must be one of existing, expansion, greenfield")
        if key == "ug_design_mode" and value is None:
            value = ""
        if key == "ug_width_override_field" and (
                not isinstance(value, str) or not value.strip() or len(value) > 64 or not value.isprintable()):
            raise InvalidFttxConfigError("ug_width_override_field must be a field name of 1-64 printable characters")
        if key == "allow_documented_b2b_exceptions" and not isinstance(value, bool):
            raise InvalidFttxConfigError(
                "allow_documented_b2b_exceptions must be a boolean"
            )
        enum_cls = _ENUM_FIELDS.get(key)
        if enum_cls is not None and isinstance(value, str):
            try:
                value = enum_cls(value)
            except ValueError:
                valid = [e.value for e in enum_cls]
                raise InvalidFttxConfigError(
                    f"Invalid value {value!r} for {key!r} — expected one of {valid}"
                )
        setattr(config, key, value)
    if config.b2b_routing_mode == B2BRoutingMode.POLE_TO_POLE:
        if config.deployment_type != DeploymentType.AERIAL:
            raise InvalidFttxConfigError(
                "Pole-to-pole box routing is available only for aerial deployments"
            )
        if config.cascade_architecture == CascadeArchitecture.LEGACY:
            raise InvalidFttxConfigError(
                "Pole-to-pole box routing is available only with PCC cascading"
            )
    return config
