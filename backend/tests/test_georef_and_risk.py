"""Georeferencing, ground-truth validation, spatial projection, and deterministic risk tests."""

from __future__ import annotations

from app.services.georeferencing_service import (
    CameraIntrinsics,
    evaluate_ground_truth_accuracy,
    project_pixel_to_ground,
    utm_epsg_for_latlon,
)
from app.services.geospatial_service import compute_projected_area_sq_km
from app.services.risk_engine import RiskLevel, calculate_deterministic_risk


def test_georeferencing_calibrated_nadir_accuracy():
    intrinsics = CameraIntrinsics(fx=1600.0, fy=1600.0, cx=960.0, cy=540.0)
    res = project_pixel_to_ground(
        incident_id="inc_test",
        pixel_x=960.0,
        pixel_y=540.0,
        image_width=1920,
        image_height=1080,
        gnss_lat=29.7604,
        gnss_lon=-95.3698,
        altitude_m=80.0,
        terrain_elevation_m=0.0,
        roll_deg=0.0,
        pitch_deg=-90.0,
        yaw_deg=0.0,
        intrinsics=intrinsics,
    )
    assert res.latitude is not None and abs(res.latitude - 29.7604) < 1e-4
    assert res.longitude is not None and abs(res.longitude - (-95.3698)) < 1e-4
    assert res.is_approximate is False
    assert res.utm_epsg == "EPSG:32615"
    assert res.uncertainty_meters is not None and res.uncertainty_meters < 10.0


def test_georeferencing_missing_gnss_returns_null_never_fabricates():
    res = project_pixel_to_ground(
        incident_id="inc_test",
        pixel_x=100.0,
        pixel_y=200.0,
        image_width=640,
        image_height=480,
        gnss_lat=None,
        gnss_lon=None,
        altitude_m=50.0,
    )
    assert res.latitude is None
    assert res.longitude is None
    assert res.is_approximate is True
    assert res.coordinate_source == "unavailable"


def test_ground_truth_error_metrics_and_projected_area():
    eval_res = evaluate_ground_truth_accuracy(
        [
            {"predicted_lat": 29.7604, "predicted_lon": -95.3698, "truth_lat": 29.76042, "truth_lon": -95.36981},
            {"predicted_lat": 29.7610, "predicted_lon": -95.3700, "truth_lat": 29.76103, "truth_lon": -95.37002},
        ]
    )
    assert eval_res["sample_count"] == 2
    assert eval_res["mean_error_m"] is not None and eval_res["mean_error_m"] < 10.0
    assert eval_res["target_10m_achieved"] is True

    poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [-95.38, 29.75],
                [-95.37, 29.75],
                [-95.37, 29.76],
                [-95.38, 29.76],
                [-95.38, 29.75],
            ]
        ],
    }
    area_km2, crs = compute_projected_area_sq_km(poly, 29.755, -95.375)
    assert crs == utm_epsg_for_latlon(29.755, -95.375)
    assert 0.9 < area_km2 < 1.3


def test_deterministic_risk_engine_reproducibility():
    r1 = calculate_deterministic_risk(
        incident_id="inc_test",
        survivor_count=4,
        mean_detection_confidence=0.88,
        flood_area_sq_km=12.5,
        isolated_survivor_count=3,
        major_or_collapsed_buildings=4,
        road_closures_count=2,
        exposed_population_estimate=3200,
        nearest_facility_km=6.5,
        evidence_age_hours=1.0,
        available_resource_units=4,
    )
    r2 = calculate_deterministic_risk(
        incident_id="inc_test",
        survivor_count=4,
        mean_detection_confidence=0.88,
        flood_area_sq_km=12.5,
        isolated_survivor_count=3,
        major_or_collapsed_buildings=4,
        road_closures_count=2,
        exposed_population_estimate=3200,
        nearest_facility_km=6.5,
        evidence_age_hours=1.0,
        available_resource_units=4,
    )
    assert r1.numerical_score == r2.numerical_score
    assert r1.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
    assert sum(r1.factor_breakdown.values()) >= 0.0
