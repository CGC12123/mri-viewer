import copy
import json
import os
import sys
import threading
import uuid
from pathlib import Path

from fastapi import HTTPException

PROJECT = Path(__file__).resolve().parents[1]


def resolve_config_path() -> Path:
    return Path(os.environ.get("MRI_VIEWER_CONFIG", PROJECT / "config.json")).expanduser().resolve()


def resolve_state_path() -> Path:
    return Path(os.environ.get("MRI_VIEWER_STATE", PROJECT / ".run" / "viewer-state.json")).expanduser().resolve()


def safe_resolve(path_str: str | Path, must_exist: bool = True) -> Path:
    try:
        return Path(path_str).expanduser().resolve(strict=must_exist)
    except (FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(404, "路径不存在或无法访问") from exc


def _default_state() -> dict:
    return {
        "schema_version": 2,
        "datasets": [],
        "hidden_config_datasets": [],
        "sources": [],
        "source_overrides": {},
        "hidden_config_sources": [],
        "tasks": [],
    }


class ConfigStore:
    def __init__(self, config_path: Path | None = None, state_path: Path | None = None):
        self.lock = threading.RLock()
        self.config_path = (config_path or resolve_config_path()).resolve()
        self.state_path = (state_path or resolve_state_path()).resolve()
        self.config: dict = {}
        self.state: dict = _default_state()
        self.reload()

    def reload(self):
        with self.lock:
            self.config = json.loads(self.config_path.read_text(encoding="utf-8"))
            cfg_datasets = self.config.get("datasets", [])
            if len({item["id"] for item in cfg_datasets}) != len(cfg_datasets):
                raise ValueError("数据集 ID 重复")
            cfg_sources = self.config.get("inference_sources", [])
            if len({item["id"] for item in cfg_sources}) != len(cfg_sources):
                raise ValueError("推理源 ID 重复")

            if self.state_path.exists():
                raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                self.state = self._migrate_if_needed(raw)
            else:
                self.state = _default_state()

    def _migrate_if_needed(self, raw: dict) -> dict:
        if raw.get("schema_version", 1) >= 2:
            state = _default_state()
            state.update(raw)
            return state

        cfg_sources = {item["id"]: item for item in self.config.get("inference_sources", [])}
        cfg_dataset_ids = {item["id"] for item in self.config.get("datasets", [])}

        legacy_sources = raw.get("sources", [])
        legacy_by_id = {item["id"]: item for item in legacy_sources if isinstance(item, dict) and "id" in item}

        runtime_sources = []
        overrides = dict(raw.get("source_overrides", {}))
        hidden_sources = list(raw.get("hidden_config_sources", []))

        for item in legacy_sources:
            sid = item.get("id")
            if sid in cfg_sources:
                base = cfg_sources[sid]
                diff = {}
                if item.get("name") != base.get("name"):
                    diff["name"] = item.get("name")
                if item.get("root") != base.get("root"):
                    diff["root"] = item.get("root")
                if diff:
                    overrides[sid] = diff
            else:
                runtime_sources.append(item)

        for cid in cfg_sources:
            if cid not in legacy_by_id and cid not in hidden_sources:
                hidden_sources.append(cid)

        seen_datasets = set(cfg_dataset_ids)
        runtime_datasets = []
        for ds in raw.get("datasets", []):
            did = ds.get("id")
            if did and did not in seen_datasets:
                seen_datasets.add(did)
                runtime_datasets.append(ds)

        migrated = {
            "schema_version": 2,
            "datasets": runtime_datasets,
            "hidden_config_datasets": list(raw.get("hidden_config_datasets", [])),
            "sources": runtime_sources,
            "source_overrides": overrides,
            "hidden_config_sources": hidden_sources,
            "tasks": list(raw.get("tasks", [])),
        }
        self.state = migrated
        self.save_state()
        return migrated

    def save_state(self):
        with self.lock:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.state_path.parent / f".{self.state_path.name}.{uuid.uuid4().hex}.tmp"
            payload = json.dumps(self.state, ensure_ascii=False, indent=2)
            with open(tmp_path, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            tmp_path.replace(self.state_path)

    def get_browse_roots(self) -> list[Path]:
        roots = []
        for base in self.config.get("browse_roots", []):
            resolved = Path(base).expanduser().resolve(strict=False)
            if resolved.is_dir():
                roots.append(resolved)
            else:
                print(f"[mri-viewer] warning: browse_root unavailable: {base}", file=sys.stderr)
        return roots

    def validate_root(self, root: str | Path) -> Path:
        resolved = safe_resolve(root, must_exist=True)
        roots = self.get_browse_roots()
        if not any(resolved.is_relative_to(base) for base in roots):
            raise HTTPException(403, "目录不在允许访问的范围中")
        return resolved

    def _check_dir_availability(self, root_str: str) -> tuple[Path, bool, str | None]:
        resolved = Path(root_str).expanduser().resolve(strict=False)
        if not resolved.exists() or not resolved.is_dir():
            return resolved, False, "目录不存在"
        roots = self.get_browse_roots()
        if roots and not any(resolved.is_relative_to(base) for base in roots):
            return resolved, False, "目录不在允许访问的范围中"
        return resolved, True, None

    def list_datasets(self) -> list[dict]:
        with self.lock:
            hidden = set(self.state.get("hidden_config_datasets", []))
            items = []
            for base in self.config.get("datasets", []):
                if base["id"] in hidden:
                    continue
                resolved, available, error = self._check_dir_availability(base["root"])
                items.append({
                    **base,
                    "root": resolved,
                    "root_str": str(resolved),
                    "origin": "config",
                    "available": available,
                    "error": error,
                })
            for rt in self.state.get("datasets", []):
                resolved, available, error = self._check_dir_availability(rt["root"])
                items.append({
                    **rt,
                    "root": resolved,
                    "root_str": str(resolved),
                    "origin": "runtime",
                    "available": available,
                    "error": error,
                })
            return items

    def get_dataset(self, dataset_id: str, require_available: bool = True) -> dict:
        for item in self.list_datasets():
            if item["id"] == dataset_id:
                if require_available and not item["available"]:
                    reason = item.get("error") or item.get("root_str")
                    raise HTTPException(422, f"数据集不可用: {reason}")
                return item
        raise HTTPException(404, "数据集不存在")

    def add_dataset(self, item: dict) -> dict:
        with self.lock:
            self.state.setdefault("datasets", []).append(item)
            self.save_state()
        return item

    def remove_dataset(self, dataset_id: str) -> dict:
        with self.lock:
            cfg_ids = {item["id"] for item in self.config.get("datasets", [])}
            if dataset_id in cfg_ids:
                hidden = self.state.setdefault("hidden_config_datasets", [])
                if dataset_id in hidden:
                    raise HTTPException(404, "数据集不存在")
                hidden.append(dataset_id)
                self.save_state()
                return {"id": dataset_id}
            datasets = self.state.get("datasets", [])
            target = next((d for d in datasets if d["id"] == dataset_id), None)
            if target is None:
                raise HTTPException(404, "数据集不存在")
            datasets.remove(target)
            self.save_state()
            return {"id": dataset_id}

    def list_sources(self) -> list[dict]:
        with self.lock:
            hidden = set(self.state.get("hidden_config_sources", []))
            overrides = self.state.get("source_overrides", {})
            items = []
            for base in self.config.get("inference_sources", []):
                if base["id"] in hidden:
                    continue
                merged = {**base, **overrides.get(base["id"], {})}
                resolved, available, error = self._check_dir_availability(merged["root"])
                items.append({
                    "id": merged["id"],
                    "name": merged["name"],
                    "root": str(resolved),
                    "origin": "config",
                    "available": available,
                    "error": error,
                })
            for rt in self.state.get("sources", []):
                resolved, available, error = self._check_dir_availability(rt["root"])
                items.append({
                    "id": rt["id"],
                    "name": rt["name"],
                    "root": str(resolved),
                    "origin": "runtime",
                    "available": available,
                    "error": error,
                })
            return items

    def get_source(self, source_id: str, require_available: bool = True) -> dict:
        for item in self.list_sources():
            if item["id"] == source_id:
                if require_available:
                    self.validate_root(item["root"])
                return item
        raise HTTPException(404, "推理结果目录不存在")

    def add_source(self, name: str, root: Path) -> dict:
        item = {"id": uuid.uuid4().hex, "name": name.strip(), "root": str(root)}
        with self.lock:
            self.state.setdefault("sources", []).append(item)
            self.save_state()
        return {**item, "origin": "runtime", "available": True, "error": None}

    def update_source(self, source_id: str, name: str, root: Path) -> dict:
        clean_name = name.strip()
        root_str = str(root)
        with self.lock:
            cfg_base = next((s for s in self.config.get("inference_sources", []) if s["id"] == source_id), None)
            if cfg_base is not None:
                if source_id in self.state.get("hidden_config_sources", []):
                    raise HTTPException(404, "推理结果目录不存在")
                overrides = self.state.setdefault("source_overrides", {})
                diff = {}
                if clean_name != cfg_base["name"]:
                    diff["name"] = clean_name
                if root_str != str(Path(cfg_base["root"]).expanduser().resolve(strict=False)):
                    diff["root"] = root_str
                if diff:
                    overrides[source_id] = diff
                else:
                    overrides.pop(source_id, None)
                self.save_state()
                return {"id": source_id, "name": clean_name, "root": root_str, "origin": "config", "available": True, "error": None}

            for rt in self.state.get("sources", []):
                if rt["id"] == source_id:
                    rt["name"] = clean_name
                    rt["root"] = root_str
                    self.save_state()
                    return {"id": source_id, "name": clean_name, "root": root_str, "origin": "runtime", "available": True, "error": None}
            raise HTTPException(404, "推理结果目录不存在")

    def remove_source(self, source_id: str) -> dict:
        with self.lock:
            cfg_base = next((s for s in self.config.get("inference_sources", []) if s["id"] == source_id), None)
            if cfg_base is not None:
                hidden = self.state.setdefault("hidden_config_sources", [])
                if source_id in hidden:
                    raise HTTPException(404, "推理结果目录不存在")
                hidden.append(source_id)
                self.state.get("source_overrides", {}).pop(source_id, None)
            else:
                sources = self.state.get("sources", [])
                target = next((s for s in sources if s["id"] == source_id), None)
                if target is None:
                    raise HTTPException(404, "推理结果目录不存在")
                sources.remove(target)

            for task in self.state.get("tasks", []):
                task["sources"] = [value for value in task.get("sources", []) if value != source_id]
                for matches in task.get("matches", {}).values():
                    matches.pop(source_id, None)
                for reviews in task.get("reviews", {}).values():
                    reviews.pop(source_id, None)
            self.save_state()
            return {"id": source_id}

    def list_tasks(self) -> list[dict]:
        with self.lock:
            return copy.deepcopy(self.state.get("tasks", []))

    def get_task(self, task_id: str) -> dict:
        with self.lock:
            for item in self.state.get("tasks", []):
                if item["id"] == task_id:
                    return item
            raise HTTPException(404, "评估任务不存在")

    def add_task(self, payload: dict) -> dict:
        item = {"id": uuid.uuid4().hex, **payload}
        with self.lock:
            self.state.setdefault("tasks", []).append(item)
            self.save_state()
        return item

    def update_task(self, task_id: str, payload: dict) -> dict:
        with self.lock:
            item = self.get_task(task_id)
            item.update(payload)
            self.save_state()
            return item


store = ConfigStore()
