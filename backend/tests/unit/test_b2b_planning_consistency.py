"""Planning and final box-to-box validation must agree.

Behavioural tests for the B2B corrective plan: every fixture is a small road
network built with the engine's own geometry layer, routed by the real
CableRouter, measured by the real NetworkDistanceOracle and judged by the real
validation gates — no mocked distances.
"""

import itertools

import pytest

from app.modules.fttx_designer.engine.cable_routing import (
    CableRouter,
    NetworkDistanceOracle,
    route_fdt_to_fats,
)
from app.modules.fttx_designer.engine.distance_oracle import (
    _network_distance,
    clear_distance_oracle,
    install_distance_oracle,
)
from app.modules.fttx_designer.engine.domain import FAT, FDT, RoadSegment
from app.modules.fttx_designer.engine.final_settle import settle_wings_on_final_endpoints
from app.modules.fttx_designer.engine.geometry_compat import (
    QgsCoordinateReferenceSystem,
    QgsGeometry,
    QgsPointXY,
    QgsVectorLayer,
)
from app.modules.fttx_designer.engine.hop_limits import _b2b_endpoint
from app.modules.fttx_designer.engine.spatial_utils import DistanceCalculator
from app.modules.fttx_designer.engine.wing_chain import (
    _ordered_wing_fats,
    _wing_chain_objective,
    reset_repair_move_ledger,
)


class FakeLogger:
    def __init__(self):
        self.messages = []

    def start_module(self, _name):
        pass

    def end_module(self, _name):
        pass

    def log(self, message):
        self.messages.append(message)

    def error(self, message):
        self.messages.append(message)


class Net:
    """A road network with a live routing graph and an installed oracle."""

    def __init__(self, roads):
        crs = QgsCoordinateReferenceSystem("EPSG:32631")
        self.geoms = {
            rid: QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in pts])
            for rid, pts in roads.items()
        }
        self.roads = {
            rid: RoadSegment(id=rid, geometry=g, fid=rid, length=g.length())
            for rid, g in self.geoms.items()
        }
        layer = QgsVectorLayer.from_records(
            [{"geometry": g, "road_id": rid} for rid, g in self.geoms.items()], crs=crs,
        )
        self.layer = layer
        self.dist_calc = DistanceCalculator(crs)
        self.router = CableRouter(layer, self.dist_calc, roads=self.roads)
        self.oracle = NetworkDistanceOracle(self.router, dist_calc=self.dist_calc)
        self.fdts = []
        self.extra = []      # candidate FATs not (yet) in any FDT, still tied in
        install_distance_oracle(self.oracle)

    def rebuild(self):
        """Tie every current device endpoint into the graph, as the pipeline does."""
        pts, road_ids = [], {}
        for fdt in self.fdts:
            for dev, rid in [(fdt, fdt.primary_road_id)] + [(f, f.road_id) for f in fdt.fats]:
                p = _b2b_endpoint(dev)
                pts.append(p)
                road_ids[(round(p.x(), 6), round(p.y(), 6))] = rid
        for fat in self.extra:
            p = _b2b_endpoint(fat)
            pts.append(p)
            road_ids[(round(p.x(), 6), round(p.y(), 6))] = fat.road_id
        self.router.build_master_graph(pts, point_road_ids=road_ids)
        self.oracle.refresh()


def make_fat(name, xy, road_id, wing="A", seq=1, endpoint=None):
    pt = QgsPointXY(*xy)
    end = QgsPointXY(*endpoint) if endpoint else pt
    return FAT(
        name=name, geometry=pt, road_id=road_id, total_customers=7,
        cascade_order=seq, from_device="", to_device="", wing=wing,
        fat_sequence=f"{seq:02d}", snapped_geometry=end, offset_geometry=end,
    )


def make_fdt(name, xy, road_id, fats, serial="01"):
    fdt = FDT(
        name=name, geometry=QgsPointXY(*xy), total_customers=7 * len(fats),
        total_fat=len(fats), wing_a_count=0, wing_b_count=0, fdt_serial=serial,
        fats=list(fats), primary_road_id=road_id, snapped_geometry=QgsPointXY(*xy),
    )
    for fat in fats:
        fat.parent_fdt = name
    return fdt


@pytest.fixture(autouse=True)
def _isolate_engine_globals():
    reset_repair_move_ledger()
    yield
    clear_distance_oracle()
    reset_repair_move_ledger()


def _wing_names(fdt, wing):
    return [f.name for f in _ordered_wing_fats(fdt, wing)]


# ── Chunk 1: final endpoints decide order; planning metric == routed metric ──

def test_oracle_counts_device_stubs_exactly_like_the_routed_cable():
    """A pole 6 m off the road: the cable runs pole->road->road->pole. The
    oracle used for every planning decision must report that same length."""
    net = Net({1: [(0, 0), (100, 0)], 2: [(100, 0), (100, 100)]})
    a = make_fat("A", (20, 0), 1, endpoint=(20, 6))
    b = make_fat("B", (100, 60), 2, endpoint=(106, 60))
    fdt = make_fdt("FDT-01", (0, 0), 1, [a, b])
    net.fdts = [fdt]
    net.rebuild()

    decided = net.oracle.distance(_b2b_endpoint(a), _b2b_endpoint(b))
    geometry, routed = net.router.find_shortest_path_points(
        _b2b_endpoint(a), _b2b_endpoint(b), start_road_id=1, end_road_id=2)

    assert not geometry.isEmpty()
    assert routed == pytest.approx(6 + 80 + 60 + 6)
    assert decided == pytest.approx(routed, abs=1e-6)


def _snap_reversal_fixture():
    """Three FATs on one 1 km road. Before snapping the identity order a,b,c
    is ideal; snapping moves them so that order now has a 300 m first hop."""
    net = Net({1: [(x, 0) for x in range(0, 1001, 50)]})
    a = make_fat("a", (100, 0), 1, seq=1, endpoint=(300, 4))
    b = make_fat("b", (200, 0), 1, seq=2, endpoint=(200, 4))
    c = make_fat("c", (300, 0), 1, seq=3, endpoint=(100, 4))
    fdt = make_fdt("FDT-01", (0, 0), 1, [a, b, c])
    net.fdts = [fdt]
    return net, fdt


def test_snapping_that_reverses_the_best_order_is_resettled_and_routed_optimally():
    net, fdt = _snap_reversal_fixture()
    net.rebuild()
    # The pre-settle (pre-snap) order is now non-compliant on final endpoints.
    shipped_before = _ordered_wing_fats(fdt, "A")
    assert [f.name for f in shipped_before] == ["a", "b", "c"]
    assert _wing_chain_objective(fdt, shipped_before)[0] > 0

    summary = settle_wings_on_final_endpoints(
        [fdt], FakeLogger(), net.rebuild, roads=net.roads, dist_calc=net.dist_calc)

    shipped = _ordered_wing_fats(fdt, "A")
    best = min(itertools.permutations(shipped),
               key=lambda p: _wing_chain_objective(fdt, list(p)))
    assert _wing_chain_objective(fdt, shipped) == _wing_chain_objective(fdt, list(best))
    assert _wing_chain_objective(fdt, shipped)[0] == 0.0
    assert [f.geometry.x() for f in shipped] == [300, 200, 100]   # c, b, a by identity
    assert summary["reordered_wings"] == 1
    assert summary["endpoints_moved"] == 0

    cables = route_fdt_to_fats([fdt], net.router, FakeLogger())
    assert [c.end_device for c in cables] == [f.name for f in shipped]
    prev = _b2b_endpoint(fdt)
    for cable, fat in zip(cables, shipped):
        decided = _network_distance(prev, _b2b_endpoint(fat), dist_calc=net.dist_calc)
        assert cable.length == pytest.approx(decided, abs=1e-6)
        assert cable.length <= 250.0
        prev = _b2b_endpoint(fat)


