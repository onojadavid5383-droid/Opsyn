"""
Independent geodesic lengths for the lifecycle suites: Vincenty's inverse formula on the WGS84 ellipsoid -- the
measure PostGIS ::geography uses -- computed without PostGIS, so tests check stored lengths against a reference that
isn't the code under test. (A sphere is not good enough here: near the equator a north-south metre on the sphere is
~0.56 % longer than on the ellipsoid.) Stored lengths are numeric(12,2): compare within half a centimetre.
"""
import math

CM = 0.005


def vincenty_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Inverse geodesic on the WGS84 ellipsoid (Vincenty 1975) -- what ::geography measures, computed independently."""
    a, f = 6378137.0, 1 / 298.257223563
    b = a * (1 - f)
    L = math.radians(lon2 - lon1)
    U1, U2 = math.atan((1 - f) * math.tan(math.radians(lat1))), math.atan((1 - f) * math.tan(math.radians(lat2)))
    sU1, cU1, sU2, cU2 = math.sin(U1), math.cos(U1), math.sin(U2), math.cos(U2)
    lam = L
    for _ in range(200):
        sl, cl = math.sin(lam), math.cos(lam)
        ss = math.hypot(cU2 * sl, cU1 * sU2 - sU1 * cU2 * cl)
        if ss == 0:
            return 0.0
        cs = sU1 * sU2 + cU1 * cU2 * cl
        sig = math.atan2(ss, cs)
        sa = cU1 * cU2 * sl / ss
        c2a = 1 - sa * sa
        c2m = cs - 2 * sU1 * sU2 / c2a if c2a else 0.0
        C = f / 16 * c2a * (4 + f * (4 - 3 * c2a))
        prev, lam = lam, L + (1 - C) * f * sa * (sig + C * ss * (c2m + C * cs * (-1 + 2 * c2m * c2m)))
        if abs(lam - prev) < 1e-12:
            break
    u2 = c2a * (a * a - b * b) / (b * b)
    A = 1 + u2 / 16384 * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)))
    B = u2 / 1024 * (256 + u2 * (-128 + u2 * (74 - 47 * u2)))
    ds = B * ss * (c2m + B / 4 * (cs * (-1 + 2 * c2m * c2m) - B / 6 * c2m * (-3 + 4 * ss * ss) * (-3 + 4 * c2m * c2m)))
    return b * A * (sig - ds)


def geodesic_m(coords) -> float:
    """Length of a lng/lat polyline on the WGS84 ellipsoid (m)."""
    return sum(vincenty_m(x1, y1, x2, y2) for (x1, y1), (x2, y2) in zip(coords, coords[1:]))
