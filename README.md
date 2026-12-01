<div align="center">

# MRI Viewer

**A NIfTI Multimodal Viewer & Model Inference Comparison Workbench built with Vue 3, HTML5 Canvas, and FastAPI**

English | [简体中文](README_ZH.md)

![Vue 3](https://img.shields.io/badge/Vue-3.5-42b883?style=flat-square&logo=vue.js&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.136-009688?style=flat-square&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)
![NiBabel](https://img.shields.io/badge/NIfTI-NiBabel%205.3-0ea5e9?style=flat-square)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue?style=flat-square)](LICENSE)

</div>

Synchronously inspect structural MRI, multi-b-value IVIM, and perfusion parameter maps (CBV / CBF) within each case, and compare synthesized predictions from multiple models side-by-side against ground truth (GT) on a unified quantitative scale.

---

## Interface Previews

| Dataset Review | Model Comparison (Unified Scale) | Residual Error & ROI Overlay |
| :---: | :---: | :---: |
| [<img src="docs/images/viewer-preview.png" alt="Dataset Review interface showing case filtering, six synchronized image panes, and bottom slice controls" width="100%" />](docs/images/viewer-preview.png) | [<img src="docs/images/comparison-preview.png" alt="Inference Comparison interface showing input modalities, CBV and CBF rows, and unified row colorbars" width="100%" />](docs/images/comparison-preview.png) | [<img src="docs/images/error-mask-preview.png" alt="Residual Error Map and ROI Overlay interface showing Pred - GT diverging residuals and translucent mask contour/fill" width="100%" />](docs/images/error-mask-preview.png) |

> Previews use the public MNI ICBM 152 2009c average brain atlas with synthetic case IDs, ROI masks, CBV/CBF maps, and model outputs. [McGill Atlas Description & License](https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009) · Copyright (C) 1993–2004 Louis Collins, McConnell Brain Imaging Centre, Montreal Neurological Institute, McGill University.

---

## Highlights

- **Synchronized Tri-Planar Review**: Axial, Coronal, and Sagittal views with automatic RAS canonicalization, physical voxel spacing, linked pan/zoom, and a hollow-center crosshair.
- **Interactive Window/Level & Colormaps**: Right-click drag W/L adjustment, 48-bin histogram with dual sliders & presets; Gray, `Jet`, `Turbo`, `Viridis`, `Inferno`, and `Diverging` colormaps with default zero-black background masking.
- **Model Comparison & Error Maps**: Side-by-side multi-model view with column reordering, **Residual (`Pred − GT`)** and **Absolute Error (`|Pred − GT|`)** modes, **Unified Row Scale & Shared Colorbar** (per-pane option retained), and `Space`-hold GT blink.
- **Mask / ROI Overlay**: Overlay single- or multi-label masks (`Fill + Contour`, `Contour`, or `Fill`) across all viewports with shared slice fetching.
- **Caching & Configurable Auth**: Backend LRU volume & directory scan caches plus client-side prefetching; configurable `none` / `password` / `users` authentication with RBAC.

---

## Quick Start

Requirements: **Python 3.10+** and **Node.js 22.12+** (for building the frontend).

```bash
# 1. Install Python dependencies
python -m pip install -r requirements.txt

# 2. Build frontend static assets
cd frontend && npm ci && npm run build && cd ..

# 3. Create config.json from template and adjust your data paths
cp config.example.json config.json

# 4. Start the server (foreground, press Ctrl+C to stop)
bash run.sh
```

By default the server binds `http://127.0.0.1:8765/`. For LAN direct access, authentication setup, or SSH tunneling, see the Configuration guide below.

---

## Documentation

| Guide | Topics Covered |
| --- | --- |
| [Configuration, Auth & Remote Access](docs/configuration_en.md) | `config.json` schema, `browse_roots` scoping, `scrypt` password hashing, `users` RBAC, SSH forwarding & env overrides |
| [Data Structure & Display Conventions](docs/data-format_en.md) | `cases.json` / `case.json` layouts, IVIM b-values, inference directory scanning, RAS & neurological conventions |
| [Usage Guide & Development](docs/usage-and-dev_en.md) | Full shortcuts & W/L controls, Comparison Settings workflow, Vite dev server, and backend `unittest` commands |

---

## License

This project is licensed under the [GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE).
