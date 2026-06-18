"""Image processing for SEM analyzer.

Pure PIL/NumPy helpers — no Streamlit here so this stays unit-testable.
All overlay drawing returns a NEW RGBA image; inputs are never mutated.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Corner keys used by panel labels and scale bars.
CORNERS = ["top-left", "top-right", "bottom-left", "bottom-right"]

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def get_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Load a scalable TrueType font, falling back to PIL's bitmap default."""
    candidates = _FONT_CANDIDATES if bold else _FONT_CANDIDATES[::-1]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def to_rgba(img: Image.Image) -> Image.Image:
    return img.convert("RGBA")


# --------------------------------------------------------------------------- #
# Info strip (the black data bar at the bottom of Hitachi SEM JPEGs)
# --------------------------------------------------------------------------- #
def detect_info_strip(img: Image.Image, dark_frac: float = 0.5) -> int:
    """Return the height in px of the dark info strip at the image bottom.

    Scans rows from the bottom up while each row is "mostly black"
    (>= dark_frac of pixels below gray 40). Returns 0 if no strip found.
    """
    gray = np.asarray(img.convert("L"))
    h = gray.shape[0]
    row = h - 1
    while row >= 0 and (gray[row] < 40).mean() >= dark_frac:
        row -= 1
    strip = h - 1 - row
    # Ignore spurious 1-2px detections.
    return strip if strip >= 3 else 0


def crop_bottom(img: Image.Image, strip_px: int) -> Image.Image:
    """Remove `strip_px` rows from the bottom of the image."""
    if strip_px <= 0:
        return img.copy()
    w, h = img.size
    strip_px = min(strip_px, h - 1)
    return img.crop((0, 0, w, h - strip_px))


