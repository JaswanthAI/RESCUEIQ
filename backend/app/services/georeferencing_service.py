"""Camera calibration, lens undistortion, ground projection, and positional uncertainty pipeline."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from pyproj import CRS, Transformer

from app.schemas.contracts import GeoreferenceResult, ValidationStatus


@dataclass(frozen=True)
class CameraIntrinsics:
    """Pinhole camera intrinsics and Brown-Conrady distortion parameters."""

    fx: float
    fy: float
    cx: float
    cy: float
    k1: float = 0.0
    k2: float = 0.0
    p1: float = 0.0
    p2: float = 0.0
    k3: float = 0.0

    def matrix(self) -> np.ndarray:
        return np.array(
            [
                [self.fx, 0.0, self.cx],
                [0.0, self.fy, self.cy],
                [0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )

    def dist_coeffs(self) -> np.ndarray:
        return np.array([self.k1, self.k2, self.p1, self.p2, self.k3], dtype=np.float64)


def default_uav_intrinsics(image_width: int = 1920, image_height: int = 1080) -> CameraIntrinsics:
    """Derive approximate pinhole intrinsics (~74 deg HFOV typical UAV sensor) when calibration is absent."""
    fx = 0.85 * float(image_width)
    fy = fx
    return CameraIntrinsics(
        fx=fx,
        fy=fy,
        cx=float(image_width) / 2.0,
        cy=float(image_height) / 2.0,
    )


def utm_epsg_for_latlon(lat: float, lon: float) -> str:
    """Return WGS84 UTM EPSG code for any geographic coordinate."""
    zone = int(math.floor((lon + 180.0) / 6.0) + 1)
    zone = max(1, min(60, zone))
    epsg = (32600 + zone) if lat >= 0.0 else (32700 + zone)
    return f"EPSG:{epsg}"


def _rotation_ned_to_world_enu(roll_deg: float, pitch_deg: float, yaw_deg: float) -> np.ndarray:
    """Build 3x3 rotation matrix mapping camera optical frame to local ENU ground frame.

    Convention:
    - At roll=0, pitch=-90 (nadir downward camera), yaw=0 (North):
      camera +Z optical axis points straight down (-Up in ENU),
      camera +X points East, camera -Y points North.
    - Pitch = -90 is nadir; pitch = 0 is forward horizon.
    """
    r = math.radians(roll_deg)
    # Convert nadir-referenced or horizon-referenced pitch: if pitch_deg <= 0, -90 is nadir
    # Pitch offset from nadir (+90 moves -90 nadir to 0 optical-down)
    p = math.radians(pitch_deg + 90.0)
    y = math.radians(yaw_deg)

    # Rotation around X (pitch tilt from nadir), Y (roll), Z (yaw clockwise from North)
    rx = np.array(
        [[1.0, 0.0, 0.0], [0.0, math.cos(p), -math.sin(p)], [0.0, math.sin(p), math.cos(p)]],
        dtype=np.float64,
    )
    ry = np.array(
        [[math.cos(r), 0.0, math.sin(r)], [0.0, 1.0, 0.0], [-math.sin(r), 0.0, math.cos(r)]],
        dtype=np.float64,
    )
    # Yaw clockwise from North in ENU means rotation around Up (+Z) by -yaw
    rz = np.array(
        [[math.cos(-y), -math.sin(-y), 0.0], [math.sin(-y), math.cos(-y), 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    # Camera frame (x-right, y-down, z-forward) -> nadir ENU base (x=East, y=-North, z=-Up)
    cam_to_enu_nadir = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, -1.0, 0.0],
            [0.0, 0.0, -1.0],
        ],
        dtype=np.float64,
    )
    return rz @ ry @ rx @ cam_to_enu_nadir


def project_pixel_to_ground(
    *,
    incident_id: str,
    pixel_x: float,
    pixel_y: float,
    image_width: int,
    image_height: int,
    gnss_lat: float | None,
    gnss_lon: float | None,
    altitude_m: float | None,
    terrain_elevation_m: float = 0.0,
    roll_deg: float | None = None,
    pitch_deg: float | None = None,
    yaw_deg: float | None = None,
    intrinsics: CameraIntrinsics | None = None,
    gnss_sigma_m: float = 2.5,
    source_references: list[str] | None = None,
) -> GeoreferenceResult:
    """Project an image pixel to WGS84 & UTM coordinates using camera geometry.

    When GNSS or altitude metadata is missing, returns explicit null coordinates
    with an approximate flag and warning rather than inventing coordinates.
    """
    warnings: list[str] = []
    if gnss_lat is None or gnss_lon is None:
        warnings.append("GNSS coordinates unavailable; pixel cannot be georeferenced.")
        return GeoreferenceResult(
            incident_id=incident_id,
            agent_id="agent_06_geointelligence",
            source_references=source_references or [],
            processing_method="pinhole_undistort_ground_plane_v1",
            model_version="rescueiq-georef-1.0",
            validation_status=ValidationStatus.FAILED,
            warnings=warnings,
            pixel_x=pixel_x,
            pixel_y=pixel_y,
            is_approximate=True,
            coordinate_source="unavailable",
            measurement_method="insufficient_metadata",
        )

    agl_m = (altitude_m - terrain_elevation_m) if altitude_m is not None else None
    if agl_m is None or agl_m <= 1.0:
        # Insufficient altitude/DEM data -> cannot project offset reliably; mark approximate at GNSS nadir
        warnings.append(
            "Drone altitude above ground unavailable or <=1m; falling back to approximate GNSS nadir."
        )
        utm_epsg = utm_epsg_for_latlon(gnss_lat, gnss_lon)
        to_utm = Transformer.from_crs(
            CRS.from_epsg(4326), CRS.from_string(utm_epsg), always_xy=True
        )
        easting, northing = to_utm.transform(gnss_lon, gnss_lat)
        return GeoreferenceResult(
            incident_id=incident_id,
            agent_id="agent_06_geointelligence",
            source_references=source_references or [],
            processing_method="gnss_nadir_fallback_v1",
            model_version="rescueiq-georef-1.0",
            validation_status=ValidationStatus.APPROXIMATE,
            warnings=warnings,
            pixel_x=pixel_x,
            pixel_y=pixel_y,
            latitude=round(gnss_lat, 7),
            longitude=round(gnss_lon, 7),
            utm_epsg=utm_epsg,
            utm_easting=round(easting, 3),
            utm_northing=round(northing, 3),
            uncertainty_meters=round(max(25.0, gnss_sigma_m * 5.0), 2),
            is_approximate=True,
            coordinate_source="gnss_nadir_approximate",
            measurement_method="gnss_center_fallback",
        )

    calibrated = intrinsics is not None
    cam = intrinsics or default_uav_intrinsics(image_width, image_height)
    if not calibrated:
        warnings.append("Using estimated pinhole intrinsics; coordinates marked approximate.")

    imu_complete = roll_deg is not None and pitch_deg is not None and yaw_deg is not None
    r_deg = roll_deg if roll_deg is not None else 0.0
    p_deg = pitch_deg if pitch_deg is not None else -90.0
    y_deg = yaw_deg if yaw_deg is not None else 0.0
    if not imu_complete:
        warnings.append(
            "Partial IMU orientation metadata (assumed nadir/north defaults where absent)."
        )

    # 1. Lens distortion correction -> normalized image ray
    pts = np.array([[[float(pixel_x), float(pixel_y)]]], dtype=np.float64)
    undistorted = cv2.undistortPoints(pts, cam.matrix(), cam.dist_coeffs())
    xn, yn = float(undistorted[0, 0, 0]), float(undistorted[0, 0, 1])
    ray_cam = np.array([xn, yn, 1.0], dtype=np.float64)
    ray_cam /= np.linalg.norm(ray_cam)

    # 2. Camera-to-world ENU rotation
    rot = _rotation_ned_to_world_enu(r_deg, p_deg, y_deg)
    ray_enu = rot @ ray_cam

    # 3. Intersect ray from camera origin (0, 0, agl_m) with ground plane Z = 0
    if ray_enu[2] >= -1e-3:
        warnings.append(
            "Optical ray does not intersect ground plane cleanly; clamped to approximate GNSS."
        )
        utm_epsg = utm_epsg_for_latlon(gnss_lat, gnss_lon)
        to_utm = Transformer.from_crs(
            CRS.from_epsg(4326), CRS.from_string(utm_epsg), always_xy=True
        )
        easting, northing = to_utm.transform(gnss_lon, gnss_lat)
        return GeoreferenceResult(
            incident_id=incident_id,
            agent_id="agent_06_geointelligence",
            source_references=source_references or [],
            processing_method="pinhole_ray_horizon_clamp_v1",
            model_version="rescueiq-georef-1.0",
            validation_status=ValidationStatus.APPROXIMATE,
            warnings=warnings,
            pixel_x=pixel_x,
            pixel_y=pixel_y,
            latitude=round(gnss_lat, 7),
            longitude=round(gnss_lon, 7),
            utm_epsg=utm_epsg,
            utm_easting=round(easting, 3),
            utm_northing=round(northing, 3),
            uncertainty_meters=45.0,
            is_approximate=True,
            coordinate_source="gnss_horizon_clamp",
            measurement_method="ray_plane_fallback",
        )

    t_scale = -agl_m / ray_enu[2]
    dx_east = float(t_scale * ray_enu[0])
    dy_north = float(t_scale * ray_enu[1])

    # 4. Transform camera GNSS center to local UTM, apply ENU offsets, and back to WGS84
    utm_epsg = utm_epsg_for_latlon(gnss_lat, gnss_lon)
    to_utm = Transformer.from_crs(CRS.from_epsg(4326), CRS.from_string(utm_epsg), always_xy=True)
    to_wgs = Transformer.from_crs(CRS.from_string(utm_epsg), CRS.from_epsg(4326), always_xy=True)

    cam_e, cam_n = to_utm.transform(gnss_lon, gnss_lat)
    tgt_e = cam_e + dx_east
    tgt_n = cam_n + dy_north
    tgt_lon, tgt_lat = to_wgs.transform(tgt_e, tgt_n)

    # 5. Positional uncertainty estimation (RSS of GNSS + angular IMU error + altitude error)
    angular_sigma_rad = math.radians(1.5 if imu_complete else 6.0)
    slant_range = math.hypot(agl_m, math.hypot(dx_east, dy_north))
    angular_err_m = slant_range * angular_sigma_rad
    alt_err_m = (0.03 * agl_m) if calibrated else (0.12 * agl_m)
    uncertainty_m = math.sqrt(gnss_sigma_m**2 + angular_err_m**2 + alt_err_m**2)

    is_approx = not (calibrated and imu_complete)
    val_status = ValidationStatus.VALID if not is_approx else ValidationStatus.APPROXIMATE

    return GeoreferenceResult(
        incident_id=incident_id,
        agent_id="agent_06_geointelligence",
        source_references=source_references or [],
        processing_method="pinhole_undistort_enu_ray_intersection_v1",
        model_version="rescueiq-georef-1.0",
        confidence=round(max(0.1, min(0.99, 1.0 - uncertainty_m / 100.0)), 3),
        validation_status=val_status,
        warnings=warnings,
        pixel_x=pixel_x,
        pixel_y=pixel_y,
        latitude=round(tgt_lat, 7),
        longitude=round(tgt_lon, 7),
        utm_epsg=utm_epsg,
        utm_easting=round(tgt_e, 3),
        utm_northing=round(tgt_n, 3),
        uncertainty_meters=round(uncertainty_m, 2),
        is_approximate=is_approx,
        coordinate_source="gnss_imu_camera_projection"
        if not is_approx
        else "gnss_partial_metadata_projection",
        measurement_method="pinhole_ray_ground_plane",
    )


def evaluate_ground_truth_accuracy(
    samples: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute measured positional error statistics against ground control points.

    Each sample dict requires:
    - predicted_lat, predicted_lon
    - truth_lat, truth_lon
    """
    if not samples:
        return {
            "sample_count": 0,
            "mean_error_m": None,
            "median_error_m": None,
            "rmse_m": None,
            "max_error_m": None,
            "target_10m_achieved": None,
            "coordinate_source": "no_ground_truth_samples",
            "measurement_method": "none",
        }

    errors_m: list[float] = []
    for sample in samples:
        plat = sample["predicted_lat"]
        plon = sample["predicted_lon"]
        tlat = sample["truth_lat"]
        tlon = sample["truth_lon"]
        epsg = utm_epsg_for_latlon(tlat, tlon)
        to_utm = Transformer.from_crs(CRS.from_epsg(4326), CRS.from_string(epsg), always_xy=True)
        pe, pn = to_utm.transform(plon, plat)
        te, tn = to_utm.transform(tlon, tlat)
        errors_m.append(math.hypot(pe - te, pn - tn))

    arr = np.array(errors_m, dtype=np.float64)
    mean_err = float(np.mean(arr))
    median_err = float(np.median(arr))
    rmse_err = float(np.sqrt(np.mean(arr**2)))
    max_err = float(np.max(arr))
    return {
        "sample_count": len(errors_m),
        "mean_error_m": round(mean_err, 3),
        "median_error_m": round(median_err, 3),
        "rmse_m": round(rmse_err, 3),
        "max_error_m": round(max_err, 3),
        "target_10m_achieved": mean_err <= 10.0,
        "coordinate_source": "ground_control_validation_set",
        "measurement_method": "utm_euclidean_residual",
    }