def test_post_snap_settle_preserves_membership_and_is_deterministic():
    names = []
    for _ in range(2):
        reset_repair_move_ledger()
        net, fdt = _snap_reversal_fixture()
        members_before = {id(f) for f in fdt.fats}
        settle_wings_on_final_endpoints(
            [fdt], FakeLogger(), net.rebuild, roads=net.roads, dist_calc=net.dist_calc)
        assert {id(f) for f in fdt.fats} == members_before
        assert fdt.total_fat == 3 and fdt.wing_a_count == 3
        chain = _ordered_wing_fats(fdt, "A")
        assert chain[0].from_device == fdt.name
        assert all(chain[i].to_device == chain[i + 1].name for i in range(len(chain) - 1))
        names.append([(f.name, f.geometry.x()) for f in chain])
        clear_distance_oracle()
    assert names[0] == names[1]


# ── Chunk 2: one detour rule, enforced by planning and by the final audit ────

from app.modules.fttx_designer.engine.domain import CableSegment  # noqa: E402
from app.modules.fttx_designer.engine.errors import ValidationError  # noqa: E402
from app.modules.fttx_designer.engine.hop_limits import (  # noqa: E402
    b2b_detour_excess,
    is_b2b_detour,
)
from app.modules.fttx_designer.engine.repair.wing_repair import (  # noqa: E402
    _repair_wing_membership_by_swap,
)
from app.modules.fttx_designer.engine.validation import (  # noqa: E402
    audit_b2b_detours,
    report_b2b_detours,
    validate_box_to_box_cable_constraints,
)
from app.modules.fttx_designer.engine.wing_chain import (  # noqa: E402
    _apply_explicit_wing_order,
    _best_valid_wing_insertion,
    _optimal_wing_order,
    _wing_chain_violations,
)
from app.modules.fttx_designer.engine.wing_assignment import (  # noqa: E402
    create_fdt_wing_cascades,
)

# A city block: main road y=0 (x 0..300), connector x=300 (y 0..50) and a
# parallel street y=50 running back west to x=150.
#   Q (250,0) and P (250,50) are 50 m apart but 150 m by road: 3.0x, a detour
#   well under the 250 m hop limit.
#   R (170,50) sits on the parallel street; Q->R is 230 m for 94 m (2.44x, ok).
BLOCK = {1: [(0, 0), (300, 0)], 2: [(300, 0), (300, 50)], 3: [(300, 50), (150, 50)]}


def _block(wing_a, wing_b=(), extra=()):
    net = Net(BLOCK)
    pos = {"Q": ((250, 0), 1), "P": ((250, 50), 3), "R": ((170, 50), 3)}
    fats = {}
    for wing, names in (("A", wing_a), ("B", wing_b)):
        for seq, n in enumerate(names, start=1):
            fats[n] = make_fat(n, pos[n][0], pos[n][1], wing=wing, seq=seq)
    fdt = make_fdt("FDT-01", (200, 0), 1, list(fats.values()))
    for n in extra:
        fats[n] = make_fat(n, pos[n][0], pos[n][1], wing="", seq=9)
        net.extra.append(fats[n])
    net.fdts = [fdt]
    net.rebuild()
    return net, fdt, fats


def _route_and_audit(net, fdt):
    cables = route_fdt_to_fats([fdt], net.router, FakeLogger())
    return cables, audit_b2b_detours(cables, net.dist_calc, FakeLogger())


def test_detour_threshold_boundaries_are_inclusive_and_shared():
    assert is_b2b_detour(120.0, 48.0)                 # exactly 2.5x and exactly 120 m
    assert not is_b2b_detour(119.99, 47.99)           # ratio ok-ish but under 120 m
    assert not is_b2b_detour(120.0, 48.01)            # 120 m but just under 2.5x
    assert not is_b2b_detour(500.0, 0.01)             # coincident endpoints
    assert not is_b2b_detour(500.0, 0.0)
    for routed, straight in [(120.0, 48.0), (119.99, 47.99), (120.0, 48.01), (229.54, 86.85)]:
        assert (b2b_detour_excess(routed, straight) > 0) == is_b2b_detour(routed, straight)

    def cable(routed, straight):
        g = QgsGeometry.fromPolylineXY([QgsPointXY(0, 0), QgsPointXY(straight, 0)])
        return CableSegment(name=f"c{routed}", start_device="a", end_device="b",
                            geometry=g, length=routed, fdt_id="FDT-01")
    flagged = audit_b2b_detours([cable(120.0, 48.0), cable(119.99, 47.99),
                                 cable(120.0, 48.01)], DistanceCalculator(
                                     QgsCoordinateReferenceSystem("EPSG:32631")), FakeLogger())
    assert [s["name"] for s in flagged] == ["c120.0"]


def test_hop_under_250m_that_is_a_detour_is_a_planning_violation_and_flagged_by_the_audit():
    net, fdt, f = _block(["Q", "P"])
    violations = _wing_chain_violations(fdt, [f["Q"], f["P"]], dist_calc=net.dist_calc)
    assert [(v[1].name, round(v[2], 6)) for v in violations] == [("P", 150.0)]
    assert violations[0][2] < 250.0

    cables, suspects = _route_and_audit(net, fdt)
    hop = next(c for c in cables if c.end_device == "P")
    assert hop.length == pytest.approx(150.0)
    assert [s["to"] for s in suspects] == ["P"]
    # Advisory, as in the source script: logged and tagged on the cable, while
    # the length gate — which this 150 m hop passes — decides.
    logger = FakeLogger()
    assert report_b2b_detours(suspects, b2b_cables=cables, logger=logger)["undetermined"] == suspects
    assert hop.core_info["detour_suspect"] and hop.core_info["detour_cause"] == "undetermined"
    assert any(m.startswith("WARNING [B2B_DETOUR]") for m in logger.messages)
    validate_box_to_box_cable_constraints(cables, FakeLogger(), allow_documented_exceptions=False)


def test_ordering_prefers_the_compliant_chain_over_a_shorter_detour_chain():
    net, fdt, f = _block(["Q", "P", "R"])
    shorter_detour = [f["Q"], f["P"], f["R"]]
    compliant = [f["Q"], f["R"], f["P"]]
    assert _wing_chain_objective(fdt, shorter_detour)[1] < _wing_chain_objective(fdt, compliant)[1]
    assert _wing_chain_objective(fdt, shorter_detour)[0] > 0
    assert _wing_chain_objective(fdt, compliant)[0] == 0.0

    assert [x.name for x in _optimal_wing_order(fdt, [f["Q"], f["P"], f["R"]])] == ["Q", "R", "P"]

    create_fdt_wing_cascades([fdt], FakeLogger(), dist_calc=net.dist_calc)
    shipped = _ordered_wing_fats(fdt, "A")
    assert [x.geometry.x() for x in shipped] == [250, 170, 250]
    cables, suspects = _route_and_audit(net, fdt)
    assert suspects == []
    assert all(c.length <= 250.0 for c in cables)


