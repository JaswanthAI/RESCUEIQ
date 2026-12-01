"""SSRF protection utilities for any outbound HTTP calls."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


def validate_external_url_ssrf(url: str, allowed_hosts: set[str] | None = None) -> str:
    """Reject internal/private/metadata URLs and enforce optional host allowlists."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("External URL must use https with a valid hostname")
    host = parsed.hostname.lower()
    if allowed_hosts is not None and host not in allowed_hosts:
        raise ValueError(f"Host '{host}' is not in the outbound allowlist")
    if host in {"localhost", "127.0.0.1", "metadata.google.internal", "169.254.169.254"}:
        raise ValueError("Access to internal or metadata hosts is forbidden")
    try:
        ip_obj = ipaddress.ip_address(host)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError("Private or reserved IP targets are forbidden")
    except ValueError:
        try:
            resolved = socket.gethostbyname(host)
            ip_obj = ipaddress.ip_address(resolved)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
            ):
                raise ValueError("Hostname resolves to private IP range")
        except OSError:
            pass
    return url
