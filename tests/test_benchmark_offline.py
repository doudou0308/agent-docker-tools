from io import BytesIO
import unittest
from unittest.mock import patch

from scripts.benchmark_offline import process_stream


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

    def test_rejects_incomplete_responses(self):
        for data in (b'', b'data: [DONE]\n', b'data: {"choices":[{"delta":{"content":"incomplete"}}]}\n'):
            with self.assertRaises(ValueError):
                process_stream(BytesIO(data), 0)
