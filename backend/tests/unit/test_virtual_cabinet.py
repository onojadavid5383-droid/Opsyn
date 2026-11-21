from uuid import UUID, uuid4

import pytest

from app.modules.network.cabinet_layout import layout, module_size
from app.modules.network.topology import fibre_identity, fibres_for


@pytest.mark.parametrize(("capacity", "count"), [(144, 6), (288, 12), (576, 24)])
def test_cabinet_presets_number_and_identify_slots(capacity, count):
    cabinet = uuid4()
    modules = layout(cabinet, capacity, module_size(capacity, None))
    positions = [position for module in modules for position in module["positions"]]
    assert len(modules) == count
    assert [p["no"] for p in positions] == list(range(1, capacity + 1))
    assert positions[54]["label"] == "T03/P07"
    assert len({UUID(p["id"]) for p in positions}) == capacity
    assert layout(cabinet, capacity + 24, 24)[:count] == modules


@pytest.mark.parametrize("size", [12, 48])
def test_configurable_module_width(size):
    assert len(layout(uuid4(), 144, size)) == 144 // size


def test_never_infers_layout_from_missing_capacity():
    assert module_size(None, None) is None
    assert module_size(50, None) is None


def test_cable_identity_shares_tube_and_core_numbering():
    assert [fibre_identity(n)["colour"] for n in (1, 2, 12, 13)] == ["Blue", "Orange", "Aqua", "Blue"]
    assert fibre_identity(31)["tube_colour"] == "Green"
    assert fibre_identity(31)["colour"] == "Red"
    assert (fibre_identity(145)["tube_no"], fibre_identity(145)["tube_group"]) == (13, 2)
    assert (fibre_identity(289)["tube_no"], fibre_identity(289)["tube_group"]) == (25, 3)
    recorded = fibres_for(24, {13: {"status": "FAULTY"}}, 6)[12]
    assert recorded == {**fibre_identity(13, 6), "status": "FAULTY", "recorded": True}
    assert (recorded["tube_no"], recorded["position"]) == (3, 1)