def test_insertion_and_wing_swap_repair_account_for_detours():
    net, fdt, f = _block(["Q", "R"], extra=["P"])
    best = _best_valid_wing_insertion(fdt, f["P"], dist_calc=net.dist_calc)
    assert best is not None
    _cost, wing_a, wing_b = best
    assert [x.name for x in wing_a] == ["Q", "R", "P"]

    clear_distance_oracle()
    reset_repair_move_ledger()
    net, fdt, f = _block(["Q", "P"], ["R"])
    applied = _repair_wing_membership_by_swap([fdt], FakeLogger(), roads=net.roads,
                                              dist_calc=net.dist_calc)
    assert applied == 1
    for wing in ("A", "B"):
        assert _wing_chain_violations(fdt, _ordered_wing_fats(fdt, wing),
                                      dist_calc=net.dist_calc) == []
    cables, suspects = _route_and_audit(net, fdt)
    assert suspects == []


def test_unavoidable_detour_is_reported_not_hidden():
    """Q and P alone: every order contains the Q-P hop or a detour first hop."""
    net, fdt, f = _block(["Q", "P"])
    create_fdt_wing_cascades([fdt], FakeLogger(), dist_calc=net.dist_calc)
    shipped = _ordered_wing_fats(fdt, "A")
    assert _wing_chain_objective(fdt, shipped)[0] > 0
    assert _wing_chain_violations(fdt, shipped, dist_calc=net.dist_calc)
    cables, suspects = _route_and_audit(net, fdt)
    assert suspects
    report_b2b_detours(suspects, b2b_cables=cables)
    assert [c.name for c in cables if c.core_info.get("detour_suspect")] == [s["name"] for s in suspects]


# ── Chunk 3: wing membership repair that ordering cannot do ──────────────────

from app.modules.fttx_designer.engine.config import CapacityProfile  # noqa: E402
from app.modules.fttx_designer.engine.fdt_boundary import _enforce_fdt_boundaries  # noqa: E402
from app.modules.fttx_designer.engine.repair.outlier_repair import (  # noqa: E402
    _repair_fdt_outliers_by_relay,
)
from app.modules.fttx_designer.engine.repair.wing_repair import (  # noqa: E402
    _cluster_relay_repair,
    _repair_wing_chain_continuity,
)
from app.modules.fttx_designer.engine.wing_chain import (  # noqa: E402
    _ownership_change_keeps_reachability,
    _wing_chain_is_valid,
)

# Three FATs per FDT, both at MIN and MAX: no single-FAT move is ever legal.
TIGHT = CapacityProfile(pon_count=1, wings=("A", "B"), max_fat_per_wing=4,
                        max_fat_per_fdt=3, max_fdt_capacity=24, cores_per_fdt=2,
                        min_fat_per_fdt=3)
LOOSE = CapacityProfile(pon_count=1, wings=("A", "B"), max_fat_per_wing=4,
                        max_fat_per_fdt=3, max_fdt_capacity=24, cores_per_fdt=2,
                        min_fat_per_fdt=1)
LONG_ROAD = {1: [(x, 0) for x in range(0, 1201, 50)]}


def _crossed_clusters():
    """FDT-S at x=0 owns s1 plus a two-FAT cluster at x~900; FDT-T at x=1000
    owns t3 plus a two-FAT cluster at x~130. Each wing has an ~800 m hop."""
    net = Net(LONG_ROAD)
    s = make_fdt("FDT-S", (0, 0), 1, [make_fat("s1", (60, 0), 1, seq=1),
                                      make_fat("k1", (900, 0), 1, seq=2),
                                      make_fat("k2", (930, 0), 1, seq=3)], serial="01")
    t = make_fdt("FDT-T", (1000, 0), 1, [make_fat("t3", (1050, 0), 1, seq=1),
                                         make_fat("t1", (120, 0), 1, seq=2),
                                         make_fat("t2", (150, 0), 1, seq=3)], serial="02")
    net.fdts = [s, t]
    net.rebuild()
    return net, s, t


def _all_valid(fdts, dist_calc):
    return all(_wing_chain_is_valid(f, _ordered_wing_fats(f, w), dist_calc=dist_calc)
               for f in fdts for w in ("A", "B"))


def test_wing_no_ordering_can_fix_is_fixed_by_a_cluster_relay():
    net, s, t = _crossed_clusters()
    s_members = list(s.fats)
    assert not any(_wing_chain_is_valid(s, list(p), dist_calc=net.dist_calc)
                   for p in itertools.permutations(s_members))
    every_fat = {id(f) for f in s.fats + t.fats}

    logger = FakeLogger()
    _repair_wing_chain_continuity([s, t], logger, roads=net.roads,
                                  dist_calc=net.dist_calc, profile=TIGHT)

    assert any("CHAIN_REPAIR_CLUSTER_RELAY" in m for m in logger.messages)
    assert _all_valid([s, t], net.dist_calc)
    assert len(s.fats) == 3 and len(t.fats) == 3                       # capacity kept
    assert {id(f) for f in s.fats + t.fats} == every_fat                # complete
    assert len({id(f) for f in s.fats} & {id(f) for f in t.fats}) == 0  # unique
    assert sorted(f.geometry.x() for f in s.fats) == [60, 120, 150]
    assert sorted(f.geometry.x() for f in t.fats) == [900, 930, 1050]
    for fdt in (s, t):
        assert all(f.parent_fdt == fdt.name for f in fdt.fats)
    cables = route_fdt_to_fats([s, t], net.router, FakeLogger(), profile=TIGHT)
    validate_box_to_box_cable_constraints(cables, FakeLogger(), allow_documented_exceptions=False)
    assert audit_b2b_detours(cables, net.dist_calc, FakeLogger()) == []


def test_cluster_relay_is_deterministic():
    results = []
    for _ in range(2):
        reset_repair_move_ledger()
        net, s, t = _crossed_clusters()
        _repair_wing_chain_continuity([s, t], FakeLogger(), roads=net.roads,
                                      dist_calc=net.dist_calc, profile=TIGHT)
        results.append([(fdt.name, [(f.name, f.geometry.x()) for f in fdt.fats]) for fdt in (s, t)])
        clear_distance_oracle()
    assert results[0] == results[1]


def test_cluster_relay_that_would_invalidate_the_destination_is_rejected():
    """The cluster at x~600 is 400 m from FDT-T: taking it would break T."""
    net = Net(LONG_ROAD)
    s = make_fdt("FDT-S", (0, 0), 1, [make_fat("s1", (60, 0), 1, seq=1),
                                      make_fat("k1", (600, 0), 1, seq=2),
                                      make_fat("k2", (620, 0), 1, seq=3)], serial="01")
    t = make_fdt("FDT-T", (1100, 0), 1, [make_fat("t1", (1050, 0), 1, seq=1),
                                         make_fat("t2", (1150, 0), 1, seq=2),
                                         make_fat("t3", (1200, 0), 1, seq=3)], serial="02")
    net.fdts = [s, t]
    net.rebuild()
    before = [(fdt.name, [id(f) for f in fdt.fats]) for fdt in (s, t)]

    assert _cluster_relay_repair(s, "A", 1, [s, t], FakeLogger(), roads=net.roads,
                                 dist_calc=net.dist_calc, profile=TIGHT) is False
    assert [(fdt.name, [id(f) for f in fdt.fats]) for fdt in (s, t)] == before


# Detour trap for the FDT-level passes: X (250,50) is 150 m by road from FDT-T
# (250,0) but only 50 m straight (3.0x), and 250 m from its own FDT-S (0,50).
TRAP = {1: [(0, 0), (300, 0)], 2: [(300, 0), (300, 50)], 3: [(300, 50), (0, 50)]}


