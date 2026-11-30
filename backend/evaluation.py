from pathlib import Path

import nibabel as nib
import numpy as np
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from backend.config_store import safe_resolve


class ReviewInput(BaseModel):
    score: int | None = Field(default=None, ge=1, le=5)
    note: str = ""


def register_evaluation_routes(
    app,
    task_record,
    source_record,
    image_path,
    scan_source,
    save_state,
    require_auth,
    require_reviewer,
):
    @app.get("/api/tasks/{task}/cases/{case}/reviews", dependencies=[Depends(require_auth)])
    def reviews(task: str, case: str):
        return task_record(task).get("reviews", {}).get(case, {})

    @app.put("/api/tasks/{task}/cases/{case}/reviews/{source}", dependencies=[Depends(require_reviewer)])
    def save_review(task: str, case: str, source: str, body: ReviewInput):
        item = task_record(task)
        if source not in item["sources"] or case not in item["matches"]:
            raise HTTPException(404, "病例或方法不存在")
        review = body.model_dump()
        item.setdefault("reviews", {}).setdefault(case, {})[source] = review
        save_state()
        return review

    @app.get("/api/tasks/{task}/cases/{case}/metrics", dependencies=[Depends(require_auth)])
    def metrics(task: str, case: str, modality: str, mask: str = ""):
        item = task_record(task)
        if modality not in ("CBF", "CBV"):
            raise HTTPException(422, "参数无效")
        reference = nib.load(image_path(item["dataset"], case, modality))
        if reference.ndim != 3:
            raise HTTPException(422, "参考图像必须为三维")
        expected = np.asarray(reference.dataobj, dtype=np.float32)
        include = np.isfinite(expected)
        if mask:
            mask_image = nib.load(image_path(item["dataset"], case, mask))
            if (
                mask_image.ndim != 3
                or mask_image.shape != reference.shape
                or not np.allclose(mask_image.affine, reference.affine, atol=1e-4)
            ):
                raise HTTPException(422, "掩膜与参考图像的空间网格不同")
            mask_values = np.asarray(mask_image.dataobj)
            include &= np.isfinite(mask_values) & (mask_values != 0)
        results = []
        for source in item["sources"]:
            match = item["matches"].get(case, {}).get(source)
            entries = {entry["key"]: entry for entry in scan_source(source)}
            if match not in entries:
                results.append({"source": source, "status": "病例尚未对应"})
                continue
            if f"syn_{modality}.nii.gz" not in entries[match]["files"]:
                results.append({"source": source, "status": "结果文件缺失"})
                continue
            root = safe_resolve(source_record(source)["root"], must_exist=True)
            path = safe_resolve(root / match / f"syn_{modality}.nii.gz", must_exist=True)
            if not path.is_relative_to(root):
                raise HTTPException(400, "影像路径无效")
            image = nib.load(path)
            if (
                image.ndim != 3
                or image.shape != reference.shape
                or not np.allclose(image.affine, reference.affine, atol=1e-4)
            ):
                results.append({"source": source, "status": "空间网格不同"})
                continue
            prediction = np.asarray(image.dataobj, dtype=np.float32)
            valid = include & np.isfinite(prediction)
            count = int(np.count_nonzero(valid))
            if not count:
                results.append({"source": source, "status": "没有有效体素"})
                continue
            difference = prediction[valid].astype(np.float64) - expected[valid].astype(np.float64)
            results.append({
                "source": source,
                "status": "完成",
                "count": count,
                "mae": float(np.mean(np.abs(difference))),
                "rmse": float(np.sqrt(np.mean(difference ** 2))),
            })
        return {"modality": modality, "mask": mask, "results": results}
