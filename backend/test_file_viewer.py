import unittest
import nibabel as nib
import numpy as np
from fastapi.testclient import TestClient
from backend.app import app, catalog, image_path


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
        plane = np.frombuffer(response.content, dtype="<f4").reshape(int(response.headers["X-Height"]), int(response.headers["X-Width"]))
        np.testing.assert_array_equal(plane, np.asarray(image.dataobj, dtype=np.float32)[:, :, index].T[::-1, :])
        self.assertEqual(client.get("/api/files/browse", params={"path": "/"}).status_code, 403)
        self.assertEqual(client.get("/api/files/slice", params={"path": path, "index": info["shape"][2]}).status_code, 422)


    def test_authorized_roots(self):
        client = TestClient(app)
        roots = client.get("/api/files/roots")
        self.assertEqual(roots.status_code, 200)
        self.assertEqual(set(roots.json()), {"/DATA2024/cgc", "/DATA_Inter/cgc"})
        for path in roots.json():
            self.assertEqual(client.get("/api/files/browse", params={"path": path}).status_code, 200)
        for path in ("/DATA2024", "/DATA_Inter"):
            self.assertEqual(client.get("/api/files/browse", params={"path": path}).status_code, 403)



if __name__ == "__main__":
    unittest.main()
