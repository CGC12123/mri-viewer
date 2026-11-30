import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import nibabel as nib
import numpy as np


@dataclass(frozen=True)
class CachedVolume:
    data: np.ndarray
    window_bounds: tuple[float, float]
    data_range: tuple[float, float]
    shape: tuple[int, ...]
    affine: np.ndarray
    nbytes: int


def _compute_bounds(data: np.ndarray) -> tuple[tuple[float, float], tuple[float, float]]:
    finite_mask = np.isfinite(data)
    if not np.any(finite_mask):
        return (0.0, 1.0), (0.0, 1.0)
    finite_vals = data[finite_mask]
    data_min = float(np.min(finite_vals))
    data_max = float(np.max(finite_vals))
    if data_max <= data_min:
        data_max = data_min + 1.0

    nonzero = finite_vals[finite_vals != 0]
    if not nonzero.size:
        window = (0.0, 1.0)
    else:
        lower, upper = np.percentile(nonzero, (1, 99))
        if upper <= lower:
            lower, upper = float(lower) - 0.5, float(upper) + 0.5
        window = (float(lower), float(upper))
    return window, (data_min, data_max)


class VolumeCache:
    def __init__(self, max_entries: int = 48, max_bytes: int = 512 * 1024 * 1024):
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._entries: OrderedDict[tuple, CachedVolume] = OrderedDict()
        self._total_bytes = 0
        self.hits = 0
        self.misses = 0

    def clear(self):
        with self._lock:
            self._entries.clear()
            self._total_bytes = 0

    def get_or_load(
        self,
        path: Path,
        orientation: np.ndarray | None = None,
        channel: int = 0,
    ) -> CachedVolume:
        resolved = path.resolve(strict=True)
        st = resolved.stat()
        ornt_key = (
            tuple(int(x) for x in orientation.flatten())
            if orientation is not None
            else "canonical"
        )
        key = (str(resolved), st.st_mtime_ns, st.st_size, ornt_key, int(channel))

        with self._lock:
            cached = self._entries.get(key)
            if cached is not None:
                self._entries.move_to_end(key)
                self.hits += 1
                return cached

        image = nib.load(resolved)
        if orientation is None:
            canonical = nib.as_closest_canonical(image)
            raw = canonical.dataobj[..., channel] if canonical.ndim == 4 else canonical.dataobj
            data = np.asarray(raw, dtype=np.float32)
            out_shape = canonical.shape[:3]
            out_affine = canonical.affine
        else:
            raw = image.dataobj[..., channel] if image.ndim == 4 else image.dataobj
            data = np.asarray(raw, dtype=np.float32)
            data = nib.orientations.apply_orientation(data, orientation)
            out_shape = data.shape[:3]
            out_affine = image.affine @ nib.orientations.inv_ornt_aff(orientation, image.shape[:3])

        data = np.ascontiguousarray(data, dtype=np.float32)
        data.setflags(write=False)
        window_bounds, data_range = _compute_bounds(data)
        entry = CachedVolume(
            data=data,
            window_bounds=window_bounds,
            data_range=data_range,
            shape=out_shape,
            affine=out_affine,
            nbytes=int(data.nbytes),
        )

        with self._lock:
            self.misses += 1
            if key in self._entries:
                self._entries.move_to_end(key)
                return self._entries[key]
            self._entries[key] = entry
            self._total_bytes += entry.nbytes
            while (len(self._entries) > self.max_entries or self._total_bytes > self.max_bytes) and len(self._entries) > 1:
                _, evicted = self._entries.popitem(last=False)
                self._total_bytes -= evicted.nbytes
        return entry


class ScanCache:
    def __init__(self, ttl_seconds: float = 15.0):
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._entries: dict[str, tuple[str, int, float, list[dict]]] = {}

    def invalidate(self, source_id: str | None = None):
        with self._lock:
            if source_id is None:
                self._entries.clear()
            else:
                self._entries.pop(source_id, None)

    def get_or_scan(self, source_id: str, root: Path, scanner, force_refresh: bool = False) -> list[dict]:
        resolved = root.resolve(strict=True)
        mtime_ns = resolved.stat().st_mtime_ns
        now = time.monotonic()
        if not force_refresh:
            with self._lock:
                cached = self._entries.get(source_id)
                if cached is not None:
                    c_root, c_mtime, c_ts, c_data = cached
                    if c_root == str(resolved) and c_mtime == mtime_ns and (now - c_ts) < self.ttl_seconds:
                        return c_data
        result = scanner(resolved)
        with self._lock:
            self._entries[source_id] = (str(resolved), mtime_ns, time.monotonic(), result)
        return result


volume_cache = VolumeCache()
scan_cache = ScanCache()
