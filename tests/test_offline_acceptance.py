from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.offline_acceptance import run_acceptance


class OfflineAcceptanceTests(unittest.TestCase):
    def test_model_failure_preserves_partial_case_without_claiming_offline_pass(self):
        with TemporaryDirectory() as directory:
            bundle = Path(directory)
            examples = bundle / "examples"
            examples.mkdir()
            (examples / "topic.txt").write_text("概括两份材料的差异。", encoding="utf-8")
            output = bundle / "results"
            with redirect_stdout(StringIO()), patch("scripts.offline_acceptance.verify", return_value=62), patch(
                "scripts.offline_acceptance.lookup_model", return_value={}
            ), patch("scripts.analyze_offline.request_json", side_effect=RuntimeError("模型请求超时")) as request:
                self.assertFalse(run_acceptance(bundle, output))
            request.assert_called_once()
            summary = json.loads((output / "acceptance.json").read_text(encoding="utf-8"))
            self.assertFalse(summary["verified"])
            self.assertEqual(summary["network_state"], "not_measured")
            self.assertEqual(summary["cases"][0]["model_error"], "模型请求超时")
            self.assertTrue((output / "topic.evidence.json").is_file())
            self.assertIn("部分报告", (output / "topic.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
