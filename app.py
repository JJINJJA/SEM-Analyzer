"""SEM analyzer — interactive SEM image measurement & figure tool.

Run:  streamlit run app.py
"""

from __future__ import annotations

import glob
import io
import math
import os
import subprocess
import sys
import tempfile
import zipfile

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image

# --- Compatibility shim for streamlit-drawable-canvas on newer Streamlit ------
# Streamlit >= ~1.40 removed streamlit.elements.image.image_to_url, which
# drawable-canvas 0.9.3 calls to embed the canvas background. We restore it with
# a self-contained version that returns a base64 data URI. This avoids relying
# on Streamlit's MediaFileManager (whose newer behavior fails to serve the
# background in frozen/exe builds), so the image shows everywhere.
import streamlit.elements.image as _st_image  # noqa: E402
if not hasattr(_st_image, "image_to_url"):
    import base64 as _b64
    import io as _io

    import numpy as _np
    from PIL import Image as _PILImage

    # drawable-canvas re-requests the background URL on EVERY rerun; encoding a
    # full SEM image to base64 each time made live drawing janky. image_id already
    # embeds an md5 of the image, so cache the last result keyed by it.
    _url_cache = {}

    def _image_to_url(image, width, clamp, channels, output_format, image_id):
        if image_id in _url_cache:
            return _url_cache[image_id]
        if isinstance(image, _PILImage.Image):
            img = image
        else:
            img = _PILImage.fromarray(_np.asarray(image).astype("uint8"))
        fmt = (output_format or "PNG").upper()
        if fmt == "AUTO":
            fmt = "PNG"
        if img.mode not in ("RGB", "RGBA", "L"):
            img = img.convert("RGB")
        buf = _io.BytesIO()
        img.save(buf, format=fmt)
        encoded = _b64.b64encode(buf.getvalue()).decode("ascii")
        url = f"data:image/{fmt.lower()};base64,{encoded}"
        _url_cache.clear()  # bound memory: keep only the latest background
        _url_cache[image_id] = url
        return url

    _st_image.image_to_url = _image_to_url

from streamlit_drawable_canvas import st_canvas  # noqa: E402

import imaging as im
import sem_meta

st.set_page_config(page_title="SEM analyzer", layout="wide")

DISPLAY_MAX = 1000  # max canvas width in px
IMG_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")
LETTERS = "abcdefghijklmnopqrstuvwxyz"

# Top-right "Made by" + 설명서 button and its guide popup. Implemented as a
# CSS-only modal (hidden checkbox toggled by <label>s) because the frozen build
# pins Streamlit 1.26, which predates st.dialog/st.popover. No JS — st.markdown
# strips <script> — so the open/close is driven purely by :checked + sibling CSS.
GUIDE_HTML = """
<style>
#guideToggle{display:none;}
.guide-topbar{text-align:right; margin:-0.6rem 0 0.2rem 0;}
.guide-topbar .madeby{color:#9aa0a6; font-size:0.8rem; margin-right:0.9rem;}
.guide-btn{display:inline-block; background:#2b6cb0; color:#fff !important;
  padding:0.28rem 0.8rem; border-radius:7px; font-size:0.85rem; font-weight:600;
  cursor:pointer; user-select:none;}
.guide-btn:hover{background:#3182ce;}
.guide-overlay{display:none; position:fixed; inset:0; z-index:99999;
  background:rgba(0,0,0,0.62);}
#guideToggle:checked ~ .guide-overlay{display:block;}
.guide-backdrop{position:absolute; inset:0; cursor:pointer;}
.guide-modal{position:relative; z-index:1; margin:5vh auto; max-width:640px;
  width:90%; max-height:85vh; overflow-y:auto; background:#1a1d24; color:#e8eaed;
  border-radius:14px; padding:1.6rem 1.9rem; line-height:1.65;
  box-shadow:0 12px 48px rgba(0,0,0,0.55);}
.guide-close{position:absolute; top:0.7rem; right:1.1rem; font-size:1.4rem;
  color:#9aa0a6; cursor:pointer; line-height:1; user-select:none;}
.guide-modal h2{margin:0 0 0.4rem 0; font-size:1.35rem;}
.guide-modal h3{color:#63b3ed; font-size:1rem; margin:1.1rem 0 0.2rem 0;}
.guide-modal p{margin:0.35rem 0; font-size:0.92rem;}
.guide-modal ol{padding-left:1.25rem; margin:0.3rem 0; font-size:0.92rem;}
.guide-modal li{margin:0.4rem 0;}
.guide-modal code{background:#2a2e37; padding:0 0.25rem; border-radius:4px;}
.guide-modal .tip{color:#9aa0a6; font-size:0.85rem; margin-top:1.1rem;}
</style>
<input type="checkbox" id="guideToggle">
<div class="guide-topbar">
  <span class="madeby">Made by JongJin Chung</span>
  <label class="guide-btn" for="guideToggle">📖 설명서</label>
</div>
<div class="guide-overlay">
  <label class="guide-backdrop" for="guideToggle"></label>
  <div class="guide-modal">
    <label class="guide-close" for="guideToggle">✕</label>
    <h2>🔬 SEM analyzer 사용 설명서</h2>
    <p>SEM 이미지에서 입자·구조의 크기를 측정하고, 논문·보고서용 Figure(스케일바·패널 라벨 포함)를 만드는 도구입니다. 모든 처리는 사용자 PC 안에서만 이루어져 미발표 데이터도 안전합니다.</p>
    <h3>사용 순서</h3>
    <ol>
      <li><b>이미지 불러오기</b> — 좌측 패널에서 ‘폴더 경로’ 또는 ‘파일 업로드’. 같은 이름의 <code>.txt</code> 메타데이터가 있으면 배율·스케일바를 자동 인식합니다.</li>
      <li><b>스케일 보정</b> — ‘자동 보정’(메타데이터+스케일바 검출) 또는 ‘수동 보정’(스케일바 위에 선 긋기). 보정해야 µm 단위로 측정됩니다.</li>
      <li><b>측정</b> — 상단에서 ‘직선’(길이)·‘원’(지름)을 골라 이미지 위에 그리면 값이 자동 계산되어 <b>선 중앙</b>에 표시되고, 아래 표에 누적됩니다.</li>
      <li><b>편집</b> — ‘선택/편집’ 모드에서 개체를 클릭해 이동·크기 조절, Delete로 삭제. 되돌리기 Ctrl+Z.</li>
      <li><b>논문 Fig 요소</b> — 스케일바 자동 그리기, 패널 라벨(a, b, c…), 텍스트 박스 추가.</li>
      <li><b>크롭</b> — 하단 장비 정보바를 잘라낼 수 있습니다.</li>
      <li><b>내보내기</b> — ‘PNG 다운로드’로 주석 포함 이미지, ‘측정값 CSV’로 수치 데이터를 저장합니다.</li>
      <li><b>몽타주</b> — 여러 이미지를 한 장으로 배치해 비교용 그림을 만듭니다.</li>
    </ol>
    <h3>⚠️ 주의</h3>
    <p>현재 <b>히타치(Hitachi) SEM 장비</b> 이미지로만 실제 검증되었습니다. 그 외 제조사 장비의 이미지는 아직 적용해보지 않아 <b>정상 작동을 보장할 수 없습니다</b> (특히 메타데이터 자동 인식·스케일바 자동 검출). 다른 장비 이미지는 결과를 직접 확인하고 ‘수동 보정’을 사용하세요.</p>
    <p class="tip">💡 작업 중 검은 콘솔 창을 닫으면 프로그램이 종료됩니다. · 닫기: ✕ 또는 바깥 영역 클릭</p>
  </div>
</div>
"""


