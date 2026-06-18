# SEM analyzer

Interactive measurement & figure-prep tool for SEM (Scanning Electron Microscope)
images, built with [Streamlit](https://streamlit.io/). Calibrate from the scale
bar, draw measurements in real units (µm/nm), crop the data bar, and assemble
publication-ready figure panels — all in the browser.

Originally built for Hitachi S-4700 micrographs (with `.txt` metadata sidecars),
but works with any image once a scale is set manually.

## Features

- **Scale calibration**
  - Auto: reads the `MicronMarker` value from the Hitachi `.txt` sidecar and
    detects the tick-ruler scale bar in the image (cross-validated to scale
    inversely with magnification across an image series).
  - Manual: draw a line over any scale bar and enter its real length — works
    for any vendor/image (ImageJ-style "Set Scale").
- **Measurement** — draw lines (length) or circles (diameter); values shown in
  µm/nm in a table and labeled on the image. Toggle labels on/off.
- **Drawing tools** — straight line / circle / freehand, with color and width
  pickers.
- **Crop** — auto-detect and remove the black info/data strip at the bottom.
- **Figure elements**
  - New clean scale bar (length, corner, color, thickness, label).
  - Panel labels `a) b) c) …` in any corner, with size and background options.
  - Free text boxes at any position.
- **Montage** — arrange 2 or 4 images per row into a single figure, with
  per-image scale bars and automatic `a/b/c…` panel labels. Export the combined
  figure (PNG) or each processed image (ZIP).
- **Export** — annotated PNG and measurements CSV per image.

## Install

Requires Python 3.10+.

```bash
git clone <your-repo-url>
cd SEM-analyzer
python -m venv .venv && source .venv/bin/activate   # or: uv venv .venv
pip install -r requirements.txt                      # or: uv pip install -r requirements.txt
```

## Run

```bash
streamlit run app.py
```

Then open the URL it prints (default <http://localhost:8501>).

## Distribute to non-technical users

To ship a double-click `.exe` (no Python needed) or a shareable web link, see
[PACKAGING.md](PACKAGING.md).

## Usage

1. **Load images** — in the sidebar, either enter a folder path (Hitachi `.txt`
   sidecars next to the images are read automatically) or upload files. You may
   upload the matching `.txt` files alongside images to enable auto-calibration.
2. **Single edit · measure tab**
   - Confirm/redo the scale calibration (auto, or draw a line on the scale bar).
   - Optionally crop the bottom info strip.
   - Pick a drawing mode, color, and width; draw lines/circles to measure.
   - Add a fresh scale bar, panel label, or text boxes for figures.
   - Download the annotated PNG and the measurements CSV.
3. **Montage tab** — pick images in order, choose 2 or 4 per row, toggle crop /
   scale bar / auto panel labels, and download the combined figure or a ZIP of
   processed images.

## Project layout

| File | Purpose |
|------|---------|
| `app.py` | Streamlit UI (loading, single-edit tab, montage tab) |
| `imaging.py` | Pure image ops: strip detection, crop, scale-bar detection, overlays |
| `sem_meta.py` | Hitachi `.txt` sidecar parser |

## Notes

- Auto scale-bar detection is tuned for Hitachi tick-ruler markers. For other
  vendors, use **manual calibration** — it always works.
- Bring your own SEM images; no sample data is bundled.

## License

MIT — see [LICENSE](LICENSE).
