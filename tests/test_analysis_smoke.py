import unittest
from unittest.mock import Mock, patch

from scripts import analysis_smoke


class ReadinessTests(unittest.TestCase):
    def test_probe_uses_remaining_budget_and_retains_its_error(self):
        server = Mock()
        server.poll.return_value = None
        client = Mock()
        client.open.side_effect = TimeoutError("sample probe expired")
        clock = Mock()
        clock.monotonic.side_effect = [0, 0, 0.5, 1]

        with patch.object(analysis_smoke, "time", clock):
            with self.assertRaisesRegex(RuntimeError, "within 1s.*sample probe expired"):
                analysis_smoke.wait_for_rest(server, client, 1)
        client.open.assert_called_once_with("http://127.0.0.1:8089/check_connection", timeout=1)
        clock.sleep.assert_called_once_with(0.5)

    def test_exited_entrypoint_reports_its_status_without_a_probe(self):
        server = Mock()
        server.poll.return_value = 7
        client = Mock()

        with self.assertRaisesRegex(RuntimeError, "exited before readiness with status 7"):
            analysis_smoke.wait_for_rest(server, client, 180)
        client.open.assert_not_called()