def _rerun():
    """Rerun the script (st.rerun on newer Streamlit, experimental_rerun on 1.26)."""
    if hasattr(st, "rerun"):
        st.rerun()
    else:
        st.experimental_rerun()


# --------------------------------------------------------------------------- #
# State
# --------------------------------------------------------------------------- #
# Sidebar styling: widen it, pin the app-name header to the top (content below
# scrolls under it), and render the 화면 mode radio as a segmented toggle. Uses
# the CSS :has() selector (modern browsers); degrades to a plain layout otherwise.
SIDEBAR_CSS = """
<style>
/* widen only while expanded; collapsed keeps Streamlit's default so the main
   area doesn't overlap the folded sidebar space */
section[data-testid="stSidebar"][aria-expanded="true"]{width:32rem !important;}
section[data-testid="stSidebar"][aria-expanded="true"] > div{width:32rem !important;}

/* lift content toward the top */
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:0.6rem !important;}
section[data-testid="stSidebar"] .block-container{padding-top:0.6rem !important;}

/* pin the app-name header; everything below (프로젝트 …) scrolls under it */
section[data-testid="stSidebar"] [data-testid="element-container"]:has(.sidebar-header){
  position:sticky; top:0; z-index:50;
  background:var(--secondary-background-color, #1a1d24);
  padding:0.2rem 0 0.5rem 0; margin-bottom:0.2rem;
  border-bottom:1px solid rgba(255,255,255,0.12);
}
.sidebar-header{line-height:1.25;}

/* 화면 mode radio -> segmented toggle (the radio right after .seg-mode-anchor) */
[data-testid="element-container"]:has(.seg-mode-anchor) + [data-testid="element-container"] div[role="radiogroup"]{
  display:flex; gap:0; border:1px solid #3a4252; border-radius:8px; overflow:hidden; margin-top:0.2rem;
}
[data-testid="element-container"]:has(.seg-mode-anchor) + [data-testid="element-container"] div[role="radiogroup"] > label{
  flex:1 1 0; margin:0 !important; padding:0.45rem 0.4rem;
  justify-content:center; align-items:center;
  background:var(--secondary-background-color, #1a1d24); border-right:1px solid #3a4252;
}
[data-testid="element-container"]:has(.seg-mode-anchor) + [data-testid="element-container"] div[role="radiogroup"] > label:last-child{border-right:none;}
[data-testid="element-container"]:has(.seg-mode-anchor) + [data-testid="element-container"] div[role="radiogroup"] > label > div:first-child{display:none !important;}
[data-testid="element-container"]:has(.seg-mode-anchor) + [data-testid="element-container"] div[role="radiogroup"] > label:has(input:checked){background:#2b6cb0;}
[data-testid="element-container"]:has(.seg-mode-anchor) + [data-testid="element-container"] div[role="radiogroup"] > label:has(input:checked) *{color:#fff !important; font-weight:700;}

</style>
"""


def init_state():
    ss = st.session_state
    ss.setdefault("project", "untitled")
    ss.setdefault("save_name", "")    # custom download filename (blank -> default)
    ss.setdefault("images", {})       # name -> {img, meta, um_per_px, strip}
    ss.setdefault("textboxes", {})    # name -> [box, ...]


def save_basename(default: str) -> str:
    """The sidebar's custom save filename if set, else a sensible default.
    Returned without extension; callers append .png/.csv/.zip."""
    return st.session_state.get("save_name", "").strip() or default


def auto_calibrate(img: Image.Image, meta: dict | None):
    """Best-effort µm/px from sidecar MicronMarker + detected scale-bar px."""
    strip = im.detect_info_strip(img)
    um_per_px = None
    if meta and meta.get("micron_marker_um") and strip > 0:
        bar_px = im.detect_scalebar_px(img, img.size[1] - strip)
        if bar_px:
            um_per_px = meta["micron_marker_um"] / bar_px
    return um_per_px, strip


def add_image(name: str, img: Image.Image, meta: dict | None):
    um_per_px, strip = auto_calibrate(img, meta)
    thumb = img.convert("RGB").copy()
    thumb.thumbnail((180, 180))
    st.session_state.images[name] = {
        "img": img.convert("RGBA"),
        "thumb": thumb,
        "meta": meta or {},
        "um_per_px": um_per_px,
        "strip": strip,
    }
    st.session_state.textboxes.setdefault(name, [])


