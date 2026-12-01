[← Back to README](../README.md) · [简体中文](data-format.md) | English

# Data Directory Structure & Display Conventions

## Dataset Layout

Datasets list cases in `cases.json` at the dataset root, and each case folder supplies a `case.json` mapping modality names to NIfTI volumes.

```mermaid
flowchart LR
    root["dataset/"] --> index["cases.json"]
    root --> gbm["glioblastoma/"]
    root --> ast["astrocytoma/"]
    root --> other["Other Categories/"]
    gbm --> case1["CASE_001/"]
    gbm --> case2["CASE_002/"]
    ast --> case3["CASE_003/"]
    case1 --> meta["case.json"]
    case1 --> structural["T1W.nii.gz · T1c.nii.gz<br/>T2W.nii.gz · T2FLAIR.nii.gz"]
    case1 --> ivim["IVIM.nii.gz"]
    case1 --> perfusion["CBV.nii.gz · CBF.nii.gz"]
    case1 --> masks["mask.nii.gz (optional)"]
```

| File | Purpose & Requirements |
| --- | --- |
| `dataset/cases.json` | Required index listing `case_id`, `category`, and relative `path` |
| `dataset/glioblastoma/CASE_001/case.json` | Required per-case metadata mapping `files` and optional IVIM `bvalues_s_per_mm2` |
| `dataset/glioblastoma/CASE_001/T2W.nii.gz` | Primary 3D spatial reference grid (falls back to `T1W` / `T1c` / `T2FLAIR` / first modality if absent) |
| Other NIfTI volumes | Registered under `files` in `case.json`; supports `.nii` and `.nii.gz` (3D or 4D) |

### Root Index: `cases.json`

```json
{
  "cases": [
    {
      "case_id": "CASE_001",
      "category": "glioblastoma",
      "path": "glioblastoma/CASE_001"
    },
    {
      "case_id": "CASE_002",
      "category": "glioblastoma",
      "path": "glioblastoma/CASE_002"
    },
    {
      "case_id": "CASE_003",
      "category": "astrocytoma",
      "path": "astrocytoma/CASE_003"
    }
  ]
}
```

- `case_id`: Display and search identifier; keep consistent across datasets for cross-dataset comparison.
- `category`: Category label shown in the sidebar filter.
- `path`: Relative path from dataset root (absolute paths, `..`, and duplicate paths are rejected).

### Case Metadata: `case.json`

```json
{
  "files": {
    "T1W": { "path": "T1W.nii.gz" },
    "T1c": { "path": "T1c.nii.gz" },
    "T2W": { "path": "T2W.nii.gz" },
    "T2FLAIR": { "path": "T2FLAIR.nii.gz" },
    "IVIM": { "path": "IVIM.nii.gz" },
    "CBV": { "path": "CBV.nii.gz" },
    "CBF": { "path": "CBF.nii.gz" },
    "mask": { "path": "mask.nii.gz" }
  },
  "bvalues_s_per_mm2": [0, 50, 100, 200, 400, 800, 1000]
}
```

- `files` keys populate the modality dropdown; `path` is relative to the case directory and must remain inside it.
- `bvalues_s_per_mm2` must match the 4th dimension of `IVIM.nii.gz` in length and order (falls back to channel indices when omitted).
- All modalities in a case must share the exact 3D `shape` and `affine` (within `1e-4` tolerance) of the reference image; register and resample volumes beforehand.

### Inference Directories

Each inference source points to a root folder scanned two levels deep (`<category>/<case_id>/`) for `syn_CBV.nii.gz` and `syn_CBF.nii.gz`. Cases matching uniquely by `case_id` auto-link, and manual remapping is available inside each method card.

---

## Spatial & Numeric Conventions

- **RAS Canonicalization**: Volumes are reoriented to RAS via NiBabel axis permutation/flipping without resampling interpolation; viewport aspect ratios honor physical voxel spacing.
- **Neurological Display Convention**: Axial and Coronal views place Left (`L`) on the left and Right (`R`) on the right; Sagittal places Posterior (`P`) on the left and Anterior (`A`) on the right.
- **Default Display Bounds**: Computed from `P1–P99` of finite non-zero voxels. Colormaps and W/L changes affect rendering only; voxel readouts always preserve raw underlying values.
- **Read-Only Access**: All NIfTI images and case metadata are read-only; viewer task configurations are persisted separately in `.run/viewer-state.json`.