def _trap():
    net = Net(TRAP)
    x = make_fat("X", (250, 50), 3, seq=2)
    s = make_fdt("FDT-S", (0, 50), 3, [make_fat("Y", (20, 50), 3, seq=1), x], serial="01")
    t = make_fdt("FDT-T", (250, 0), 1, [make_fat("Z", (200, 0), 1, seq=1)], serial="02")
    net.fdts = [s, t]
    net.rebuild()
    return net, s, t, x


def test_relay_and_boundary_moves_that_would_create_a_detour_are_rejected():
    net, s, t, x = _trap()
    assert not _ownership_change_keeps_reachability([(x, s, t)], dist_calc=net.dist_calc)

    logger = FakeLogger()
    _repair_fdt_outliers_by_relay([s, t], logger, roads=net.roads,
                                  dist_calc=net.dist_calc, profile=LOOSE)
    assert x in s.fats and x not in t.fats
    assert any("FAT=X" in m and "WOULD_BREAK_B2B_HOP_RULES" in m for m in logger.messages)

    clear_distance_oracle()
    net, s, t, x = _trap()
    logger = FakeLogger()
    _enforce_fdt_boundaries([s, t], net.dist_calc, logger, roads=net.roads, profile=LOOSE)
    assert x in s.fats and x not in t.fats
    assert any("FAT=X" in m and "WOULD_BREAK_B2B_HOP_RULES" in m for m in logger.messages)


def test_cascade_relay_search_is_bounded_when_no_chain_exists(monkeypatch):
    """Eleven full FDTs close together: every displacement is a legal
    insertion, so the DFS fans out at every level, yet no FDT has spare
    capacity to end a chain. Unbounded, this search grows exponentially. The
    stranded FAT sits 1.1 km down its own wing, so removing it is a genuine
    improvement and the search does run."""
    from app.modules.fttx_designer.engine.repair import wing_repair
    from app.modules.fttx_designer.engine.repair.repair_context import RepairContext

    net = Net({1: [(x, 0) for x in range(-1000, 2401, 10)]})
    source = make_fdt("FDT-00", (-1000, 0), 1, [make_fat("s1", (-980, 0), 1, seq=1),
                                                make_fat("bad", (120, 0), 1, seq=2)])
    others = [
        make_fdt(f"FDT-{i:02d}", (100 * i, 0), 1,
                 [make_fat(f"f{i}-{k}", (100 * i + 20 * k, 0), 1, seq=k) for k in (1, 2, 3)],
                 serial=f"{i:02d}")
        for i in range(1, 12)
    ]
    net.fdts = [source] + others
    net.rebuild()
    bad = next(f for f in source.fats if f.name == "bad")
    before = [(fdt.name, [f.name for f in fdt.fats]) for fdt in net.fdts]

    probed, real = [], wing_repair._best_valid_wing_insertion

    def counting(fdt, fat, **kwargs):
        probed.append(fdt.name)
        return real(fdt, fat, **kwargs)

    monkeypatch.setattr(wing_repair, "_best_valid_wing_insertion", counting)
    monkeypatch.setattr(wing_repair, "MAX_CASCADE_RELAY_EVALUATIONS", 200)
    ctx = RepairContext()
    assert not wing_repair._cascade_relay_repair(
        bad, source, net.fdts, FakeLogger(), roads=net.roads, dist_calc=net.dist_calc,
        max_depth=4, profile=LOOSE, ctx=ctx)

    assert len(probed) == 200
    assert set(probed) <= {f"FDT-{i:02d}" for i in range(1, 1 + wing_repair.MAX_CASCADE_RELAY_NEIGHBOURS)}
    assert ctx.blocked[("cascade-relay", "LOCAL_SEARCH_CAP")] == 1
    assert [(fdt.name, [f.name for f in fdt.fats]) for fdt in net.fdts] == before


def test_insertion_skips_out_of_reach_fdts_without_changing_results(monkeypatch):
    from app.modules.fttx_designer.engine import wing_chain

    net = Net({1: [(x, 0) for x in range(0, 3001, 50)]})
    near = make_fdt("FDT-NEAR", (0, 0), 1, [make_fat("n1", (100, 0), 1, seq=1)], serial="01")
    far = make_fdt("FDT-FAR", (2500, 0), 1, [make_fat("f1", (2600, 0), 1, seq=1)], serial="02")
    cand = make_fat("c", (300, 0), 1)
    net.fdts, net.extra = [near, far], [cand]
    net.rebuild()

    checks = []
    real_valid = wing_chain._wing_chain_is_valid
    monkeypatch.setattr(wing_chain, "_wing_chain_is_valid",
                        lambda *a, **k: checks.append(1) or real_valid(*a, **k))

    assert wing_chain._best_valid_wing_insertion(far, cand, dist_calc=net.dist_calc) is None
    assert checks == []                                     # pruned before any chain check

    pruned = wing_chain._best_valid_wing_insertion(near, cand, dist_calc=net.dist_calc)
    monkeypatch.setattr(wing_chain, "_within_hop_reach", lambda *a, **k: True)
    unpruned = wing_chain._best_valid_wing_insertion(near, cand, dist_calc=net.dist_calc)
    assert pruned is not None
    assert pruned[0] == pytest.approx(unpruned[0])
    assert [[f.name for f in w] for w in pruned[1:]] == [[f.name for f in w] for w in unpruned[1:]]
    assert wing_chain._best_valid_wing_insertion(far, cand, dist_calc=net.dist_calc) is None


def test_infeasible_partition_ends_in_an_actionable_failure():
    net = Net(LONG_ROAD)
    s = make_fdt("FDT-S", (0, 0), 1, [make_fat("s1", (60, 0), 1, seq=1),
                                      make_fat("far", (900, 0), 1, seq=2)], serial="01")
    net.fdts = [s]
    net.rebuild()
    logger = FakeLogger()
    _repair_wing_chain_continuity([s], logger, roads=net.roads, dist_calc=net.dist_calc,
                                  profile=LOOSE)
    unresolved = [m for m in logger.messages if "CHAIN-REPAIR unresolved" in m]
    assert unresolved and "FDT-S" in unresolved[0]
    cables = route_fdt_to_fats([s], net.router, FakeLogger(), profile=LOOSE)
    with pytest.raises(ValidationError, match="CABLE_LENGTH_EXCEEDED") as err:
        validate_box_to_box_cable_constraints(cables, FakeLogger(),
                                              allow_documented_exceptions=False)
    far_name = next(f.name for f in s.fats if f.geometry.x() == 900)
    assert far_name in str(err.value)


# ── Chunk 4: bounded repair of violations that only appear once routed ──────

from app.modules.fttx_designer.engine.final_settle import (  # noqa: E402
    repair_routed_violations,
    routed_hop_violations,
)

# Road 1 is a U (0,0)->(0,100)->(100,100)->(100,0); road 2 closes it along y=0.
# A (0,20) and B (100,20) share road 1, so the router takes the road-1
# substring round the U (260 m) although the graph path over road 2 is 140 m.
# A second, unconnected FDT far away must never be re-routed.
U_ROAD = {1: [(0, 0), (0, 100), (100, 100), (100, 0)], 2: [(0, 0), (100, 0)],
          3: [(900, 0), (1100, 0)]}


def _u_fixture():
    net = Net(U_ROAD)
    fdt = make_fdt("FDT-01", (50, 0), 2, [make_fat("A", (0, 20), 1, seq=1),
                                          make_fat("B", (100, 20), 1, seq=2)], serial="01")
    far = make_fdt("FDT-02", (1000, 0), 3, [make_fat("F1", (1050, 0), 3, seq=1)], serial="02")
    net.fdts = [fdt, far]
    net.rebuild()
    return net, fdt, far