def sidebar_image_picker(ss, mode):
    """Clickable thumbnail picker in the sidebar.

    single  : click selects the active image (ss.sel_name).
    montage : click toggles the image into ss.montage_order (kept in click order).
    """
    names = list(ss.images.keys())
    ss.setdefault("sel_name", names[0])
    if ss.sel_name not in names:
        ss.sel_name = names[0]
    ss.setdefault("montage_order", [])
    ss.montage_order = [n for n in ss.montage_order if n in names]

    if mode == "montage":
        st.caption(f"클릭 = Figure에 추가/제거 (순서대로) · 선택 {len(ss.montage_order)}장")
    else:
        st.caption(f"이미지 {len(names)}개 — 클릭해 선택")

    per_row = 2
    for i in range(0, len(names), per_row):
        cols = st.columns(per_row)
        for col, nm in zip(cols, names[i:i + per_row]):
            rec = ss.images[nm]
            col.image(rec.get("thumb", rec["img"]), use_column_width=True)
            cal = "✅" if rec["um_per_px"] else "⚠️"
            if mode == "montage":
                mark = f"[{ss.montage_order.index(nm) + 1}]" if nm in ss.montage_order else cal
                if col.button(f"{mark} {nm}", key=f"pick_{nm}", use_container_width=True):
                    if nm in ss.montage_order:
                        ss.montage_order.remove(nm)
                    else:
                        ss.montage_order.append(nm)
                    _rerun()
            else:
                mark = "🔵" if nm == ss.sel_name else cal
                if col.button(f"{mark} {nm}", key=f"pick_{nm}", use_container_width=True):
                    ss.sel_name = nm
                    _rerun()


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def pick_folder_dialog():
    """Open a native Windows folder picker (the app runs locally).

    Returns the selected path, "" if cancelled, or None if unavailable
    (e.g. not on Windows — caller should fall back to a text input).
    """
    if not sys.platform.startswith("win"):
        return None

    tmp = tempfile.gettempdir()
    out_path = os.path.join(tmp, "sem_pick_result.txt")
    ps_path = os.path.join(tmp, "sem_pick.ps1")
    log_path = os.path.join(tmp, "sem_pick.log")

    def _log(msg):
        try:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(str(msg) + "\n")
        except Exception:
            pass

    try:
        if os.path.exists(out_path):
            os.remove(out_path)
    except Exception:
        pass

    # Run as a .ps1 file (avoids command-line quoting). Windows blocks a background
    # process from stealing focus, so the dialog opens behind the browser. We use
    # the AttachThreadInput trick to attach to the foreground thread's input queue,
    # which lets SetForegroundWindow actually bring the (tiny off-screen, top-most)
    # owner — and thus its modal folder dialog — to the front.
    # The path is written WITHOUT a BOM so it stays a valid filesystem path.
    script = (
        'Add-Type -AssemblyName System.Windows.Forms\n'
        'Add-Type @"\n'
        'using System;\n'
        'using System.Runtime.InteropServices;\n'
        'public class Win {\n'
        '  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();\n'
        '  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr p);\n'
        '  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();\n'
        '  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool f);\n'
        '  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);\n'
        '  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);\n'
        '  public static void Force(IntPtr h) {\n'
        '    uint fg = GetWindowThreadProcessId(GetForegroundWindow(), IntPtr.Zero);\n'
        '    uint cur = GetCurrentThreadId();\n'
        '    if (fg != cur) AttachThreadInput(cur, fg, true);\n'
        '    BringWindowToTop(h); SetForegroundWindow(h);\n'
        '    if (fg != cur) AttachThreadInput(cur, fg, false);\n'
        '  }\n'
        '}\n'
        '"@\n'
        '$o = New-Object System.Windows.Forms.Form\n'
        "$o.TopMost = $true; $o.ShowInTaskbar = $false; $o.StartPosition = 'Manual'\n"
        '$o.Left = -3000; $o.Top = -3000; $o.Width = 1; $o.Height = 1\n'
        '$o.Show(); [Win]::Force($o.Handle)\n'
        '$d = New-Object System.Windows.Forms.FolderBrowserDialog\n'
        "$d.Description = 'Select SEM image folder'\n"
        '$r = $d.ShowDialog($o)\n'
        '$o.Close()\n'
        'if ($r -eq [System.Windows.Forms.DialogResult]::OK) {\n'
        f'  [System.IO.File]::WriteAllText("{out_path}", $d.SelectedPath, '
        '(New-Object System.Text.UTF8Encoding($false)))\n'
        '}\n'
    )
    try:
        with open(ps_path, "w", encoding="utf-8") as fh:
            fh.write(script)
    except Exception as exc:  # noqa: BLE001
        _log(f"write ps EXC: {exc}")
        return None

    # PyInstaller prepends its bundle dir to PATH; strip it so the child
    # powershell loads system DLLs (a polluted PATH can break .NET/GUI startup).
    env = dict(os.environ)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        env["PATH"] = os.pathsep.join(
            p for p in env.get("PATH", "").split(os.pathsep) if meipass not in p)

    _log(f"=== start meipass={meipass} ===")
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-STA", "-File", ps_path],
            capture_output=True, timeout=120, env=env,
        )
        _log(f"rc={result.returncode} "
             f"err={result.stderr.decode('utf-8', 'replace')[:600]!r}")
    except Exception as exc:  # noqa: BLE001
        _log(f"run EXC {type(exc).__name__}: {exc}")
        return None

    if os.path.exists(out_path):
        try:
            with open(out_path, encoding="utf-8-sig") as fh:
                sel = fh.read().strip().lstrip("﻿")
            _log(f"selected={sel!r}")
            return sel
        except Exception as exc:  # noqa: BLE001
            _log(f"read EXC: {exc}")
            return None
    _log("no result file (cancelled or dialog not shown)")
    return ""


