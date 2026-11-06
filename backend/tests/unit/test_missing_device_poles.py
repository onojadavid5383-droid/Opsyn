"""Physical support and proposal regressions for pole-to-pole designs."""

import pytest
from shapely.geometry import box

from app.modules.fttx_designer.engine.config import FTTXConfig
from app.modules.fttx_designer.engine.domain import FAT, FDT, Homepass, PoleStructure, RoadSegment
from app.modules.fttx_designer.engine.geometry_compat import (
    QgsCoordinateReferenceSystem,
    QgsGeometry,
    QgsPointXY,
)
from app.modules.fttx_designer.engine.spatial_utils import DistanceCalculator
from app.modules.fttx_designer.engine.structures import (
    propose_missing_device_poles,
    snap_to_structures,
)


class Logger:
    def __init__(self):
        self.messages = []

    def log(self, message):
        self.messages.append(message)

    def start_module(self, _name):
        pass

    def end_module(self, _name):
        pass


def point(x, y=0):
    return QgsPointXY(x, y)


def xy(value):
    return value.x(), value.y()


def fat(name="FAT-01A-01", x=9.39, y=0, wing="A"):
    return FAT(
        name=name,
        geometry=point(x, y),
        road_id=1,
        total_customers=1,
        cascade_order=1,
        from_device="FDT-01",
        to_device="",
        wing=wing,
        parent_fdt="FDT-01",
        customers=[1],
    )


def fixture(fats=None):
    fats = [fat()] if fats is None else fats
    road_geom = QgsGeometry.fromPolylineXY([point(-250), point(250)])
    roads = {1: RoadSegment(id=1, fid=1, geometry=road_geom, length=500)}
    pole = PoleStructure(id=273, name="P273", geometry=point(0))
    fdt = FDT(
        name="FDT-01",
        geometry=point(0),
        total_customers=len(fats),
        total_fat=len(fats),
        wing_a_count=len(fats),
        wing_b_count=0,
        fats=fats,
        primary_road_id=1,
        snapped_geometry=pole.geometry,
        support_geometry=pole.geometry,
        structure_name=pole.name,
        zone_geometry=QgsGeometry(box(-250, -25, 250, 25)),
    )
    homepasses = [Homepass(fid=1, geometry=point(20, 10), customer_count=1)]
    dist = DistanceCalculator(QgsCoordinateReferenceSystem("EPSG:32631"))
    return fdt, fats, homepasses, [pole], roads, FTTXConfig(), dist, Logger()


def propose(values):
    fdt, fats, homes, poles, roads, config, dist, logger = values
    return propose_missing_device_poles([fdt], fats, homes, poles, roads, config, dist, logger)


def test_unmounted_fat_939_metres_from_nearest_pole_gets_real_proposed_support():
    values = fixture()
    fdt, fats, _homes, poles, _roads, _config, dist, _logger = values
    device = fats[0]
    original_position = xy(device.geometry)

    proposed = propose(values)

    assert len(proposed) == 1
    assert proposed[0].status == "proposed"
    assert proposed[0].id != poles[0].id
    assert xy(device.support_geometry) == xy(proposed[0].geometry)
    assert dist.distance_points(device.support_geometry, device.geometry) <= 1.0
    assert xy(device.geometry) == original_position
    assert xy(fdt.support_geometry) == xy(poles[0].geometry)


def test_proposals_disabled_keeps_missing_support_explicit():
    values = fixture()
    values[5].allow_proposed_poles = False

    assert propose(values) == []
    assert values[1][0].support_geometry is None


@pytest.mark.parametrize("invalid_site", ["missing_road", "off_road", "customer_unreachable"])
def test_missing_support_proposal_does_not_bypass_geometry_constraints(invalid_site):
    values = fixture()
    _fdt, fats, homes, _poles, roads, _config, _dist, _logger = values
    if invalid_site == "missing_road":
        roads.clear()
    elif invalid_site == "off_road":
        fats[0].geometry = point(9.39, 100)
    else:
        homes[0].geometry = point(250, 10)

    assert propose(values) == []
    assert fats[0].support_geometry is None


def test_mounted_devices_do_not_generate_duplicate_supports():
    values = fixture()
    device = values[1][0]
    pole = values[3][0]
    device.support_geometry = pole.geometry
    device.structure_name = pole.name

    assert propose(values) == []
    assert xy(device.support_geometry) == xy(pole.geometry)


def test_unmounted_fdt_gets_a_support_even_without_fat_densification_demand():
    values = fixture(fats=[])
    device = values[0]
    device.geometry = point(30)
    device.snapped_geometry = None
    device.support_geometry = None
    device.structure_name = ""

    proposed = propose(values)

    assert len(proposed) == 1
    assert proposed[0].status == "proposed"
    assert xy(device.support_geometry) == xy(proposed[0].geometry)
    assert xy(device.geometry) == (30, 0)


def test_fan_out_preserves_the_physical_support_anchor():
    values = fixture([fat(x=-1), fat(name="FAT-01B-01", x=-2, wing="B")])
    fdt, fats, _homes, poles, roads, _config, dist, logger = values

    snap_to_structures([fdt], fats, [], poles, roads, dist, logger)

    for device in fats:
        assert xy(device.support_geometry) == xy(poles[0].geometry)
        assert dist.distance_points(device.snapped_geometry, device.support_geometry) == pytest.approx(0.5)


def test_customer_reach_fallback_clears_the_physical_support():
    values = fixture([fat(x=-1), fat(name="FAT-01B-01", x=-2, wing="B")])
    fdt, fats, homes, poles, roads, _config, dist, logger = values
    homes[0].geometry = point(-150.999, 1)
    fats[1].customers = []

    snap_to_structures([fdt], fats, homes, poles, roads, dist, logger)

    assert xy(fats[0].snapped_geometry) == xy(fats[0].geometry)
    assert fats[0].structure_name == ""
    assert fats[0].support_geometry is None
    assert xy(fats[1].support_geometry) == xy(poles[0].geometry)
