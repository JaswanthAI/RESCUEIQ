"""Pixel -> ground georeferencing for UAV imagery (pinhole model, flat terrain plane)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import mean, median

import numpy as np

R_EARTH = 6378137.0

@dataclass
class Camera:
    fx: float; fy: float; cx: float; cy: float
    k1: float = 0.0; k2: float = 0.0  # radial distortion

@dataclass
class Pose:
    lat: float; lon: float; alt_m: float          # altitude above MSL
    roll_deg: float; pitch_deg: float; yaw_deg: float  # pitch=-90 => nadir; yaw: heading from north, clockwise
    gnss_sigma_m: float = 5.0
    angle_sigma_deg: float = 1.0

def undistort(c: Camera, u: float, v: float) -> tuple[float, float]:
    x, y = (u - c.cx) / c.fx, (v - c.cy) / c.fy
    xu, yu = x, y
    for _ in range(5):  # fixed-point inversion of radial model
        r2 = xu * xu + yu * yu
        d = 1 + c.k1 * r2 + c.k2 * r2 * r2
        xu, yu = x / d, y / d
    return xu, yu

def _rot(roll, pitch, yaw):
    r, p, y = map(math.radians, (roll, pitch, yaw))
    # camera frame: x right, y down, z forward. World ENU: x east, y north, z up.
    # Base: camera looking horizontally north with pitch 0 => forward=(0,1,0), right=(1,0,0), down=(0,0,-1)
    base = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float).T  # cols = cam axes in ENU
    Rp = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    Rr = np.array([[math.cos(r), 0, math.sin(r)], [0, 1, 0], [-math.sin(r), 0, math.cos(r)]])
    Ry = np.array([[math.cos(-y), -math.sin(-y), 0], [math.sin(-y), math.cos(-y), 0], [0, 0, 1]])
    return Ry @ Rp @ base @ Rr

def pixel_to_ground(cam: Camera, pose: Pose, u: float, v: float, terrain_elev_m: float = 0.0):
    """Returns dict(lat, lon, uncertainty_m, range_m) or None if the ray does not hit the ground."""
    h = pose.alt_m - terrain_elev_m
    if h <= 0:
        return None
    xn, yn = undistort(cam, u, v)
    ray = _rot(pose.roll_deg, pose.pitch_deg, pose.yaw_deg) @ np.array([xn, yn, 1.0])
    if ray[2] >= -1e-6:
        return None  # at/above horizon
    t = h / -ray[2]
    east, north = ray[0] * t, ray[1] * t
    rng = float(np.linalg.norm(ray * t))
    lat = pose.lat + math.degrees(north / R_EARTH)
    lon = pose.lon + math.degrees(east / (R_EARTH * math.cos(math.radians(pose.lat))))
    unc = math.hypot(pose.gnss_sigma_m, rng * math.tan(math.radians(pose.angle_sigma_deg)))
    return {"lat": lat, "lon": lon, "uncertainty_m": round(unc, 2), "range_m": round(rng, 2)}

def haversine_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(a))

def positional_error_stats(pairs: list[tuple[tuple[float, float], tuple[float, float]]]) -> dict:
    """pairs of ((pred_lat, pred_lon), (truth_lat, truth_lon)). Returns measured stats; None if no samples."""
    if not pairs:
        return {"sample_count": 0, "mean_m": None, "median_m": None, "rmse_m": None, "max_m": None,
                "meets_10m_target": None}
    errs = [haversine_m(p[0], p[1], t[0], t[1]) for p, t in pairs]
    return {"sample_count": len(errs), "mean_m": mean(errs), "median_m": median(errs),
            "rmse_m": math.sqrt(sum(e * e for e in errs) / len(errs)), "max_m": max(errs),
            "meets_10m_target": mean(errs) <= 10.0}