def load_from_folder(folder: str):
    folder = folder.strip().strip("﻿").strip().strip('"')
    if not os.path.isdir(folder):
        st.error(f"폴더를 찾을 수 없습니다: {folder}")
        return
    paths = sorted(
        p for p in glob.glob(os.path.join(folder, "*"))
        if p.lower().endswith(IMG_EXT)
    )
    if not paths:
        st.warning("이미지 파일이 없습니다 (jpg/png/tif).")
        return
    for p in paths:
        try:
            img = Image.open(p)
            img.load()
        except Exception as exc:  # noqa: BLE001
            st.warning(f"열기 실패: {os.path.basename(p)} ({exc})")
            continue
        meta = sem_meta.load_sidecar(p)
        add_image(os.path.basename(p), img, meta)
    st.success(f"{len(paths)}개 이미지 로드 완료.")


def load_from_uploads(files):
    sidecars = {}
    images = {}
    for f in files:
        base, ext = os.path.splitext(f.name)
        if ext.lower() == ".txt":
            sidecars[base] = sem_meta.load_sidecar_bytes(f.getvalue())
        elif ext.lower() in IMG_EXT:
            images[f.name] = (base, f)
    for name, (base, f) in images.items():
        try:
            img = Image.open(io.BytesIO(f.getvalue()))
            img.load()
        except Exception as exc:  # noqa: BLE001
            st.warning(f"열기 실패: {name} ({exc})")
            continue
        add_image(name, img, sidecars.get(base))
    st.success(f"{len(images)}개 이미지 로드 완료.")


# --------------------------------------------------------------------------- #
# Shared: build the composed background (crop + overlays), no measurements
# --------------------------------------------------------------------------- #
def compose_background(rec, opts):
    """Apply crop + scale bar + panel label + text boxes. Returns full-res RGBA."""
    img = rec["img"]
    if opts.get("crop"):
        img = im.crop_bottom(img, opts.get("strip", rec["strip"]))
    if opts.get("scalebar") and rec["um_per_px"]:
        img = im.draw_scalebar(
            img, rec["um_per_px"], opts["sb_len"], corner=opts["sb_corner"],
            color=opts["sb_color"], thickness=opts["sb_thick"],
            show_label=opts["sb_label"], font_size=opts["sb_font"],
        )
    if opts.get("boxes"):
        img = im.draw_text_boxes(img, opts["boxes"])
    if opts.get("panel_text"):
        img = im.draw_panel_label(
            img, opts["panel_text"], corner=opts["panel_corner"],
            font_size=opts["panel_font"], color=opts["panel_color"],
            bg=opts["panel_bg"],
        )
    return img


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
def sidebar():
    ss = st.session_state
    with st.sidebar:
        st.markdown(
            "<div class='sidebar-header'>"
            "<span style='font-size:1.4rem; font-weight:700;'>🔬 SEM analyzer</span><br>"
            "<span style='font-size:0.78rem; color:#9aa0a6;'>v1.0.0 · 업데이트 2026-06-18</span>"
            "</div>",
            unsafe_allow_html=True,
        )
        st.header("📁 프로젝트")
        ss.project = st.text_input("프로젝트 이름", ss.project)
        ss.save_name = st.text_input(
            "저장 파일명 (선택)", ss.get("save_name", ""),
            placeholder="비우면: 프로젝트명_이미지명",
            help="다운로드되는 PNG/CSV 파일 이름입니다. 확장자는 자동으로 붙습니다.",
        )

        st.divider()
        st.subheader("이미지 불러오기")
        mode = st.radio("방식", ["폴더 경로", "파일 업로드"], horizontal=True)
        if mode == "폴더 경로":
            st.caption(".txt 사이드카를 자동 인식해 보정까지 됩니다.")
            if st.button("📁 폴더 찾기", use_container_width=True):
                picked = pick_folder_dialog()
                if picked:
                    ss["picked_folder"] = picked
                    load_from_folder(picked)
                elif picked is None:
                    ss["folder_dialog_na"] = True
            if ss.get("picked_folder"):
                st.caption(f"선택됨: {ss['picked_folder']}")
            if ss.get("folder_dialog_na"):
                st.caption("⚠️ 폴더 선택 창은 Windows에서만 열립니다. 아래에 직접 입력하세요.")
                folder = st.text_input("폴더 경로 직접 입력", "")
                if st.button("📂 이 경로 불러오기", use_container_width=True) and folder:
                    load_from_folder(folder)
        else:
            files = st.file_uploader(
                "이미지 + (선택) .txt", accept_multiple_files=True,
                type=[e.strip(".") for e in IMG_EXT] + ["txt"],
            )
            if st.button("📂 불러오기", use_container_width=True) and files:
                load_from_uploads(files)

        if ss.images:
            st.divider()
            st.markdown("<div class='seg-mode-anchor'></div>", unsafe_allow_html=True)
            mode_label = st.radio(
                "화면", ["🖼 단일 편집·측정", "🔲 Figures (2개 이상)"],
                horizontal=True, key="mode_label")
            ss.mode = "montage" if "Figures" in mode_label else "single"
            sidebar_image_picker(ss, ss.mode)
            if st.button("🗑 전체 비우기", use_container_width=True):
                for k in ("images", "textboxes"):
                    ss[k] = {}
                for k in ("sel_name", "montage_order"):
                    ss.pop(k, None)
                _rerun()


# --------------------------------------------------------------------------- #
# Keyboard shortcuts (Ctrl+Z undo / Ctrl+Shift+Z / Ctrl+Y redo)
# --------------------------------------------------------------------------- #
# drawable-canvas has no key bindings, but its toolbar renders icon <img>s in
# the order [download, undo, redo, reset]. We bind keys on the parent document
# and click the matching toolbar image inside the canvas iframe.
_UNDO_JS = """
<script>
(function () {
  const doc = window.parent.document;
  if (doc.__semUndoBound) return;
  doc.__semUndoBound = true;
  doc.addEventListener("keydown", function (e) {
    if (!(e.ctrlKey || e.metaKey)) return;
    const z = (e.key === "z" || e.key === "Z");
    const y = (e.key === "y" || e.key === "Y");
    if (!z && !y) return;
    const redo = (z && e.shiftKey) || y;
    e.preventDefault();
    doc.querySelectorAll("iframe").forEach(function (f) {
      try {
        const idoc = f.contentWindow.document;
        const imgs = idoc.querySelectorAll('img[src^="data:image"]');
        if (imgs.length >= 3) { (redo ? imgs[2] : imgs[1]).click(); }
      } catch (err) {}
    });
  }, true);
})();
</script>
"""


