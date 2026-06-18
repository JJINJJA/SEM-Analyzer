"""Hitachi SEM .txt sidecar parser.

Each SEM image (e.g. 10K.jpg) is shipped with a sibling 10K.txt holding the
acquisition metadata as `key=value` lines. The most useful fields for
calibration are DataSize, Magnification and MicronMarker (scale-bar length).
"""

from __future__ import annotations

import os
import re
from typing import Optional


def _decode(raw: bytes) -> str:
    """Decode bytes trying the encodings Hitachi exporters actually use."""
    for enc in ("utf-8", "utf-16", "utf-16-le", "utf-16-be", "cp949", "latin-1"):
        try:
            text = raw.decode(enc)
            if "=" in text and ("SemImageFile" in text or "Magnification" in text):
                return text
        except (UnicodeDecodeError, UnicodeError):
            continue
    # Last resort: never raise, just give a best-effort string.
    return raw.decode("latin-1", errors="replace")


def parse_text(text: str) -> dict:
    """Parse `key=value` lines into a flat dict (values stripped)."""
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if "=" in line:
            key, _, value = line.partition("=")
            fields[key.strip()] = value.strip()
    return fields


def _to_float(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", value)
    return float(match.group()) if match else None


def summarize(fields: dict) -> dict:
    """Pull the calibration-relevant fields into a normalized dict.

    Returns keys:
        data_w, data_h      image pixel size from metadata (may be None)
        magnification        float magnification (may be None)
        micron_marker_um     scale-bar physical length in micrometers (may be None)
        instrument, condition  human-readable strings
    """
    data_w = data_h = None
    size = fields.get("DataSize")
    if size and "x" in size.lower():
        try:
            w, h = re.split(r"[xX]", size)
            data_w, data_h = int(w), int(h)
        except ValueError:
            pass

    # MicronMarker is stored in nanometers (e.g. 5000 -> 5.00 um).
    marker_nm = _to_float(fields.get("MicronMarker"))
    micron_marker_um = marker_nm / 1000.0 if marker_nm else None

    return {
        "data_w": data_w,
        "data_h": data_h,
        "magnification": _to_float(fields.get("Magnification")),
        "micron_marker_um": micron_marker_um,
        "instrument": fields.get("InstructName") or fields.get("DataNumber"),
        "condition": fields.get("Condition"),
    }


def load_sidecar(image_path: str) -> Optional[dict]:
    """Return summarized metadata for a SEM image, or None if no sidecar."""
    txt_path = os.path.splitext(image_path)[0] + ".txt"
    if not os.path.exists(txt_path):
        return None
    with open(txt_path, "rb") as fh:
        meta = summarize(parse_text(_decode(fh.read())))
    meta["sidecar_path"] = txt_path
    return meta


def load_sidecar_bytes(raw: bytes) -> dict:
    """Parse sidecar metadata from raw bytes (for uploaded .txt files)."""
    return summarize(parse_text(_decode(raw)))