def _route(net, fdts):
    return route_fdt_to_fats(fdts, net.router, FakeLogger(), profile=LOOSE)


def test_routing_only_violation_is_repaired_and_rerouted():
    net, fdt, far = _u_fixture()
    assert _wing_chain_violations(fdt, _ordered_wing_fats(fdt, "A"), dist_calc=net.dist_calc) == []
    cables = _route(net, [fdt, far])
    bad = routed_hop_violations(cables, net.dist_calc)
    assert [(c.end_device, kind, round(c.length)) for c, kind in bad] == [(bad[0][0].end_device, "length", 260)]
    old_ids = {id(c) for c in cables}
    far_cable_ids = {id(c) for c in cables if c.fdt_id == "FDT-02"}

    logger = FakeLogger()
    repaired, summary = repair_routed_violations(
        [fdt, far], cables, logger, route_fdts=lambda subset: _route(net, subset),
        rebuild_graph=net.rebuild, oracle=net.oracle, roads=net.roads,
        dist_calc=net.dist_calc, profile=LOOSE)

    assert summary["stopped"] == "clean" and summary["final"] == 0
    assert summary["attempts"] == 1 and summary["rerouted_fdts"] == 1
    assert routed_hop_violations(repaired, net.dist_calc) == []
    validate_box_to_box_cable_constraints(repaired, FakeLogger(), allow_documented_exceptions=False)
    assert audit_b2b_detours(repaired, net.dist_calc, FakeLogger()) == []
    # The unaffected FDT kept its original cable objects; every FDT-01 cable is new.
    assert {id(c) for c in repaired if c.fdt_id == "FDT-02"} == far_cable_ids
    assert not ({id(c) for c in repaired if c.fdt_id == "FDT-01"} & old_ids)
    # No stale route: the cables are exactly the current chains, hop by hop.
    for wing in ("A", "B"):
        chain = _ordered_wing_fats(fdt, wing)
        hops = [(c.start_device, c.end_device) for c in repaired
                if c.fdt_id == "FDT-01" and c.core_info["wing"] == wing]
        assert hops == list(zip([fdt.name] + [f.name for f in chain[:-1]], [f.name for f in chain]))
    assert len(fdt.fats) == 2 and {f.geometry.x() for f in fdt.fats} == {0, 100}


def test_unrecoverable_routed_violation_terminates_within_the_limit():
    net = Net(LONG_ROAD)
    s = make_fdt("FDT-S", (0, 0), 1, [make_fat("s1", (60, 0), 1, seq=1),
                                      make_fat("far", (900, 0), 1, seq=2)], serial="01")
    net.fdts = [s]
    net.rebuild()
    cables = _route(net, [s])
    repaired, summary = repair_routed_violations(
        [s], cables, FakeLogger(), route_fdts=lambda subset: _route(net, subset),
        rebuild_graph=net.rebuild, oracle=net.oracle, roads=net.roads,
        dist_calc=net.dist_calc, profile=LOOSE, max_attempts=3)
    assert summary["final"] == 1 and summary["attempts"] <= 3
    assert summary["stopped"] in {"no-progress", "no-improvement", "repeated-state", "attempt-limit"}
    with pytest.raises(ValidationError, match="CABLE_LENGTH_EXCEEDED"):
        validate_box_to_box_cable_constraints(repaired, FakeLogger(), allow_documented_exceptions=False)


def test_repair_cannot_loop_when_rerouting_never_helps():
    """A router that always returns over-length cables: the repair must stop
    on lack of improvement, well inside its attempt budget."""
    net, fdt, far = _u_fixture()
    real = _route(net, [fdt, far])
    calls = []

    def always_bad(subset):
        calls.append([f.name for f in subset])
        out = _route(net, subset)
        for c in out:
            c.length = 999.0
        return out

    _cables, summary = repair_routed_violations(
        [fdt, far], real, FakeLogger(), route_fdts=always_bad, rebuild_graph=net.rebuild,
        oracle=net.oracle, roads=net.roads, dist_calc=net.dist_calc, profile=LOOSE,
        max_attempts=5)
    assert summary["final"] > 0
    assert summary["attempts"] == len(calls) <= 2
    assert summary["stopped"] in {"no-improvement", "no-progress", "repeated-state"}


def test_routed_length_record_is_keyed_to_the_exact_endpoints():
    net, fdt, _far = _u_fixture()
    a, b = (_b2b_endpoint(f) for f in fdt.fats)
    assert net.oracle.distance(a, b) == pytest.approx(140.0)
    net.oracle.record_routed_length(a, b, 260.0)
    assert net.oracle.distance(b, a) == pytest.approx(260.0)
    moved = QgsPointXY(a.x(), a.y() + 1.0)
    assert net.oracle.distance(moved, b) != pytest.approx(260.0)


# ── Chunk 5: diagnostics say what the evidence supports, and no more ────────

from app.modules.fttx_designer.engine.noding_repair import (  # noqa: E402
    diagnose_and_report_b2b_detours,
)

NODING_INSTRUCTIONS = "QGIS Road Graph Noding Repair Instructions"


def test_clean_graph_geographic_detour_gets_no_noding_advice_and_a_precise_warning():
    net, fdt, f = _block(["Q", "P"])
    _cables, suspects = _route_and_audit(net, fdt)
    assert len(suspects) == 1

    logger = FakeLogger()
    audit_b2b_detours(_cables, net.dist_calc, logger)
    assert not any("almost always an unnoded junction" in m for m in logger.messages)
    assert any("Cause not yet determined" in m for m in logger.messages)

    diagnosis, layer = diagnose_and_report_b2b_detours(
        suspects, net.layer, list(fdt.fats), [fdt], net.dist_calc, logger)
    assert diagnosis["total_defects"] == 0 and diagnosis["suspects_near_defects"] == 0
    assert layer is None
    assert not any(NODING_INSTRUCTIONS in m for m in logger.messages)
    assert any("follow real street geometry" in m for m in logger.messages)

    roads = {fdt.name: fdt.primary_road_id, **{x.name: x.road_id for x in fdt.fats}}
    logger = FakeLogger()
    by_cause = report_b2b_detours(suspects, diagnosis=diagnosis, device_roads=roads,
                                  b2b_cables=_cables, logger=logger)
    assert by_cause["geographic"] == suspects and not by_cause["graph"]
    msg = "\n".join(logger.messages)
    assert msg.startswith("WARNING [B2B_GEOGRAPHIC_DETOUR]")
    assert "B2B_GRAPH_DETOUR" not in msg and "Correct the road graph" not in msg
    q, p = (next(x for x in fdt.fats if x.geometry.y() == y) for y in (0, 50))
    assert f"{q.name} (road 1) -> {p.name} (road 3)" in msg
    assert "routed 150.00m vs straight 50.00m (3.00x" in msg
    assert "routed >= 2.5x straight and >= 120 m" in msg


