import hashlib
import json
import uuid
from functools import lru_cache
from pathlib import Path

import nibabel as nib
import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.auth import AuthManager, make_dependencies
from backend.config_store import PROJECT, safe_resolve, store
from backend.evaluation import register_evaluation_routes
from backend.files import register_file_routes
from backend.nifti_cache import scan_cache, volume_cache

CONFIG = store.config
STATE = store.state
DATASETS: dict[str, dict] = {}


def _sync_datasets_view():
    DATASETS.clear()
    for item in store.list_datasets():
        DATASETS[item["id"]] = item


_sync_datasets_view()

auth_manager = AuthManager(lambda: store.config, PROJECT / ".run")
require_auth, require_reviewer, require_admin = make_dependencies(auth_manager)

app = FastAPI(title="MRI Viewer", docs_url=None, redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=2)
app.include_router(auth_manager.make_router())


class SourceInput(BaseModel):
    name: str
    root: str


class TaskInput(BaseModel):
    name: str
    dataset: str
    sources: list[str]
    matches: dict[str, dict[str, str]]
    inputs: list[str] = ["T1W", "T1c", "T2W", "T2FLAIR"]


class FolderDatasetInput(SourceInput):
    case_pattern: str
    reference_file: str


def save_state():
    store.save_state()


def source_record(source: str) -> dict:
    return store.get_source(source, require_available=True)


def task_record(task: str) -> dict:
    return store.get_task(task)


def dataset_record(dataset: str) -> dict:
    item = store.get_dataset(dataset, require_available=True)
    store.validate_root(item["root"])
    return item


def _scan_source_dir(root: Path) -> list[dict]:
    result = []
    for path in sorted(root.glob("*/*")):
        try:
            resolved = path.resolve(strict=True)
        except OSError:
            continue
        if not resolved.is_dir() or not resolved.is_relative_to(root):
            continue
        files = [name for name in ("syn_CBF.nii.gz", "syn_CBV.nii.gz") if (resolved / name).is_file()]
        if files:
            result.append({
                "key": str(path.relative_to(root)),
                "case_id": path.name,
                "category": path.parent.name,
                "files": files,
            })
    return result


def scan_source(source: str, force_refresh: bool = False) -> list[dict]:
    root = safe_resolve(source_record(source)["root"], must_exist=True)
    return scan_cache.get_or_scan(source, root, _scan_source_dir, force_refresh=force_refresh)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/inference-sources", dependencies=[Depends(require_auth)])
def inference_sources():
    return store.list_sources()


@app.post("/api/inference-sources", dependencies=[Depends(require_admin)])
def add_inference_source(body: SourceInput):
    root = store.validate_root(body.root)
    if not root.is_dir() or not body.name.strip():
        raise HTTPException(422, "名称或目录无效")
    return store.add_source(body.name, root)


@app.put("/api/inference-sources/{source}", dependencies=[Depends(require_admin)])
def update_source(source: str, body: SourceInput):
    source_record(source)
    root = store.validate_root(body.root)
    if not root.is_dir() or not body.name.strip():
        raise HTTPException(422, "名称或目录无效")
    updated = store.update_source(source, body.name, root)
    scan_cache.invalidate(source)
    return updated


@app.delete("/api/inference-sources/{source}", dependencies=[Depends(require_admin)])
def remove_inference_source(source: str):
    result = store.remove_source(source)
    scan_cache.invalidate(source)
    return result


@app.get("/api/inference-sources/{source}/cases", dependencies=[Depends(require_auth)])
def inference_cases(source: str, refresh: bool = False):
    return scan_source(source, force_refresh=refresh)


@app.post("/api/inference-sources/{source}/refresh", dependencies=[Depends(require_admin)])
def refresh_inference_source(source: str):
    scan_cache.invalidate(source)
    return {"count": len(scan_source(source, force_refresh=True))}


@app.get("/api/tasks", dependencies=[Depends(require_auth)])
def tasks():
    return store.list_tasks()


@app.post("/api/tasks", dependencies=[Depends(require_admin)])
def add_task(body: TaskInput):
    dataset_record(body.dataset)
    for source in body.sources:
        source_record(source)
    if not body.name.strip():
        raise HTTPException(422, "任务名称不能为空")
    payload = {**body.model_dump(), "name": body.name.strip()}
    return store.add_task(payload)