def inject_undo_shortcut():
    components.html(_UNDO_JS, height=0)


# --------------------------------------------------------------------------- #
# Single edit / measure tab
# --------------------------------------------------------------------------- #
def single_tab():
    ss = st.session_state
    if not ss.images:
        st.info("좌측에서 이미지를 불러오세요.")
        return

    inject_undo_shortcut()

    names = list(ss.images.keys())
    ss.setdefault("sel_name", names[0])
    if ss.sel_name not in names:
        ss.sel_name = names[0]
    name = ss.sel_name
    rec = ss.images[name]
    meta = rec["meta"]

    info = []
    if meta.get("instrument"):
        info.append(f"장비 {meta['instrument']}")
    if meta.get("magnification"):
        info.append(f"배율 ×{meta['magnification']:.0f}")
    if meta.get("micron_marker_um"):
        info.append(f"스케일바 {im.fmt_length(meta['micron_marker_um'])}")
    if info:
        st.caption(" · ".join(info))

    # ---- top drawing toolbar (above the canvas) ----
    mode_map = {"직선": "line", "원": "circle", "자유": "freedraw", "선택/편집": "transform"}
    tb = st.columns([2.6, 0.9, 1.0, 1.1, 1.9])
    mode_kr = tb[0].radio("✏️ 그리기 모드", list(mode_map), horizontal=True)
    stroke_color = tb[1].color_picker("선 색", "#FFFFFF")
    stroke_width = tb[2].slider("굵기", 1, 12, 3)
    show_len = tb[3].checkbox("길이/지름 표시", value=True)
    tb[4].caption("↩️ **Ctrl+Z** 취소 · ↪️ **Ctrl+Shift+Z** 다시")
    if mode_kr == "선택/편집":
        st.caption("🖱️ 개체를 클릭해 **크기 조절·이동**하세요. 삭제: 개체 선택 후 "
                   "**Delete 키**, 전체 지우기는 캔버스 아래 🗑 버튼.")

    left, right = st.columns([3, 2])

    # ---- right column: configuration ----
    with right:
        st.markdown("##### 1. 스케일 보정")
        has_meta = bool(meta.get("micron_marker_um"))
        if rec["um_per_px"]:
            st.success(f"보정됨: {rec['um_per_px'] * 1000:.3f} nm/px "
                       f"({1 / rec['um_per_px']:.2f} px/µm)")
        elif not has_meta:
            st.warning("메타데이터(.txt) 없음 — 같은 이름의 .txt를 함께 업로드하거나 "
                       "'폴더 경로' 모드를 쓰면 자동 보정됩니다. 또는 아래 수동 보정.")
        else:
            st.warning("보정 필요 — 자동 보정 또는 수동 보정을 사용하세요.")
        if st.button("🔄 자동 보정 (메타데이터+스케일바)"):
            up, strip = auto_calibrate(rec["img"], meta)
            if up:
                rec["um_per_px"], rec["strip"] = up, strip
                _rerun()
            elif not has_meta:
                st.error("메타데이터(.txt)가 없어 자동 보정 불가 — .txt를 함께 업로드하거나 "
                         "'폴더 경로' 모드를 쓰세요. 지금은 수동 보정을 사용하세요.")
            else:
                st.error("스케일바 자동 검출 실패 — 수동 보정을 사용하세요.")

        with st.expander("✍️ 수동 보정 (스케일바에 선 긋기)"):
            known = st.number_input(
                "스케일바 실제 길이 (µm)",
                value=float(meta.get("micron_marker_um") or 5.0),
                min_value=0.0001, step=0.1, format="%.4f",
            )
            cal_w, cal_h, cal_scale = display_size(rec["img"])
            st.caption("아래 이미지의 스케일바 위에 선을 그으세요.")
            cal_canvas = st_canvas(
                background_image=rec["img"], drawing_mode="line",
                stroke_width=3, stroke_color="#FF0000",
                width=cal_w, height=cal_h, key=f"cal_{name}",
                update_streamlit=True,
            )
            if st.button("📏 이 선으로 보정"):
                obj = last_object(cal_canvas, "line")
                if obj:
                    px = bbox_len(obj) / cal_scale
                    rec["um_per_px"] = known / px
                    st.success(f"보정 완료: {known} µm = {px:.1f} px")
                    _rerun()
                else:
                    st.error("선을 먼저 그어주세요.")

        st.markdown("##### 2. 크롭")
        crop = st.checkbox("하단 정보바 잘라내기", value=rec["strip"] > 0)
        strip = st.number_input("자를 높이 (px)", value=int(rec["strip"]),
                                min_value=0, step=1) if crop else 0

        st.markdown("##### 3. 논문 Fig 요소  ⭐")
        sb_on = st.checkbox("스케일바 자동 그리기", value=bool(rec["um_per_px"]))
        if sb_on and not rec["um_per_px"]:
            st.warning("스케일바는 스케일 보정 후 그려집니다 (1번 보정 먼저).")
        sb_opts = scalebar_controls(meta, rec) if sb_on else {}
        panel_opts = panel_controls(name)
        box_opts = textbox_controls(name)

    opts = {
        "crop": crop, "strip": strip,
        "scalebar": sb_on, **sb_opts, **panel_opts,
        "boxes": ss.textboxes[name], **box_opts,
    }

    # ---- left column: canvas + measurements ----
    with left:
        # Cache the composed background so it isn't rebuilt on every live rerun.
        bg_sig = f"{name}|{rec['um_per_px']}|{opts!r}"
        if ss.get("_bg_sig") == bg_sig and "_bg_cached" in ss:
            bg = ss["_bg_cached"]
        else:
            bg = compose_background(rec, opts)
            ss["_bg_sig"], ss["_bg_cached"] = bg_sig, bg
        cw, ch, scale = display_size(bg)

        draw_key = f"drawing_{name}"
        ss.setdefault(draw_key, None)
        # drawable-canvas wipes its objects when drawing_mode (or crop) changes, and
        # its frontend reloads initial_drawing whenever that prop changes — so the
        # old trick of toggling initial_drawing back to None silently cleared the
        # canvas. Instead: bump a generation counter in the canvas `key` on every
        # mode/crop change (forcing a clean remount) and seed it with a snapshot of
        # the current drawing that stays FROZEN for that generation's lifetime.
        # Frozen snapshot => live strokes aren't reverted mid-draw; remount => the
        # drawing is reliably restored after the switch.
        gen_key, snap_key, sig_key = f"gen_{name}", f"snap_{name}", f"sig_{name}"
        canvas_sig = (mode_kr, crop, strip)
        if ss.get(sig_key) != canvas_sig:
            ss[sig_key] = canvas_sig
            ss[snap_key] = dict(ss[draw_key]) if ss[draw_key] else None
            ss[gen_key] = ss.get(gen_key, 0) + 1

        # Display-res copy of the background (cached; resize only when bg changes).
        # We feed this to the canvas instead of the full-res bg: smaller = faster
        # live updates, and it's where we bake the measurement label.
        if ss.get("_dispbg_sig") == bg_sig and "_dispbg" in ss:
            disp_base = ss["_dispbg"]
        else:
            disp_base = bg.resize((cw, ch)) if (cw, ch) != bg.size else bg.copy()
            ss["_dispbg_sig"], ss["_dispbg"] = bg_sig, disp_base

        # Bake the measured length/diameter onto the canvas background so the value
        # shows on the drawing itself (not only in the "5. 출력" preview). Uses the
        # drawing persisted from the previous rerun; update_streamlit=True makes
        # each new stroke trigger a rerun, so the label appears as you draw.
        canvas_bg = disp_base
        if show_len and rec["um_per_px"]:
            live_meas, _ = extract_measurements(ss[draw_key], scale, rec["um_per_px"])
            if live_meas:
                disp_meas = [{**m, "mx": m["mx"] * scale, "my": m["my"] * scale}
                             for m in live_meas]
                canvas_bg = im.draw_measurement_labels(
                    disp_base.copy(), disp_meas, stroke_color,
                    font_size=max(15, int(28 * scale)))

        # Signature of the drawing baked into the canvas background this render;
        # compared after the canvas runs to catch a brand-new/edited stroke.
        baked_sig = _draw_sig(ss[draw_key])

        canvas = st_canvas(
            background_image=canvas_bg, drawing_mode=mode_map[mode_kr],
            initial_drawing=ss.get(snap_key),
            stroke_width=stroke_width, stroke_color=stroke_color,
            fill_color="#00000000", width=cw, height=ch,
            key=f"main_{name}_{ss[gen_key]}", update_streamlit=True,
        )
        # Mirror the canvas state into session — but NOT on the render right after a
        # remount (gen just changed), when the canvas is still loading the snapshot
        # and may report a transient empty. On every later render mirror faithfully,
        # INCLUDING an empty object list (-> None), so deleting the last shape clears
        # it AND its baked label instead of leaving a stale drawing behind.
        pgen_key = f"pgen_{name}"
        fresh_mount = ss.get(pgen_key) != ss[gen_key]
        ss[pgen_key] = ss[gen_key]
        if canvas.json_data is not None and not fresh_mount:
            ss[draw_key] = canvas.json_data if canvas.json_data.get("objects") else None

        # The label is baked from the PREVIOUS render's state, so a fresh stroke
        # would otherwise only show its length after the next interaction. If the
        # drawing changed, rerun once to re-bake immediately (kills the 1-frame lag).
        if show_len and rec["um_per_px"] and _draw_sig(ss[draw_key]) != baked_sig:
            _rerun()

        has_objs = bool(ss[draw_key] and ss[draw_key].get("objects"))
        bc1, bc2 = st.columns(2)
        if bc1.button("↩️ 마지막 개체 삭제", use_container_width=True, disabled=not has_objs):
            objs = ss[draw_key]["objects"][:-1]
            ss[draw_key] = {**ss[draw_key], "objects": objs} if objs else None
            ss[snap_key] = dict(ss[draw_key]) if ss[draw_key] else None
            ss[gen_key] += 1
            _rerun()
        if bc2.button("🗑 전체 삭제", use_container_width=True, disabled=not has_objs):
            ss[draw_key] = ss[snap_key] = None
            ss[gen_key] += 1
            _rerun()
        st.caption("그리면 길이가 **자동 계산**됩니다 · 선택/편집에서 개체 클릭→이동·크기조절 · "
                   "삭제: 위 버튼 또는 **Delete 키** · 취소 **Ctrl+Z**")

        measurements, rows = extract_measurements(ss[draw_key], scale, rec["um_per_px"])
        if rows:
            st.markdown("##### 측정 결과")
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        elif rec["um_per_px"] is None:
            st.info("측정값(µm)을 보려면 먼저 스케일 보정을 하세요.")

        # ---- export & preview ----
        st.markdown("##### 5. 출력")
        final = im.composite_canvas(bg, canvas.image_data, scale)
        if show_len:
            final = im.draw_measurement_labels(final, measurements, stroke_color)
        if rows and show_len:
            st.image(final, caption="📐 측정 길이가 선 위에 표시된 결과 (다운로드 PNG와 동일)",
                     use_column_width=True)
        out_base = save_basename(f"{ss.project}_{os.path.splitext(name)[0]}")
        st.download_button(
            "⬇️ PNG 다운로드", png_bytes(final),
            file_name=f"{out_base}.png",
            mime="image/png", use_container_width=True,
        )
        if rows:
            csv = pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "⬇️ 측정값 CSV", csv,
                file_name=f"{out_base}.csv",
                mime="text/csv", use_container_width=True,
            )