def test_detected_noding_defect_still_gets_graph_repair_guidance():
    # Road 2's end (150,0) lands on road 1's interior with no vertex there.
    net = Net({1: [(0, 0), (300, 0)], 2: [(150, 0), (150, 100)]})
    suspect = {"name": "B2B_FDT-01A_02_X_Y", "from": "X", "to": "Y", "routed": 200.0,
               "straight": 60.0, "ratio": 3.33, "x": 150.0, "y": 10.0}
    logger = FakeLogger()
    diagnosis, layer = diagnose_and_report_b2b_detours(
        [suspect], net.layer, [], [], net.dist_calc, logger)
    assert diagnosis["defect_breakdown"]["T_UNNODED"] == 1
    assert diagnosis["suspects_near_defects"] == 1
    assert layer is not None
    assert any(NODING_INSTRUCTIONS in m and "T_UNNODED" in m for m in logger.messages)
    logger = FakeLogger()
    assert report_b2b_detours([suspect], diagnosis=diagnosis, device_roads={"X": 1, "Y": 2},
                              logger=logger)["graph"] == [suspect]
    assert logger.messages[0].startswith("WARNING [B2B_GRAPH_DETOUR] 1 hop(s) have road-graph noding")


def test_detours_never_stop_a_design_the_length_gate_decides():
    """Source-script behaviour: a detour that fits its hop limit ships, tagged;
    one that does not is a length violation, failing or documented exactly as
    the length gate's exception setting says."""
    net, fdt, _f = _block(["Q", "P"])
    cables, suspects = _route_and_audit(net, fdt)
    diagnosis, _layer = diagnose_and_report_b2b_detours(
        suspects, net.layer, list(fdt.fats), [fdt], net.dist_calc, FakeLogger())
    report_b2b_detours(suspects, diagnosis=diagnosis, b2b_cables=cables)
    flagged = [c for c in cables if c.core_info.get("detour_suspect")]
    assert [c.name for c in flagged] == [suspects[0]["name"]]
    assert flagged[0].core_info["detour_cause"] == "geographic"
    assert flagged[0].core_info["detour_ratio"] == pytest.approx(3.0)
    validate_box_to_box_cable_constraints(cables, FakeLogger(), allow_documented_exceptions=False)

    long_hop = next(c for c in cables if c.name == suspects[0]["name"])
    long_hop.length = 448.23
    with pytest.raises(ValidationError, match="CABLE_LENGTH_EXCEEDED"):
        validate_box_to_box_cable_constraints(cables, FakeLogger(), allow_documented_exceptions=False)
    validate_box_to_box_cable_constraints(cables, FakeLogger(), allow_documented_exceptions=True)
    assert long_hop.core_info["length_exception"] and long_hop.core_info["detour_suspect"]


def test_documented_exceptions_default_on_as_in_the_source_script():
    from app.modules.fttx_designer.engine.config import ALLOW_DOCUMENTED_B2B_EXCEPTIONS, FTTXConfig
    assert ALLOW_DOCUMENTED_B2B_EXCEPTIONS is True
    assert FTTXConfig().allow_documented_b2b_exceptions is True


def test_route_stats_count_same_road_master_and_graph_rebuild_separately():
    net = Net({1: [(0, 0), (100, 0)], 2: [(100, 0), (100, 100)]})
    a, b, c = QgsPointXY(10, 0), QgsPointXY(60, 0), QgsPointXY(100, 50)
    net.router.build_master_graph([a, b, c], point_road_ids={
        (10.0, 0.0): 1, (60.0, 0.0): 1, (100.0, 50.0): 2})
    stats = net.router.route_stats

    net.router.find_shortest_path_points(a, b, start_road_id=1, end_road_id=1)
    assert stats == {"master": 0, "same_road": 1, "temp_graph": 0, "fallback": 0}
    net.router.find_shortest_path_points(a, c, start_road_id=1, end_road_id=2)
    assert stats == {"master": 1, "same_road": 1, "temp_graph": 0, "fallback": 0}
    untied = QgsPointXY(40, 0)
    net.router.find_shortest_path_points(untied, c, start_road_id=1, end_road_id=2)
    assert stats == {"master": 1, "same_road": 1, "temp_graph": 1, "fallback": 0}


# ── Chunk 6: bounded, atomic wing repair ─────────────────────────────────────
# A dense Dual-PON area kept runs on "Wing Assignment" for minutes: every
# impossible hop re-ran full direct/swap/cluster/cascade searches, the cascade
# committed its floor backfill before knowing whether a relay existed, and
# neither cancellation nor progress reached the inner loops.

from app.modules.fttx_designer.engine.config import (  # noqa: E402
    CAPACITY_PROFILES,
    MAX_MOVES_PER_FAT,
    PONArchitecture,
)
from app.modules.fttx_designer.engine.errors import DesignCancelledError  # noqa: E402
from app.modules.fttx_designer.engine.repair import wing_repair as _wr  # noqa: E402
from app.modules.fttx_designer.engine.repair.repair_context import (  # noqa: E402
    RepairBudgetExhausted,
    RepairContext,
    restore_design,
    snapshot_design,
)
from app.modules.fttx_designer.engine.wing_chain import _REPAIR_MOVE_LEDGER  # noqa: E402

# MIN 2 / MAX 3 FATs per FDT, single PON (wings A/B).
FLOOR2 = CapacityProfile(pon_count=1, wings=("A", "B"), max_fat_per_wing=4,
                         max_fat_per_fdt=3, max_fdt_capacity=24, cores_per_fdt=2,
                         min_fat_per_fdt=2)
DUAL = CAPACITY_PROFILES[PONArchitecture.DUAL_PON]


def _state(fdts):
    """Every attribute of every FDT and FAT, plus the move ledger."""
    def attrs(obj):
        return {k: ([id(x) for x in v] if k == "fats" else repr(v)) for k, v in vars(obj).items()}
    fats = [f for fdt in fdts for f in fdt.fats]
    return ([(id(d), attrs(d)) for d in fdts], [(id(f), attrs(f)) for f in fats],
            dict(_REPAIR_MOVE_LEDGER))


def _backfill_fixture(t_fats):
    """S sits at MIN (2) with a FAT stranded 870 m down its wing. D, above
    MIN and next door, has a FAT that legally refills S. T near the stray FAT
    holds ``t_fats``; U beyond T has spare capacity."""
    net = Net({1: [(x, 0) for x in range(0, 1601, 10)]})
    s = make_fdt("FDT-S", (0, 0), 1, [make_fat("s1", (30, 0), 1, seq=1),
                                      make_fat("bad", (900, 0), 1, seq=2)], serial="01")
    d = make_fdt("FDT-D", (100, 0), 1, [make_fat("d1", (60, 0), 1, seq=1),
                                        make_fat("d2", (120, 0), 1, seq=2),
                                        make_fat("d3", (140, 0), 1, seq=3)], serial="02")
    t = make_fdt("FDT-T", (1000, 0), 1,
                 [make_fat(f"t{i}", (x, 0), 1, seq=i + 1) for i, x in enumerate(t_fats)], serial="03")
    u = make_fdt("FDT-U", (1300, 0), 1, [make_fat("u1", (1350, 0), 1, seq=1),
                                         make_fat("u2", (1400, 0), 1, seq=2)], serial="04")
    net.fdts = [s, d, t, u]
    net.rebuild()
    bad = next(f for f in s.fats if f.name == "bad")
    return net, s, d, t, u, bad


def _cascade(net, s, bad, ctx=None, max_depth=4):
    return _wr._cascade_relay_repair(bad, s, net.fdts, FakeLogger(), roads=net.roads,
                                     dist_calc=net.dist_calc, max_depth=max_depth,
                                     profile=FLOOR2, ctx=ctx)


