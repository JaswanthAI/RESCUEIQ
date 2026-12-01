"""Geospatial helpers. Areas/distances use projected CRS (auto-UTM), never degrees."""
from __future__ import annotations

from pyproj import Transformer
from shapely.geometry import Point, mapping, shape
from shapely.ops import transform


def utm_epsg(lon: float, lat: float) -> int:
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone

def _to_utm(geom):
    c = geom.centroid
    t = Transformer.from_crs(4326, utm_epsg(c.x, c.y), always_xy=True)
    return transform(t.transform, geom), t

def area_km2(geojson_geom: dict) -> float:
    g, _ = _to_utm(shape(geojson_geom))
    return g.area / 1e6

def point_in_polygon(lon: float, lat: float, geojson_geom: dict) -> bool:
    return shape(geojson_geom).contains(Point(lon, lat))

def distance_to_geom_m(lon: float, lat: float, geojson_geom: dict) -> float:
    poly, t = _to_utm(shape(geojson_geom))
    x, y = t.transform(lon, lat)
    return Point(x, y).distance(poly)

def buffer_m(geojson_geom: dict, metres: float) -> dict:
    g, t = _to_utm(shape(geojson_geom))
    inv = Transformer.from_crs(t.target_crs, 4326, always_xy=True)
    return mapping(transform(inv.transform, g.buffer(metres)))

def flood_exposure_fraction(points: list[tuple[float, float]], flood_geom: dict) -> float | None:
    """Fraction of (lon,lat) points inside flood polygon; None if no points."""
    if not points:
        return None
    return sum(point_in_polygon(x, y, flood_geom) for x, y in points) / len(points)
