# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for SEM analyzer (onedir build).

Build on Windows:  pyinstaller SEM-analyzer.spec --noconfirm
Output:            dist/SEM-analyzer/SEM-analyzer.exe  (+ supporting folder)
"""

from PyInstaller.utils.hooks import collect_all, copy_metadata

# App source files must travel alongside launcher so `streamlit run app.py`
# can import the sibling modules.
datas = [("app.py", "."), ("imaging.py", "."), ("sem_meta.py", ".")]
binaries = []
hiddenimports = []

# Streamlit + the drawable-canvas component ship frontend assets and rely on
# importlib.metadata at runtime, so collect everything for them.
for pkg in (
    "streamlit",
    "streamlit_drawable_canvas",
    "cv2",
    "pandas",
    "PIL",
    "numpy",
    "altair",
    "pyarrow",
):
    p_datas, p_binaries, p_hidden = collect_all(pkg)
    datas += p_datas
    binaries += p_binaries
    hiddenimports += p_hidden

for pkg in ("streamlit", "streamlit_drawable_canvas"):
    datas += copy_metadata(pkg)


a = Analysis(
    ["launcher.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # pywin32 is pulled in transitively but never used by this app (folder
    # picking uses PowerShell). Its DLLs aren't post-installed, which breaks
    # PyInstaller's pythoncom hook, so exclude the whole win32 family.
    excludes=[
        "pythoncom", "pywintypes", "win32com", "win32api",
        "win32con", "win32gui", "win32file", "pythonwin",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SEM-analyzer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SEM-analyzer",
)
