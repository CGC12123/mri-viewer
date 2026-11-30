import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.auth import AuthManager, hash_password, make_dependencies, verify_password
from backend.config_store import ConfigStore
from backend.nifti_cache import ScanCache, volume_cache
from backend.app import app, store as app_store


class AuthTests(unittest.TestCase):
    def _build_app(self, auth_cfg: dict, tmpdir: Path):
        cfg = {"auth": auth_cfg}
        mgr = AuthManager(lambda: cfg, tmpdir)
        req_auth, req_rev, req_admin = make_dependencies(mgr)
        test_app = FastAPI()
        test_app.include_router(mgr.make_router())

        @test_app.get("/api/read", dependencies=[Depends(req_auth)])
        def read_ep():
            return {"ok": True}

        @test_app.put("/api/review", dependencies=[Depends(req_rev)])
        def review_ep():
            return {"ok": True}

        @test_app.post("/api/admin", dependencies=[Depends(req_admin)])
        def admin_ep():
            return {"ok": True}

        return mgr, test_app

    def test_password_hashing(self):
        hashed = hash_password("secret-123")
        self.assertTrue(hashed.startswith("scrypt$"))
        self.assertTrue(verify_password("secret-123", hashed))
        self.assertFalse(verify_password("wrong", hashed))

    def test_remote_auth_safety_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr, _ = self._build_app({"mode": "none", "allow_unauthenticated_remote": False}, Path(tmp))
            mgr.check_remote_auth_safety("127.0.0.1")
            with self.assertRaises(RuntimeError):
                mgr.check_remote_auth_safety("0.0.0.0")

            mgr_pw, _ = self._build_app({"mode": "password", "password_hash": hash_password("abc")}, Path(tmp))
            mgr_pw.check_remote_auth_safety("0.0.0.0")

    def test_password_mode_login_logout_and_rate_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, test_app = self._build_app(
                {"mode": "password", "password_hash": hash_password("lab-pass")},
                Path(tmp),
            )
            client = TestClient(test_app)
            self.assertEqual(client.get("/api/read").status_code, 401)
            status = client.get("/api/auth/status").json()
            self.assertEqual(status["mode"], "password")
            self.assertFalse(status["authenticated"])

            self.assertEqual(client.post("/api/auth/login", json={"password": "wrong"}).status_code, 401)
            ok = client.post("/api/auth/login", json={"password": "lab-pass"})
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(client.get("/api/read").status_code, 200)
            self.assertEqual(client.post("/api/admin").status_code, 200)

            client.post("/api/auth/logout")
            self.assertEqual(client.get("/api/read").status_code, 401)

            for _ in range(10):
                res = client.post("/api/auth/login", json={"password": "bad"})
                self.assertEqual(res.status_code, 401)
            self.assertEqual(client.post("/api/auth/login", json={"password": "bad"}).status_code, 429)

    def test_users_mode_rbac(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, test_app = self._build_app(
                {
                    "mode": "users",
                    "users": [
                        {"username": "alice", "password_hash": hash_password("p1"), "role": "admin"},
                        {"username": "bob", "password_hash": hash_password("p2"), "role": "reviewer"},
                        {"username": "carol", "password_hash": hash_password("p3"), "role": "viewer"},
                    ],
                },
                Path(tmp),
            )
            client = TestClient(test_app)
            self.assertEqual(client.post("/api/auth/login", json={"username": "carol", "password": "p3"}).status_code, 200)
            self.assertEqual(client.get("/api/read").status_code, 200)
            self.assertEqual(client.put("/api/review").status_code, 403)
            self.assertEqual(client.post("/api/admin").status_code, 403)

            self.assertEqual(client.post("/api/auth/login", json={"username": "bob", "password": "p2"}).status_code, 200)
            self.assertEqual(client.put("/api/review").status_code, 200)
            self.assertEqual(client.post("/api/admin").status_code, 403)

            self.assertEqual(client.post("/api/auth/login", json={"username": "alice", "password": "p1"}).status_code, 200)
            self.assertEqual(client.post("/api/admin").status_code, 200)


class ConfigStoreTests(unittest.TestCase):
    def test_v1_migration_and_two_layer_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ds_ok = root / "ds_ok"
            ds_ok.mkdir()
            src_a = root / "src_a"
            src_a.mkdir()
            src_rt = root / "src_rt"
            src_rt.mkdir()

            cfg_path = root / "config.json"
            state_path = root / "viewer-state.json"

            cfg_path.write_text(
                json.dumps({
                    "datasets": [
                        {"id": "ds1", "name": "DS1", "root": str(ds_ok)},
                        {"id": "ds_missing", "name": "Missing", "root": str(root / "nope")},
                    ],
                    "inference_sources": [
                        {"id": "src_a", "name": "ModelA", "root": str(src_a)},
                        {"id": "src_deleted", "name": "DeletedInV1", "root": str(src_a)},
                    ],
                    "browse_roots": [str(root)],
                }),
                encoding="utf-8",
            )
            # Legacy v1 state: renamed src_a, omitted src_deleted, added src_rt, kept task
            state_path.write_text(
                json.dumps({
                    "sources": [
                        {"id": "src_a", "name": "ModelA-Edited", "root": str(src_a)},
                        {"id": "src_rt", "name": "RuntimeModel", "root": str(src_rt)},
                    ],
                    "tasks": [{"id": "t1", "name": "Task1", "dataset": "ds1", "sources": ["src_a"], "matches": {}}],
                }),
                encoding="utf-8",
            )

            cs = ConfigStore(config_path=cfg_path, state_path=state_path)
            self.assertEqual(cs.state["schema_version"], 2)
            self.assertEqual(cs.state["hidden_config_sources"], ["src_deleted"])
            self.assertEqual(cs.state["source_overrides"], {"src_a": {"name": "ModelA-Edited"}})
            self.assertEqual([s["id"] for s in cs.list_sources()], ["src_a", "src_rt"])
            self.assertEqual(cs.list_sources()[0]["name"], "ModelA-Edited")

            # Missing dataset degrades gracefully instead of crashing startup
            datasets = {d["id"]: d for d in cs.list_datasets()}
            self.assertTrue(datasets["ds1"]["available"])
            self.assertFalse(datasets["ds_missing"]["available"])

            # Adding a new source to config.json immediately appears on reload
            cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg_data["inference_sources"].append({"id": "src_new", "name": "NewCfg", "root": str(src_a)})
            cfg_path.write_text(json.dumps(cfg_data), encoding="utf-8")
            cs.reload()
            self.assertIn("src_new", [s["id"] for s in cs.list_sources()])

            # Deleting a config source hides it persistently
            cs.remove_source("src_new")
            self.assertNotIn("src_new", [s["id"] for s in cs.list_sources()])
            self.assertIn("src_new", cs.state["hidden_config_sources"])

    def test_concurrent_save_state_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = root / "config.json"
            state_path = root / "viewer-state.json"
            cfg_path.write_text(json.dumps({"datasets": [], "browse_roots": [str(root)]}), encoding="utf-8")
            cs = ConfigStore(config_path=cfg_path, state_path=state_path)

            errors = []

            def worker(idx):
                try:
                    for j in range(10):
                        cs.add_task({"name": f"T-{idx}-{j}", "dataset": "d", "sources": [], "matches": {}})
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertFalse(errors)
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["tasks"]), 40)