@app.put("/api/tasks/{task}", dependencies=[Depends(require_admin)])
def update_task(task: str, body: TaskInput):
    dataset_record(body.dataset)
    for source in body.sources:
        source_record(source)
    payload = {**body.model_dump(), "name": body.name.strip() or body.name}
    return store.update_task(task, payload)


@lru_cache(maxsize=8)
def catalog(dataset: str):
    settings = dataset_record(dataset)
    root = settings["root"]
    if "case_pattern" in settings:
        records = [
            {
                "case_id": path.name,
                "category": path.parent.name if path.parent != root else "未分类",
                "path": str(path.relative_to(root)),
            }
            for path in sorted(root.glob(settings["case_pattern"]))
            if path.is_dir() and path.resolve().is_relative_to(root) and (path / settings["reference_file"]).is_file()
        ]
    else:
        cases_file = root / "cases.json"
        if not cases_file.is_file():
            raise HTTPException(422, "数据集缺少 cases.json")
        records = json.loads(cases_file.read_text(encoding="utf-8"))["cases"]
    result = {}
    for entry in records:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("病例索引包含无效相对路径")
        key = hashlib.sha256(str(relative).encode()).hexdigest()[:20]
        if key in result:
            raise ValueError("病例索引重复")
        result[key] = {
            "key": key,
            "case_id": entry["case_id"],
            "category": entry["category"],
            "relative": relative,
        }
    return result


def case_record(dataset: str, case: str):
    record = catalog(dataset).get(case)
    if record is None:
        raise HTTPException(404, "病例不存在")
    root = dataset_record(dataset)["root"]
    path = safe_resolve(root / record["relative"], must_exist=True)
    if not path.is_relative_to(root):
        raise HTTPException(400, "病例路径超出数据目录")
    return path, record


@lru_cache(maxsize=32)
def metadata(dataset: str, case: str):
    path, _ = case_record(dataset, case)
    settings = dataset_record(dataset)
    if "case_pattern" in settings:
        files = {
            file.name.removesuffix(".gz").removesuffix(".nii"): {"path": file.name}
            for file in sorted(path.iterdir())
            if file.is_file() and file.name.endswith((".nii", ".nii.gz"))
        }
        return {"files": files}
    return json.loads((path / "case.json").read_text(encoding="utf-8"))


def image_path(dataset: str, case: str, modality: str) -> Path:
    root, _ = case_record(dataset, case)
    files = metadata(dataset, case)["files"]
    if modality not in files:
        raise HTTPException(404, "该病例没有此模态")
    path = safe_resolve(root / files[modality]["path"], must_exist=True)
    if not path.is_relative_to(root) or not path.name.endswith((".nii", ".nii.gz")):
        raise HTTPException(400, "影像路径无效")
    return path


@lru_cache(maxsize=32)
def reference(dataset: str, case: str):
    settings = dataset_record(dataset)
    if "reference_file" in settings:
        reference_name = settings["reference_file"].removesuffix(".gz").removesuffix(".nii")
    else:
        files = metadata(dataset, case)["files"]
        reference_name = next((cand for cand in ("T2W", "T1W", "T1c", "T2FLAIR") if cand in files), next(iter(files)))
    image = nib.load(image_path(dataset, case, reference_name))
    if image.ndim != 3 or not np.isfinite(image.affine).all():
        raise ValueError("参考影像空间信息无效")
    orientation = nib.orientations.ornt_transform(
        nib.orientations.io_orientation(image.affine),
        nib.orientations.axcodes2ornt(("R", "A", "S")),
    )
    affine = image.affine @ nib.orientations.inv_ornt_aff(orientation, image.shape)
    order = np.argsort(orientation[:, 0].astype(int))
    shape = tuple(int(image.shape[index]) for index in order)
    spacing = tuple(float(value) for value in nib.affines.voxel_sizes(affine))
    return image.shape, image.affine, orientation, shape, spacing, affine


def volume(dataset: str, case: str, modality: str, channel: int = 0):
    path = image_path(dataset, case, modality)
    image = nib.load(path)
    shape, affine, orientation, _, _, _ = reference(dataset, case)
    if image.ndim not in (3, 4):
        raise HTTPException(422, "仅支持三维或四维 NIfTI")
    if image.shape[:3] != shape or not np.allclose(image.affine, affine, atol=1e-4):
        raise HTTPException(422, "该模态与参考空间网格不同，无法同步显示")
    channels = image.shape[3] if image.ndim == 4 else 1
    if channel < 0 or channel >= channels:
        raise HTTPException(422, "通道索引超出范围")
    cached = volume_cache.get_or_load(path, orientation=orientation, channel=channel)
    return cached.data, cached.window_bounds, cached.data_range