def detect_scalebar_px(img: Image.Image, strip_top: int) -> Optional[float]:
    """Detect the micron-marker bar length (px) inside the bottom info strip.

    Hitachi SEM markers are tick rulers: a row of short, evenly-spaced
    vertical ticks. We slide a sub-band across the strip, cluster the bright
    columns, and pick the band whose narrow clusters are most numerous and
    evenly spaced — the bar span is first-tick to last-tick. Falls back to the
    longest solid bright run for non-ticked (solid) bars.
    """
    gray = np.asarray(img.convert("L"))
    h = gray.shape[0]
    strip_top = max(0, min(strip_top, h - 1))
    strip_h = h - strip_top
    if strip_h < 6:
        return None
    band = gray[strip_top:h]

    best_span = 0.0
    best_score = 0.0
    sub = max(6, strip_h // 4)
    for top in range(0, strip_h - sub + 1, 3):
        bright_cols = np.where((band[top:top + sub] > 200).any(axis=0))[0]
        if len(bright_cols) < 6:
            continue
        # cluster columns separated by gaps > 15px
        gaps = np.where(np.diff(bright_cols) > 15)[0]
        starts = [bright_cols[0]] + [bright_cols[i + 1] for i in gaps]
        ends = [bright_cols[i] for i in gaps] + [bright_cols[-1]]
        narrow = [(a, b) for a, b in zip(starts, ends) if b - a < 12]
        if len(narrow) < 3:
            continue
        centers = np.array([(a + b) / 2 for a, b in narrow])
        spacing = np.diff(centers)
        if spacing.mean() <= 0:
            continue
        evenness = spacing.std() / spacing.mean()
        score = len(narrow) * (1 - min(evenness, 1.0))
        if score > best_score:
            best_score = score
            best_span = float(narrow[-1][1] - narrow[0][0])

    if best_span >= 20:
        return best_span

    # Fallback: longest contiguous bright run (solid bar).
    best_run = 0
    for row in range(strip_top, h):
        run = local = 0
        for val in gray[row] > 200:
            local = local + 1 if val else 0
            run = max(run, local)
        best_run = max(best_run, run)
    return float(best_run) if best_run >= 20 else None


# --------------------------------------------------------------------------- #
# Overlays: scale bar, text boxes, panel labels, measurements
# --------------------------------------------------------------------------- #
def _corner_xy(corner: str, w: int, h: int, box_w: int, box_h: int, margin: int):
    """Top-left anchor for a box of (box_w, box_h) placed in a given corner."""
    left = "left" in corner
    top = "top" in corner
    x = margin if left else w - box_w - margin
    y = margin if top else h - box_h - margin
    return x, y


def draw_scalebar(
    img: Image.Image,
    um_per_px: float,
    bar_length_um: float,
    corner: str = "bottom-right",
    color: str = "#FFFFFF",
    thickness: int = 8,
    margin: int = 30,
    show_label: bool = True,
    font_size: int = 36,
    outline: bool = True,
) -> Image.Image:
    """Draw a fresh scale bar of `bar_length_um` micrometers."""
    out = to_rgba(img)
    draw = ImageDraw.Draw(out)
    w, h = out.size
    bar_px = max(1, int(round(bar_length_um / um_per_px)))

    label = _fmt_um(bar_length_um)
    font = get_font(font_size)
    tb = draw.textbbox((0, 0), label, font=font) if show_label else (0, 0, 0, 0)
    text_w, text_h = tb[2] - tb[0], tb[3] - tb[1]

    block_w = max(bar_px, text_w)
    gap = max(4, font_size // 6)
    block_h = thickness + (text_h + gap if show_label else 0)
    x, y = _corner_xy(corner, w, h, block_w, block_h, margin)

    # Bar centered horizontally within the block.
    bar_x = x + (block_w - bar_px) // 2
    label_below = "top" in corner  # if anchored at top, put label under the bar
    bar_y = y + (text_h + gap if (show_label and not label_below) else 0)

    if outline:
        draw.rectangle([bar_x - 2, bar_y - 2, bar_x + bar_px + 2, bar_y + thickness + 2],
                       fill="#000000")
    draw.rectangle([bar_x, bar_y, bar_x + bar_px, bar_y + thickness], fill=color)

    if show_label:
        text_x = x + (block_w - text_w) // 2
        text_y = bar_y + thickness + gap if label_below else y
        _text_with_halo(draw, (text_x, text_y), label, font, color)
    return out


def draw_text_boxes(img: Image.Image, boxes: list) -> Image.Image:
    """Render free text annotations.

    Each box: {text, x_frac, y_frac, size, color, bg(optional bool)}.
    x_frac/y_frac are 0..1 positions of the text's top-left.
    """
    out = to_rgba(img)
    draw = ImageDraw.Draw(out)
    w, h = out.size
    for box in boxes:
        text = box.get("text", "")
        if not text:
            continue
        font = get_font(int(box.get("size", 32)), bold=box.get("bold", True))
        x = int(box.get("x_frac", 0.1) * w)
        y = int(box.get("y_frac", 0.1) * h)
        color = box.get("color", "#FFFF00")
        if box.get("bg"):
            tb = draw.textbbox((x, y), text, font=font)
            pad = 6
            draw.rectangle([tb[0] - pad, tb[1] - pad, tb[2] + pad, tb[3] + pad],
                           fill="#000000B0")
            draw.text((x, y), text, font=font, fill=color)
        else:
            _text_with_halo(draw, (x, y), text, font, color)
    return out


def draw_panel_label(
    img: Image.Image,
    text: str,
    corner: str = "top-left",
    font_size: int = 48,
    color: str = "#FFFFFF",
    margin: int = 20,
    bg: bool = True,
) -> Image.Image:
    """Draw a figure panel label like 'a)' in a chosen corner."""
    if not text:
        return img.copy()
    out = to_rgba(img)
    draw = ImageDraw.Draw(out)
    w, h = out.size
    font = get_font(font_size)
    tb = draw.textbbox((0, 0), text, font=font)
    text_w, text_h = tb[2] - tb[0], tb[3] - tb[1]
    pad = max(6, font_size // 6)
    box_w, box_h = text_w + 2 * pad, text_h + 2 * pad
    x, y = _corner_xy(corner, w, h, box_w, box_h, margin)
    if bg:
        draw.rectangle([x, y, x + box_w, y + box_h], fill="#000000C0")
        draw.text((x + pad - tb[0], y + pad - tb[1]), text, font=font, fill=color)
    else:
        _text_with_halo(draw, (x + pad - tb[0], y + pad - tb[1]), text, font, color)
    return out


def draw_measurements(
    img: Image.Image,
    measurements: list,
    color: str = "#00FF00",
    width: int = 3,
    show_label: bool = True,
    font_size: int = 28,
) -> Image.Image:
    """Draw measurement lines/circles (in full-res image coords) + labels.

    Each measurement: {kind:'line'|'circle', ...geometry..., label:str}
      line:   x1,y1,x2,y2
      circle: cx,cy,r
    """
    out = to_rgba(img)
    draw = ImageDraw.Draw(out)
    font = get_font(font_size)
    for m in measurements:
        if m["kind"] == "line":
            x1, y1, x2, y2 = m["x1"], m["y1"], m["x2"], m["y2"]
            draw.line([x1, y1, x2, y2], fill=color, width=width)
            mid = ((x1 + x2) / 2, (y1 + y2) / 2)
            if show_label and m.get("label"):
                _text_with_halo(draw, (mid[0] + 6, mid[1] + 6), m["label"], font, color)
        elif m["kind"] == "circle":
            cx, cy, r = m["cx"], m["cy"], m["r"]
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width)
            if show_label and m.get("label"):
                _text_with_halo(draw, (cx + r * 0.4, cy - r * 0.4), m["label"], font, color)
    return out


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def _fmt_um(value_um: float) -> str:
    """Human-readable micron label: nm below 1 um, else um."""
    if value_um < 1.0:
        return f"{value_um * 1000:.0f} nm"
    if value_um == int(value_um):
        return f"{int(value_um)} µm"
    return f"{value_um:.2f} µm"


def fmt_length(value_um: float) -> str:
    return _fmt_um(value_um)


def _text_with_halo(draw, xy, text, font, fill):
    """Draw text with a thin black halo so it stays readable on any background."""
    x, y = xy
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
        draw.text((x + dx, y + dy), text, font=font, fill="#000000")
    draw.text((x, y), text, font=font, fill=fill)


def line_length_um(x1, y1, x2, y2, um_per_px) -> float:
    return math.hypot(x2 - x1, y2 - y1) * um_per_px


def draw_measurement_labels(
    img: Image.Image,
    measurements: list,
    color: str = "#00FF00",
    font_size: int = 28,
) -> Image.Image:
    """Draw measurement labels — line labels are rotated parallel to the line."""
    out = to_rgba(img)
    font = get_font(font_size)
    for m in measurements:
        if not m.get("label") or "mx" not in m:
            continue
        angle = m.get("angle", 0.0)
        # keep text upright/readable: fold angle into (-90, 90]
        while angle > 90:
            angle -= 180
        while angle <= -90:
            angle += 180
        _draw_rotated_text(out, (m["mx"], m["my"]), m["label"], font, color, angle,
                           offset=font_size * 0.7)
    return out


def _draw_rotated_text(base, center, text, font, fill, angle_deg, offset=18):
    """Render haloed text rotated by angle_deg, offset perpendicular above center."""
    measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bb = measure.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad = 6
    tile = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 0))
    _text_with_halo(ImageDraw.Draw(tile), (pad - bb[0], pad - bb[1]), text, font, fill)
    rot = tile.rotate(-angle_deg, expand=True, resample=Image.BICUBIC)
    rad = math.radians(angle_deg)
    cx = center[0] + math.sin(rad) * offset
    cy = center[1] - math.cos(rad) * offset
    base.alpha_composite(rot, (int(cx - rot.width / 2), int(cy - rot.height / 2)))


def composite_canvas(bg: Image.Image, canvas_rgba: np.ndarray, scale: float) -> Image.Image:
    """Alpha-composite a canvas drawing layer (display res) onto a full-res bg."""
    out = to_rgba(bg)
    if canvas_rgba is None:
        return out
    layer = Image.fromarray(canvas_rgba.astype("uint8"), "RGBA")
    if scale != 1.0:
        layer = layer.resize(out.size, Image.NEAREST)
    out.alpha_composite(layer)
    return out
