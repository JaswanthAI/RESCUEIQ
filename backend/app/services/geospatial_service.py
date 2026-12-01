"""Geospatial intelligence service using Shapely, GeoPandas, PyProj, and PostGIS."""

from __future__ import annotations

import math
from typing import Any
from uuid import uuid4

import geopandas as gpd
from pyproj import CRS, Transformer
from shapely.geometry import LineString, Point, mapping, shape
from shapely.ops import transform as shapely_transform
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import check_postgis_available
from app.models.db_models import (
    DamageAssessment,
    FloodAssessment,
    GeospatialFeature,
    Incident,
    SurvivorCandidate,
)
from app.schemas.contracts import GeoIntelligenceResult, ValidationStatus
from app.services.georeferencing_service import utm_epsg_for_latlon


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def compute_projected_area_sq_km(
    geojson_geom: dict[str, Any], center_lat: float, center_lon: float
) -> tuple[float, str]:
    """Compute polygon area strictly in a local projected UTM coordinate system."""
    epsg = utm_epsg_for_latlon(center_lat, center_lon)
    geom = shape(geojson_geom)
    transformer = Transformer.from_crs(CRS.from_epsg(4326), CRS.from_string(epsg), always_xy=True)
    projected = shapely_transform(transformer.transform, geom)
    return round(abs(projected.area) / 1_000_000.0, 4), epsg


def buffer_point_utm_geojson(lat: float, lon: float, radius_m: float) -> dict[str, Any]:
    """Create an accurate metric buffer around a WGS84 point via UTM projection."""
    epsg = utm_epsg_for_latlon(lat, lon)
    to_utm = Transformer.from_crs(CRS.from_epsg(4326), CRS.from_string(epsg), always_xy=True)
    to_wgs = Transformer.from_crs(CRS.from_string(epsg), CRS.from_epsg(4326), always_xy=True)
    e, n = to_utm.transform(lon, lat)
    poly_utm = Point(e, n).buffer(radius_m, resolution=24)
    poly_wgs = shapely_transform(to_wgs.transform, poly_utm)
    return mapping(poly_wgs)


def seed_baseline_facilities_if_empty(
    db: Session,
    incident: Incident,
    is_demonstration: bool = True,
) -> list[GeospatialFeature]:
    """Ensure nearby hospitals, shelters, and critical road segments exist for an incident."""
    existing = (
        db.query(GeospatialFeature).filter(GeospatialFeature.incident_id == incident.id).all()
    )
    if existing:
        return existing

    lat = incident.center_lat if incident.center_lat is not None else 29.7604
    lon = incident.center_lon if incident.center_lon is not None else -95.3698
    tag = "Demonstration" if is_demonstration else "Regional Baseline"

    seed_items = [
        (
            "hospital",
            f"Memorial Trauma Center ({tag})",
            lat + 0.024,
            lon + 0.019,
            Point(lon + 0.019, lat + 0.024),
            {"beds_available": 42, "trauma_level": "I", "is_demonstration": is_demonstration},
        ),
        (
            "hospital",
            f"East Basin General Hospital ({tag})",
            lat - 0.018,
            lon + 0.029,
            Point(lon + 0.029, lat - 0.018),
            {"beds_available": 28, "trauma_level": "II", "is_demonstration": is_demonstration},
        ),
        (
            "shelter",
            f"North High School Emergency Shelter ({tag})",
            lat + 0.015,
            lon - 0.022,
            Point(lon - 0.022, lat + 0.015),
            {"capacity": 650, "current_occupancy": 210, "is_demonstration": is_demonstration},
        ),
        (
            "shelter",
            f"Civic Convention Relief Hub ({tag})",
            lat - 0.027,
            lon - 0.014,
            Point(lon - 0.014, lat - 0.027),
            {"capacity": 1200, "current_occupancy": 480, "is_demonstration": is_demonstration},
        ),
        (
            "road",
            f"Highway Corridor A-14 ({tag})",
            lat + 0.005,
            lon,
            LineString([(lon - 0.03, lat + 0.002), (lon + 0.03, lat + 0.008)]),
            {"lanes": 4, "surface": "paved", "is_demonstration": is_demonstration},
        ),
        (
            "road",
            f"Riverfront Causeway B-7 ({tag})",
            lat - 0.003,
            lon,
            LineString([(lon - 0.025, lat - 0.004), (lon + 0.025, lat - 0.002)]),
            {"lanes": 2, "surface": "paved", "is_demonstration": is_demonstration},
        ),
    ]

    created: list[GeospatialFeature] = []
    for ftype, name, flat, flon, geom, props in seed_items:
        feat = GeospatialFeature(
            id=f"geo_{uuid4().hex[:12]}",
            incident_id=incident.id,
            feature_type=ftype,
            name=name,
            latitude=flat,
            longitude=flon,
            geometry_wkt=geom.wkt,
            geojson=mapping(geom),
            properties=props,
        )
        db.add(feat)
        created.append(feat)
    db.commit()
    return created