def nice_scalebar_um(um_per_px, img_w):
    """A clean scale-bar length (~20% of image width), rounded to 1/2/5×10^n."""
    target = img_w * um_per_px / 5.0
    if target <= 0:
        return 5.0
    exp = math.floor(math.log10(target))
    base = target / (10 ** exp)
    nice = 1 if base < 1.5 else 2 if base < 3.5 else 5 if base < 7.5 else 10
    return nice * (10 ** exp)


def scalebar_controls(meta, rec):
    upp = rec.get("um_per_px")
    default_len = (nice_scalebar_um(upp, rec["img"].size[0]) if upp
                   else float(meta.get("micron_marker_um") or 5.0))
    c1, c2 = st.columns(2)
    length = c1.number_input("스케일바 길이 (µm)",
                             value=float(default_len),
                             min_value=0.0001, step=0.5, format="%.3f")
    corner = c2.selectbox("위치", im.CORNERS, index=3, key="sb_corner")
    color = c1.color_picker("색", "#FFFFFF", key="sb_color")
    thick = c2.slider("굵기 (px)", 2, 30, 8, key="sb_thick")
    font = c1.slider("글자 크기", 12, 80, 36, key="sb_font")
    label = c2.checkbox("길이 글자 표시", value=True, key="sb_label")
    return {"sb_len": length, "sb_corner": corner, "sb_color": color,
            "sb_thick": thick, "sb_font": font, "sb_label": label}


