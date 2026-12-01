import os

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", 200 * 1024 * 1024))
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./data/uploads")
# role -> api key (replace with Firebase Auth in production)
API_KEYS = {os.getenv("RESCUEIQ_ADMIN_KEY", "dev-admin"): "admin",
            os.getenv("RESCUEIQ_OPERATOR_KEY", "dev-operator"): "operator",
            os.getenv("RESCUEIQ_VIEWER_KEY", "dev-viewer"): "viewer"}
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
