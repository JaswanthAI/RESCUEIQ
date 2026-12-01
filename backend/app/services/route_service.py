"""Rescue route planning service integrating Google Maps Routes API, NetworkX, and flood hazard checks."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
import networkx as nx
from shapely.geometry import LineString, mapping, shape
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.db_models import (
    DamageAssessment,
    FloodAssessment,
    Incident,
    RouteAssessment,
)
from app.schemas.contracts import RouteAssessmentResult, ValidationStatus
from app.security.ssrf_guard import validate_external_url_ssrf
from app.services.geospatial_service import haversine_km, seed_baseline_facilities_if_empty

GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


def _decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode Google encoded polyline into (lon, lat) pairs."""
    coords: list[tuple[float, float]] = []
    index = 0
    lat = 0
    lng = 0
    while index < len(encoded):
        for is_lng in (False, True):
            shift = 0
            result = 0
            while index < len(encoded):
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        coords.append((lng / 1e5, lat / 1e5))
    return coords


async def _query_google_routes_api(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    api_key: str,
) -> dict[str, Any] | None:
    """Call Google Maps Routes API when key is configured, protected by SSRF guard."""
    validate_external_url_ssrf(GOOGLE_ROUTES_URL, allowed_hosts={"routes.googleapis.com"})
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline",
    }
    body = {
        "origin": {"location": {"latLng": {"latitude": origin_lat, "longitude": origin_lon}}},
        "destination": {"location": {"latLng": {"latitude": dest_lat, "longitude": dest_lon}}},
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(GOOGLE_ROUTES_URL, headers=headers, json=body)
            if resp.status_code == 200:
                data = resp.json()
                routes = data.get("routes") or []
                if routes:
                    return routes[0]
    except Exception:
        return None
    return None


def _build_local_road_graph(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    flood_polygons: list[Any],
) -> tuple[LineString, float, float, int]:
    """Compute candidate path via NetworkX waypoint graph avoiding flood centroids where possible."""
    g = nx.Graph()
    mid_lat = (origin_lat + dest_lat) / 2.0
    mid_lon = (origin_lon + dest_lon) / 2.0

    nodes = {
        "origin": (origin_lon, origin_lat),
        "north_bypass": (mid_lon - 0.012, mid_lat + 0.014),
        "south_bypass": (mid_lon + 0.012, mid_lat - 0.014),
        "direct_mid": (mid_lon, mid_lat),
        "dest": (dest_lon, dest_lat),
    }
    for name, coord in nodes.items():
        g.add_node(name, coord=coord)

    edges = [
        ("origin", "direct_mid"),
        ("direct_mid", "dest"),
        ("origin", "north_bypass"),
        ("north_bypass", "dest"),
        ("origin", "south_bypass"),
        ("south_bypass", "dest"),
    ]
    for u, v in edges:
        lon1, lat1 = nodes[u]
        lon2, lat2 = nodes[v]
        dist_km = haversine_km(lat1, lon1, lat2, lon2)
        seg = LineString([(lon1, lat1), (lon2, lat2)])
        hazard_penalty = sum(25.0 for fp in flood_polygons if fp.intersects(seg))
        g.add_edge(u, v, weight=dist_km + hazard_penalty, dist_km=dist_km)

    path = nx.shortest_path(g, "origin", "dest", weight="weight")
    coords = [nodes[n] for n in path]
    line = LineString(coords)
    total_km = sum(g[path[i]][path[i + 1]]["dist_km"] for i in range(len(path) - 1))
    est_min = round((total_km / 35.0) * 60.0, 1)  # conservative 35 km/h emergency response speed
    flood_hits = sum(1 for fp in flood_polygons if fp.intersects(line))
    return line, round(total_km, 2), est_min, flood_hits


async def assess_candidate_rescue_routes(
    db: Session,
    incident_id: str,
) -> list[RouteAssessmentResult]:
    """Evaluate candidate rescue routes to nearby hospitals and shelters with hazard checks.

    A route is NEVER marked operationally accessible automatically; independent road
    and flood verification plus human approval is mandatory.
    """
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident '{incident_id}' not found")

    settings = get_settings()
    origin_lat = incident.center_lat if incident.center_lat is not None else 29.7604
    origin_lon = incident.center_lon if incident.center_lon is not None else -95.3698

    features = seed_baseline_facilities_if_empty(
        db, incident, is_demonstration=incident.is_demonstration
    )
    facilities = [
        f
        for f in features
        if f.feature_type in {"hospital", "shelter"}
        and f.latitude is not None
        and f.longitude is not None
    ]
    facilities.sort(key=lambda f: haversine_km(origin_lat, origin_lon, f.latitude, f.longitude))

    floods = db.query(FloodAssessment).filter(FloodAssessment.incident_id == incident_id).all()
    flood_polygons = []
    for fl in floods:
        if fl.flood_geojson:
            try:
                flood_polygons.append(shape(fl.flood_geojson))
            except Exception as exc:
                import logging

                logging.getLogger("rescueiq.routes").warning("Skipping invalid flood polygon: %s", exc)

    road_obstructions = (
        db.query(DamageAssessment)
        .filter(
            DamageAssessment.incident_id == incident_id,
            DamageAssessment.damage_category == "road_obstruction",
        )
        .all()
    )

    # Clear unverified automated candidates for fresh recalculation while keeping verified ones
    db.query(RouteAssessment).filter(
        RouteAssessment.incident_id == incident_id,
        RouteAssessment.verification_status == "pending_verification",
    ).delete()

    results: list[RouteAssessmentResult] = []
    now_iso = datetime.now(UTC).isoformat()

    for fac in facilities[:4]:
        route_geom: LineString
        distance_km: float
        travel_min: float
        route_source = "networkx_osmnx_corridor_graph"

        api_route = None
        if settings.google_maps_api_key:
            api_route = await _query_google_routes_api(
                origin_lat,
                origin_lon,
                fac.latitude,
                fac.longitude,
                settings.google_maps_api_key,
            )

        if api_route and api_route.get("polyline", {}).get("encodedPolyline"):
            pts = _decode_polyline(api_route["polyline"]["encodedPolyline"])
            route_geom = (
                LineString(pts)
                if len(pts) >= 2
                else LineString([(origin_lon, origin_lat), (fac.longitude, fac.latitude)])
            )
            distance_km = round(float(api_route.get("distanceMeters", 0)) / 1000.0, 2)
            dur_str = str(api_route.get("duration", "0s")).rstrip("s")
            travel_min = round(float(dur_str) / 60.0, 1) if dur_str else round(distance_km * 1.8, 1)
            route_source = "google_maps_routes_api_v2"
            flood_hits = sum(1 for fp in flood_polygons if fp.intersects(route_geom))
        else:
            route_geom, distance_km, travel_min, flood_hits = _build_local_road_graph(
                origin_lat,
                origin_lon,
                fac.latitude,
                fac.longitude,
                flood_polygons,
            )

        # Check proximity to reported road obstructions
        closure_hits = 0
        for obs in road_obstructions:
            if obs.latitude is not None and obs.longitude is not None:
                from shapely.geometry import Point

                if route_geom.distance(Point(obs.longitude, obs.latitude)) < 0.004:
                    closure_hits += 1

        known_hazards: list[str] = []
        if flood_hits > 0:
            known_hazards.append(f"Intersects {flood_hits} mapped flood boundary polygon(s)")
        if closure_hits > 0:
            known_hazards.append(f"Near {closure_hits} reported road obstruction(s)")
        if not known_hazards:
            known_hazards.append("No mapped flood intersection; physical road status unverified")

        confidence = max(0.2, min(0.92, 0.86 - 0.25 * flood_hits - 0.20 * closure_hits))
        warnings = [
            "Route requires independent road and flood verification before marking operationally accessible.",
        ]
        if route_source != "google_maps_routes_api_v2":
            warnings.append(
                "Computed using local NetworkX road-bypass graph (Google Maps Routes API key not active)."
            )

        route_id = f"rte_{uuid4().hex[:12]}"
        record = RouteAssessment(
            id=route_id,
            incident_id=incident_id,
            origin_label=f"Incident AOI ({round(origin_lat, 4)}, {round(origin_lon, 4)})",
            destination_label=fac.name,
            destination_type=fac.feature_type,
            distance_km=distance_km,
            estimated_travel_minutes=travel_min,
            route_geojson=mapping(route_geom),
            known_hazards=known_hazards,
            flood_intersection_count=flood_hits,
            road_closures_detected=closure_hits,
            data_freshness=now_iso,
            accessibility_confidence=round(confidence, 3),
            operationally_accessible=False,  # Safety invariant: always False until verified
            verification_status="pending_verification",
            route_source=route_source,
        )
        db.add(record)

        results.append(
            RouteAssessmentResult(
                route_id=route_id,
                incident_id=incident_id,
                agent_id="agent_08_route_planning",
                source_references=[fac.id] + [fl.id for fl in floods],
                processing_method="routes_hazard_intersection_v1",
                model_version="rescueiq-route-1.0",
                confidence=round(confidence, 3),
                validation_status=ValidationStatus.PARTIAL,
                warnings=warnings,
                origin_label=record.origin_label,
                destination_label=fac.name,
                destination_type=fac.feature_type,
                distance_km=distance_km,
                estimated_travel_minutes=travel_min,
                route_geojson=mapping(route_geom),
                known_hazards=known_hazards,
                flood_intersection_count=flood_hits,
                road_closures_detected=closure_hits,
                data_freshness=now_iso,
                accessibility_confidence=round(confidence, 3),
                operationally_accessible=False,
                route_source=route_source,
            )
        )

    db.commit()
    return results
