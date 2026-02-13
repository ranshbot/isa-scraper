"""Download files and compute SHA256 hashes."""
import hashlib
import re
from pathlib import Path
from typing import Optional, Tuple
import httpx


def sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_of_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def sanitize_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = name.strip('. ')
    return name[:200] if name else "unnamed"


def download_file(
    url: str, downloads_dir: Path, filename_hint: Optional[str] = None
) -> Tuple[Path, str, int, str]:
    """Download a file, return (path, sha256, size, content_type)."""
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()

    content_type = resp.headers.get("content-type", "application/octet-stream").split(";")[0].strip()
    data = resp.content
    file_hash = sha256_of_bytes(data)

    if filename_hint:
        fname = sanitize_filename(filename_hint)
    else:
        # Try to get from URL
        fname = sanitize_filename(url.split("/")[-1].split("?")[0])

    if not fname or fname == "unnamed":
        fname = file_hash[:12]

    # Add extension if missing
    if "." not in fname:
        ext_map = {"application/pdf": ".pdf", "text/html": ".html"}
        fname += ext_map.get(content_type, "")

    dest = downloads_dir / fname
    # Avoid collisions
    if dest.exists():
        stem = dest.stem
        suffix = dest.suffix
        i = 1
        while dest.exists():
            dest = downloads_dir / f"{stem}_{i}{suffix}"
            i += 1

    dest.write_bytes(data)
    return dest, file_hash, len(data), content_type
