"""Safe upload handling: size limit, file-signature check, hashing, original preserved."""
import hashlib
import os
import uuid

from .config import MAX_UPLOAD_BYTES, UPLOAD_DIR

SIGNATURES = [(b"\xff\xd8\xff", "image"), (b"\x89PNG\r\n\x1a\n", "image"),
              (b"II*\x00", "image"), (b"MM\x00*", "image"), (b"\x00\x00\x00", "video"),  # mp4/mov 'ftyp' boxes
              (b"RIFF", "video"), (b"\x1aE\xdf\xa3", "video")]

class UploadError(ValueError): ...

def sniff(head: bytes, filename: str) -> str:
    low = filename.lower()
    if low.endswith((".geojson", ".json")):
        if not head.lstrip().startswith(b"{"): raise UploadError("not JSON")
        return "geojson"
    if low.endswith(".csv"):
        if b"\x00" in head: raise UploadError("binary data in CSV")
        return "csv"
    for sig, kind in SIGNATURES:
        if head.startswith(sig):
            if sig == b"\x00\x00\x00" and b"ftyp" not in head[:16]: continue
            return kind
    raise UploadError("unsupported or mismatched file signature")

def save(incident_id: str, filename: str, data: bytes) -> tuple[str, str, str]:
    if len(data) > MAX_UPLOAD_BYTES: raise UploadError("file too large")
    kind = sniff(data[:32], filename)
    sha = hashlib.sha256(data).hexdigest()
    d = os.path.join(UPLOAD_DIR, incident_id); os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{uuid.uuid4().hex}.bin")   # never trust user-supplied filename for the path
    with open(path, "wb") as f: f.write(data)
    return kind, sha, path
