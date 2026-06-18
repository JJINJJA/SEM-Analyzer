"""Smoke test: the drawing canvas must render without raising.

This guards against Streamlit/streamlit-drawable-canvas version drift — most
notably the `streamlit.elements.image.image_to_url` removal that broke the
canvas on Streamlit >= ~1.40 (fixed by the compat shim in app.py).

A plain server health check does NOT exercise the canvas, so run this after
any rebuild:  python -m pytest test_smoke.py  (or:  python test_smoke.py)
"""

from PIL import Image

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # AppTest was added in Streamlit 1.28; pinned build uses 1.26
    AppTest = None


def _run_with_loaded_image():
    assert AppTest is not None, "AppTest unavailable on this Streamlit version"
    at = AppTest.from_file("app.py", default_timeout=60)
    at.session_state["project"] = "test"
    at.session_state["images"] = {
        "1.jpg": {
            "img": Image.new("RGB", (400, 300), (128, 128, 128)).convert("RGBA"),
            "meta": {"micron_marker_um": 5.0, "magnification": 10000.0},
            "um_per_px": 0.01,
            "strip": 0,
        }
    }
    at.session_state["textboxes"] = {"1.jpg": []}
    at.run()
    return at


def test_canvas_renders_without_exception():
    at = _run_with_loaded_image()
    assert not at.exception, f"app raised: {[str(getattr(e, 'value', e)) for e in at.exception]}"


def test_montage_mode_renders():
    at = AppTest.from_file("app.py", default_timeout=60)
    at.session_state["project"] = "test"
    at.session_state["images"] = {
        "1.jpg": {
            "img": Image.new("RGB", (400, 300), (128, 128, 128)).convert("RGBA"),
            "meta": {"micron_marker_um": 5.0},
            "um_per_px": 0.01,
            "strip": 0,
        }
    }
    at.session_state["textboxes"] = {"1.jpg": []}
    at.session_state["mode"] = "montage"
    at.session_state["montage_order"] = ["1.jpg"]
    at.run()
    assert not at.exception, f"montage raised: {[str(getattr(e, 'value', e)) for e in at.exception]}"


if __name__ == "__main__":
    if AppTest is None:
        print("SKIP — AppTest unavailable on this Streamlit version")
        raise SystemExit(0)
    at = _run_with_loaded_image()
    if at.exception:
        print("FAIL:", [str(getattr(e, "value", e)) for e in at.exception])
        raise SystemExit(1)
    print("OK — canvas renders without exception")
