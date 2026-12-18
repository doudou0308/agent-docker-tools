"""Small offline tests for cache validation, archives and loopback checks."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import model


class ModelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for key, path in (("ROOT", self.root), ("RUNTIME", self.root / "runtime")):
            p = patch.object(model, key, path)
            p.start()
            self.addCleanup(p.stop)

    def test_reuse_and_reject_changed_cache(self):
        cache = self.root / "downloads"
        cache.mkdir()
        path = cache / "part"
        path.write_bytes(b"abc")
        source = ("https://example.org/part", 3, model.digest(path))
        with patch("subprocess.run") as run:
            self.assertEqual(model.download(source), path)
            path.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                model.download(source)
            run.assert_not_called()

    def test_archive_layouts(self):
        for i, prefix in enumerate(("", "nested/")):
            archive = self.root / f"{i}.zip"
            with ZipFile(archive, "w") as z:
                z.writestr(prefix + "strata.py", "ok")
            out = self.root / str(i)
            model.unpack(archive, out, "strata.py")
            self.assertEqual((out / "strata.py").read_text(), "ok")

    def test_partial_runtime_is_not_accepted(self):
        model.RUNTIME.mkdir()
        (model.RUNTIME / "SHA256SUMS").write_text("")
        with self.assertRaises(ValueError):
            model.verify()
        with self.assertRaises(ValueError):
            model.prepare()

    def test_no_redirect_or_proxy(self):
        with patch("http.client.HTTPConnection") as http:
            http.return_value.getresponse.return_value.status = 302
            with self.assertRaises(ValueError):
                model.check()
            http.assert_called_once_with("127.0.0.1", model.PORT, timeout=300)

    def test_wrong_model_prevents_inference(self):
        with patch.object(model, "request", return_value={"data": [{"id": "other"}]}) as req:
            with self.assertRaises(ValueError):
                model.check()
            req.assert_called_once_with("models")


if __name__ == "__main__":
    unittest.main()
