"""File upload validation: magic-byte verification, MIME checks, and safe storage."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

ALLOWED_SIGNATURES: dict[str, tuple[list[bytes], set[str]]] = {
    ".png": ([b"\x89PNG\r\n\x1a\n"], {"image/png"}),
    ".jpg": ([b"\xff\xd8\xff"], {"image/jpeg", "image/jpg"}),
    ".jpeg": ([b"\xff\xd8\xff"], {"image/jpeg", "image/jpg"}),
    ".tif": ([b"II*\x00", b"MM\x00*"], {"image/tiff", "image/x-tiff", "application/octet-stream"}),
    ".tiff": ([b"II*\x00", b"MM\x00*"], {"image/tiff", "image/x-tiff", "application/octet-stream"}),
    ".mp4": ([b"ftyp"], {"video/mp4", "application/octet-stream"}),
    ".mov": ([b"ftyp"], {"video/quicktime", "application/octet-stream"}),
    ".avi": ([b"RIFF"], {"video/x-msvideo", "video/avi", "application/octet-stream"}),
    ".webm": ([b"\x1a\x45\xdf\xa3"], {"video/webm"}),
    ".zip": ([b"PK\x03\x04", b"PK\x05\x06"], {"application/zip", "application/x-zip-compressed"}),
    ".geojson": ([b"{", b"["], {"application/geo+json", "application/json", "text/plain"}),
    ".json": ([b"{", b"["], {"application/json", "text/plain"}),
    ".csv": ([], {"text/csv", "text/plain", "application/vnd.ms-excel", "application/csv"}),
}

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Prevent path traversal and unsafe filesystem characters."""
    base = Path(filename or "evidence.bin").name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or "evidence.bin"


def verify_magic_bytes(ext: str, header: bytes) -> bool:
    """Verify file magic-byte header matches expected extension."""
    if ext not in ALLOWED_SIGNATURES:
        return False
    signatures, _ = ALLOWED_SIGNATURES[ext]
    if ext == ".csv":
        # Ensure CSV is valid UTF-8/ASCII text without null bytes
        if b"\x00" in header:
            return False
        try:
            header.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    if ext in {".mp4", ".mov"}:
        # ISO BMFF box places 'ftyp' at byte offset 4
        return len(header) >= 8 and header[4:8] == b"ftyp"
    if ext in {".geojson", ".json"}:
        stripped = header.lstrip()
        return any(stripped.startswith(sig) for sig in signatures)
    return any(header.startswith(sig) for sig in signatures)


async def validate_and_persist_upload(
    file: UploadFile,
    uploads_dir: Path,
    max_size_bytes: int,
) -> dict:
    """Validate uploaded file signature, MIME, and size; persist safely."""
    safe_name = sanitize_filename(file.filename or "upload.bin")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_SIGNATURES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_SIGNATURES.keys())}",
        )

    content = await file.read()
    size_bytes = len(content)
    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty"
        )
    if size_bytes > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds max upload limit ({max_size_bytes} bytes)",
        )

    header = content[:512]
    if not verify_magic_bytes(ext, header):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content signature does not match extension '{ext}'",
        )

    _, allowed_mimes = ALLOWED_SIGNATURES[ext]
    mime_type = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    if mime_type not in allowed_mimes and mime_type != "application/octet-stream":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"MIME type '{mime_type}' is not valid for '{ext}'",
        )

    sha256 = hashlib.sha256(content).hexdigest()
    unique_name = f"{uuid4().hex[:12]}_{safe_name}"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    target_path = (uploads_dir / unique_name).resolve()
    if not str(target_path).startswith(str(uploads_dir.resolve())):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path")

    target_path.write_bytes(content)

    media_type = _classify_media_type(ext)
    return {
        "filename": safe_name,
        "ext": ext,
        "media_type": media_type,
        "mime_type": mime_type,
        "sha256": sha256,
        "size_bytes": size_bytes,
        "storage_path": str(target_path),
    }


def _classify_media_type(ext: str) -> str:
    if ext in {".mp4", ".mov", ".avi", ".webm"}:
        return "uav_video"
    if ext in {".tif", ".tiff"}:
        return "geotiff_imagery"
    if ext in {".png", ".jpg", ".jpeg"}:
        return "uav_image"
    if ext in {".geojson", ".json"}:
        return "geojson"
    if ext == ".csv":
        return "csv_dataset"
    if ext == ".zip":
        return "shapefile_archive"
    return "unknown"
