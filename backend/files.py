import numpy as np
import nibabel as nib
from pathlib import Path
from fastapi import HTTPException, Query, Response


def register_file_routes(app, roots):
    allowed = [Path(root).expanduser().resolve(strict=True) for root in roots]

    def checked_path(value, directory=False):
        path = Path(value).expanduser().resolve(strict=True)
        if not any(path.is_relative_to(root) for root in allowed):
            raise HTTPException(403, "路径不在允许访问的目录中")
        if directory and not path.is_dir():
            raise HTTPException(422, "路径不是文件夹")
        if not directory and (not path.is_file() or not path.name.endswith((".nii", ".nii.gz"))):
            raise HTTPException(422, "路径不是 NIfTI 文件")
        return path

    def image_data(path):
        image = nib.load(checked_path(path))
        if image.ndim not in (3, 4) or not np.isfinite(image.affine).all():
            raise HTTPException(422, "影像维度或空间信息无效")
        canonical = nib.as_closest_canonical(image)
        return image, canonical

    @app.get("/api/files/roots")
    def file_roots():
        return [str(root) for root in allowed]

    @app.get("/api/files/browse")
    def browse(path: str):
        root = checked_path(path, directory=True)
        entries = []
        for entry in sorted(root.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
            resolved = entry.resolve(strict=True)
            if not any(resolved.is_relative_to(base) for base in allowed):
                continue
            if entry.is_dir():
                entries.append({"name": entry.name, "path": str(resolved), "directory": True})
            elif entry.is_file() and entry.name.endswith((".nii", ".nii.gz")):
                entries.append({"name": entry.name, "path": str(resolved), "directory": False})
        return entries

    @app.get("/api/files/info")
    def file_info(path: str):
        image, canonical = image_data(path)
        return {"path": str(checked_path(path)), "shape": canonical.shape[:3],
                "spacing": nib.affines.voxel_sizes(canonical.affine).tolist(),
                "affine": canonical.affine.tolist(), "original_shape": image.shape,
                "modalities": [{"name": Path(path).name, "channels": image.shape[3] if image.ndim == 4 else 1, "bvalues": []}]}

    @app.get("/api/files/slice")
    def file_slice(path: str, axis: str = "axial", index: int = Query(ge=0), channel: int = Query(default=0, ge=0)):
        image, canonical = image_data(path)
        axis_number = {"axial": 2, "coronal": 1, "sagittal": 0}.get(axis)
        if axis_number is None:
            raise HTTPException(422, "观察方向无效")
        channels = image.shape[3] if image.ndim == 4 else 1
        if channel >= channels or index >= canonical.shape[axis_number]:
            raise HTTPException(422, "切片或通道索引超出范围")
        data = np.asarray(canonical.dataobj[..., channel] if canonical.ndim == 4 else canonical.dataobj, dtype=np.float32)
        values = data[np.isfinite(data) & (data != 0)]
        lower, upper = np.percentile(values, (1, 99)) if values.size else (0.0, 1.0)
        if upper <= lower:
            lower, upper = float(lower) - 0.5, float(upper) + 0.5
        output = np.ascontiguousarray(np.take(data, index, axis=axis_number).T[::-1, :], dtype="<f4")
        return Response(output.tobytes(), media_type="application/octet-stream", headers={
            "X-Width": str(output.shape[1]), "X-Height": str(output.shape[0]),
            "X-Window-Min": str(lower), "X-Window-Max": str(upper), "Cache-Control": "no-store"})
