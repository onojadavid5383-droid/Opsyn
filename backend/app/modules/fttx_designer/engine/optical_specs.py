"""Optical equipment specifications for a run (underground plan §13.5, §15; Phase 7).

The optical trace (optical.py) reads its parameters from FTTXConfig's optical_* fields, which default to
documented planning values. An ``OpticalSpecs`` carries the tenant's confirmed equipment figures (loaded
server-side, never taken from the run config) and replaces those fields for the run. Its presence is what makes
the optical results final-ready; without it every optical result is preliminary (P7-E03), whatever the client
sends (P7-S02).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Dict

OPTICAL_SPEC_FIELDS = (
    "olt_launch_power_dbm", "optical_budget_class", "optical_splitter_library", "optical_fiber_atten_db_per_km",
    "optical_splice_loss_db", "optical_connector_loss_db", "optical_engineering_margin_db",
)


@dataclass(frozen=True)
class OpticalSpecs:
    values: Dict[str, Any] = field(default_factory=dict)
    source: str = "tenant"          # where the figures came from (e.g. the catalogue entry's code)

    def __post_init__(self):
        unknown = set(self.values) - set(OPTICAL_SPEC_FIELDS)
        if unknown:
            raise ValueError(f"unknown optical spec field(s): {sorted(unknown)}")


def apply_specs(config, specs: "OpticalSpecs"):
    """A copy of ``config`` with the confirmed equipment figures in place of its optical defaults."""
    return dataclasses.replace(config, **dict(specs.values))