@app.get("/api/datasets", dependencies=[Depends(require_auth)])
def datasets():
    _sync_datasets_view()
    result = []
    for item in store.list_datasets():
        count = 0
        error = item["error"]
        available = item["available"]
        if available:
            try:
                count = len(catalog(item["id"]))
            except Exception as exc:
                available = False
                error = str(getattr(exc, "detail", exc))
        result.append({
            "id": item["id"],
            "name": item["name"],
            "root": item["root_str"],
            "origin": item["origin"],
            "available": available,
            "error": error,
            "count": count,
        })
    return result


@app.get("/api/datasets/{dataset}/cases", dependencies=[Depends(require_auth)])
def cases(dataset: str):
    return [{key: item[key] for key in ("key", "case_id", "category")} for item in catalog(dataset).values()]


@app.get("/api/datasets/{dataset}/cases/{case}", dependencies=[Depends(require_auth)])
def case_info(dataset: str, case: str):
    _, record = case_record(dataset, case)
    meta = metadata(dataset, case)
    _, _, _, shape, spacing, affine = reference(dataset, case)
    modalities = []
    for name in meta["files"]:
        image = nib.load(image_path(dataset, case, name))
        if image.ndim in (3, 4):
            modalities.append({
                "name": name,
                "channels": image.shape[3] if image.ndim == 4 else 1,
                "bvalues": meta.get("bvalues_s_per_mm2", []) if name == "IVIM" else [],
            })
    return {
        "key": case,
        "case_id": record["case_id"],
        "category": record["category"],
        "shape": shape,
        "spacing": spacing,
        "affine": affine.tolist(),
        "modalities": modalities,
        "orientation": "RAS",
        "display_convention": "neurological",
    }


@app.get("/api/datasets/{dataset}/cases/{case}/slice", dependencies=[Depends(require_auth)])
def slice_image(
    dataset: str,
    case: str,
    modality: str,
    axis: str = "axial",
    index: int = Query(ge=0),
    channel: int = Query(default=0, ge=0),
):
    axis_number = {"axial": 2, "coronal": 1, "sagittal": 0}.get(axis)
    if axis_number is None:
        raise HTTPException(422, "观察方向无效")
    data, bounds, data_range = volume(dataset, case, modality, channel)
    if index >= data.shape[axis_number]:
        raise HTTPException(422, "切片索引超出范围")
    plane = np.take(data, index, axis=axis_number).T[::-1, :]
    output = np.ascontiguousarray(plane, dtype="<f4")
    return Response(
        output.tobytes(),
        media_type="application/octet-stream",
        headers={
            "X-Width": str(output.shape[1]),
            "X-Height": str(output.shape[0]),
            "X-Window-Min": str(bounds[0]),
            "X-Window-Max": str(bounds[1]),
            "X-Data-Min": str(data_range[0]),
            "X-Data-Max": str(data_range[1]),
            "Cache-Control": "private, max-age=3600",
            "Vary": "Cookie",
        },
    )


@app.get("/api/tasks/{task}/cases/{case}/slice", dependencies=[Depends(require_auth)])
def task_slice(
    task: str,
    case: str,
    source: str,
    modality: str,
    axis: str = "axial",
    index: int = Query(ge=0),
):
    item = task_record(task)
    if source not in item["sources"] or modality not in ("CBF", "CBV"):
        raise HTTPException(422, "方法或参数无效")
    matched = item["matches"].get(case, {}).get(source)
    entries = {entry["key"]: entry for entry in scan_source(source)}
    if matched not in entries:
        raise HTTPException(404, "该病例没有已确认的推理结果")
    root = safe_resolve(source_record(source)["root"], must_exist=True)
    path = safe_resolve(root / matched / f"syn_{modality}.nii.gz", must_exist=True)
    if not path.is_relative_to(root):
        raise HTTPException(400, "影像路径无效")
    image = nib.load(path)
    shape, affine, orientation, _, _, _ = reference(item["dataset"], case)
    if image.ndim != 3 or image.shape != shape or not np.allclose(image.affine, affine, atol=1e-4):
        raise HTTPException(422, "推理结果与参考影像空间网格不同")
    axis_number = {"axial": 2, "coronal": 1, "sagittal": 0}.get(axis)
    if axis_number is None:
        raise HTTPException(422, "观察方向无效")

    cached = volume_cache.get_or_load(path, orientation=orientation, channel=0)
    if index >= cached.data.shape[axis_number]:
        raise HTTPException(422, "切片索引超出范围")

    output = np.ascontiguousarray(np.take(cached.data, index, axis=axis_number).T[::-1, :], dtype="<f4")
    return Response(
        output.tobytes(),
        media_type="application/octet-stream",
        headers={
            "X-Width": str(output.shape[1]),
            "X-Height": str(output.shape[0]),
            "X-Window-Min": str(cached.window_bounds[0]),
            "X-Window-Max": str(cached.window_bounds[1]),
            "X-Data-Min": str(cached.data_range[0]),
            "X-Data-Max": str(cached.data_range[1]),
            "Cache-Control": "private, max-age=300",
            "Vary": "Cookie",
        },
    )


