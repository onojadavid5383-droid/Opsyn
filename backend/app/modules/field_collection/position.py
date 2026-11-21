"""Strict conversion from an ODK geopoint to the platform's 2D GeoJSON."""
import math


def geopoint(value: str, max_accuracy_m: float) -> dict:
    """ODK is lat/lon/altitude/accuracy; GeoJSON is longitude/latitude."""
    try:
        if not isinstance(value, str) or len(value.split()) != 4 or type(max_accuracy_m) not in (int, float):
            raise ValueError('invalid geopoint')
        lat, lon, altitude, accuracy = map(float, value.split())
        if (not all(math.isfinite(n) for n in (lat, lon, altitude, accuracy, max_accuracy_m))
                or not -90 <= lat <= 90 or not -180 <= lon <= 180
                or max_accuracy_m <= 0 or accuracy < 0 or accuracy > max_accuracy_m):
            raise ValueError('geopoint outside policy')
    except (TypeError, ValueError):
        raise ValueError('A finite lat/lon/altitude/accuracy geopoint within the configured accuracy limit is required.') from None
    return {'type': 'Point', 'coordinates': [lon, lat]}
