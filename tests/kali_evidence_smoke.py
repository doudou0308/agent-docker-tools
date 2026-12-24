"""Opt-in integration test using the local kali-docker SSH alias and real containers."""

import hashlib
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest
from unittest.mock import patch

from scripts.analyze_offline import collect_samples


class KaliIntegrationTests(unittest.TestCase):
    def test_duplicate_attachments_over_ssh(self):
        fixtures = (b"offline fixture\n" * 4096, bytes(65536))
        types = ("text/plain", "application/octet-stream")
        timings = []
        with TemporaryDirectory() as directory:
            paths = [Path(directory) / f"样本 {i}.bin" for i in range(8)]
            for i, path in enumerate(paths):
                path.write_bytes(fixtures[i % 2])

            for run in range(3):
                # Count actual transfers while letting ssh and Docker do the work.
                with patch("scripts.kali_evidence.subprocess.run", wraps=subprocess.run) as ssh:
                    started = perf_counter()
                    records = collect_samples(paths, kali=True)
                    timings.append(perf_counter() - started)

                for i, path in enumerate(paths):
                    record = records[f"A{i + 1}"]
                    self.assertEqual(record["name"], path.name)
                    self.assertEqual(record["sha256"], hashlib.sha256(fixtures[i % 2]).hexdigest())
                    expected = {"sha256_match": True, "mime_type": types[i % 2]}
                    if i >= 2:
                        expected["reused_from"] = f"A{i % 2 + 1}"
                    self.assertEqual(record.get("kali"), expected, record.get("kali_error"))
                sent = [call.kwargs["input"] for call in ssh.call_args_list]
                self.assertEqual(sent, list(fixtures))
                print(f"Run {run + 1}: {len(sent)} SSH calls, {sum(map(len, sent))} bytes, {timings[-1]:.3f}s")
        print(f"Median collection time: {median(timings):.3f}s")
