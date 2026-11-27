"""Logical cabinet positions and their explicitly installed termination ports."""
import json
from typing import Literal
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

MODULE_SIZES = (12, 24, 48)
DEFAULT_MODULE_SIZE = 24
MAX_POSITIONS = 4096
CONFIGURATION_KEY = "_cabinet_configuration"


class CabinetConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["standard", "custom"]
    connector: Literal["SC", "LC"]
    polish: Literal["APC", "UPC"]
    arrangement: Literal["separate", "integrated"] = "separate"
    adapter: Literal["simplex", "duplex"] | None = None
    adapters_per_tray: int | None = Field(default=None, strict=True, ge=1, le=48)
    termination_trays: int | None = Field(default=None, strict=True, ge=1, le=576)
    splice_capacity: Literal[12, 24, 48] = 24
    distribution_trays: int | None = Field(default=None, strict=True, ge=1, le=576)
    additional_trays: int = Field(default=0, strict=True, ge=0, le=576)


def calculate(capacity: int | None, config: CabinetConfiguration) -> dict:
    if capacity not in (144, 288, 576):
        raise ValueError("Choose 144F, 288F or 576F for a configured cabinet.")
    custom = config.mode == "custom"
    default_adapter = "simplex" if config.connector == "SC" else "duplex"
    adapter = (config.adapter or default_adapter) if custom else default_adapter
    adapters = (config.adapters_per_tray or 12) if custom else 12
    ports_per_adapter = 2 if adapter == "duplex" else 1
    ports_per_tray = adapters * ports_per_adapter
    required = (capacity + ports_per_tray - 1) // ports_per_tray
    trays = (config.termination_trays or required) if custom else required
    splice_capacity = config.splice_capacity if custom else 24
    required_distribution = (capacity + splice_capacity - 1) // splice_capacity
    distribution = (config.distribution_trays or required_distribution) if custom else required_distribution
    additional = config.additional_trays if custom else 0
    arrangement = config.arrangement if custom else "separate"
    positions = trays * ports_per_tray
    if positions < capacity or positions > MAX_POSITIONS:
        raise ValueError(f"Termination positions must cover design capacity and total at most {MAX_POSITIONS}.")
    if distribution < required_distribution:
        raise ValueError("Distribution splice trays must cover the design fibre capacity.")
    splice_trays = distribution + additional
    return dict(mode=config.mode, connector=config.connector, polish=config.polish, adapter=adapter,
                adapters_per_tray=adapters, ports_per_adapter=ports_per_adapter, ports_per_tray=ports_per_tray,
                termination_trays=trays, total_adapters=trays * adapters, total_positions=positions,
                installed_ports=capacity, spare_positions=positions - capacity,
                splice_capacity=splice_capacity, distribution_trays=distribution, additional_trays=additional,
                splice_trays=splice_trays, arrangement=arrangement,
                physical_trays=max(trays, distribution) + additional if arrangement == "integrated" else trays + splice_trays)


def configured_layout(asset_id: UUID, plan: dict) -> list[dict]:
    per_tray = plan["ports_per_tray"]
    per_adapter = plan["ports_per_adapter"]
    modules = []
    for tray in range(1, plan["termination_trays"] + 1):
        tray_label = f"T{tray:02d}"
        positions = []
        for local in range(per_tray):
            number = (tray - 1) * per_tray + local + 1
            adapter = f"A{local // per_adapter + 1:02d}"
            positions.append({
                "id": str(uuid5(asset_id, f"cabinet-port:{number}")),
                "label": f"P{number:03d}",
                "no": number,
                "tray_label": tray_label,
                "adapter_label": adapter,
                "adapter_position": f"{adapter}-{'AB'[local % 2]}" if per_adapter == 2 else adapter,
            })
        adapters = [
            {"label": pair[0]["adapter_label"], "port_position_ids": [p["id"] for p in pair]}
            for start in range(0, per_tray, per_adapter)
            for pair in [positions[start:start + per_adapter]]
        ]
        modules.append({"label": tray_label, "positions": positions, "adapters": adapters})
    return modules


async def provision(db, asset, plan: dict) -> None:
    positions = [p for module in configured_layout(asset.id, plan) for p in module["positions"]
                 if p["no"] <= plan["installed_ports"]]
    connector = f'{plan["connector"]}_{plan["polish"]}'
    for p in positions:
        p["attributes"] = {"connector_type": connector, "tray_label": p["tray_label"],
                           "adapter_label": p["adapter_label"], "adapter_position": p["adapter_position"]}
    await db.execute(text("""
        INSERT INTO net_ports (id, tenant_id, asset_id, port_label, port_no, port_type, direction, attributes, source_table)
        SELECT x.id, :tenant, :asset, x.label, x.no, 'CABINET', 'BIDI', x.attributes, 'cabinet_configuration'
        FROM jsonb_to_recordset(CAST(:positions AS jsonb)) AS x(id uuid, label text, no int, attributes jsonb)
    """), {"tenant": asset.tenant_id, "asset": asset.id, "positions": json.dumps(positions)})
    await db.execute(text("""
        INSERT INTO net_splice_trays (tenant_id, asset_id, tray_no, capacity, created_by)
        SELECT :tenant, :asset, tray, :capacity, :actor FROM generate_series(1, CAST(:count AS integer)) AS tray
    """), {"tenant": asset.tenant_id, "asset": asset.id, "capacity": plan["splice_capacity"],
           "actor": asset.created_by, "count": plan["splice_trays"]})


def module_size(capacity: int | None, recorded: int | None) -> int | None:
    if recorded is not None:
        return recorded
    return DEFAULT_MODULE_SIZE if capacity in (144, 288, 576) else None


def layout(asset_id: UUID, capacity: int, size: int) -> list[dict]:
    return [
        {
            "label": f"T{module:02d}",
            "positions": [
                {
                    "id": str(uuid5(asset_id, f"cabinet-port:{first + local}")),
                    "label": f"T{module:02d}/P{local + 1:02d}",
                    "no": first + local,
                }
                for local in range(size)
            ],
        }
        for module, first in enumerate(range(1, capacity + 1, size), 1)
    ]