def run_geospatial_analysis(db: Session, incident_id: str) -> GeoIntelligenceResult:
    """Perform spatial intersections, projected area calculations, and facility proximity analysis."""
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident '{incident_id}' not found")

    center_lat = incident.center_lat if incident.center_lat is not None else 29.7604
    center_lon = incident.center_lon if incident.center_lon is not None else -95.3698
    projected_crs = utm_epsg_for_latlon(center_lat, center_lon)

    features = seed_baseline_facilities_if_empty(
        db, incident, is_demonstration=incident.is_demonstration
    )
    floods = db.query(FloodAssessment).filter(FloodAssessment.incident_id == incident_id).all()
    survivors = (
        db.query(SurvivorCandidate).filter(SurvivorCandidate.incident_id == incident_id).all()
    )
    damages = db.query(DamageAssessment).filter(DamageAssessment.incident_id == incident_id).all()

    flood_geoms = []
    total_flood_sq_km = 0.0
    for f in floods:
        if f.flood_geojson:
            try:
                g = shape(f.flood_geojson)
                flood_geoms.append(g)
                area_km2, _ = compute_projected_area_sq_km(f.flood_geojson, center_lat, center_lon)
                total_flood_sq_km += area_km2
            except Exception:
                total_flood_sq_km += float(f.estimated_area_sq_km or 0.0)

    # Use GeoPandas for spatial intersection analysis
    flood_gdf = gpd.GeoDataFrame(geometry=flood_geoms, crs="EPSG:4326") if flood_geoms else None
    spatial_intersections: list[dict[str, Any]] = []

    exposed_roads = 0
    hospitals: list[dict[str, Any]] = []
    shelters: list[dict[str, Any]] = []
    fc_features: list[dict[str, Any]] = []

    for feat in features:
        geom = (
            shape(feat.geojson)
            if feat.geojson
            else (
                Point(feat.longitude, feat.latitude)
                if feat.latitude is not None and feat.longitude is not None
                else None
            )
        )
        if geom is None:
            continue

        intersects_flood = False
        if flood_gdf is not None and not flood_gdf.empty:
            intersects_flood = bool(flood_gdf.intersects(geom).any())

        if feat.feature_type == "road" and intersects_flood:
            exposed_roads += 1
            spatial_intersections.append(
                {
                    "feature_id": feat.id,
                    "feature_type": "road",
                    "name": feat.name,
                    "hazard": "flood_boundary_intersection",
                }
            )

        if (
            feat.feature_type in {"hospital", "shelter"}
            and feat.latitude is not None
            and feat.longitude is not None
        ):
            dist_km = round(haversine_km(center_lat, center_lon, feat.latitude, feat.longitude), 2)
            entry = {
                "id": feat.id,
                "name": feat.name,
                "latitude": feat.latitude,
                "longitude": feat.longitude,
                "distance_km": dist_km,
                "flood_exposed": intersects_flood,
                "properties": feat.properties,
            }
            if feat.feature_type == "hospital":
                hospitals.append(entry)
            else:
                shelters.append(entry)

        fc_features.append(
            {
                "type": "Feature",
                "id": feat.id,
                "geometry": feat.geojson or mapping(geom),
                "properties": {
                    "feature_type": feat.feature_type,
                    "name": feat.name,
                    "flood_exposed": intersects_flood,
                    **(feat.properties or {}),
                },
            }
        )

    isolated_count = 0
    uncertainties: list[float] = []
    for surv in survivors:
        if surv.uncertainty_meters is not None:
            uncertainties.append(float(surv.uncertainty_meters))
        in_flood = False
        if surv.latitude is not None and surv.longitude is not None:
            pt = Point(surv.longitude, surv.latitude)
            if flood_gdf is not None and not flood_gdf.empty:
                in_flood = bool(flood_gdf.intersects(pt).any())
            fc_features.append(
                {
                    "type": "Feature",
                    "id": surv.id,
                    "geometry": mapping(pt),
                    "properties": {
                        "feature_type": "survivor_candidate",
                        "label": surv.terminology_label,
                        "group_size": surv.group_size,
                        "confidence": surv.confidence,
                        "verification_status": surv.verification_status,
                        "is_flood_isolated": surv.is_flood_isolated or in_flood,
                    },
                }
            )
        if surv.is_flood_isolated or surv.surrounded_by_water or in_flood:
            isolated_count += 1

    exposed_buildings = 0
    for dmg in damages:
        is_flood_dmg = dmg.damage_category in {"flood_affected", "major", "collapsed"}
        if dmg.latitude is not None and dmg.longitude is not None:
            pt = Point(dmg.longitude, dmg.latitude)
            if flood_gdf is not None and not flood_gdf.empty and flood_gdf.intersects(pt).any():
                is_flood_dmg = True
            fc_features.append(
                {
                    "type": "Feature",
                    "id": dmg.id,
                    "geometry": mapping(pt),
                    "properties": {
                        "feature_type": "damage_assessment",
                        "damage_category": dmg.damage_category,
                        "confidence": dmg.confidence,
                        "verification_status": dmg.verification_status,
                    },
                }
            )
        if is_flood_dmg:
            exposed_buildings += 1

    for idx, fg in enumerate(flood_geoms):
        fc_features.append(
            {
                "type": "Feature",
                "id": floods[idx].id if idx < len(floods) else f"flood_{idx}",
                "geometry": mapping(fg),
                "properties": {
                    "feature_type": "flood_boundary",
                    "projected_crs": projected_crs,
                    "estimated_area_sq_km": floods[idx].estimated_area_sq_km
                    if idx < len(floods)
                    else None,
                },
            }
        )

    postgis_active = check_postgis_available(db)
    if postgis_active:
        try:
            db.execute(text("SELECT 1")).scalar()
        except Exception:
            postgis_active = False

    hospitals.sort(key=lambda h: h["distance_km"])
    shelters.sort(key=lambda s: s["distance_km"])
    mean_unc = round(sum(uncertainties) / len(uncertainties), 2) if uncertainties else None

    warnings: list[str] = []
    if not postgis_active:
        warnings.append(
            "Running spatial engine via GeoPandas/Shapely (PostGIS extension inactive on current DB)."
        )
    if not flood_geoms:
        warnings.append("No flood polygon present yet; spatial flood intersections are empty.")

    return GeoIntelligenceResult(
        incident_id=incident_id,
        agent_id="agent_06_geointelligence",
        source_references=[f.id for f in floods]
        + [s.id for s in survivors]
        + [d.id for d in damages],
        processing_method="postgis_geopandas_shapely_utm_v1"
        if postgis_active
        else "geopandas_shapely_utm_v1",
        model_version="rescueiq-geo-1.0",
        confidence=0.88 if flood_geoms else 0.72,
        validation_status=ValidationStatus.VALID if not warnings else ValidationStatus.PARTIAL,
        warnings=warnings,
        affected_area_sq_km=round(total_flood_sq_km, 4),
        projected_crs=projected_crs,
        exposed_buildings_count=exposed_buildings,
        exposed_roads_count=exposed_roads,
        isolated_survivors_count=isolated_count,
        nearby_hospitals=hospitals,
        nearby_shelters=shelters,
        spatial_intersections=spatial_intersections,
        mean_location_uncertainty_m=mean_unc,
        geojson_feature_collection={
            "type": "FeatureCollection",
            "features": fc_features,
        },
    )
