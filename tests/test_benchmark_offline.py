from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.benchmark_offline import main, process_stream


class StreamTimingTests(unittest.TestCase):
    def test_only_visible_text_counts(self):
        stream = BytesIO(
            b': keep-alive\n\ndata: {"choices":[{"delta":{"role":"assistant"}}]}\n'
            b'data: {"choices":[{"delta":{"reasoning_content":"thinking"}}]}\n'
            b'data: {"choices":[{"delta":{"content":"ok"}}]}\n'
            b'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"timings":{"predicted_per_second":32}}\n'
            b'data: {"choices":[]}\ndata: [DONE]\n'
        )
        with patch("scripts.benchmark_offline.monotonic", side_effect=[2.5, 4.0]):
            result = process_stream(stream, 2.0)
        self.assertEqual(result["first_text_s"], 0.5)
        self.assertEqual(result["total_s"], 2.0)
        self.assertEqual(result["text"], "ok")
        self.assertEqual(result["server_tokens_s"], 32)

    def test_reports_streamed_model_errors(self):
        stream = BytesIO(b'data: {"error":{"message":"model stopped"}}\n')
        with self.assertRaisesRegex(ValueError, "model stopped"):
            process_stream(stream, 0)

    def test_saves_utf8_results_to_a_new_path(self):
        sample = {"first_text_s": 0.25, "total_s": 1.0, "text": "结果"}
        with TemporaryDirectory() as directory, patch(
            "scripts.benchmark_offline.measure", return_value=sample
        ) as measure, patch("scripts.benchmark_offline.sample_memory"):
            output = Path(directory) / "基准.json"
            args = ["--runs", "1", "--output", str(output)]
            main(args)
            data = output.read_bytes()
            self.assertIn("结果".encode("utf-8"), data)
            result = json.loads(data)
            self.assertEqual(result["runs"], [sample])
            self.assertEqual(result["request"]["max_tokens"], 128)
            self.assertEqual(result["request"]["temperature"], 0)
            self.assertFalse(result["request"]["chat_template_kwargs"]["enable_thinking"])
            with self.assertRaises(SystemExit) as error:
                main(args)
            self.assertEqual(error.exception.code, 1)
            self.assertEqual(measure.call_count, 2)
            self.assertEqual(output.read_bytes(), data)

    def test_rejects_incomplete_responses(self):
        for data in (b'', b'data: [DONE]\n', b'data: {"choices":[{"delta":{"content":"incomplete"}}]}\n'):
            with self.assertRaises(ValueError):
                process_stream(BytesIO(data), 0)
