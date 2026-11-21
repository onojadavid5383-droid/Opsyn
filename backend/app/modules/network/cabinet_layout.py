"""Logical cabinet positions and their explicitly installed termination ports."""
from uuid import UUID, uuid5

MODULE_SIZES = (12, 24, 48)
DEFAULT_MODULE_SIZE = 24
MAX_POSITIONS = 4096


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