def panel_controls(name):
    with st.expander("🔤 패널 라벨 (a, b, c …)"):
        text = st.text_input("라벨 텍스트", "", key=f"panel_text_{name}",
                             placeholder="예: a)")
        c1, c2 = st.columns(2)
        corner = c1.selectbox("위치", im.CORNERS, index=0, key=f"panel_corner_{name}")
        font = c2.slider("크기", 16, 120, 48, key=f"panel_font_{name}")
        color = c1.color_picker("색", "#FFFFFF", key=f"panel_color_{name}")
        bg = c2.checkbox("배경 박스", value=True, key=f"panel_bg_{name}")
    return {"panel_text": text, "panel_corner": corner, "panel_font": font,
            "panel_color": color, "panel_bg": bg}


def textbox_controls(name):
    ss = st.session_state
    with st.expander(f"💬 텍스트 박스 ({len(ss.textboxes[name])}개)"):
        with st.form(f"addtext_{name}", clear_on_submit=True):
            txt = st.text_input("내용")
            c1, c2 = st.columns(2)
            xf = c1.slider("가로 위치 %", 0, 100, 10) / 100
            yf = c2.slider("세로 위치 %", 0, 100, 10) / 100
            size = c1.slider("글자 크기", 10, 100, 32)
            color = c2.color_picker("색", "#FFFF00")
            bgbox = c1.checkbox("배경 박스", value=False)
            if st.form_submit_button("➕ 추가") and txt:
                ss.textboxes[name].append(
                    {"text": txt, "x_frac": xf, "y_frac": yf,
                     "size": size, "color": color, "bg": bgbox})
                _rerun()
        for i, b in enumerate(list(ss.textboxes[name])):
            cols = st.columns([5, 1])
            cols[0].write(f"“{b['text']}”")
            if cols[1].button("✖", key=f"deltext_{name}_{i}"):
                ss.textboxes[name].pop(i)
                _rerun()
    return {}


