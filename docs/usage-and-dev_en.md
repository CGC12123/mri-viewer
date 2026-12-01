[← Back to README](../README.md) · [简体中文](usage-and-dev.md) | English

# Usage Guide & Development

## Dataset Review & General Controls

The six viewports in **Dataset Review** default to `T1W`, `T1c`, `T2W`, `T2FLAIR`, `CBV`, and `CBF` (missing modalities automatically fall back to other available modalities in the case). Each pane supports independent modality, IVIM channel, colormap, and display range controls.

| Action | How to Use |
| --- | --- |
| Select Case | Filter by category or search by `case_id` on the left sidebar, or press `[` / `]` for previous / next case |
| Switch Dataset | Select from the top bar; Review mode preserves the matching `case_id` when available |
| Orientation | Choose Axial, Coronal, or Sagittal from the top segmented control |
| Navigate Slices | Scroll mouse wheel (single tick steps one slice; continuous scroll steps smoothly), drag the bottom slider, or press arrow keys |
| Adjust Window / Level | **Right-click drag** (or `Alt + Left-drag`) anywhere in a viewport for live W/L adjustment; or open "Display Settings" for the histogram, dual sliders, and `P1–P99` / `0–P99` / `Min–Max` / `±Sym` presets |
| Colormaps & Zero Mask | Choose Gray, `Jet`, `Turbo`, `Viridis`, `Inferno`, or Diverging; pseudo-color maps default to masking zero-valued background pixels to black |
| Mask / ROI Overlay | Click **Mask** in the top bar to pick `mask` / `wm_roi`, switch Fill+Contour / Contour / Fill, and tune color and opacity |
| Maximize Pane | Double-click any viewport (or click its top-right maximize icon) to inspect full-screen; press `Esc` or double-click again to restore |
| Zoom & Interpolation | `Ctrl / ⌘ + Wheel` or `+` / `−` to zoom; toggle Smooth vs. Pixelated (nearest-neighbor) rendering in the bottom bar |
| Pan & Crosshair | Left-click drag to pan all panes synchronously; click to place the hollow-center crosshair; press `0` or Reset to restore view |
| Voxel Readout | Hover or place crosshair to inspect exact raw voxel values in the pane header; bottom bar displays `(X, Y, Z)` coordinates and voxel spacing |
| Browse IVIM | Select `IVIM` and use the channel dropdown (displays b-values when `bvalues_s_per_mm2` metadata is present) |
| Font Scale | Choose Compact, Standard, Comfortable, or Large from the top-right Font menu (persisted in `localStorage`) |

---

## Model Inference Comparison

**Inference Comparison** organizes views into three synchronized rows: Input Modalities, CBV, and CBF. Horizontal scrolling links CBV and CBF tracks with the `GT` reference column pinned on the left:

- **Comparison Modes**: Toggle between **Raw**, **Residual (`Pred − GT`)**, and **Absolute Error (`|Pred − GT|`)** to inspect regional over-/under-estimation.
- **Unified Scale & Colorbar**: Defaults to **Unified Row Scale + Shared Right-Side Colorbar** (click the shared colorbar to adjust W/L or colormap for the entire row), while retaining options for **Independent Per-Pane Scale** and **Per-Pane Colorbars**.
- **Blink GT**: Hold **Compare GT** in the toolbar (or hold `Space`) to temporarily preview GT directly inside every model column.
- **Column Reordering**: Use the up/down arrows on method cards in **Comparison Settings** to reorder displayed model columns.

Open **Comparison Settings** to switch reference datasets, toggle input modalities, add/edit/remove inference directories, and verify per-case matching. Selecting input modalities previews immediately; enabling, reordering, or remapping methods takes effect upon saving. **Revert** discards unsaved changes, and **Save & Refresh** persists configuration while rescanning source directories and clearing slice caches.

---

## Development & Testing

FastAPI serves both `/api/*` endpoints and the static `frontend/dist/` bundle. For frontend hot-reload development, run the Python backend in one terminal and Vite in another:

```bash
cd frontend
npm run dev
```

Vite proxies `/api` requests to `http://127.0.0.1:8765` (update `frontend/vite.config.js` if you change the backend port).

Run the backend test suite (pass `MRI_VIEWER_AUTH_MODE=none` for real-data and file-viewer tests when auth is enabled in `config.json`):

```bash
MRI_VIEWER_AUTH_MODE=none python -B -m unittest backend.test_real_data backend.test_file_viewer backend.test_improvements.ConfigStoreTests backend.test_improvements.CacheTests -v
python -B -m unittest backend.test_improvements.AuthTests -v
```
