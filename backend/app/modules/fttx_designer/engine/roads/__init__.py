"""Road intelligence for underground design (plan §6; Phase 2): widths now, corridors next."""
from .width import ROAD_WIDTH_DEFAULTS_M, RoadWidth, layer_attribute_reader, parse_lanes, parse_width, road_width

__all__ = ["ROAD_WIDTH_DEFAULTS_M", "RoadWidth", "layer_attribute_reader", "parse_lanes", "parse_width", "road_width"]