# --------------------------------------------------------------------------- #
# Montage tab (2 / 4 per row)
# --------------------------------------------------------------------------- #
def montage_tab():
    ss = st.session_state
    if not ss.images:
        st.info("좌측에서 이미지를 불러오세요.")
        return

    picked = list(ss.get("montage_order", []))
    if not picked:
        st.info("좌측 사이드바에서 썸네일을 **클릭**해 Figure에 넣을 이미지를 순서대로 추가하세요.")
        return
    st.caption("배치 순서:  " + "   ".join(f"{i + 1}. {n}" for i, n in enumerate(picked)))

    c1, c2, c3, c4 = st.columns(4)
    per_row = int(c1.number_input("한 행 칸 수 (열)", min_value=1, max_value=10,
                                  value=min(2, len(picked)), step=1))
    rows_n = math.ceil(len(picked) / per_row)
    c1.caption(f"= {rows_n} × {per_row} 배열")
    crop = c2.checkbox("정보바 크롭", value=True)
    add_sb = c3.checkbox("스케일바", value=True)
    auto_label = c4.checkbox("패널 라벨 a,b,c…", value=True)

    c5, c6, c7, c8 = st.columns(4)
    gap = c5.slider("간격 (px)", 0, 60, 12)
    bg_color = c6.color_picker("배경색", "#FFFFFF")
    cell_w = c7.slider("셀 너비 (px)", 300, 1200, 640)
    label_corner = c8.selectbox("패널 라벨 위치", im.CORNERS, index=0)

    # ---- scale-bar controls (now fully editable) ----
    s1, s2, s3, s4 = st.columns(4)
    use_orig = s1.checkbox("원본 스케일바 크기", value=True,
                           help="각 사진에 적혀있던 스케일바 값(메타데이터)을 그대로 사용")
    sb_len = s2.number_input("공통 길이 µm", value=5.0, min_value=0.0001, step=0.5,
                             disabled=use_orig)
    sb_corner = s3.selectbox("스케일바 위치", im.CORNERS, index=3)
    sb_color = s4.color_picker("스케일바 색", "#FFFFFF")
    sb_thick = st.slider("스케일바 굵기 (px)", 2, 40, 8)

    cells = []
    warn = []
    for idx, name in enumerate(picked):
        rec = ss.images[name]
        img = rec["img"]
        if crop:
            img = im.crop_bottom(img, rec["strip"])
        if add_sb:
            if rec["um_per_px"]:
                length = (rec["meta"].get("micron_marker_um") or sb_len) if use_orig else sb_len
                img = im.draw_scalebar(img, rec["um_per_px"], length,
                                       corner=sb_corner, color=sb_color,
                                       thickness=sb_thick,
                                       font_size=max(20, cell_w // 22))
            else:
                warn.append(name)
        if auto_label:
            img = im.draw_panel_label(
                img, f"{LETTERS[idx]})", corner=label_corner,
                font_size=max(20, cell_w // 14))
        cells.append(img)

    if warn:
        st.warning("스케일바 생략 (보정 안 됨): " + ", ".join(warn))

    montage = build_montage(cells, per_row, cell_w, gap, bg_color)
    st.image(montage, caption=f"{ss.project} — {len(cells)}장", use_column_width=True)
    st.download_button(
        "⬇️ Figure PNG 다운로드", png_bytes(montage),
        file_name=f"{save_basename(f'{ss.project}_figure')}.png", mime="image/png",
        use_container_width=True,
    )

    # batch zip of individually processed cells
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, cell in zip(picked, cells):
            zf.writestr(f"{os.path.splitext(name)[0]}.png", png_bytes(cell))
    st.download_button(
        "⬇️ 개별 가공본 ZIP", buf.getvalue(),
        file_name=f"{save_basename(f'{ss.project}_processed')}.zip", mime="application/zip",
        use_container_width=True,
    )


def build_montage(cells, per_row, cell_w, gap, bg_color):
    """Arrange cell images into a grid, each resized to cell_w wide."""
    resized = []
    for c in cells:
        w, h = c.size
        nh = int(h * cell_w / w)
        resized.append(c.convert("RGB").resize((cell_w, nh)))
    row_h = max(r.size[1] for r in resized)
    rows = math.ceil(len(resized) / per_row)
    total_w = per_row * cell_w + (per_row + 1) * gap
    total_h = rows * row_h + (rows + 1) * gap
    canvas = Image.new("RGB", (total_w, total_h), bg_color)
    for i, r in enumerate(resized):
        col, row = i % per_row, i // per_row
        x = gap + col * (cell_w + gap)
        y = gap + row * (row_h + gap) + (row_h - r.size[1]) // 2
        canvas.paste(r, (x, y))
    return canvas


# --------------------------------------------------------------------------- #
# Canvas helpers
# --------------------------------------------------------------------------- #
def display_size(img: Image.Image):
    w, h = img.size
    scale = min(1.0, DISPLAY_MAX / w)
    return int(w * scale), int(h * scale), scale


def last_object(canvas, obj_type):
    if not canvas.json_data:
        return None
    objs = [o for o in canvas.json_data.get("objects", []) if o.get("type") == obj_type]
    return objs[-1] if objs else None


def bbox_len(obj):
    """Length of a line object's bounding-box diagonal (in display px)."""
    w = obj.get("width", 0) * obj.get("scaleX", 1)
    h = obj.get("height", 0) * obj.get("scaleY", 1)
    return math.hypot(w, h)


def _draw_sig(json_data):
    """Geometry signature of drawn objects — changes when a shape is added,
    moved, resized, or deleted. Used to detect live edits so the baked-in
    measurement label can be refreshed without a one-frame lag."""
    objs = json_data.get("objects", []) if json_data else []
    return [(o.get("type"),
             round(o.get("left", 0), 1), round(o.get("top", 0), 1),
             round(o.get("width", 0) * o.get("scaleX", 1), 1),
             round(o.get("height", 0) * o.get("scaleY", 1), 1),
             round(o.get("radius", 0) * o.get("scaleX", 1), 1)) for o in objs]


def extract_measurements(json_data, scale, um_per_px):
    """Parse fabric json -> (label dicts with position+angle, table rows)."""
    measurements, rows = [], []
    if not json_data or um_per_px is None:
        return measurements, rows
    n = 0
    for obj in json_data.get("objects", []):
        t = obj.get("type")
        sx, sy = obj.get("scaleX", 1), obj.get("scaleY", 1)
        if t == "line":
            n += 1
            wbb, hbb = obj.get("width", 0) * sx, obj.get("height", 0) * sy
            full_len = math.hypot(wbb, hbb) / scale
            val = full_len * um_per_px
            label = im.fmt_length(val)
            # left/top is the bbox center when originX/Y == "center" (fabric line
            # default in drawable-canvas), else the bbox top-left.
            cx = obj.get("left", 0) + (0 if obj.get("originX") == "center" else wbb / 2)
            cy = obj.get("top", 0) + (0 if obj.get("originY") == "center" else hbb / 2)
            mx, my = cx / scale, cy / scale
            dx = obj.get("x2", 0) - obj.get("x1", 0)
            dy = obj.get("y2", 0) - obj.get("y1", 0)
            angle = math.degrees(math.atan2(dy, dx))
            measurements.append({"kind": "line", "label": label,
                                 "mx": mx, "my": my, "angle": angle})
            rows.append({"#": n, "유형": "길이", "값(µm)": round(val, 4), "표시": label})
        elif t == "circle":
            n += 1
            r_disp = obj.get("radius", 0) * sx
            r_full = r_disp / scale
            val = 2 * r_full * um_per_px
            label = im.fmt_length(val)
            cx = (obj.get("left", 0) + r_disp) / scale
            cy = (obj.get("top", 0) + r_disp) / scale
            measurements.append({"kind": "circle", "label": label,
                                 "mx": cx, "my": cy - r_full - 6, "angle": 0})
            rows.append({"#": n, "유형": "지름", "값(µm)": round(val, 4), "표시": label})
    return measurements, rows


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    init_state()
    st.markdown(SIDEBAR_CSS, unsafe_allow_html=True)
    st.markdown(GUIDE_HTML, unsafe_allow_html=True)
    sidebar()
    if st.session_state.get("mode", "single") == "montage":
        montage_tab()
    else:
        single_tab()


if __name__ == "__main__":
    main()
