import ipaddress
import os
import re
import socket
from urllib.parse import urlparse
from fastapi import HTTPException


FORBIDDEN_HOSTNAMES = {
    "localhost",
    "metadata.google.internal",
    "instance-data",
    "169.254.169.254",
    "fd00::",
}


def is_ip_private_or_restricted(ip_str: str) -> bool:
    """
    Check if an IP address string resolves to a private, loopback, link-local,
    multicast, or cloud metadata address.
    """
    try:
        ip = ipaddress.ip_address(ip_str)
        # Check IPv4 mapped in IPv6
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
            or str(ip) == "169.254.169.254"
        )
    except ValueError:
        return True


def validate_safe_url(url: str, allowed_schemes: tuple[str, ...] = ("http", "https")) -> str:
    """
    Validate that a URL is safe to fetch and does NOT resolve to internal network services
    or cloud metadata endpoints (SSRF Defense).
    Returns the cleaned URL string or raises HTTPException(400).
    """
    if not url or not isinstance(url, str):
        raise HTTPException(status_code=400, detail="Invalid URL provided.")

    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in allowed_schemes:
        raise HTTPException(
            status_code=400,
            detail=f"URL scheme '{parsed.scheme}' is not allowed. Supported schemes: {', '.join(allowed_schemes)}",
        )

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise HTTPException(status_code=400, detail="URL must contain a valid hostname.")

    if hostname in FORBIDDEN_HOSTNAMES or hostname.endswith(".internal") or hostname.endswith(".local"):
        raise HTTPException(status_code=400, detail="Access to internal or cloud metadata endpoints is prohibited.")

    # Check direct IP literals
    if is_ip_private_or_restricted(hostname):
        raise HTTPException(status_code=400, detail="Access to private or loopback IP ranges is prohibited.")

    # Resolve hostname via DNS and check all resolved A/AAAA addresses
    try:
        addr_info = socket.getaddrinfo(hostname, None)
        for _, _, _, _, sockaddr in addr_info:
            resolved_ip = sockaddr[0]
            if is_ip_private_or_restricted(resolved_ip):
                raise HTTPException(
                    status_code=400,
                    detail="Target hostname resolves to a prohibited internal IP address.",
                )
    except socket.gaierror:
        # Host cannot be resolved
        raise HTTPException(status_code=400, detail=f"Hostname '{hostname}' could not be resolved.")

    return url.strip()


def sanitize_filename(filename: str | None) -> str:
    """
    Sanitize an uploaded file name to eliminate directory traversal attacks,
    null bytes, and shell metacharacters.
    """
    if not filename:
        return "unnamed_upload"
    # Strip path components
    base = os.path.basename(filename.strip().replace("\\", "/"))
    # Remove null bytes and control chars
    clean = re.sub(r"[\x00-\x1f\x7f]", "", base)
    # Allow only safe alphanumeric, dots, hyphens, and underscores
    clean = re.sub(r"[^\w\.\-\ ]", "_", clean)
    return clean[:200] or "unnamed_upload"
