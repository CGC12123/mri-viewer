from pathlib import Path

import nibabel as nib
import numpy as np
from fastapi import Depends, HTTPException, Query, Response

from backend.config_store import safe_resolve


def register_file_routes(app, roots_or_getter, volume_cache, require_admin):
    def allowed_roots() -> list[Path]:
        if callable(roots_or_getter):
            return roots_or_getter()
        return [Path(root).expanduser().resolve(strict=False) for root in roots_or_getter]

    def checked_path(value: str, directory: bool = False) -> Path:
        path = safe_resolve(value, must_exist=True)
        roots = allowed_roots()
        if not any(path.is_relative_to(root) for root in roots):
            raise HTTPException(403, "路径不在允许访问的目录中")
        if directory and not path.is_dir():
            raise HTTPException(422, "路径不是文件夹")
        if not directory and (not path.is_file() or not path.name.endswith((".nii", ".nii.gz"))):
            raise HTTPException(422, "路径不是 NIfTI 文件")
        return path

    def load_header(path: str):
        resolved = checked_path(path)
        image = nib.load(resolved)
        if image.ndim not in (3, 4) or not np.isfinite(image.affine).all():
            raise HTTPException(422, "影像维度或空间信息无效")
        return resolved, image

    @app.get("/api/files/roots", dependencies=[Depends(require_admin)])
    def file_roots():
        return [str(root) for root in allowed_roots()]

    @app.get("/api/files/browse", dependencies=[Depends(require_admin)])
    def browse(path: str):
        root = checked_path(path, directory=True)
        roots = allowed_roots()
        entries = []
        for entry in sorted(root.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
            try:
                resolved = entry.resolve(strict=True)
            except OSError:
                continue
            if not any(resolved.is_relative_to(base) for base in roots):
                continue
            if resolved.is_dir():
                entries.append({"name": entry.name, "path": str(resolved), "directory": True})
            elif resolved.is_file() and entry.name.endswith((".nii", ".nii.gz")):
                entries.append({"name": entry.name, "path": str(resolved), "directory": False})
        return entries

    @app.get("/api/files/info", dependencies=[Depends(require_admin)])
    def file_info(path: str):
        resolved, image = load_header(path)
        orientation = nib.orientations.ornt_transform(
            nib.orientations.io_orientation(image.affine),
            nib.orientations.axcodes2ornt(("R", "A", "S")),
        )
        canonical_affine = image.affine @ nib.orientations.inv_ornt_aff(orientation, image.shape[:3])
        order = np.argsort(orientation[:, 0].astype(int))
        shape = [int(image.shape[idx]) for idx in order]
        return {
            "path": str(resolved),
            "shape": shape,
            "spacing": nib.affines.voxel_sizes(canonical_affine).tolist(),
            "affine": canonical_affine.tolist(),
            "original_shape": list(image.shape),
            "modalities": [
                {
                    "name": resolved.name,
                    "channels": image.shape[3] if image.ndim == 4 else 1,
                    "bvalues": [],
                }
            ],
        }

    @app.get("/api/files/slice", dependencies=[Depends(require_admin)])
    def file_slice(
        path: str,
        axis: str = "axial",
        index: int = Query(ge=0),
        channel: int = Query(default=0, ge=0),
    ):
        resolved, image = load_header(path)
        axis_number = {"axial": 2, "coronal": 1, "sagittal": 0}.get(axis)
        if axis_number is None:
            raise HTTPException(422, "观察方向无效")
        channels = image.shape[3] if image.ndim == 4 else 1
        if channel >= channels:
            raise HTTPException(422, "切片或通道索引超出范围")

        vol = volume_cache.get_or_load(resolved, orientation=None, channel=channel)
        if index >= vol.data.shape[axis_number]:
            raise HTTPException(422, "切片或通道索引超出范围")

        output = np.ascontiguousarray(np.take(vol.data, index, axis=axis_number).T[::-1, :], dtype="<f4")
        return Response(
            output.tobytes(),
            media_type="application/octet-stream",
            headers={
                "X-Width": str(output.shape[1]),
                "X-Height": str(output.shape[0]),
                "X-Window-Min": str(vol.window_bounds[0]),
                "X-Window-Max": str(vol.window_bounds[1]),
                "X-Data-Min": str(vol.data_range[0]),
                "X-Data-Max": str(vol.data_range[1]),
                "Cache-Control": "private, max-age=300",
                "Vary": "Cookie",
            },
        )
