import hashlib
import unittest

import nibabel as nib
import numpy as np
from fastapi.testclient import TestClient

from backend.app import DATASETS, app, image_path


class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_catalogs_and_real_slices(self):
        datasets = self.client.get("/api/datasets").json()
        self.assertEqual({item["id"] for item in datasets}, {"curated", "processed"})
        for dataset in datasets:
            with self.subTest(dataset=dataset["id"]):
                root = DATASETS[dataset["id"]]["root"]
                before = hashlib.sha256((root / "cases.json").read_bytes()).hexdigest()
                response = self.client.get(f"/api/datasets/{dataset['id']}/cases")
                self.assertEqual(response.status_code, 200)
                cases = response.json()
                self.assertEqual(len(cases), dataset["count"])
                self.assertGreater(len(cases), 0)
                case = cases[0]["key"]
                base = f"/api/datasets/{dataset['id']}/cases/{case}"
                info_response = self.client.get(base)
                self.assertEqual(info_response.status_code, 200)
                info = info_response.json()
                for modality in ("T1W", "T1c", "T2W", "T2FLAIR", "CBV", "CBF"):
                    index = info["shape"][2] // 2
                    response = self.client.get(base + "/slice", params={"modality": modality, "index": index})
                    self.assertEqual(response.status_code, 200, response.text[:200] if response.status_code != 200 else "")
                    plane = np.frombuffer(response.content, dtype="<f4").reshape(
                        int(response.headers["X-Height"]), int(response.headers["X-Width"]))
                    canonical = nib.as_closest_canonical(nib.load(image_path(dataset["id"], case, modality)))
                    expected = canonical.get_fdata(dtype=np.float32)[:, :, index].T[::-1, :]
                    np.testing.assert_array_equal(plane, expected)
                    self.assertGreater(float(response.headers["X-Window-Max"]), float(response.headers["X-Window-Min"]))
                data = nib.as_closest_canonical(nib.load(image_path(dataset["id"], case, "T2W"))).get_fdata(dtype=np.float32)
                for axis, dimension in (("coronal", 1), ("sagittal", 0)):
                    index = info["shape"][dimension] // 2
                    response = self.client.get(base + "/slice", params={"modality": "T2W", "axis": axis, "index": index})
                    self.assertEqual(response.status_code, 200)
                    actual = np.frombuffer(response.content, dtype="<f4").reshape(
                        int(response.headers["X-Height"]), int(response.headers["X-Width"]))
                    np.testing.assert_array_equal(actual, np.take(data, index, axis=dimension).T[::-1, :])
                ivim = next(item for item in info["modalities"] if item["name"] == "IVIM")
                self.assertEqual(len(ivim["bvalues"]), ivim["channels"])
                image = nib.load(image_path(dataset["id"], case, "IVIM"))
                orientation = nib.orientations.ornt_transform(
                    nib.orientations.io_orientation(image.affine), nib.orientations.axcodes2ornt(("R", "A", "S")))
                for channel in (0, ivim["channels"] - 1):
                    index = info["shape"][2] // 2
                    response = self.client.get(base + "/slice", params={"modality": "IVIM", "index": index, "channel": channel})
                    self.assertEqual(response.status_code, 200)
                    expected = nib.orientations.apply_orientation(np.asarray(image.dataobj[..., channel], dtype=np.float32), orientation)[:, :, index].T[::-1, :]
                    np.testing.assert_array_equal(np.frombuffer(response.content, dtype="<f4").reshape(expected.shape), expected)
                for params in ({"modality": "T2W", "index": 999999}, {"modality": "IVIM", "index": 0, "channel": 999}, {"modality": "T2W", "index": -1}, {"modality": "T2W", "index": 0, "axis": "invalid"}):
                    self.assertEqual(self.client.get(base + "/slice", params=params).status_code, 422)
                self.assertEqual(self.client.get(base + "/slice", params={"modality": "unknown", "index": 0}).status_code, 404)
                self.assertEqual(hashlib.sha256((root / "cases.json").read_bytes()).hexdigest(), before)

    def test_unknown_sources_are_rejected(self):
        self.assertEqual(self.client.get("/api/datasets/not-configured/cases").status_code, 404)
        self.assertEqual(self.client.get("/api/datasets/curated/cases/not-a-case").status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