class CacheTests(unittest.TestCase):
    def test_task_slice_and_scan_cache_hits(self):
        client = TestClient(app)
        tasks = client.get("/api/tasks").json()
        if not tasks:
            self.skipTest("no existing task in viewer-state")
        task = tasks[0]
        if not task.get("sources") or not task.get("matches"):
            self.skipTest("task has no sources or matches")
        source_id = task["sources"][0]
        case_key = next((k for k, m in task["matches"].items() if source_id in m), None)
        if not case_key:
            self.skipTest("no matched case for first source")

        volume_cache.clear()
        misses_before = volume_cache.misses
        hits_before = volume_cache.hits

        r1 = client.get(
            f"/api/tasks/{task['id']}/cases/{case_key}/slice",
            params={"source": source_id, "modality": "CBV", "axis": "axial", "index": 5},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertIn("X-Data-Min", r1.headers)
        self.assertNotEqual(r1.headers.get("Cache-Control"), "no-store")

        r2 = client.get(
            f"/api/tasks/{task['id']}/cases/{case_key}/slice",
            params={"source": source_id, "modality": "CBV", "axis": "axial", "index": 6},
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(volume_cache.misses, misses_before + 1)
        self.assertGreaterEqual(volume_cache.hits, hits_before + 1)

    def test_scan_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sc = ScanCache(ttl_seconds=60.0)
            calls = 0

            def scanner(p):
                nonlocal calls
                calls += 1
                return [{"key": "a/b"}]

            sc.get_or_scan("s1", root, scanner)
            sc.get_or_scan("s1", root, scanner)
            self.assertEqual(calls, 1)
            sc.get_or_scan("s1", root, scanner, force_refresh=True)
            self.assertEqual(calls, 2)


if __name__ == "__main__":
    unittest.main()