def test_failed_cascade_after_a_legal_backfill_changes_nothing():
    # T and U both full: a backfill into S is legal, but no relay chain ends.
    net, s, d, t, u, bad = _backfill_fixture([960, 1040, 1200])
    u.fats.append(make_fat("u3", (1450, 0), 1, seq=3))
    net.rebuild()
    assert _wr._plan_floor_backfill(bad, s, net.fdts, FLOOR2, RepairContext(),
                                    dist_calc=net.dist_calc) is not None
    before = _state(net.fdts)
    ctx = RepairContext()
    assert _cascade(net, s, bad, ctx) is False
    assert _state(net.fdts) == before
    assert ctx.blocked[("cascade-relay", "NO_RELAY_CHAIN")] == 1


def test_exhaustion_or_cancellation_after_a_tentative_backfill_changes_nothing():
    net, s, d, t, u, bad = _backfill_fixture([960, 1040, 1200])
    probe = RepairContext()
    assert _wr._plan_floor_backfill(bad, s, net.fdts, FLOOR2, probe, dist_calc=net.dist_calc)
    backfill_cost = probe.evaluations
    before = _state(net.fdts)

    # Budget for the backfill and the source check only: the relay search hits the cap.
    with pytest.raises(RepairBudgetExhausted):
        _cascade(net, s, bad, RepairContext(max_evaluations=backfill_cost + 1))
    assert _state(net.fdts) == before

    def cancel_after_backfill(_msg):
        if ctx.evaluations >= backfill_cost:
            raise DesignCancelledError("Design run cancelled by user.")
    ctx = RepairContext(checkpoint=cancel_after_backfill, checkpoint_interval_s=0.0)
    with pytest.raises(DesignCancelledError):
        _cascade(net, s, bad, ctx)
    assert ctx.evaluations >= backfill_cost
    assert _state(net.fdts) == before


def test_backfill_plus_cascade_commits_a_complete_valid_plan_and_charges_each_move_once():
    net, s, d, t, u, bad = _backfill_fixture([960, 1040])          # T has spare capacity
    every_fat = sorted(id(f) for fdt in net.fdts for f in fdt.fats)
    ctx = RepairContext()
    assert _cascade(net, s, bad, ctx) is True

    assert sorted(id(f) for fdt in net.fdts for f in fdt.fats) == every_fat   # each FAT once
    for fdt in net.fdts:
        assert FLOOR2.min_fat_per_fdt <= len(fdt.fats) <= FLOOR2.max_fat_per_fdt
        assert all(f.wing in FLOOR2.wings and f.parent_fdt == fdt.name for f in fdt.fats)
        for wing in FLOOR2.wings:
            assert len(_ordered_wing_fats(fdt, wing)) <= FLOOR2.max_fat_per_wing
    assert bad in t.fats and len(s.fats) == 2 and len(d.fats) == 2
    refill = next(f for f in s.fats if f.geometry.x() != 30)
    assert _all_valid([s, t], net.dist_calc)
    assert _REPAIR_MOVE_LEDGER == {id(bad): 1, id(refill): 1}


def test_fats_without_move_budget_cannot_be_moved_by_a_cascade():
    # Depth-2 relay: bad -> T displacing t@1200 -> U (spare).
    net, s, d, t, u, bad = _backfill_fixture([960, 1040, 1200])
    assert _cascade(net, s, bad, max_depth=2) is True                # sanity: it exists

    for exhaust in ("bad", "donor", "displaced"):
        reset_repair_move_ledger()
        net, s, d, t, u, bad = _backfill_fixture([960, 1040, 1200])
        group = {"bad": [bad], "donor": d.fats, "displaced": t.fats}[exhaust]
        for fat in group:
            _REPAIR_MOVE_LEDGER[id(fat)] = MAX_MOVES_PER_FAT
        before = _state(net.fdts)
        ctx = RepairContext()
        assert _cascade(net, s, bad, ctx, max_depth=2) is False, exhaust
        assert _state(net.fdts) == before, exhaust


def _stranded_area(n_fdts=6, profile=FLOOR2):
    """``n_fdts`` FDTs 400 m apart, each with one FAT stranded on a far road
    no other device can reach within 250 m."""
    net = Net({1: [(x, 0) for x in range(0, 400 * n_fdts + 1, 20)],
               2: [(0, 0), (0, 3000)],
               3: [(x, 3000) for x in range(0, 400 * n_fdts + 1, 20)]})
    fdts = []
    for i in range(n_fdts):
        x0 = 400 * i
        fats = [make_fat(f"n{i}", (x0 + 40, 0), 1, seq=1),
                make_fat(f"x{i}", (x0 + 40, 3000), 3, seq=2)]
        if i % 2:
            fats.append(make_fat(f"m{i}", (x0 + 80, 0), 1, seq=3))
        fdts.append(make_fdt(f"FDT-{i:02d}", (x0, 0), 1, fats, serial=f"{i:02d}"))
    net.fdts = fdts
    net.rebuild()
    return net


