"""Byte-range streaming for FilmSens media (Chromium needs 206 to seek MP4)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from fastapi import Request
from fastapi.responses import Response, StreamingResponse


class InvalidRange(ValueError):
    pass


def parse_byte_range(header: str | None, total: int) -> tuple[int, int] | None:
    """Return inclusive (start, end), None when the header should be ignored."""
    if not header:
        return None
    unit, separator, raw = header.partition("=")
    if unit.strip().lower() != "bytes" or not separator or not raw.strip():
        return None
    spec = raw.strip()
    if "," in spec:
        # Multi-range is optional per RFC 9110; serving the complete file is valid.
        return None
    if total <= 0 or "-" not in spec:
        raise InvalidRange("empty representation or malformed range")
    start_text, end_text = spec.split("-", 1)
    try:
        if start_text == "":
            suffix = int(end_text)
            if suffix <= 0:
                raise InvalidRange("suffix length must be positive")
            return max(0, total - suffix), total - 1
        start = int(start_text)
        end = int(end_text) if end_text else total - 1
    except ValueError as exc:
        raise InvalidRange("range bounds must be integers") from exc
    if start < 0 or start >= total or end < start:
        raise InvalidRange("range is outside the representation")
    return start, min(end, total - 1)


def iter_file_range(path: Path, start: int, end: int, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
    """Yield inclusive byte range [start, end] without loading the file into memory."""
    remaining = end - start + 1
    with path.open("rb") as handle:
        handle.seek(start)
        while remaining > 0:
            chunk = handle.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def stream_file_response(path: Path, request: Request, media_type: str) -> Response:
    size = path.stat().st_size
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
    try:
        byte_range = parse_byte_range(request.headers.get("range"), size)
    except InvalidRange:
        return Response(
            status_code=416,
            headers={"Accept-Ranges": "bytes", "Content-Range": f"bytes */{size}"},
        )
    if byte_range is None:
        body = iter_file_range(path, 0, size - 1) if size else iter(())
        return StreamingResponse(
            body,
            media_type=media_type,
            headers={**headers, "Content-Length": str(size)},
        )
    start, end = byte_range
    return StreamingResponse(
        iter_file_range(path, start, end),
        status_code=206,
        media_type=media_type,
        headers={
            **headers,
            "Content-Length": str(end - start + 1),
            "Content-Range": f"bytes {start}-{end}/{size}",
        },
    )
