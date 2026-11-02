import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

import nibabel as nib
import numpy as np
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles


PROJECT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path(os.environ.get("MRI_VIEWER_CONFIG", PROJECT / "config.json")).resolve()
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
DATASETS = {item["id"]: {**item, "root": Path(item["root"]).expanduser().resolve(strict=True)}
            for item in CONFIG["datasets"]}
if len(DATASETS) != len(CONFIG["datasets"]):
    raise ValueError("数据集 ID 重复")

app = FastAPI(title="MRI Viewer", docs_url=None, redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=2)


def dataset_record(dataset):
    if dataset not in DATASETS:
        raise HTTPException(404, "数据集不存在")
    return DATASETS[dataset]


@lru_cache(maxsize=8)
def catalog(dataset):
    root = dataset_record(dataset)["root"]
    records = json.loads((root / "cases.json").read_text(encoding="utf-8"))["cases"]
    result = {}
    for entry in records:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("病例索引包含无效相对路径")
        key = hashlib.sha256(str(relative).encode()).hexdigest()[:20]
        if key in result:
            raise ValueError("病例索引重复")
        result[key] = {"key": key, "case_id": entry["case_id"],
                       "category": entry["category"], "relative": relative}
    return result


def case_record(dataset, case):
    record = catalog(dataset).get(case)
    if record is None:
        raise HTTPException(404, "病例不存在")
    root = dataset_record(dataset)["root"]
    path = (root / record["relative"]).resolve(strict=True)
    if not path.is_relative_to(root):
        raise HTTPException(400, "病例路径超出数据目录")
    return path, record


@lru_cache(maxsize=32)
def metadata(dataset, case):
    path, _ = case_record(dataset, case)
    return json.loads((path / "case.json").read_text(encoding="utf-8"))


def image_path(dataset, case, modality):
    root, _ = case_record(dataset, case)
    files = metadata(dataset, case)["files"]
    if modality not in files:
        raise HTTPException(404, "该病例没有此模态")
    path = (root / files[modality]["path"]).resolve(strict=True)
    if not path.is_relative_to(root) or not path.name.endswith((".nii", ".nii.gz")):
        raise HTTPException(400, "影像路径无效")
    return path


@lru_cache(maxsize=32)
def reference(dataset, case):
    image = nib.load(image_path(dataset, case, "T2W"))
    if image.ndim != 3 or not np.isfinite(image.affine).all():
        raise ValueError("T2W 空间信息无效")
    orientation = nib.orientations.ornt_transform(
        nib.orientations.io_orientation(image.affine), nib.orientations.axcodes2ornt(("R", "A", "S")))
    affine = image.affine @ nib.orientations.inv_ornt_aff(orientation, image.shape)
    order = np.argsort(orientation[:, 0].astype(int))
    shape = tuple(int(image.shape[index]) for index in order)
    spacing = tuple(float(value) for value in nib.affines.voxel_sizes(affine))
    return image.shape, image.affine, orientation, shape, spacing, affine


@lru_cache(maxsize=24)
def volume(dataset, case, modality, channel=0):
    image = nib.load(image_path(dataset, case, modality))
    shape, affine, orientation, _, _, _ = reference(dataset, case)
    if image.ndim not in (3, 4):
        raise HTTPException(422, "仅支持三维或四维 NIfTI")
    if image.shape[:3] != shape or not np.allclose(image.affine, affine, atol=1e-4):
        raise HTTPException(422, "该模态与 T2W 空间网格不同，无法同步显示")
    channels = image.shape[3] if image.ndim == 4 else 1
    if channel < 0 or channel >= channels:
        raise HTTPException(422, "通道索引超出范围")
    data = np.asarray(image.dataobj[..., channel] if image.ndim == 4 else image.dataobj, dtype=np.float32)
    data = nib.orientations.apply_orientation(data, orientation)
    data.setflags(write=False)
    values = data[np.isfinite(data) & (data != 0)]
    if not values.size:
        bounds = (0.0, 1.0)
    else:
        lower, upper = np.percentile(values, (1, 99))
        if upper <= lower:
            lower, upper = float(lower) - 0.5, float(upper) + 0.5
        bounds = (float(lower), float(upper))
    return data, bounds


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/datasets")
def datasets():
    return [{"id": item["id"], "name": item["name"], "count": len(catalog(item["id"]))}
            for item in DATASETS.values()]


@app.get("/api/datasets/{dataset}/cases")
def cases(dataset: str):
    return [{key: item[key] for key in ("key", "case_id", "category")}
            for item in catalog(dataset).values()]


@app.get("/api/datasets/{dataset}/cases/{case}")
def case_info(dataset: str, case: str):
    _, record = case_record(dataset, case)
    meta = metadata(dataset, case)
    _, _, _, shape, spacing, affine = reference(dataset, case)
    modalities = []
    for name in meta["files"]:
        image = nib.load(image_path(dataset, case, name))
        if image.ndim in (3, 4):
            modalities.append({"name": name, "channels": image.shape[3] if image.ndim == 4 else 1,
                               "bvalues": meta.get("bvalues_s_per_mm2", []) if name == "IVIM" else []})
    return {"key": case, "case_id": record["case_id"], "category": record["category"],
            "shape": shape, "spacing": spacing, "affine": affine.tolist(), "modalities": modalities,
            "orientation": "RAS", "display_convention": "neurological"}


@app.get("/api/datasets/{dataset}/cases/{case}/slice")
def slice_image(dataset: str, case: str, modality: str, axis: str = "axial",
                index: int = Query(ge=0), channel: int = Query(default=0, ge=0)):
    axis_number = {"axial": 2, "coronal": 1, "sagittal": 0}.get(axis)
    if axis_number is None:
        raise HTTPException(422, "观察方向无效")
    data, bounds = volume(dataset, case, modality, channel)
    if index >= data.shape[axis_number]:
        raise HTTPException(422, "切片索引超出范围")
    plane = np.take(data, index, axis=axis_number).T[::-1, :]
    output = np.ascontiguousarray(plane, dtype="<f4")
    return Response(output.tobytes(), media_type="application/octet-stream", headers={
        "X-Width": str(output.shape[1]), "X-Height": str(output.shape[0]),
        "X-Window-Min": str(bounds[0]), "X-Window-Max": str(bounds[1]),
        "Cache-Control": "private, max-age=3600"})


DIST = PROJECT / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
