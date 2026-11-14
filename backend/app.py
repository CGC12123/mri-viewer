import hashlib
import json
import os
import uuid
from functools import lru_cache
from pathlib import Path

import nibabel as nib
import numpy as np
from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel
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

STATE_PATH = PROJECT / ".run" / "viewer-state.json"
STATE = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {
    "sources": CONFIG.get("inference_sources", []), "tasks": []}


STATE.setdefault("datasets", [])
for item in STATE["datasets"]:
    if item["id"] in DATASETS:
        raise ValueError("数据集 ID 重复")
    DATASETS[item["id"]] = {**item, "root": Path(item["root"]).expanduser().resolve(strict=True)}



def save_state():
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_PATH.with_suffix(".new")
    temporary.write_text(json.dumps(STATE, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(STATE_PATH)


class SourceInput(BaseModel):
    name: str
    root: str


class TaskInput(BaseModel):
    name: str
    dataset: str
    sources: list[str]
    matches: dict[str, dict[str, str]]
    inputs: list[str] = ["T1W", "T1c", "T2W", "T2FLAIR"]


def validate_root(root):
    resolved = Path(root).expanduser().resolve(strict=True)
    if not any(resolved.is_relative_to(Path(base).resolve(strict=True)) for base in CONFIG["browse_roots"]):
        raise HTTPException(403, "目录不在允许访问的范围中")
    return resolved



def source_record(source):
    for item in STATE["sources"]:
        if item["id"] == source:
            validate_root(item["root"])
            return item
    raise HTTPException(404, "推理结果目录不存在")


def task_record(task):
    for item in STATE["tasks"]:
        if item["id"] == task:
            return item
    raise HTTPException(404, "评估任务不存在")


def scan_source(source):
    root = Path(source_record(source)["root"]).expanduser().resolve(strict=True)
    result = []
    for path in sorted(root.glob("*/*")):
        if not path.is_dir() or not path.resolve().is_relative_to(root):
            continue
        files = [name for name in ("syn_CBF.nii.gz", "syn_CBV.nii.gz") if (path / name).is_file()]
        if files:
            result.append({"key": str(path.relative_to(root)), "case_id": path.name,
                           "category": path.parent.name, "files": files})
    return result


@app.get("/api/inference-sources")
def inference_sources():
    return STATE["sources"]


@app.post("/api/inference-sources")
def add_inference_source(body: SourceInput):
    root = Path(body.root).expanduser().resolve(strict=True)
    if not any(root.is_relative_to(Path(base).resolve(strict=True)) for base in CONFIG["browse_roots"]):
        raise HTTPException(403, "目录不在允许访问的范围中")
    if not root.is_dir() or not body.name.strip():
        raise HTTPException(422, "名称或目录无效")
    item = {"id": uuid.uuid4().hex, "name": body.name.strip(), "root": str(root)}
    STATE["sources"].append(item)
    save_state()
    return item


@app.delete("/api/inference-sources/{source}")
def remove_inference_source(source: str):
    item = next((item for item in STATE["sources"] if item["id"] == source), None)
    if item is None:
        raise HTTPException(404, "推理结果目录不存在")
    STATE["sources"].remove(item)
    for task in STATE["tasks"]:
        task["sources"] = [value for value in task["sources"] if value != source]
        for matches in task["matches"].values():
            matches.pop(source, None)
        for reviews in task.get("reviews", {}).values():
            reviews.pop(source, None)
    save_state()
    return {"id": source}


@app.get("/api/inference-sources/{source}/cases")
def inference_cases(source: str):
    return scan_source(source)


@app.get("/api/tasks")
def tasks():
    return STATE["tasks"]


@app.post("/api/tasks")
def add_task(body: TaskInput):
    dataset_record(body.dataset)
    for source in body.sources:
        source_record(source)
    if not body.name.strip():
        raise HTTPException(422, "任务名称不能为空")
    item = {"id": uuid.uuid4().hex, **body.model_dump(), "name": body.name.strip()}
    STATE["tasks"].append(item)
    save_state()
    return item


@app.put("/api/tasks/{task}")
def update_task(task: str, body: TaskInput):
    item = task_record(task)
    dataset_record(body.dataset)
    for source in body.sources:
        source_record(source)
    item.update(body.model_dump())
    save_state()
    return item


def dataset_record(dataset):
    if dataset not in DATASETS:
        raise HTTPException(404, "数据集不存在")
    validate_root(DATASETS[dataset]["root"])
    return DATASETS[dataset]


@lru_cache(maxsize=8)
def catalog(dataset):
    root = dataset_record(dataset)["root"]
    settings = dataset_record(dataset)
    if "case_pattern" in settings:
        records = [{"case_id": path.name, "category": path.parent.name if path.parent != root else "未分类", "path": str(path.relative_to(root))}
                   for path in sorted(root.glob(settings["case_pattern"]))
                   if path.is_dir() and path.resolve().is_relative_to(root) and (path / settings["reference_file"]).is_file()]
    else:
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
    if "case_pattern" in dataset_record(dataset):
        files = {file.name.removesuffix(".gz").removesuffix(".nii"): {"path": file.name}
                 for file in sorted(path.iterdir()) if file.is_file() and file.name.endswith((".nii", ".nii.gz"))}
        return {"files": files}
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
    settings = dataset_record(dataset)
    reference_name = settings["reference_file"].removesuffix(".gz").removesuffix(".nii") if "reference_file" in settings else "T2W"
    image = nib.load(image_path(dataset, case, reference_name))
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


@app.get("/api/tasks/{task}/cases/{case}/slice")
def task_slice(task: str, case: str, source: str, modality: str, axis: str = "axial",
               index: int = Query(ge=0)):
    item = task_record(task)
    if source not in item["sources"] or modality not in ("CBF", "CBV"):
        raise HTTPException(422, "方法或参数无效")
    matched = item["matches"].get(case, {}).get(source)
    entries = {entry["key"]: entry for entry in scan_source(source)}
    if matched not in entries:
        raise HTTPException(404, "该病例没有已确认的推理结果")
    root = Path(source_record(source)["root"]).resolve(strict=True)
    path = (root / matched / f"syn_{modality}.nii.gz").resolve(strict=True)
    if not path.is_relative_to(root):
        raise HTTPException(400, "影像路径无效")
    image = nib.load(path)
    shape, affine, orientation, _, _, _ = reference(item["dataset"], case)
    if image.ndim != 3 or image.shape != shape or not np.allclose(image.affine, affine, atol=1e-4):
        raise HTTPException(422, "推理结果与参考影像空间网格不同")
    axis_number = {"axial": 2, "coronal": 1, "sagittal": 0}.get(axis)
    if axis_number is None:
        raise HTTPException(422, "观察方向无效")
    data = nib.orientations.apply_orientation(np.asarray(image.dataobj, dtype=np.float32), orientation)
    if index >= data.shape[axis_number]:
        raise HTTPException(422, "切片索引超出范围")
    values = data[np.isfinite(data) & (data != 0)]
    lower, upper = np.percentile(values, (1, 99)) if values.size else (0.0, 1.0)
    if upper <= lower:
        lower, upper = float(lower) - 0.5, float(upper) + 0.5
    output = np.ascontiguousarray(np.take(data, index, axis=axis_number).T[::-1, :], dtype="<f4")
    return Response(output.tobytes(), media_type="application/octet-stream", headers={
        "X-Width": str(output.shape[1]), "X-Height": str(output.shape[0]),
        "X-Window-Min": str(lower), "X-Window-Max": str(upper), "Cache-Control": "no-store"})


from backend.files import register_file_routes
register_file_routes(app, CONFIG["browse_roots"])

from backend.evaluation import register_evaluation_routes
register_evaluation_routes(app, task_record, source_record, image_path, scan_source, save_state)

@app.post("/api/datasets")
def add_dataset(body: SourceInput):
    root = Path(body.root).expanduser().resolve(strict=True)
    if not any(root.is_relative_to(Path(base).resolve(strict=True)) for base in CONFIG["browse_roots"]):
        raise HTTPException(403, "目录不在允许访问的范围中")
    if not root.is_dir() or not body.name.strip():
        raise HTTPException(422, "名称或目录无效")
    index = json.loads((root / "cases.json").read_text(encoding="utf-8"))["cases"]
    if not index:
        raise HTTPException(422, "数据集没有病例")
    seen = set()
    for entry in index:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts or str(relative) in seen:
            raise HTTPException(422, "病例路径无效或重复")
        case_path = (root / relative).resolve(strict=True)
        if not case_path.is_relative_to(root) or not (case_path / "case.json").is_file():
            raise HTTPException(422, "病例路径或元数据无效")
        entry["case_id"]
        entry["category"]
        seen.add(str(relative))
    item = {"id": uuid.uuid4().hex, "name": body.name.strip(), "root": str(root)}
    STATE["datasets"].append(item)
    DATASETS[item["id"]] = {**item, "root": root}
    save_state()
    return item



class FolderDatasetInput(SourceInput):
    case_pattern: str
    reference_file: str


@app.post("/api/folder-datasets")
def add_folder_dataset(body: FolderDatasetInput):
    root = validate_root(body.root)
    pattern = Path(body.case_pattern)
    reference_file = Path(body.reference_file)
    if pattern.is_absolute() or ".." in pattern.parts or reference_file.name != body.reference_file:
        raise HTTPException(422, "目录规则或参考文件名称无效")
    if not body.name.strip() or not body.reference_file.endswith((".nii", ".nii.gz")):
        raise HTTPException(422, "名称或参考文件格式无效")
    paths = [path for path in root.glob(body.case_pattern) if path.is_dir() and path.resolve().is_relative_to(root) and (path / body.reference_file).is_file()]
    if not paths:
        raise HTTPException(422, "没有找到包含参考影像的病例目录")
    for path in paths:
        image = nib.load(path / body.reference_file)
        if image.ndim != 3 or not np.isfinite(image.affine).all():
            raise HTTPException(422, "参考影像必须是空间信息有效的三维 NIfTI")
    item = {"id": uuid.uuid4().hex, **body.model_dump(), "root": str(root)}
    STATE["datasets"].append(item)
    DATASETS[item["id"]] = {**item, "root": root}
    save_state()
    return item


@app.post("/api/datasets/{dataset}/refresh")
def refresh_dataset(dataset: str):
    dataset_record(dataset)
    catalog.cache_clear()
    metadata.cache_clear()
    reference.cache_clear()
    volume.cache_clear()
    return {"count": len(catalog(dataset))}



@app.put("/api/inference-sources/{source}")
def update_source(source: str, body: SourceInput):
    item = source_record(source)
    root = validate_root(body.root)
    if not root.is_dir() or not body.name.strip():
        raise HTTPException(422, "名称或目录无效")
    item.update({"name": body.name.strip(), "root": str(root)})
    save_state()
    return item



DIST = PROJECT / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