def test_unsuccessful_repair_work_is_charged_and_bounded_by_the_shared_budget():
    net = _stranded_area()
    ctx = RepairContext()
    logger = FakeLogger()
    _repair_wing_chain_continuity(net.fdts, logger, roads=net.roads,
                                  dist_calc=net.dist_calc, profile=FLOOR2, ctx=ctx)
    assert ctx.committed == 0 and ctx.evaluations > 0           # failed searches cost budget
    assert ctx.blocked                                           # and were tallied, not logged
    assert not any("[FDT-MOVE-BLOCKED] FAT=" in m for m in logger.messages)
    full_cost = ctx.evaluations

    for cap in (1, full_cost // 2):
        reset_repair_move_ledger()
        net = _stranded_area()
        expected = len(_wr._detect_violations(net.fdts, FLOOR2, net.dist_calc))
        ctx = RepairContext(max_evaluations=cap)
        logger = FakeLogger()
        _repair_wing_chain_continuity(net.fdts, logger, roads=net.roads,
                                      dist_calc=net.dist_calc, profile=FLOOR2, ctx=ctx)
        assert ctx.evaluations <= cap and ctx.stop_reason.startswith("evaluation cap")
        assert sum("CHAIN-REPAIR unresolved" in m for m in logger.messages) == expected == 9
        assert any("stopped: evaluation cap" in m for m in logger.messages)


def test_deadline_uses_the_monotonic_clock_not_wall_time():
    ticks = iter(range(10_000))
    ctx = RepairContext(deadline_s=5.0, clock=lambda: float(next(ticks)))
    net = _stranded_area(12)
    _repair_wing_chain_continuity(net.fdts, FakeLogger(), roads=net.roads,
                                  dist_calc=net.dist_calc, profile=FLOOR2, ctx=ctx)
    assert ctx.stop_reason == "deadline (5s)"
    assert ctx.evaluations <= 5


def test_a_cycling_repair_stops_on_the_repeated_state(monkeypatch):
    """Backstop for the termination argument: even a repair that keeps
    moving one FAT back and forth cannot run the loop to its pass limit."""
    net, s, t = _crossed_clusters()
    k1 = next(f for f in s.fats if f.geometry.x() == 900)

    def ping_pong(violations, fdts, logger, profile, ctx, roads, dist_calc, topo, memo=None):
        src, dst = (s, t) if k1 in s.fats else (t, s)
        _wr._commit_wings(src, _wr._planned_wings(src, profile, removed=(k1,)), profile)
        lo = _ordered_wing_fats(dst, "A") + [k1]
        _wr._commit_wings(dst, _wr._planned_wings(dst, profile, {"A": lo}), profile)
        return [src, dst]

    monkeypatch.setattr(_wr, "_try_single_fat_repair", ping_pong)
    logger = FakeLogger()
    _repair_wing_chain_continuity([s, t], logger, roads=net.roads, dist_calc=net.dist_calc,
                                  profile=LOOSE, max_passes=50)
    summary = next(m for m in logger.messages if m.startswith("[CHAIN-REPAIR-SUMMARY]"))
    assert "stopped: repeated-state" in summary
    assert int(summary.split(": ")[1].split(" repair")[0]) <= 3       # far below max_passes=50


def test_no_committed_repair_adds_a_violating_hop(monkeypatch):
    net, s, t = _crossed_clusters()
    counts, real = [], _wr._detect_violations

    def recording(*args, **kwargs):
        found = real(*args, **kwargs)
        counts.append(len(found))
        return found

    monkeypatch.setattr(_wr, "_detect_violations", recording)
    _repair_wing_chain_continuity([s, t], FakeLogger(), roads=net.roads,
                                  dist_calc=net.dist_calc, profile=TIGHT)
    assert len(counts) >= 2 and counts[-1] == 0
    assert all(after <= before for before, after in zip(counts, counts[1:]))


def test_snapshot_restore_retains_the_best_state_in_place():
    net, s, t = _crossed_clusters()
    before = _state([s, t])
    snap = snapshot_design([s, t])
    _repair_wing_chain_continuity([s, t], FakeLogger(), roads=net.roads,
                                  dist_calc=net.dist_calc, profile=TIGHT)
    assert _state([s, t])[:2] != before[:2]
    restored = restore_design(snap)
    assert restored[0] is s and restored[1] is t                    # same objects
    assert _state([s, t])[:2] == before[:2]
    assert _state(restore_design(snap))[:2] == before[:2]           # snapshot reusable


def test_dense_dual_pon_area_at_minimum_finishes_within_budget_and_reports_truthfully():
    """Twelve Dual-PON FDTs, most at the 14-FAT floor, each with a FAT on a
    far road that no FDT can reach under 250 m."""
    roads = {1: [(x, 0) for x in range(0, 5201, 20)],
             2: [(0, 0), (0, 3000)],
             3: [(x, 3000) for x in range(0, 5201, 20)]}
    net = Net(roads)
    plan = (("A", 4), ("B", 4), ("C", 3), ("D", 3))
    fdts = []
    for i in range(12):
        x0, fats, seq = 200 + 400 * i, [], 0
        for wing, n in plan:
            for k in range(n):
                seq += 1
                if wing == "A" and k == n - 1:
                    fats.append(make_fat(f"far{i}", (x0 + 30, 3000), 3, wing=wing, seq=k + 1))
                else:
                    off = {"A": 10, "B": -10, "C": 15, "D": -15}[wing] * (k + 1)
                    fats.append(make_fat(f"f{i}{wing}{k}", (x0 + off, 0), 1, wing=wing, seq=k + 1))
        if i % 4 == 3:                                          # a few FDTs at 15
            fats.append(make_fat(f"extra{i}", (x0 + 5, 0), 1, wing="D", seq=4))
        fdts.append(make_fdt(f"FDT-{i:02d}", (x0, 0), 1, fats, serial=f"{i:02d}"))
    net.fdts = fdts
    net.rebuild()
    pon_of = {id(f): _wr._pon_of(f) for fdt in fdts for f in fdt.fats}
    every_fat = sorted(pon_of)

    ctx = RepairContext(max_evaluations=4000)
    logger = FakeLogger()
    _repair_wing_chain_continuity(fdts, logger, roads=net.roads, dist_calc=net.dist_calc,
                                  profile=DUAL, ctx=ctx)

    assert ctx.evaluations <= 4000
    unresolved = [m for m in logger.messages if "CHAIN-REPAIR unresolved" in m]
    assert len(unresolved) == 12 and all("far" in m for m in unresolved)
    assert sorted(id(f) for fdt in fdts for f in fdt.fats) == every_fat
    for fdt in fdts:
        assert DUAL.min_fat_per_fdt <= len(fdt.fats) <= DUAL.max_fat_per_fdt
        assert all(_wr._pon_of(f) == pon_of[id(f)] for f in fdt.fats)   # PON kept
    assert len([m for m in logger.messages if "[FDT-MOVE-BLOCKED]" in m]) <= 1


def test_checkpoints_fire_inside_repair_and_cancellation_propagates():
    net = _stranded_area()
    messages = []
    ctx = RepairContext(checkpoint=messages.append, checkpoint_interval_s=0.0,
                        stage="Wing repair pass 1/5")
    _repair_wing_chain_continuity(net.fdts, FakeLogger(), roads=net.roads,
                                  dist_calc=net.dist_calc, profile=FLOOR2, ctx=ctx)
    assert len(messages) >= ctx.evaluations > 0
    assert all(m.startswith("Wing repair pass 1/5: ") and "candidate checks" in m for m in messages)

    reset_repair_move_ledger()
    net = _stranded_area()

    def cancel(_msg):
        raise DesignCancelledError("Design run cancelled by user.")
    with pytest.raises(DesignCancelledError):
        _repair_wing_chain_continuity(net.fdts, FakeLogger(), roads=net.roads,
                                      dist_calc=net.dist_calc, profile=FLOOR2,
                                      ctx=RepairContext(checkpoint=cancel, checkpoint_interval_s=0.0))


def test_cancelling_during_wing_repair_ends_the_pipeline_as_cancelled():
    """End to end through run_fttx_design: the cancel lands at a wing-repair
    checkpoint and leaves as DesignCancelledError, the exception the Celery
    task maps to the 'cancelled' terminal state."""
    import json as _json

    from app.modules.fttx_designer.config_io import config_from_dict
    from app.modules.fttx_designer.engine.pipeline import run_fttx_design
    from app.modules.fttx_designer.geojson_io import build_input_layers

    x0, y0, d = 3.3700, 6.6100, 0.001
    roads = [{"type": "Feature", "properties": {},
              "geometry": {"type": "LineString", "coordinates": c}}
             for c in ([[[x0, y0 + i * d], [x0 + 3 * d, y0 + i * d]] for i in range(4)]
                       + [[[x0 + i * d, y0], [x0 + i * d, y0 + 3 * d]] for i in range(4)])]
    homes = [{"type": "Feature", "properties": {"Customers": 1},
              "geometry": {"type": "Point",
                           "coordinates": [x0 + 0.00012 + k * 0.00018, y0 + i * d + side * 0.00009]}}
             for i in range(4) for side in (-1, 1)
             if not (i == 0 and side < 0) and not (i == 3 and side > 0) for k in range(16)]
    poles = [{"type": "Feature", "properties": {},
              "geometry": {"type": "Point", "coordinates": [x0 + k * 0.0003, y0 + i * d]}}
             for i in range(4) for k in range(11)]
    poles += [{"type": "Feature", "properties": {},
               "geometry": {"type": "Point", "coordinates": [x0 + i * d, y0 + k * 0.0003]}}
              for i in range(4) for k in range(1, 10)]
    fc = lambda feats: _json.loads(_json.dumps({"type": "FeatureCollection", "features": feats}))  # noqa: E731
    layers, _crs = build_input_layers({"road": fc(roads), "homepass": fc(homes), "pole": fc(poles)})
    config = config_from_dict({"homepass_field_name": "Customers"})

    progress = []
    with pytest.raises(DesignCancelledError):
        run_fttx_design(config=config, layers=layers,
                        progress_callback=lambda _p, m="": progress.append(m),
                        cancel_check=lambda: bool(progress) and progress[-1].startswith("Wing repair"))
    assert progress[-1].startswith("Wing repair pass 1/5: ")