register_file_routes(app, store.get_browse_roots, volume_cache, require_admin)
register_evaluation_routes(
    app,
    task_record,
    source_record,
    image_path,
    scan_source,
    save_state,
    require_auth,
    require_reviewer,
)


@app.post("/api/datasets", dependencies=[Depends(require_admin)])
def add_dataset(body: SourceInput):
    root = store.validate_root(body.root)
    if not root.is_dir() or not body.name.strip():
        raise HTTPException(422, "名称或目录无效")
    cases_path = root / "cases.json"
    if not cases_path.is_file():
        raise HTTPException(422, "目录中缺少 cases.json")
    index = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    if not index:
        raise HTTPException(422, "数据集没有病例")
    seen = set()
    for entry in index:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts or str(relative) in seen:
            raise HTTPException(422, "病例路径无效或重复")
        case_path = safe_resolve(root / relative, must_exist=True)
        if not case_path.is_relative_to(root) or not (case_path / "case.json").is_file():
            raise HTTPException(422, "病例路径或元数据无效")
        entry["case_id"]
        entry["category"]
        seen.add(str(relative))
    item = {"id": uuid.uuid4().hex, "name": body.name.strip(), "root": str(root)}
    store.add_dataset(item)
    _sync_datasets_view()
    return {**item, "origin": "runtime", "available": True, "error": None, "count": len(index)}


@app.post("/api/folder-datasets", dependencies=[Depends(require_admin)])
def add_folder_dataset(body: FolderDatasetInput):
    root = store.validate_root(body.root)
    pattern = Path(body.case_pattern)
    reference_file = Path(body.reference_file)
    if pattern.is_absolute() or ".." in pattern.parts or reference_file.name != body.reference_file:
        raise HTTPException(422, "目录规则或参考文件名称无效")
    if not body.name.strip() or not body.reference_file.endswith((".nii", ".nii.gz")):
        raise HTTPException(422, "名称或参考文件格式无效")
    paths = [
        path
        for path in root.glob(body.case_pattern)
        if path.is_dir() and path.resolve().is_relative_to(root) and (path / body.reference_file).is_file()
    ]
    if not paths:
        raise HTTPException(422, "没有找到包含参考影像的病例目录")
    for path in paths:
        image = nib.load(path / body.reference_file)
        if image.ndim != 3 or not np.isfinite(image.affine).all():
            raise HTTPException(422, "参考影像必须是空间信息有效的三维 NIfTI")
    item = {"id": uuid.uuid4().hex, **body.model_dump(), "name": body.name.strip(), "root": str(root)}
    store.add_dataset(item)
    _sync_datasets_view()
    return {**item, "origin": "runtime", "available": True, "error": None, "count": len(paths)}


@app.delete("/api/datasets/{dataset}", dependencies=[Depends(require_admin)])
def remove_dataset(dataset: str):
    result = store.remove_dataset(dataset)
    _sync_datasets_view()
    catalog.cache_clear()
    metadata.cache_clear()
    reference.cache_clear()
    volume_cache.clear()
    return result


@app.post("/api/datasets/{dataset}/refresh", dependencies=[Depends(require_admin)])
def refresh_dataset(dataset: str):
    dataset_record(dataset)
    catalog.cache_clear()
    metadata.cache_clear()
    reference.cache_clear()
    volume_cache.clear()
    return {"count": len(catalog(dataset))}


DIST = PROJECT / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
