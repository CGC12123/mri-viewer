import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import nibabel as nib
import numpy as np
from fastapi.testclient import TestClient

from backend.app import app, catalog, image_path
from backend.config_store import store


class FileViewerTests(unittest.TestCase):
    def test_real_nifti(self):
        client = TestClient(app)
        case = next(iter(catalog("curated")))
        path = str(image_path("curated", case, "T2W"))
        info_response = client.get("/api/files/info", params={"path": path})
        self.assertEqual(info_response.status_code, 200, info_response.text)
        info = info_response.json()
        image = nib.as_closest_canonical(nib.load(path))
        self.assertEqual(info["shape"], list(image.shape[:3]))
        index = info["shape"][2] // 2
        response = client.get("/api/files/slice", params={"path": path, "index": index})
        self.assertEqual(response.status_code, 200, response.text if response.status_code != 200 else "")
        self.assertIn("X-Data-Min", response.headers)
        self.assertIn("X-Data-Max", response.headers)
        plane = np.frombuffer(response.content, dtype="<f4").reshape(
            int(response.headers["X-Height"]), int(response.headers["X-Width"])
        )
        np.testing.assert_array_equal(plane, np.asarray(image.dataobj, dtype=np.float32)[:, :, index].T[::-1, :])
        self.assertEqual(client.get("/api/files/browse", params={"path": "/"}).status_code, 403)
        self.assertEqual(client.get("/api/files/slice", params={"path": path, "index": info["shape"][2]}).status_code, 422)

    def test_authorized_roots(self):
        client = TestClient(app)
        roots = client.get("/api/files/roots")
        self.assertEqual(roots.status_code, 200)
        allowed = [p for p in store.get_browse_roots()]
        self.assertEqual(set(roots.json()), {str(p) for p in allowed})
        for path in roots.json():
            self.assertEqual(client.get("/api/files/browse", params={"path": path}).status_code, 200)

        blocked_paths = {"/"}
        for root in allowed:
            for ancestor in (root.parent, root.parent.parent):
                if ancestor.exists() and not any(ancestor.is_relative_to(base) for base in allowed):
                    blocked_paths.add(str(ancestor))
        for blocked in sorted(blocked_paths):
            self.assertEqual(client.get("/api/files/browse", params={"path": blocked}).status_code, 403)

    def test_broken_symlink_in_browse_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid_dir = root / "valid_subdir"
            valid_dir.mkdir()
            os.symlink(root / "nonexistent_target", root / "broken_link")
            with patch.dict(store.config, {"browse_roots": [str(root)]}):
                client = TestClient(app)
                res = client.get("/api/files/browse", params={"path": str(root)})
                self.assertEqual(res.status_code, 200, res.text)
                names = [entry["name"] for entry in res.json()]
                self.assertIn("valid_subdir", names)
                self.assertNotIn("broken_link", names)


if __name__ == "__main__":
    unittest.main()
