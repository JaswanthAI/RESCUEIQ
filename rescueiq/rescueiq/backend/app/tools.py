"""Whitelisted tool registry. No shell, arbitrary SQL, or arbitrary network access exists here."""
from . import detection, geo, risk

TOOLS = {"risk_engine": risk.assess, "dedupe": detection.suppress_duplicates,
         "yolo": detection.run_yolo_on_image, "postgis": geo, "earth_engine": None, "routes_api": None}
